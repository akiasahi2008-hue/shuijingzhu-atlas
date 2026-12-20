# HydroRIVERS v1.0 河川ルーティング検証レポート

- 対象セグメント数: **126**（うち実河川 124、伝説伏流 2）
- HydroRIVERS 区間採用率: **416 / 533 (78.0%)**
- ソース内訳: `baseline_smoothed`: 21, `historical_course`: 1, `historical_myth`: 2, `hybrid_historical`: 2, `hydrorivers`: 51, `hydrorivers_partial`: 49
- 総頂点数: **710 → 4,576**
- 蛇行係数（中央値）: **1.02 → 1.33**（最大 12.77）

## 主要・全セグメント一覧

| seg_id | 河川名 | rank | ソース | 採用区間 | 頂点数(前→後) | 蛇行係数(前→後) | 全長(km) |
|---|---|---:|---|---:|---:|---:|---:|
| `heshui_real` | 河水 | 1 | `hybrid_historical` | 44/48 | 60→415 | 1.78→2.21 | 3792.2 |
| `heshui_myth` | 河水 | 1 | `historical_myth` | 0/0 | 8→8 | 1.11→1.11 | 2120.8 |
| `heshui_congling` | 河水 | 1 | `historical_myth` | 0/0 | 5→5 | 1.03→1.03 | 1378.2 |
| `jiangshui_main` | 江水 | 1 | `hydrorivers_partial` | 38/40 | 41→274 | 1.55→2.05 | 2424.0 |
| `mianshui_upper` | 沔水 | 2 | `hydrorivers_partial` | 24/25 | 26→185 | 1.10→1.51 | 1220.2 |
| `mianshui_lower` | 沔水 | 2 | `hydrorivers_partial` | 13/14 | 15→105 | 1.24→1.56 | 1092.5 |
| `huaishui_main` | 淮水 | 2 | `hydrorivers_partial` | 20/21 | 22→119 | 1.09→1.48 | 907.3 |
| `jishui_north` | 濟水 | 2 | `hybrid_historical` | 9/9 | 27→53 | 1.18→1.26 | 777.4 |
| `jishui_south` | 濟水 | 2 | `historical_course` | 0/0 | 13→15 | 1.04→1.05 | 301.3 |
| `weishui_main` | 渭水 | 2 | `hydrorivers_partial` | 17/18 | 19→74 | 1.04→1.17 | 664.0 |
| `fenshui_main` | 汾水 | 2 | `hydrorivers` | 17/17 | 18→69 | 1.18→1.38 | 588.0 |
| `luoshui_main` | 洛水 | 2 | `hydrorivers_partial` | 8/9 | 10→24 | 1.03→1.08 | 331.0 |
| `yishui_main` | 伊水 | 3 | `hydrorivers` | 5/5 | 6→24 | 1.01→1.20 | 166.4 |
| `chanshui_main` | 瀍水 | 4 | `hydrorivers` | 2/2 | 3→2 | 1.04→1.00 | 14.5 |
| `jianshui_main` | 澗水 | 4 | `hydrorivers` | 1/1 | 2→6 | 1.00→1.18 | 32.8 |
| `kuaishui_main` | 澮水 | 4 | `hydrorivers` | 3/3 | 4→13 | 1.02→1.44 | 78.2 |
| `sushui_main` | 涑水 | 4 | `hydrorivers` | 4/4 | 5→18 | 1.04→1.28 | 116.6 |
| `yuangongshui_main` | 原公水 | 4 | `hydrorivers` | 1/1 | 2→8 | 1.00→1.68 | 51.4 |
| `dongguoshui_main` | 洞過水 | 4 | `hydrorivers_partial` | 1/2 | 3→6 | 1.00→1.08 | 92.2 |
| `jinshui_main` | 晉水 | 4 | `hydrorivers` | 1/1 | 2→4 | 1.00→1.17 | 10.4 |
| `zhanshui_main` | 湛水 | 4 | `hydrorivers_partial` | 2/3 | 4→7 | 1.11→1.68 | 52.2 |
| `r_v09_01_main` | 清水 | 4 | `hydrorivers` | 3/3 | 4→16 | 1.00→1.65 | 108.8 |
| `r_v09_02_main` | 沁水 | 3 | `hydrorivers_partial` | 6/7 | 8→83 | 1.17→1.81 | 416.9 |
| `r_v09_03_main` | 淇水 | 2 | `hydrorivers_partial` | 9/13 | 14→56 | 3.33→4.59 | 341.7 |
| `r_v09_04_main` | 蕩水 | 4 | `hydrorivers` | 1/1 | 2→12 | 1.00→1.14 | 62.2 |
| `r_v09_05_main` | 洹水 | 4 | `baseline_smoothed` | 0/3 | 4→6 | 1.18→1.20 | 117.3 |
| `r_v10_01_main` | 濁漳水 | 2 | `hydrorivers_partial` | 10/16 | 17→59 | 2.09→2.66 | 942.0 |
| `r_v10_02_main` | 清漳水 | 4 | `hydrorivers_partial` | 1/2 | 3→28 | 1.42→1.68 | 176.0 |
| `r_v11_01_main` | 易水 | 4 | `hydrorivers` | 3/3 | 4→18 | 1.25→1.54 | 101.0 |
| `r_v11_02_main` | 滱水 | 2 | `hydrorivers_partial` | 6/7 | 8→60 | 3.15→4.38 | 497.7 |
| `r_v12_01_main` | 聖水 | 4 | `hydrorivers_partial` | 1/3 | 4→12 | 1.00→1.18 | 122.7 |
| `r_v12_02_main` | 巨馬河 | 4 | `hydrorivers_partial` | 1/3 | 4→11 | 1.05→1.14 | 217.7 |
| `r_v13_01_main` | 㶟水 | 2 | `hydrorivers` | 4/4 | 5→74 | 1.15→1.44 | 524.5 |
| `r_v14_01_main` | 濕餘水 | 4 | `hydrorivers_partial` | 1/2 | 3→16 | 1.04→1.13 | 154.2 |
| `r_v14_02_main` | 沽河 | 4 | `hydrorivers` | 3/3 | 4→64 | 1.06→1.37 | 344.9 |
| `r_v14_03_main` | 鮑丘水 | 4 | `hydrorivers` | 2/2 | 3→28 | 1.09→1.80 | 175.4 |
| `r_v14_04_main` | 濡水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 42.3 |
| `r_v14_05_main` | 大遼水 | 2 | `hydrorivers_partial` | 1/2 | 3→34 | 1.38→1.83 | 192.6 |
| `r_v14_06_main` | 小遼水 | 4 | `hydrorivers` | 1/1 | 2→38 | 1.00→1.52 | 210.9 |
| `r_v14_07_main` | 浿水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 179.9 |
| `r_v16_01_main` | 穀水 | 4 | `hydrorivers` | 2/2 | 3→12 | 1.03→1.27 | 75.1 |
| `r_v16_02_main` | 甘水 | 4 | `hydrorivers` | 1/1 | 2→5 | 1.00→1.20 | 34.0 |
| `r_v16_03_main` | 漆水 | 4 | `hydrorivers` | 1/1 | 2→11 | 1.00→1.33 | 71.6 |
| `r_v16_04_main` | 滻水 | 4 | `hydrorivers` | 1/1 | 2→9 | 1.00→1.12 | 60.8 |
| `jushui_v16_main` | 沮水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 98.0 |
| `r_v20_01_main` | 漾水 | 4 | `hydrorivers` | 3/3 | 4→42 | 1.09→1.54 | 212.6 |
| `r_v20_02_main` | 丹水 | 4 | `hydrorivers` | 2/2 | 3→32 | 1.00→1.23 | 193.6 |
| `r_v21_01_main` | 汝水 | 2 | `hydrorivers_partial` | 6/8 | 9→42 | 1.05→1.18 | 412.7 |
| `r_v22_01_main` | 潁水 | 2 | `hydrorivers_partial` | 6/9 | 10→48 | 1.16→1.29 | 493.3 |
| `r_v22_02_main` | 洧水 | 3 | `hydrorivers_partial` | 5/6 | 7→14 | 1.00→2.76 | 79.6 |
| `r_v22_03_main` | 潩水 | 4 | `hydrorivers` | 1/1 | 2→36 | 1.00→2.40 | 229.7 |
| `r_v22_04_main` | 潧水 | 4 | `hydrorivers` | 1/1 | 2→8 | 1.00→1.17 | 46.6 |
| `r_v22_05_main` | 渠沙水 | 3 | `hydrorivers_partial` | 2/7 | 8→27 | 1.77→1.83 | 512.4 |
| `r_v23_01_main` | 陰溝水 | 4 | `baseline_smoothed` | 0/2 | 3→6 | 2.18→2.20 | 453.7 |
| `r_v23_02_main` | 汳水 | 4 | `hydrorivers` | 1/1 | 2→31 | 1.00→2.02 | 255.1 |
| `r_v23_03_main` | 獲水 | 4 | `baseline_smoothed` | 0/2 | 3→4 | 1.02→1.03 | 178.9 |
| `r_v24_01_main` | 睢水 | 4 | `hydrorivers_partial` | 1/2 | 3→25 | 1.00→1.53 | 305.8 |
| `r_v24_02_main` | 瓠子河 | 3 | `hydrorivers_partial` | 7/8 | 9→49 | 1.01→1.21 | 433.6 |
| `wenshui_v24_main` | 汶水 | 2 | `hydrorivers` | 7/7 | 8→27 | 1.08→1.24 | 164.5 |
| `r_v25_01_main` | 泗水 | 2 | `hydrorivers_partial` | 11/13 | 14→37 | 1.34→1.65 | 457.0 |
| `r_v25_02_main` | 沂水 | 4 | `hydrorivers_partial` | 1/3 | 4→16 | 1.02→1.20 | 274.8 |
| `r_v25_03_main` | 洙水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 136.5 |
| `r_v26_01_main` | 沭水 | 4 | `hydrorivers_partial` | 2/3 | 4→21 | 1.56→2.09 | 109.4 |
| `r_v26_02_main` | 巨洋水 | 4 | `hydrorivers` | 4/4 | 5→25 | 1.00→1.40 | 166.0 |
| `r_v26_03_main` | 淄水 | 4 | `hydrorivers_partial` | 1/3 | 4→8 | 1.01→1.14 | 167.2 |
| `wenshui_v26_main` | 汶水 | 2 | `hydrorivers` | 2/2 | 3→16 | 1.00→1.17 | 145.2 |
| `r_v26_05_main` | 濰水 | 3 | `hydrorivers_partial` | 4/6 | 7→33 | 1.27→1.50 | 293.7 |
| `r_v26_06_main` | 膠水 | 4 | `baseline_smoothed` | 0/2 | 3→5 | 1.05→1.06 | 106.1 |
| `qianshui_main` | 潛水 | 4 | `hydrorivers` | 1/1 | 2→79 | 1.00→2.07 | 337.2 |
| `tuanshui_main` | 湍水 | 4 | `hydrorivers` | 3/3 | 4→26 | 1.01→1.60 | 133.1 |
| `junshui_main` | 均水 | 4 | `hydrorivers` | 1/1 | 2→22 | 1.00→1.39 | 96.9 |
| `funshui_main` | 粉水 | 4 | `hydrorivers` | 1/1 | 2→29 | 1.00→1.36 | 124.9 |
| `baishui_main` | 白水 | 4 | `hydrorivers` | 1/1 | 2→11 | 1.00→3.09 | 47.1 |
| `bishui_main` | 比水 | 4 | `hydrorivers` | 1/1 | 2→60 | 1.00→2.18 | 221.4 |
| `r_v31_01_main` | 滍水 | 4 | `hydrorivers` | 1/1 | 2→34 | 1.00→2.04 | 152.9 |
| `r_v31_02_main` | 淯水 | 4 | `hydrorivers` | 4/4 | 5→32 | 1.03→1.25 | 144.6 |
| `r_v31_03_main` | 㶏水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 70.8 |
| `r_v31_04_main` | 灈水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 69.2 |
| `r_v31_05_main` | 瀙水 | 4 | `hydrorivers_partial` | 1/2 | 3→12 | 1.00→1.13 | 68.8 |
| `r_v31_06_main` | 潕水 | 4 | `hydrorivers_partial` | 1/3 | 4→13 | 1.37→1.56 | 94.2 |
| `r_v31_07_main` | 溳水 | 4 | `hydrorivers` | 3/3 | 4→45 | 1.00→1.50 | 214.3 |
| `r_v32_01_main` | 漻水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 114.1 |
| `r_v32_02_main` | 蘄水 | 4 | `hydrorivers` | 2/2 | 3→9 | 1.00→1.00 | 63.1 |
| `r_v32_03_main` | 決水 | 4 | `hydrorivers_partial` | 1/3 | 4→17 | 1.18→1.24 | 241.3 |
| `r_v32_04_main` | 沘水 | 4 | `hydrorivers_partial` | 1/2 | 3→12 | 1.19→1.24 | 187.9 |
| `r_v32_05_main` | 泄水 | 4 | `hydrorivers` | 2/2 | 3→25 | 1.00→1.21 | 147.3 |
| `r_v32_06_main` | 肥水 | 4 | `hydrorivers_partial` | 2/3 | 4→5 | 1.05→1.17 | 108.6 |
| `r_v32_07_main` | 施水 | 4 | `hydrorivers` | 1/1 | 2→11 | 1.00→2.19 | 92.3 |
| `jushui_v32_main` | 沮水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 206.1 |
| `r_v32_09_main` | 漳水 | 4 | `hydrorivers` | 1/1 | 2→28 | 1.00→2.19 | 162.5 |
| `r_v32_10_main` | 夏水 | 4 | `baseline_smoothed` | 0/2 | 3→5 | 1.11→1.13 | 126.4 |
| `r_v32_11_main` | 羌水 | 4 | `hydrorivers` | 1/1 | 2→16 | 1.00→1.09 | 97.2 |
| `r_v32_12_main` | 涪水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 153.0 |
| `r_v32_13_main` | 梓潼水 | 4 | `hydrorivers` | 1/1 | 2→31 | 1.00→1.28 | 140.8 |
| `r_v32_14_main` | 涔水 | 4 | `hydrorivers` | 1/1 | 2→33 | 1.00→1.43 | 142.8 |
| `r_v36_01_main` | 青衣水 | 4 | `hydrorivers` | 1/1 | 2→23 | 1.00→1.36 | 117.0 |
| `r_v36_02_main` | 桓水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 165.5 |
| `r_v36_03_main` | 若水 | 4 | `hydrorivers_partial` | 1/3 | 4→26 | 1.15→1.33 | 493.9 |
| `r_v36_04_main` | 沫水 | 4 | `hydrorivers_partial` | 1/3 | 4→25 | 3.52→3.72 | 578.7 |
| `r_v36_05_main` | 延江水 | 4 | `hydrorivers_partial` | 1/3 | 4→49 | 1.15→1.54 | 540.0 |
| `r_v36_06_main` | 存水 | 4 | `baseline_smoothed` | 0/2 | 3→2 | 1.00→1.00 | 210.3 |
| `r_v36_07_main` | 溫水 | 4 | `hydrorivers_partial` | 2/3 | 4→118 | 1.45→2.25 | 950.5 |
| `r_v37_01_main` | 淹水 | 4 | `hydrorivers_partial` | 1/2 | 3→39 | 1.07→1.88 | 304.3 |
| `r_v37_02_main` | 益州葉榆河 | 4 | `hydrorivers_partial` | 1/4 | 5→73 | 1.05→1.31 | 1073.3 |
| `r_v37_03_main` | 夷水 | 4 | `hydrorivers` | 3/3 | 4→51 | 1.00→1.32 | 282.5 |
| `r_v37_04_main` | 油水 | 4 | `hydrorivers_partial` | 1/2 | 3→24 | 1.00→1.31 | 149.2 |
| `r_v37_05_main` | 澧水 | 4 | `hydrorivers_partial` | 1/3 | 4→15 | 1.00→1.20 | 189.4 |
| `r_v37_06_main` | 沅水 | 2 | `hydrorivers` | 2/2 | 3→169 | 1.14→2.03 | 1093.9 |
| `r_v37_07_main` | 泿水 | 3 | `hydrorivers_partial` | 4/6 | 7→170 | 1.65→2.23 | 1421.7 |
| `r_v38_01_main` | 資水 | 4 | `hydrorivers_partial` | 1/4 | 5→28 | 1.10→1.37 | 381.9 |
| `r_v38_02_main` | 漣水 | 4 | `hydrorivers` | 1/1 | 2→35 | 1.00→1.53 | 161.7 |
| `r_v38_03_main` | 湘水 | 2 | `hydrorivers_partial` | 8/10 | 11→85 | 1.26→1.72 | 640.1 |
| `r_v38_04_main` | 灕水 | 4 | `hydrorivers_partial` | 1/2 | 3→64 | 1.00→1.45 | 357.3 |
| `r_v38_05_main` | 溱水 | 4 | `hydrorivers_partial` | 2/3 | 4→41 | 1.13→1.58 | 390.8 |
| `r_v39_01_main` | 洭水 | 4 | `hydrorivers_partial` | 1/2 | 3→3 | 1.06→1.05 | 189.0 |
| `r_v39_02_main` | 深水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 156.9 |
| `r_v39_03_main` | 鍾水 | 4 | `baseline_smoothed` | 0/2 | 3→5 | 1.25→1.27 | 108.4 |
| `r_v39_04_main` | 耒水 | 3 | `hydrorivers_partial` | 4/5 | 6→41 | 1.18→1.80 | 208.3 |
| `r_v39_05_main` | 洣水 | 4 | `hydrorivers` | 4/4 | 5→149 | 3.76→6.71 | 755.4 |
| `r_v39_06_main` | 漉水 | 4 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 74.3 |
| `r_v39_07_main` | 瀏水 | 4 | `hydrorivers` | 1/1 | 2→2 | 1.00→1.00 | 6.5 |
| `r_v39_08_main` | 㵋水 | 4 | `hydrorivers_partial` | 1/2 | 3→5 | 1.08→1.11 | 197.2 |
| `r_v39_09_main` | 贛水 | 2 | `hydrorivers` | 6/6 | 7→72 | 10.93→12.77 | 732.9 |
| `r_v39_10_main` | 廬江水 | 4 | `hydrorivers` | 1/1 | 2→38 | 1.00→1.85 | 238.5 |
| `r_v40_01_main` | 漸江水 | 2 | `baseline_smoothed` | 0/1 | 2→2 | 1.00→1.00 | 190.5 |
| `r_v40_02_main` | 斤江水 | 4 | `baseline_smoothed` | 0/2 | 3→5 | 1.01→1.01 | 368.1 |

