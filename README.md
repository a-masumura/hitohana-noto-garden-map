# 一人一花 in 能登半島 ガーデンマップ

「一人一花 in 能登半島」のガーデンの位置を示す3D地図です。公式サイト（https://hitori-hitohana-noto.com/ ）に埋め込んで使います。

- 地図：https://a-masumura.github.io/hitori-hitohana-noto-garden-map/

公式サイト（WordPress）にiframeで埋め込むガーデン位置マップです。

## ファイル

| ファイル | 役割 |
|---|---|
| `index.html` | 地図ページ本体（MapLibre GL JS ＋ OpenFreeMap による3D地図） |
| `gardens.geojson` | 各ガーデンの位置・名称・紹介文・写真・記事リンク |
| `positions.json` | 位置の微修正（下の「位置の微修正」）。`gardens.geojson` の位置より優先 |
| `images/` | ガーデンの写真（変換時に公式サイトからダウンロード） |
| `tools/kmz_to_geojson.py` | データ作成スクリプト（Python 3.9以降、追加インストール不要） |
| `tools/download_images.py` | 公式サイト上の写真を `images/` に保存するスクリプト |
| `.github/workflows/download-images.yml` | 上のスクリプトを GitHub 上で実行する（手動実行のみ） |

## 3D表示

- 背景地図と建物は OpenFreeMap（OpenStreetMap のデータ、APIキー・利用登録不要）を使っています。スタイルは positron（淡い配色）。
- 建物は OSM の建物の形を立ち上げた豆腐モデルです。OSM に高さや階数が登録されている建物はその高さ、登録がない建物は `index.html` の `CONFIG.defaultHeight`（6m）になります。
- 地名・道路名は日本語表記（`name:ja`、なければ `name`）に書き換えています。
- 建物はズーム15くらいから表示されます。一覧やピンからガーデンを選ぶと、斜め上から見下ろす視点で近づきます。
- 左上の「3D」で傾き（真上から／斜めから）を切り替え、「全体を表示」で全ガーデンが入る範囲に戻ります。
  右上のコンパスをドラッグすると回転・傾きを変えられます。
- 地図を単独で開いたときは、1本指（マウスのドラッグ・ホイール）でそのまま動かせます。
  WordPress などに iframe で埋め込んだときは、ページのスクロールを邪魔しないよう「Ctrl／⌘＋スクロール」、スマホでは2本指の操作になります（自動で切り替わります）。
- 左上の「航空写真」で、背景を国土地理院の航空写真（全国最新写真）に切り替えられます。航空写真のときは豆腐の建物を消しています。
- OSM の建物データは有志の入力なので、地区によって抜けがあったり、公費解体で無くなった建物が残っていたりします。
  気づいたら OpenStreetMap を直接編集すれば、数日〜数週間で地図にも反映されます。

## しくみ

地図ページは `gardens.geojson`、`positions.json`、`images/` だけを読み込みます。公式サイトへは毎回アクセスしません。

`gardens.geojson` が地図のデータの本体です。地区名・市町・紹介文などは、このファイルを直接（GitHub の画面でも）編集して直せます。
変換スクリプトは、次の2つの場面だけで使います。

- **新しいガーデンの追加**：マイマップのKMZから、まだ `gardens.geojson` に無い号の位置を取り込み、公式サイトの記事で名称などを補う。既存のガーデンには一切手を付けない。
- **公式サイトの内容の反映**（`--refresh`）：記事の文章や写真を差し替えたとき、既存ガーデンの名称・紹介文・写真・記事リンクを更新する。位置・地区名・市町・開設年はそのまま。

| 項目 | 新しいガーデンを追加するときの決め方 |
|---|---|
| 位置 | KMZの地点（名前が「第◯号」で始まるものだけ。駐車場・候補地などは無視） |
| 名称 | 記事タイトルの「第◯号：」より後ろ（「（志賀町草木）」のような地名だけなら空にし、地区名で表示） |
| 紹介文 | 記事の抜粋の最初の2文（地図用の文にしたいときは、記事の「抜粋」欄に書いておく） |
| 写真 | 記事のアイキャッチ画像を `images/garden-25.jpg` のように保存 |
| 地区名 | 紹介文の「◯◯市△△町」の町名。取れなければKMZの名前 |
| 市町 | スクリプトの `MUNICIPALITY` の登録、なければ紹介文の市町名 |
| 開設年 | 記事の公開年 |

位置の微修正は `positions.json`（下の「位置の微修正」）で行います。

## データの更新

リポジトリのフォルダで実行します（インターネット接続が必要）。

### 新しいガーデンを追加する

1. 公式サイトに「第25号：◯◯ガーデン」というタイトルで「ガーデンのご紹介」記事を公開する。
2. スタッフ用マイマップに「第25号 ◯◯」の地点を追加し、KMZを書き出す。
3. 次を実行する。

```bash
python3 tools/kmz_to_geojson.py 書き出したファイル.kmz
```

「第25号を追加しました：◯◯ガーデン／七尾市 和倉町／2027年」のように表示されるので、地区名・市町・開設年が正しいか確認し、
違っていれば `gardens.geojson` を直接直します（次に実行しても上書きされません）。
記事がまだ無いときは位置だけ追加されるので、記事公開後に `--refresh` を実行してください。

### 公式サイトの記事を直したとき

```bash
python3 tools/kmz_to_geojson.py --refresh
```

すべてのガーデンの名称・紹介文（記事の抜粋の最初の2文）・写真・記事リンクが公式サイトの内容に置き換わります。
`gardens.geojson` の紹介文を手で書き換えている場合は、それも上書きされるので注意してください。

### 警告が出たら

