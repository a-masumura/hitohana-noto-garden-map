#!/usr/bin/env python3
"""スタッフ用GoogleマイマップのKMZと公式サイトの「ガーデンのご紹介」記事から、
公開用のガーデンマップデータ（GeoJSON）を作る。

使い方（リポジトリのフォルダで実行）:
    python3 tools/kmz_to_geojson.py 書き出したファイル.kmz   … 位置もKMZから作り直す
    python3 tools/kmz_to_geojson.py                          … 位置は今の gardens.geojson のまま、
                                                               公式サイトの情報と写真だけ更新する

    出力: gardens.geojson（位置・名称・紹介文・写真・記事リンク）
          images/garden-NN.jpg など（記事のアイキャッチ画像をダウンロードしたもの）

オプション:
    --out PATH         出力先（既定: gardens.geojson）
    --no-wp            公式サイトから取得しない（位置だけ更新）
    --no-images        画像をダウンロードせず、公式サイト上の画像URLをそのまま記録する
    --wp-base URL      公式サイトのURL（既定: https://hitori-hitohana-noto.com）
    --category ID      「ガーデンのご紹介」カテゴリID（既定: 8）

抽出ルール:
    KMZのうち名前が「第◯号」で始まる地点だけを残す（駐車場・候補地・ホームセンター・宿は除外）。
    公式サイトの記事とは、記事タイトルの「第◯号」で結び付ける。
    市町名は下の MUNICIPALITY に号数で登録する。未登録の号は警告を出す。

標準ライブラリだけで動きます（追加インストール不要）。
"""
import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

NS = {"k": "http://www.opengis.net/kml/2.2"}

# 号数 → 市町。新しいガーデンが増えたらここに追記する。
MUNICIPALITY = {
    1: "七尾市", 2: "七尾市", 3: "輪島市", 4: "珠洲市", 5: "穴水町",
    6: "穴水町", 7: "珠洲市", 8: "志賀町", 9: "志賀町", 10: "輪島市",
    11: "能登町", 12: "七尾市", 13: "七尾市", 14: "氷見市", 15: "七尾市",
    16: "七尾市", 17: "七尾市", 18: "氷見市", 19: "珠洲市", 20: "輪島市",
    21: "輪島市", 22: "穴水町", 23: "輪島市", 24: "七尾市",
}


def opened_year(no: int) -> int:
    """開設年。第14号までが2025年、第15号以降が2026年。"""
    return 2025 if no <= 14 else 2026


NO_RE = re.compile(r"第\s*(\d+)\s*号")
UA = {"User-Agent": "Mozilla/5.0 (compatible; hitohana-map-builder/1.0; +https://github.com/a-masumura/hitori-hitohana-noto-garden-map)"}


# ---------- KMZ ----------
def clean_area(rest: str) -> str:
    """「9月19日_三井」「珠洲＃1」などから地区名だけを取り出す。"""
    rest = unicodedata.normalize("NFKC", rest).strip()
    rest = re.sub(r"^\d+月\d+日[_\s]*", "", rest)
    rest = re.sub(r"\s*#\s*\d+$", "", rest)
    return rest.strip(" _")


def read_kmz(path: str) -> list[dict]:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("doc.kml"))
    gardens, seen = [], set()
    for pm in root.iter(f"{{{NS['k']}}}Placemark"):
        name = (pm.findtext("k:name", namespaces=NS) or "").strip()
        m = re.match(r"^第\s*(\d+)\s*号\s*(.*)$", name)
        if not m:
            continue
        no = int(m.group(1))
        if no in seen:
            warn(f"KMZに第{no}号が複数あります（{name}）。最初のものを使います")
            continue
        coord = pm.find(".//k:Point/k:coordinates", NS)
        if coord is None:
            continue
        lon, lat, *_ = [float(v) for v in coord.text.strip().split(",")]
        seen.add(no)
        gardens.append({"no": no, "area": clean_area(m.group(2)), "lon": lon, "lat": lat})
    return sorted(gardens, key=lambda g: g["no"])


def read_geojson(path: Path) -> list[dict]:
    """既存の gardens.geojson から位置と地区名を読む（KMZを使わずに公式サイトの情報だけ更新するとき）。"""
    gj = json.loads(path.read_text(encoding="utf-8"))
    out = []
    for f in gj["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        out.append({"no": int(p["no"]), "area": p.get("area", ""), "lon": lon, "lat": lat})
    return sorted(out, key=lambda g: g["no"])


# ---------- WordPress ----------
class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, d):
        self.parts.append(d)


