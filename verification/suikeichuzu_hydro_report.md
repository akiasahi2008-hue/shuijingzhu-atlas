# 『水経注図』白線水系 抽出・ジオリファレンスレポート

## 概要

- ソース: `全部入り/水経注図_合成.pdf`（東洋文庫『水経注図』DB本図のベクター合成版）
- 抽出: 白ストローク（RGB≈1,1,1）のパスを収集し、同一ジオメトリの重複描画を除去
- ジオリファレンス: PDFラベル ↔ DB地名ラベル（`index_river.json` 本図21,245点）の同名対応から
  PDF(pt)->DB(px) アフィンを推定し、`scripts/yangtu_geo.py` の制御点59点・2次多項式で WGS84 へ

## アフィン変換（PDF pt -> DB px）

```
db_x = 6.903201 * pdf_x + 1462.895
db_y = 6.904290 * pdf_y + -393.496
```

- ラベル照合ペア: 2,274（ブートストラップ一意名1,135組＋RANSAC/反復精緻化、最終許容60px・残差60px以上を除外）
- 照合残差（DB px）: median 31.1 / mean 31.6 / p90 53.0 / max 60.1
- 参考: 1 DB px ≈ 0.078 km（DB→WGS84多項式自体の残差は LOO 中央値 15.1km、`verification/REPORT.md`）

## 抽出結果

- 線分（LineString）数: 5,732 / 頂点総数: 39,060
- 線幅クラス: 0（太） 455 / 1（中） 2,137 / 2（細） 3,140 / 3（極細） 0
- 簡略化: RDP 1.1pt（≈0.6km）

## 出力

- `geojson/suikeichuzu_hydro_dense.geojson`（WGS84・属性 cls/w/n）
- `js/suikeichuzu_hydro_lines.js`（WebGIS用バンドル・座標3桁）
- `verification/_cache/suikeichuzu_white_hydro_overlay.png`（抽出QAオーバーレイ）

## 既知の限界

- 『水経注図』自体の歪み（計里画方格子と経緯度の非線形差）により、局的に数十kmのズレがある
- 中原図オーバーレイ領域は本図より高精細な線が入るが、座標系は同一パラメータで接合済み
- 白線には河川のほか海岸線・湖岸・一部の記号線を含む（名称は付与していない）