- 「第◯号はKMZにありません」→ 地図からは消しません。ガーデンを地図から外すときは `gardens.geojson` からその号を削除する
- 「紹介記事が公式サイトに見つかりません」→ 記事タイトルに「第◯号」が入っているか確認
- 「記事はありますが、地点がありません」→ マイマップに「第◯号 ◯◯」の地点を追加してKMZを書き出す
- 「市町が分かりません」→ `gardens.geojson` の `municipality` を手で入れる

## 写真の保存

`gardens.geojson` の写真が公式サイト上のURLになっているときは、次のどちらかで `images/` に保存できます。

- GitHub の Actions タブ →「写真をダウンロード」→「Run workflow」（数十秒で終わり、自動でコミットされる）
- 手元で `python3 tools/download_images.py` を実行して commit・push

## 位置の微修正

ピンの位置は、ブラウザの「位置調整モード」で直せます（スマホでも可）。

1. `https://a-masumura.github.io/hitori-hitohana-noto-garden-map/?edit` を開く。
2. 一覧からガーデンを選ぶと真上から拡大される。左上の「航空写真」で写真に切り替えると合わせやすい。
3. ピンをドラッグして正しい位置に動かす（複数まとめて動かしてよい）。破線の輪が付いたピンが今回動かしたもの。
4. 「保存」→「コピー」→「GitHubで開く」。GitHub の編集画面で中身を全部消して貼り付け、「Commit changes…」で保存する。
5. 数分で公開中の地図に反映される。

- 修正した位置は `positions.json` に「号数: [経度, 緯度]」の形で記録され、`gardens.geojson`（マイマップ由来）の位置より優先されます。
  過去に修正したガーデンは、位置調整モードでピンの右上に黒い点が付きます。
- マイマップ側の位置に戻したいときは、`positions.json` からその号の行を消します（最後の行の後ろにカンマを残さないよう注意）。
- 変換スクリプトを実行し直しても `positions.json` は変わらないので、修正は消えません。

## 初期表示

最初は七尾湾周辺を斜めから見た3D表示になります。範囲と角度は `index.html` の `CONFIG.initialView`
（`bounds`：南西端と北東端の[経度, 緯度]、`pitch`：傾き、`bearing`：向き）で変えられます。
「全体を表示」を押すと全ガーデンが入る範囲（真上から）に切り替わります。

## 公開（GitHub Pages）

このリポジトリの `main` ブランチをそのまま GitHub Pages で公開します。

1. GitHub のリポジトリで Settings → Pages を開く。
2. Source を「Deploy from a branch」、Branch を `main` ／ `/ (root)` にして保存。
3. 数分後、`https://a-masumura.github.io/hitori-hitohana-noto-garden-map/` で地図が表示される。

> 非公開（private）リポジトリで Pages を使うには、GitHub Pro などの有料プラン（教員向けの GitHub Education 特典でも可）が必要です。
> リポジトリが非公開でも、Pages で公開した地図ページ自体は誰でも見られます。

## WordPress への埋め込み

ページに「カスタムHTML」ブロックを置き、次を貼ります。

```html
<iframe src="https://a-masumura.github.io/hitori-hitohana-noto-garden-map/"
        title="一人一花 in 能登半島 ガーデンマップ"
        style="width:100%; height:620px; border:0; border-radius:8px;"
        loading="lazy"></iframe>
```

- 個別のガーデン記事に、そのガーデンを開いた状態で埋め込むときは、URLの末尾に `?no=5` のように号数を付けます。
- 「詳しく見る」は iframe の外側（親ページ）で記事を開きます。

## 更新のしかた

1. 上の「データの更新」でスクリプトを実行する（`gardens.geojson` と `images/` が更新される）。
2. 変更をコミットして push する。

```bash
git add gardens.geojson images
git commit -m "ガーデン情報を更新"
git push
```

push すると数分で GitHub Pages の地図に反映されます。
スタッフ用マイマップの KMZ は `.gitignore` でリポジトリに入らないようにしています（駐車場・候補地などを含むため）。

## ライセンス・クレジット

### ソースコード

`index.html` と `tools/` のソースコードは [MIT License](LICENSE) です。

### ガーデンの情報・写真

`gardens.geojson` に収録したガーデンの名称・紹介文・記事リンク、および `images/` の写真は、
一人一花 in 能登半島 実行委員会の公式サイト（https://hitori-hitohana-noto.com/ ）の内容を元にしています。
著作権は実行委員会および各撮影者にあり、MIT License の対象外です。
地図の表示以外の目的で利用する場合は、実行委員会にお問い合わせください。

### 地図データ・ライブラリ

地図の表示には次のデータとライブラリを使っています。地図上の帰属表示（右下）は消さないでください。

| 名称 | 用途 | ライセンス |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | 背景地図・建物の形と高さ | © OpenStreetMap contributors, ODbL |
| [OpenMapTiles](https://openmaptiles.org/) | ベクトルタイルのスキーマ・スタイル | © OpenMapTiles, CC-BY 4.0 / BSD-3-Clause |
| [OpenFreeMap](https://openfreemap.org/) | タイル配信（positron スタイル） | 無料・APIキー不要 |
| [国土地理院 全国最新写真（シームレス）](https://maps.gsi.go.jp/development/ichiran.html) | 航空写真 | 国土地理院タイル利用規約（出典の明示） |
| [MapLibre GL JS](https://maplibre.org/) | 地図の描画 | BSD-3-Clause |
| [Google マップ](https://www.google.com/maps) | ポップアップの「ルート案内」リンク先のみ | — |

## お問い合わせ

- ガーデン・活動について：一人一花 in 能登半島 実行委員会（https://hitori-hitohana-noto.com/ ）
- 地図の仕組みについて：益邑明伸（工学院大学 建築学部 まちづくり学科 益邑研究室、https://masumura-lab.jp/ ）
