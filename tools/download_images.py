#!/usr/bin/env python3
"""gardens.geojson の写真URL（公式サイト上の画像）をダウンロードして images/ に保存し、
gardens.geojson の image をリポジトリ内のパス（images/garden-NN.jpg）に書き換える。

使い方（リポジトリのフォルダで実行。GitHub Actions の「写真をダウンロード」からも実行できる）:
    python3 tools/download_images.py

すでにリポジトリ内のパスになっている写真はそのまま。標準ライブラリだけで動きます。
"""
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse, unquote

GEOJSON = Path("gardens.geojson")
IMG_DIR = Path("images")
UA = {"User-Agent": "Mozilla/5.0 (compatible; hitohana-map-builder/1.0; "
                    "+https://github.com/a-masumura/hitori-hitohana-noto-garden-map)"}


def main() -> None:
    gj = json.loads(GEOJSON.read_text(encoding="utf-8"))
    IMG_DIR.mkdir(exist_ok=True)
    done = failed = 0
    for f in gj["features"]:
        p = f["properties"]
        url = p.get("image", "")
        if not url.startswith("http"):
            continue
        ext = Path(unquote(urlparse(url).path)).suffix.lower() or ".jpg"
        dest = IMG_DIR / f"garden-{int(p['no']):02d}{ext}"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                dest.write_bytes(r.read())
            p["image"] = dest.as_posix()
            done += 1
            print(f"第{p['no']}号: {dest}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"警告: 第{p['no']}号の写真を取得できませんでした（{e}）", file=sys.stderr)

    GEOJSON.write_text(json.dumps(gj, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{done}件を保存しました" + (f"（{failed}件失敗）" if failed else ""))
    if failed and not done:
        sys.exit(1)


if __name__ == "__main__":
    main()
