# 『水經注』歴史水系GIS (Shuijingzhu Interactive Historical River GIS)

北魏・酈道元撰**『水經注』**（Wikisource底本）の全40巻＋原序を構文解析・固有表現抽出（NER）・空間同定・現代日本語全訳し、インタラクティブに可視化した歴史水系情報システム（WebGIS）です。

---

## 🌟 プロジェクトの概要と特徴

1. **『水經注』全40巻＋原序の完全構造化**
   - **125水系／項目・713条**：經文（上流→下流）と酈道元注を分離・構造化
   - **8,855箇所**の沿線スポット（支流・故城・山岳・関津・祠廟・陵墓）を注文から抽出
   - **77件**の合流・分流ベクトル、**159語**のグロッサリー用語解説を収録
   - **22書**の主要引用典籍（『地理志』『山海經』『竹書紀年』『十三州志』『魏土地記』等）を地域分布と連動して可視化

2. **漢文原文と現代日本語全訳の統合**
   - 經文全713条の日本語訳（手動242条＋自動471条、カバー率100%）
   - 注文あり全638条の現代日本語全訳（うち53条は手作業による名文・詳説和訳、カバー率100%）

3. **『水経注図』データベースとの座標照合・検証**
   - 譚其驤『中国歴史地図集』準拠のアンカーに加え、注文スポット8,855件のうち3,031件（34.2%）を『水経注図』DB本図の地名座標へ割当（未一致分は流路線形補間）
   - 山東半島周辺は清代主要24地点、中原〜淮北（開封・曲阜・陳周辺）は清代府県城59地点による局所残差TPS補正を、互いに重ならない余弦窓付きで適用（窓外は従来の2次多項式）
   - 照合・監査レポートおよびベンチマーク結果を `verification/` に格納

---

## 🗺 主な機能

- **水系輿図**：復元流路・經文ノード・ズームに応じた沿線古跡・北魏期（520年）水系・現代省境を表示
- **流下トレース**：対象河川を上流から下流へ1条ずつカメラ追従しながら經注を辿る自動再生機能
- **支流・合流網**：支流合流（注之）と分流（出焉）の方向ベクトルを強調表示
- **沿線古跡**：カテゴリ別（支流／故城／山岳／関津／祠廟・陵墓）フィルタ表示
- **典籍分布**：引用典籍別の出現密度・分布を可視化
- **地形ベースマップ切替**：色別標高＋陰影起伏（Natural Earth）とモノクロ陰影の切替
- **文字サイズ調整・名文フィルタ・全文検索（日本語新字体でも繁体字表示の地名・河川名を検索可能）・原序モーダル・データ精度レポートモーダル**
- **初学者向け使い方ガイド**：`guide.html`。コンテンツ概要・基本操作・画面の見方・5つの表示モード・レイヤーの見方・見どころ・注意点を解説。ヘッダーの「はじめに」ボタンから遷移

---

## 📂 ディレクトリ構成

```text
.
├── index.html                        # メインWebGISアプリケーション
├── guide.html                        # 初学者向け使い方ガイド
├── css/
│   ├── style.css                     # ベーススタイルシート
│   ├── shuijingzhu.css               # 水經注GIS固有スタイル
│   └── guide.css                     # 使い方ガイド用スタイル
├── js/
│   ├── app.js                          # WebGISコントローラ・地図投影・UI制御・遅延読込
│   ├── china_geo_data.js               # 現代省境・北魏期水系データ
│   ├── shuijingzhu_atlas_data.js       # 初期表示用コアデータバンドル（流路・ノード・統計）
│   ├── shuijingzhu_atlas_landmarks.js  # 注文抽出スポット配列（8,855件・ズーム/切替時に遅延読込）
│   └── texts/                          # 經文・注文・現代日本語訳の系統別チャンク（11ファイル・オンデマンド読込）
├── assets/
│   ├── favicon.svg
│   ├── terrain_relief_color.webp     # 色別標高＋陰影起伏ベースマップ
│   └── terrain_relief.webp           # モノクロ陰影ベースマップ
├── geojson/                          # 各種GeoJSONデータ
│   ├── rivers.geojson                # 復元流路
│   ├── jing_nodes.geojson            # 經文通過ノード（713条）
│   ├── zhu_landmarks.geojson         # 注文抽出スポット（8,855件）
│   ├── confluences.geojson           # 合流・分流ベクトル（77件）
│   └── citations.geojson             # 引用典籍分布（465条）
├── data/                             # 解析・翻訳・検証中間データ（JSON）
├── 原文/                             # 『水經注』全40巻＋原序 漢文テキスト
├── verification/                     # 『水経注図』照合・監査レポート（_cacheは除外）
└── scripts/                          # 構築・検証・デプロイ用Pythonスクリプト
```

---

## 🚀 ローカルでの実行方法

ローカルHTTPサーバーを起動してブラウザからアクセスしてください：

```bash
python -m http.server 8000
```

ブラウザで `http://localhost:8000` を開くと『水經注』歴史水系GISが表示されます。

---

## 🛠 構築パイプライン

```bash
python scripts/00_fetch_base_assets.py       # 基礎地理・地形アセット取得
python scripts/01_fetch_texts.py --all       # Wikisourceから全40巻＋原序取得
python scripts/02_parse_and_ner.py           # 經注分離・固有表現抽出・典籍解析
python scripts/03_build_geo_and_bundle.py    # 空間同定・『水経注図』座標割当・GeoJSON/JS生成
python scripts/build_hydro_rivers.py         # HydroRIVERS v1.0 への流路スナップ＆古流路保護
python scripts/03_build_geo_and_bundle.py    # ルーティング済み流路をGeoJSON/JSへ反映
python scripts/04_verify_against_yangtu.py   # 『水経注図』との照合・精度検証
python scripts/ftp_upload_shuijingzhu.py --with-portal  # FTPアップロード（環境変数使用）
```

---

## 📜 クレジット・出典

- **底本テキスト**：Wikisource『水經注』（北魏・酈道元 撰）
- **河川流路ベクター**：HydroRIVERS v1.0（WWF / HydroSHEDS、CC-BY-4.0）＋北魏期主要改道区間は古流路保持
- **基礎地理データ**：`taiping-huanyuji-atlas`（CHGIS準拠・北魏520年水系）
- **地形データ**：Natural Earth（パブリックドメイン）
- **座標照合参照**：『水経注図』データベース（https://static.toyobunko-lab.jp/suikeichuzu/）
- **高密度水系レイヤー**：『水経注図』本図のベクター白線抽出・ジオリファレンス済み（`geojson/suikeichuzu_hydro_dense.geojson`、`js/suikeichuzu_hydro_lines.js`。詳細は `verification/suikeichuzu_hydro_report.md`）。背景水系と同時表示する場合、白線水系は赤系で描画し背景水系を自動減光する。原図の歪みを含むため背景水系と位置が完全一致しない箇所がある（データは原図どおり保持）。
- **長城レイヤー（データ）**：『水経注図』本図の長城レイヤー抽出・ジオリファレンス済み（`geojson/suikeichuzu_wall.geojson`、`js/suikeichuzu_wall_lines.js`。詳細は `verification/suikeichuzu_wall_report.md`。現状はWebGIS未表示）
- **開発**：`akiasahi2008-hue`