def html_to_text(s: str) -> str:
    p = _Text()
    p.feed(s or "")
    t = html.unescape("".join(p.parts))
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*(\[…\]|\[\.\.\.\]|…?\s*続きを読む.*)$", "", t)
    return t.strip()


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def fetch_wp(base: str, category: int) -> dict[int, dict]:
    posts, page = [], 1
    while True:
        url = (f"{base}/wp-json/wp/v2/posts?categories={category}&per_page=100&page={page}"
               f"&_embed=wp:featuredmedia")
        batch = get_json(url)
        posts += batch
        if len(batch) < 100:
            break
        page += 1

    out = {}
    for p in posts:
        title = html_to_text(p.get("title", {}).get("rendered", ""))
        m = NO_RE.search(title)
        if not m:
            continue
        no = int(m.group(1))
        name = re.sub(r"^.*?第\s*\d+\s*号[：:\s]*", "", title).strip()
        if re.fullmatch(r"[（(].*[)）]", name):   # 「（七尾市中島町）」のような名称未定
            name = ""
        media = (p.get("_embedded", {}).get("wp:featuredmedia") or [{}])[0] or {}
        sizes = media.get("media_details", {}).get("sizes", {})
        img = next((sizes[k]["source_url"] for k in ("medium_large", "large", "medium") if k in sizes),
                   media.get("source_url", ""))
        if no in out:
            warn(f"公式サイトに第{no}号の記事が複数あります。新しい方を使います")
            continue  # APIは新しい順に返す
        out[no] = {
            "name": name,
            "text": html_to_text(p.get("excerpt", {}).get("rendered", "")),
            "link": p.get("link", ""),
            "image": img,
        }
    return out


def download(url: str, dest: Path) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            dest.write_bytes(r.read())
        return True
    except Exception as e:  # noqa: BLE001
        warn(f"画像を取得できませんでした: {url}（{e}）")
        return False


def warn(msg: str) -> None:
    print(f"警告: {msg}", file=sys.stderr)


# ---------- main ----------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kmz", nargs="?", help="マイマップから書き出したKMZ（省略すると今の gardens.geojson の位置を使う）")
    ap.add_argument("--out", default="gardens.geojson")
    ap.add_argument("--no-wp", action="store_true")
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--wp-base", default="https://hitori-hitohana-noto.com")
    ap.add_argument("--category", type=int, default=8)
    a = ap.parse_args()

    out_path = Path(a.out)
    gardens = read_kmz(a.kmz) if a.kmz else read_geojson(out_path)

    wp = {}
    if not a.no_wp:
        wp = fetch_wp(a.wp_base.rstrip("/"), a.category)
        print(f"公式サイトから{len(wp)}件の記事を取得しました")
        if not wp:
            sys.exit("エラー: 公式サイトから記事を1件も取得できませんでした。gardens.geojson は更新しません")
        for no in sorted(set(wp) - {g['no'] for g in gardens}):
            warn(f"第{no}号の記事はありますが、KMZに地点がありません（地図には載りません）")

    img_dir = out_path.parent / "images"
    features = []
    for g in gardens:
        no = g["no"]
        muni = MUNICIPALITY.get(no, "")
        if not muni:
            warn(f"第{no}号の市町が未登録です（MUNICIPALITY に追記してください）")
        info = wp.get(no, {})
        if not a.no_wp and not info:
            warn(f"第{no}号の紹介記事が公式サイトに見つかりません")

        image = info.get("image", "")
        if image and not a.no_images:
            img_dir.mkdir(parents=True, exist_ok=True)
            ext = Path(urlparse(image).path).suffix.lower() or ".jpg"
            dest = img_dir / f"garden-{no:02d}{ext}"
            if download(image, dest):
                image = f"images/{dest.name}"

        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(g["lon"], 7), round(g["lat"], 7)]},
            "properties": {
                "no": no,
                "name": info.get("name", ""),
                "area": g["area"],
                "municipality": muni,
                "year": opened_year(no),
                "text": info.get("text", ""),
                "image": image,
                "link": info.get("link", ""),
            },
        })

    out_path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"{len(features)}件を書き出しました: {out_path}")


if __name__ == "__main__":
    main()
