#!/usr/bin/env python3
"""スタッフ用GoogleマイマップのKMZから新しいガーデンを見つけて gardens.geojson に追加し、
名称・紹介文・写真・記事リンクを公式サイトの「ガーデンのご紹介」記事で補う。

使い方（リポジトリのフォルダで実行）:
    python3 tools/kmz_to_geojson.py 書き出したファイル.kmz
        … KMZにあって gardens.geojson にまだ無い号だけを追加する（既存のガーデンは一切変更しない）
    python3 tools/kmz_to_geojson.py --refresh
        … 既存の全ガーデンの名称・紹介文・写真・記事リンクを公式サイトの内容で更新する
          （位置・地区名・市町・開設年は変えない）

    出力: gardens.geojson、images/garden-NN.jpg など（記事のアイキャッチ画像）

オプション:
    --out PATH         gardens.geojson の場所（既定: gardens.geojson）
    --no-images        画像をダウンロードせず、公式サイト上の画像URLをそのまま記録する
    --wp-base URL      公式サイトのURL（既定: https://hitori-hitohana-noto.com）
    --category ID      「ガーデンのご紹介」カテゴリID（既定: 8）

追加するガーデンの各項目:
    位置      … KMZの地点（名前が「第◯号」で始まるものだけ。駐車場・候補地などは無視）
    名称      … 記事タイトルの「第◯号：」より後ろ（「（志賀町草木）」のような地名だけなら空）
    紹介文    … 記事の抜粋の最初の2文
    地区名    … 紹介文の「◯◯市△△町」から取った町名。取れなければKMZの名前
    市町      … MUNICIPALITY の登録、なければ紹介文の市町名
    開設年    … 記事の公開年
    追加後に地区名などを手で直しても、次に実行したときに上書きされることはありません。
    位置の微修正は positions.json で行います。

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
            "date": p.get("date", ""),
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


# ---------- 新しいガーデンの補完 ----------
MUNI_RE = re.compile(r"(七尾市|輪島市|珠洲市|氷見市|羽咋市|かほく市|志賀町|穴水町|能登町|中能登町|宝達志水町)")


def first_sentences(text: str, n: int = 2) -> str:
    parts = re.findall(r"[^。！？]*[。！？]", text)
    return "".join(parts[:n]).strip() or text


def guess_muni(text: str) -> str:
    m = MUNI_RE.search(text)
    return m.group(1) if m else ""


def guess_area(text: str, muni: str) -> str:
    """「七尾市田鶴浜町の…」→「田鶴浜町」"""
    if not muni:
        return ""
    m = re.search(re.escape(muni) + r"([^\s、。,，の（(「]{1,8}?[町村])", text)
    return m.group(1) if m else ""


def save_image(url: str, no: int, img_dir: Path, enabled: bool) -> str:
    if not url or not enabled:
        return url
    img_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(urlparse(url).path).suffix.lower() or ".jpg"
    dest = img_dir / f"garden-{no:02d}{ext}"
    return f"images/{dest.name}" if download(url, dest) else url


# ---------- main ----------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kmz", nargs="?", help="マイマップから書き出したKMZ（新しいガーデンを追加する）")
    ap.add_argument("--refresh", action="store_true", help="既存ガーデンの名称・紹介文・写真・記事リンクを公式サイトで更新")
    ap.add_argument("--out", default="gardens.geojson")
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--wp-base", default="https://hitori-hitohana-noto.com")
    ap.add_argument("--category", type=int, default=8)
    a = ap.parse_args()
    if not a.kmz and not a.refresh:
        ap.error("KMZファイルを指定するか、--refresh を付けてください")

    out_path = Path(a.out)
    img_dir = out_path.parent / "images"
    gj = json.loads(out_path.read_text(encoding="utf-8"))
    features = gj["features"]
    existing = {int(f["properties"]["no"]) for f in features}

    new = []
    if a.kmz:
        kmz = read_kmz(a.kmz)
        new = [g for g in kmz if g["no"] not in existing]
        for no in sorted(existing - {g["no"] for g in kmz}):
            warn(f"第{no}号はKMZにありません（地図からは消さずに残します。消すときは gardens.geojson から手で削除）")
        if not new:
            print("新しいガーデンはありませんでした")

    wp = {}
    if new or a.refresh:
        wp = fetch_wp(a.wp_base.rstrip("/"), a.category)
        print(f"公式サイトから{len(wp)}件の記事を取得しました")
        if not wp:
            sys.exit("エラー: 公式サイトから記事を1件も取得できませんでした。gardens.geojson は更新しません")

    # 既存ガーデンの更新（--refresh のときだけ。位置・地区名・市町・開設年は変えない）
    if a.refresh:
        for f in features:
            p = f["properties"]
            info = wp.get(int(p["no"]))
            if not info:
                warn(f"第{p['no']}号の紹介記事が公式サイトに見つかりません（そのままにします）")
                continue
            p["name"] = info["name"]
            p["text"] = first_sentences(info["text"])
            p["link"] = info["link"]
            p["image"] = save_image(info["image"], int(p["no"]), img_dir, not a.no_images)
        print(f"既存の{len(features)}件を公式サイトの内容で更新しました")

    # 新しいガーデンの追加
    for g in new:
        no = g["no"]
        info = wp.get(no, {})
        if not info:
            warn(f"第{no}号の紹介記事が公式サイトにまだありません（位置だけ追加します。記事公開後に --refresh で補えます）")
        text = first_sentences(info.get("text", ""))
        muni = MUNICIPALITY.get(no) or guess_muni(text)
        area = guess_area(text, muni) or g["area"]
        year = int(info["date"][:4]) if info.get("date") else opened_year(no)
        if not muni:
            warn(f"第{no}号の市町が分かりません（gardens.geojson の municipality を手で入れてください）")
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(g["lon"], 7), round(g["lat"], 7)]},
            "properties": {
                "no": no,
                "name": info.get("name", ""),
                "area": area,
                "municipality": muni,
                "year": year,
                "text": text,
                "image": save_image(info.get("image", ""), no, img_dir, not a.no_images),
                "link": info.get("link", ""),
            },
        })
        print(f"第{no}号を追加しました：{info.get('name') or '(名称なし)'}／{muni} {area}／{year}年")

    for no in sorted(set(wp) - existing - {g["no"] for g in new}):
        warn(f"第{no}号の記事はありますが、地点がありません（マイマップに追加してKMZを書き出してください）")

    if new or a.refresh:
        features.sort(key=lambda f: int(f["properties"]["no"]))
        out_path.write_text(json.dumps(gj, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{out_path} を更新しました（全{len(features)}件）")


if __name__ == "__main__":
    main()