## フォールバック区間（計 114 件）

- heshui_real(west) 1->2:gate_rejected
- heshui_real(west) 9->10:gate_rejected
- heshui_real(west) 15->16:gate_rejected
- heshui_real(west) 16->17:gate_rejected
- jiangshui_main (江水) 14->15:gate_rejected
- jiangshui_main (江水) 28->29:gate_rejected
- mianshui_upper (沔水) 0->1:gate_rejected
- mianshui_lower (沔水) 12->13:gate_rejected
- huaishui_main (淮水) 1->2:gate_rejected
- weishui_main (渭水) 0->1:gate_rejected
- luoshui_main (洛水) 0->1:gate_rejected
- dongguoshui_main (洞過水) 0->1:gate_rejected
- zhanshui_main (湛水) 1->2:gate_rejected
- r_v09_03_main (淇水) 5->6:gate_rejected
- r_v09_03_main (淇水) 7->8:gate_rejected
- r_v09_03_main (淇水) 8->9:gate_rejected
- r_v09_03_main (淇水) 9->10:gate_rejected
- r_v09_05_main (洹水) 0->1:gate_rejected
- r_v09_05_main (洹水) 1->2:gate_rejected
- r_v09_05_main (洹水) 2->3:gate_rejected
- r_v10_01_main (濁漳水) 3->4:gate_rejected
- r_v10_01_main (濁漳水) 4->5:gate_rejected
- r_v10_01_main (濁漳水) 5->6:gate_rejected
- r_v10_01_main (濁漳水) 9->10:gate_rejected
- r_v10_01_main (濁漳水) 10->11:gate_rejected
- r_v10_01_main (濁漳水) 12->13:gate_rejected
- r_v10_02_main (清漳水) 1->2:gate_rejected
- r_v11_02_main (滱水) 4->5:gate_rejected
- r_v12_01_main (聖水) 1->2:gate_rejected
- r_v12_01_main (聖水) 2->3:gate_rejected
- r_v12_02_main (巨馬河) 0->1:gate_rejected
- r_v12_02_main (巨馬河) 1->2:gate_rejected
- r_v14_01_main (濕餘水) 0->1:gate_rejected
- r_v14_04_main (濡水) 0->1:gate_rejected
- r_v14_05_main (大遼水) 0->1:gate_rejected
- r_v14_07_main (浿水) 0->1:gate_rejected
- jushui_v16_main (沮水) 0->1:gate_rejected
- r_v21_01_main (汝水) 4->5:gate_rejected
- r_v21_01_main (汝水) 5->6:gate_rejected
- r_v22_01_main (潁水) 2->3:gate_rejected
- r_v22_01_main (潁水) 3->4:gate_rejected
- r_v22_01_main (潁水) 4->5:gate_rejected
- r_v22_02_main (洧水) 3->4:gate_rejected
- r_v22_05_main (渠沙水) 1->2:gate_rejected
- r_v22_05_main (渠沙水) 2->3:gate_rejected
- r_v22_05_main (渠沙水) 3->4:gate_rejected
- r_v22_05_main (渠沙水) 4->5:gate_rejected
- r_v22_05_main (渠沙水) 5->6:gate_rejected
- r_v23_01_main (陰溝水) 0->1:gate_rejected
- r_v23_01_main (陰溝水) 1->2:gate_rejected
- r_v23_03_main (獲水) 0->1:gate_rejected
- r_v23_03_main (獲水) 1->2:gate_rejected
- r_v24_01_main (睢水) 1->2:gate_rejected
- r_v24_02_main (瓠子河) 6->7:gate_rejected
- r_v25_01_main (泗水) 9->10:gate_rejected
- r_v25_01_main (泗水) 12->13:gate_rejected
- r_v25_02_main (沂水) 0->1:gate_rejected
- r_v25_02_main (沂水) 1->2:gate_rejected
- r_v25_03_main (洙水) 0->1:gate_rejected
- r_v26_01_main (沭水) 0->1:gate_rejected
- r_v26_03_main (淄水) 0->1:gate_rejected
- r_v26_03_main (淄水) 1->2:gate_rejected
- r_v26_05_main (濰水) 2->3:gate_rejected
- r_v26_05_main (濰水) 3->4:gate_rejected
- r_v26_06_main (膠水) 0->1:gate_rejected
- r_v26_06_main (膠水) 1->2:gate_rejected
- r_v31_03_main (㶏水) 0->1:gate_rejected
- r_v31_04_main (灈水) 0->1:gate_rejected
- r_v31_05_main (瀙水) 1->2:gate_rejected
- r_v31_06_main (潕水) 1->2:gate_rejected
- r_v31_06_main (潕水) 2->3:gate_rejected
- r_v32_01_main (漻水) 0->1:gate_rejected
- r_v32_03_main (決水) 0->1:gate_rejected
- r_v32_03_main (決水) 1->2:gate_rejected
- r_v32_04_main (沘水) 0->1:gate_rejected
- r_v32_06_main (肥水) 0->1:gate_rejected
- jushui_v32_main (沮水) 0->1:gate_rejected
- r_v32_10_main (夏水) 0->1:gate_rejected
- r_v32_10_main (夏水) 1->2:gate_rejected
- r_v32_12_main (涪水) 0->1:gate_rejected
- r_v36_02_main (桓水) 0->1:gate_rejected
- r_v36_03_main (若水) 0->1:gate_rejected
- r_v36_03_main (若水) 1->2:gate_rejected
- r_v36_04_main (沫水) 0->1:gate_rejected
- r_v36_04_main (沫水) 1->2:gate_rejected
- r_v36_05_main (延江水) 0->1:gate_rejected
- r_v36_05_main (延江水) 1->2:gate_rejected
- r_v36_06_main (存水) 0->1:gate_rejected
- r_v36_06_main (存水) 1->2:gate_rejected
- r_v36_07_main (溫水) 0->1:gate_rejected
- r_v37_01_main (淹水) 1->2:gate_rejected
- r_v37_02_main (益州葉榆河) 0->1:gate_rejected
- r_v37_02_main (益州葉榆河) 1->2:gate_rejected
- r_v37_02_main (益州葉榆河) 2->3:gate_rejected
- r_v37_04_main (油水) 1->2:gate_rejected
- r_v37_05_main (澧水) 1->2:gate_rejected
- r_v37_05_main (澧水) 2->3:gate_rejected
- r_v37_07_main (泿水) 0->1:gate_rejected
- r_v37_07_main (泿水) 2->3:gate_rejected
- r_v38_01_main (資水) 0->1:gate_rejected
