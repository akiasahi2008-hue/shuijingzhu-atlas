/**
 * 『水經注』歴史水系GIS コントローラ（全40巻・125水系／項目・713条完全版）
 */
(function () {
  'use strict';

  const RAD_TO_DEG = 180 / Math.PI;
  const DEG_TO_RAD = Math.PI / 180;
  const NORTH_WEI_LI_KM = 0.415; // 漢魏標準里（1里＝300歩×6尺・漢尺約23.1cm）に基づく参考値。北魏尺では約0.45〜0.53km説あり
  const MIN_ZOOM = 0.85;
  const MAX_ZOOM = 120;

  function haversineKm(c1, c2) {
    const R = 6371.0;
    const lon1 = c1[0] * DEG_TO_RAD;
    const lat1 = c1[1] * DEG_TO_RAD;
    const lon2 = c2[0] * DEG_TO_RAD;
    const lat2 = c2[1] * DEG_TO_RAD;
    const dlon = lon2 - lon1;
    const dlat = lat2 - lat1;
    const a = Math.sin(dlat * 0.5) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dlon * 0.5) ** 2;
    return 2 * R * Math.asin(Math.sqrt(Math.min(1.0, a)));
  }

  // 同名河川の地域補足（S7: 検索結果・トレース選択・ツールチップで巻数＋地域を区別）
  const RIVER_DISAMBIG = {
    jushui_v16: '陝西・関中',
    jushui_v32: '湖北・沮漳',
    wenshui_v24: '泰山・大汶河',
    wenshui_v26: '山東・東汶水',
  };

  function escHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // 検索専用の旧字体・異体字→新字体対応（Unicode Unihan kJapaneseOldVariant を核に、
  // 常用漢字一覧・表外漢字字体表・日本語異体字一覧・Unihan 異体字情報を統合）。
  // 歳→歲および日本語で使われる異体字 戸/峰/渓/寧/野/考/葉/高/崎 等の同値関係を含む。
  // 非BMP字（叱→𠮟）を含むため、コードポイント単位で走査する。
  // 表示は原典どおり繁体字のまま保持し、検索時のみ日本語IMEの新字体に正規化する。
  const SEARCH_KANJI_PAIRS =
    '㮣概㴑遡乘乗亂乱亙亘亞亜佛仏來来倂併值値假仮偪逼傳伝僞偽價価儉倹兑兌兒児內内兩両兪俞册冊冨富冰氷凉涼凾函剝剥剩剰劍剣劑剤劒剣勑勅勛勲勞労勳勲勵励勸勧區区卧臥卷巻卻却卽即參参叱𠮟吞呑吳呉吿告咒呪啞唖啟啓單単嚙噛嚴厳囑嘱圀国圈圏國国圍囲圓円圖図團団埜野堽岡塡填增増墮堕壄野壍塹壓圧壘塁壞壊壤壌壯壮壹壱壻婿壽寿奧奥奬奨姊姉姬姫娛娯媯嬀孃嬢學学寍寧寢寝實実寫写寬寛寶宝將将專専對対尙尚屆届屛屏屬属峯峰峽峡崕崖嶋島嶌島嶽岳巖巌巢巣帀匝帶帯幷并廢廃廣広廪廩廳庁强強彈弾彊強彌弥彎弯彥彦徑径從従徵徴德徳恆恒悅悦惠恵惡悪惱悩愼慎慘惨應応懷懐懽歓戀恋戰戦戲戯戶戸户戸戾戻拂払拔抜拜拝挾挟插挿揭掲揷挿搔掻搖揺搜捜擇択擊撃擔担據拠擧挙擴拡攝摂攪撹收収攷考效効敍叙敎教敕勅敘叙數数斷断旣既昬昏晉晋晚晩晝昼曆暦曉暁曾曽會会枡桝枼葉查査栅柵桼漆條条棊棋棧桟榮栄槇槙槩概槪概樂楽樓楼樞枢樣様橫横檜桧檝楫檢検櫻桜權権歎嘆歐欧歡歓步歩歲歳歷歴歸帰殘残殼殻毆殴每毎氣気汙汚污汚沉沈沒没泝遡涉渉淚涙淨浄淸清淺浅渴渇溈潙溪渓溫温溯遡溼湿滯滞滿満潛潜澁渋澂澄澤沢濕湿濟済濱浜濾沪瀧滝瀨瀬灣湾烟煙燈灯燒焼營営爐炉爭争爲為牀床犧犠狀状狹狭猨猿獨独獵猟獸獣獻献璢瑠瓣弁甁瓶產産甾菑畫画當当疊畳瘦痩癡痴發発皋皐盜盗盡尽眞真硏研碎砕礦鉱祕秘祿禄禪禅禮礼禰祢禱祷稅税稱称稻稲穎頴穗穂穩穏窗窓窴填竊窃竝並篡簒篭籠粹粋糺糾絕絶絚絙絲糸經経綠緑緖緒緣縁縣県縱縦總総繡繍繩縄繪絵繼継續続纖繊缺欠罐缶羣群聟婿聲声聽聴肅粛脉脈脫脱腦脳腳脚膽胆臟臓臯皐臺台與与舉挙舊旧舍舎舖舗艷艶莊荘莖茎萊莱萬万葢蓋蒍蔿蔣蒋蔥葱薰薫藏蔵藝芸藥薬蘆芦處処虛虚號号蜯蚌螢蛍蟲虫蠟蝋蠶蚕蠻蛮衞衛裝装襃褒襍雑覺覚覽覧觀観觸触說説謌歌謠謡證証譯訳譽誉讀読變変讓譲谿渓豐豊豫予貳弐賣売賴頼贊賛踐践蹋踏蹏蹄蹹踏輕軽轉転辨弁辭辞辯弁遙遥遞逓遲遅邉辺邊辺郞郎鄉郷鄕郷鄰隣醉酔醫医醬醤釀醸釋釈銳鋭鋪舗錄録錢銭鍊錬鎭鎮鐵鉄鑄鋳鑒鑑鑛鉱鑵缶閱閲關関陷陥隄堤隖塢隨随險険隱隠隸隷雙双雜雑雞鶏霸覇靈霊靑青靜静鞌鞍韵韻頟額頰頬顏顔顯顕飜翻飮飲餘余餠餅騷騒驅駆驗験驛駅髓髄體体髙高髮髪鬪闘鬬闘鬭闘鱉鼈鴞梟鷄鶏鷗鴎鹼鹸鹽塩麞獐麤粗麥麦麪麺麴麹麵麺黃黄黏粘黑黒默黙點点黨党齊斉齋斎齒歯齡齢龍竜龜亀欄欄廊廊朗朗虜虜殺殺類類隆隆塚塚﨑崎晴晴益益神神祥祥福福精精羽羽諸諸都都飯飯飼飼館館侮侮僧僧免免勉勉勤勤卑卑喝喝嘆嘆器器塀塀墨墨層層悔悔慨慨憎憎懲懲敏敏既既暑暑梅梅海海漢漢煮煮碑碑社社祉祉祈祈祖祖祝祝禍禍穀穀突突節節練練繁繁署署者者臭臭著著褐褐視視謁謁謹謹賓賓贈贈逸逸難難響響頻頻';
  const SEARCH_KANJI_MAP = Object.create(null);
  const SEARCH_KANJI_RE = (() => {
    const chars = Array.from(SEARCH_KANJI_PAIRS);
    const oldChars = [];
    for (let i = 0; i + 1 < chars.length; i += 2) {
      const oldCh = chars[i];
      const newCh = chars[i + 1];
      SEARCH_KANJI_MAP[oldCh] = newCh;
      oldChars.push('\\u{' + oldCh.codePointAt(0).toString(16) + '}');
    }
    return new RegExp('[' + oldChars.join('') + ']', 'gu');
  })();

  function normalizeSearchText(str) {
    if (!str) return '';
    return String(str)
      .normalize('NFKC')
      .toLowerCase()
      .replace(SEARCH_KANJI_RE, (ch) => SEARCH_KANJI_MAP[ch] || ch);
  }

  class MercatorProjector {
    constructor(width, height, bounds) {
      this.width = width;
      this.height = height;
      this.bounds = bounds;
      const spanLng = bounds.east - bounds.west;
      const spanLat = (this._latToMerc(bounds.north) - this._latToMerc(bounds.south)) * RAD_TO_DEG;
      this.scale = Math.min(width / spanLng, height / spanLat);
      this.padX = (width - spanLng * this.scale) * 0.5;
      this.padY = (height - spanLat * this.scale) * 0.5;
      this.northMerc = this._latToMerc(bounds.north);
    }

    _latToMerc(lat) {
      const clamped = Math.max(-80, Math.min(80, lat));
      return Math.log(Math.tan(Math.PI * 0.25 + clamped * DEG_TO_RAD * 0.5));
    }

    toScreen(lng, lat) {
      const x = (lng - this.bounds.west) * this.scale + this.padX;
      const y = (this.northMerc - this._latToMerc(lat)) * RAD_TO_DEG * this.scale + this.padY;
      return [x, y];
    }

    ringToSvgPath(ring) {
      if (!ring || !ring.length) return '';
      let out = '';
      for (let i = 0; i < ring.length; i++) {
        const [px, py] = this.toScreen(ring[i][0], ring[i][1]);
        out += (i === 0 ? 'M' : 'L') + px.toFixed(2) + ' ' + py.toFixed(2);
      }
      return out + 'Z';
    }

    lineToSvgPath(line) {
      if (!line || line.length < 2) return '';
      let out = '';
      for (let i = 0; i < line.length; i++) {
        const [px, py] = this.toScreen(line[i][0], line[i][1]);
        out += (i === 0 ? 'M' : 'L') + px.toFixed(2) + ' ' + py.toFixed(2);
      }
      return out;
    }
  }

  const LM_CAT_COLORS = {
    '支流': '#2b6a8c',
    '故城': '#9e3d2b',
    '山岳': '#6e5034',
    '関津': '#b87d1e',
    '祠廟・陵墓': '#6c4b7d',
  };

  class ShuijingzhuAtlasApp {
    constructor() {
      this.data = window.SHUIJINGZHU_DATA;
      this.texts = window.SHUIJINGZHU_TEXTS || {};
      this.projector = new MercatorProjector(1000, 700, {
        west: 66,
        east: 142,
        south: 14,
        north: 55,
      });

      this.camera = { x: 0, y: 0, k: 1.0 };
      this.fontScale = 1.0;
      this.activeSysId = 'ALL';
      this.activeSubId = 'ALL';
      this.listLimit = 120;
      this.displayMode = 'atlas'; // atlas | trace | network | landmarks | citations
      this.activeLmCat = 'ALL';
      this.activeCitBook = 'ALL';
      this.curatedOnly = false;
      this.searchQuery = '';
      this.selectedNodeId = null;
      this.selectedLm = null;

      this.traceRiverId = 'heshui';
      this.traceIndex = 0;
      this.traceTimer = null;

      // アセット更新時は必ず変更する（静的ファイルは max-age=86400 でキャッシュされるため）
      this.ASSET_VER = '20261228b';
      this._scriptPromises = new Map();
      this._loadedTextSys = new Set();
      this._allTextsLoaded = false;
      this._landmarksLoaded = Boolean(this.data.landmarks && this.data.landmarks.length);
      this._landmarksLoading = false;
      this.landmarkById = new Map();
      this._visibleLmGroups = new Map();
      this._wallLines = null;
      this._wheelRenderTimer = null;
      this._searchLoadTimer = null;
      this._searchHayCache = new Map();

      this.sysById = new Map();
      this.nodeById = new Map();
      this.riverById = new Map();
      this.glossaryByTerm = new Map();
      this.citByName = new Map();
      this.glossarySortedTerms = [];

      this._indexData();
      this._cacheDom();
      this._populateTraceSelect();
      this._populateCitSelect();
      this._renderStaticBase();
      this._renderSysDock();
      this._bindEvents();

      this.selectSystem('ALL', false);
      this.fitBounds(this.sysById.get('ALL').bounds, 0.08);
    }

    _indexData() {
      for (const s of this.data.systems) this.sysById.set(s.id, s);
      for (const r of this.data.rivers) this.riverById.set(r.id, r);
      for (const n of this.data.nodes) {
        const [sx, sy] = this.projector.toScreen(n.coord[0], n.coord[1]);
        n._sx = sx;
        n._sy = sy;
        this.nodeById.set(n.id, n);
      }
      for (const lm of this.data.landmarks) {
        const [sx, sy] = this.projector.toScreen(lm.coord[0], lm.coord[1]);
        lm._sx = sx;
        lm._sy = sy;
        this.landmarkById.set(lm.id, lm);
      }
      for (const g of this.data.glossary) {
        this.glossaryByTerm.set(g.term, g);
      }
      for (const c of this.data.citation_catalog || []) {
        this.citByName.set(c.name, c);
      }
      this.glossarySortedTerms = [...this.glossaryByTerm.keys()].sort((a, b) => b.length - a.length);
    }

    _cacheDom() {
      this.svg = document.getElementById('atlas-svg');
      this.cameraRig = document.getElementById('camera-rig');
      this.grpTerrain = document.getElementById('grp-terrain');
      this.grpProvinces = document.getElementById('grp-provinces');
      this.grpHydroBg = document.getElementById('grp-hydro-bg');
      this.grpHydroYangtu = document.getElementById('grp-hydro-yangtu');
      this.grpWallYangtu = document.getElementById('grp-wall-yangtu');
      this.grpRivers = document.getElementById('grp-rivers');
      this.grpConfluences = document.getElementById('grp-confluences');
      this.grpLandmarks = document.getElementById('grp-landmarks');
      this.grpCitations = document.getElementById('grp-citations');
      this.grpTraceHighlight = document.getElementById('grp-trace-highlight');
      this.grpJingNodes = document.getElementById('grp-jing-nodes');
      this.grpLabels = document.getElementById('grp-labels');

      this.lmCatBar = document.getElementById('lm-cat-bar');
      this.citBar = document.getElementById('cit-bar');
      this.selCitBook = document.getElementById('sel-cit-book');
      this.citAnalyticsBox = document.getElementById('cit-analytics-box');
      this.btnCuratedOnly = document.getElementById('act-curated-only');
      this.traceBar = document.getElementById('trace-bar');
      this.selTraceRiver = document.getElementById('sel-trace-river');
      this.lblTraceProgress = document.getElementById('lbl-trace-progress');
      this.actTracePlay = document.getElementById('act-trace-play');

      this.card = document.getElementById('genealogy-card');
      this.cardTitle = document.getElementById('genealogy-heading');
      this.cardSub = document.getElementById('genealogy-sub');
      this.cardBody = document.getElementById('genealogy-body');
      this.cardKicker = document.getElementById('txt-card-kicker');
      this.hoverTip = document.getElementById('hover-tip');
      this.mapKey = document.getElementById('map-key');
      this.scaleLabel = document.getElementById('scale-label-text');

      this.inpSearch = document.getElementById('inp-search');
      this.btnClearSearch = document.getElementById('act-clear-search');
      this.sysTitle = document.getElementById('sys-title');
      this.sysSpan = document.getElementById('sys-span');
      this.sysCourse = document.getElementById('sys-course');
      this.sysSummary = document.getElementById('sys-summary');
      this.sysNote = document.getElementById('sys-note');
      this.sysStats = document.getElementById('sys-stats-container');
      this.sysCitations = document.getElementById('sys-citations');
      this.subFilterBar = document.getElementById('sub-filter-bar');
      this.passageList = document.getElementById('passage-list-container');
      this.sysDockList = document.getElementById('sys-dock-list');
      this.lblActiveSys = document.getElementById('lbl-active-sys');

      this.chkTerrain = document.getElementById('chk-terrain');
      this.selTerrainStyle = document.getElementById('sel-terrain-style');
      this.terrainImg = document.getElementById('terrain-relief-img');
      this.chkHydroBg = document.getElementById('chk-hydro-bg');
      this.chkHydroYangtu = document.getElementById('chk-hydro-yangtu');
      this.chkWallYangtu = document.getElementById('chk-wall-yangtu');
      this.chkHydroBoost = document.getElementById('chk-hydro-boost');
      this.hydroBoost = true;
      try {
        this.hydroBoost = window.localStorage.getItem('sjz-hydro-boost') !== '0';
      } catch (_) {}
      if (this.chkHydroBoost) this.chkHydroBoost.checked = this.hydroBoost;
      this.chkProvinces = document.getElementById('chk-provinces');
      this.chkMyth = document.getElementById('chk-myth');
      this.chkConfluences = document.getElementById('chk-confluences');
      this.chkLandmarks = document.getElementById('chk-landmarks');
      this.chkNodeLabels = document.getElementById('chk-node-labels');
    }

    _withVer(url) {
      return window.location.protocol === 'file:' ? url : `${url}?v=${this.ASSET_VER}`;
    }

    _loadScript(url) {
      if (this._scriptPromises.has(url)) return this._scriptPromises.get(url);
      const p = new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = this._withVer(url);
        s.async = true;
        s.onload = () => resolve();
        s.onerror = () => {
          this._scriptPromises.delete(url);
          reject(new Error(`Failed to load script: ${url}`));
        };
        document.head.appendChild(s);
      });
      this._scriptPromises.set(url, p);
      return p;
    }

    _ensureTextChunk(sysId) {
      if (!sysId || this._loadedTextSys.has(sysId)) return Promise.resolve();
      const dir = this.data.texts_dir || 'js/texts';
      return this._loadScript(`${dir}/${sysId}.js`).then(() => {
        const chunk = (window.__SJZ_TEXT_CHUNKS && window.__SJZ_TEXT_CHUNKS[sysId]) || null;
        if (chunk) Object.assign(this.texts, chunk);
        this._loadedTextSys.add(sysId);
        this._searchHayCache.clear();
      });
    }

    _ensureAllTextChunks() {
      if (this._allTextsLoaded) return Promise.resolve();
      const ids = this.data.text_chunk_ids || [];
      if (!ids.length) {
        this._allTextsLoaded = true;
        return Promise.resolve();
      }
      return Promise.all(ids.map((id) => this._ensureTextChunk(id))).then(() => {
        this._allTextsLoaded = true;
      });
    }

    _hydrateLandmarks() {
      const rows = window.__SJZ_LANDMARKS || [];
      const cats = window.__SJZ_LANDMARKS_CATS || ['支流', '故城', '山岳', '関津', '祠廟・陵墓'];
      const methods = window.__SJZ_LANDMARKS_METHODS || ['interpolated', 'yangtu', 'exact', 'ref_geo'];
      const hydrated = new Array(rows.length);
      this.landmarkById.clear();
      for (let i = 0; i < rows.length; i++) {
        const row = rows[i];
        const passageId = row[3];
        const node = this.nodeById.get(passageId);
        const lng = row[4];
        const lat = row[5];
        const [sx, sy] = this.projector.toScreen(lng, lat);
        const method = typeof row[6] === 'number' ? (methods[row[6]] || 'interpolated') : row[6];
        const parentDistKm = node ? Number(haversineKm([lng, lat], node.coord).toFixed(1)) : 0;
        const isDistantRef = (method === 'exact' || method === 'ref_geo') && parentDistKm >= 200.0;
        const lm = {
          id: row[0],
          name: row[1],
          cat: typeof row[2] === 'number' ? (cats[row[2]] || String(row[2])) : row[2],
          vol: node ? node.vol : null,
          river_id: node ? node.river_id : '',
          river_name: node ? node.river_name : '',
          passage_id: passageId,
          passage_label: node ? node.label : '',
          coord: [lng, lat],
          coord_method: method,
          parent_dist_km: parentDistKm,
          is_distant_ref: isDistantRef,
          snippet: row[7] || '',
          _sx: sx,
          _sy: sy,
        };
        if (method === 'yangtu' && row.length >= 13) {
          lm.yangtu_label = row[8];
          lm.yangtu_level = row[9];
          lm.yangtu_d_km = row[10];
          lm.yangtu_same_vol = Boolean(row[11]);
          lm.yangtu_water_match = row[12];
        }
        hydrated[i] = lm;
        this.landmarkById.set(lm.id, lm);
      }
      this.data.landmarks = hydrated;
      this._landmarksLoaded = true;
      this._landmarksLoading = false;
    }

    _ensureLandmarks() {
      if (this._landmarksLoaded) return Promise.resolve();
      if (this._landmarksLoading) return this._scriptPromises.get(this.data.landmarks_external || 'js/shuijingzhu_atlas_landmarks.js') || Promise.resolve();
      this._landmarksLoading = true;
      const url = this.data.landmarks_external || 'js/shuijingzhu_atlas_landmarks.js';
      return this._loadScript(url)
        .then(() => {
          this._hydrateLandmarks();
          this.renderMap();
        })
        .catch(() => {
          this._landmarksLoading = false;
        });
    }

    _scheduleRenderMap(delay = 60) {
      if (this._wheelRenderTimer) clearTimeout(this._wheelRenderTimer);
      this._wheelRenderTimer = setTimeout(() => {
        this._wheelRenderTimer = null;
        this.renderMap();
      }, delay);
    }

    _triggerSearchTextLoad() {
      const q = this.searchQuery.trim();
      if (!q || this._allTextsLoaded) return;
      if (this._searchLoadTimer) clearTimeout(this._searchLoadTimer);
      this._searchLoadTimer = setTimeout(() => {
        this._searchLoadTimer = null;
        if (!this.searchQuery.trim() || this._allTextsLoaded) return;
        this._ensureAllTextChunks().then(() => {
          if (this.searchQuery.trim()) {
            this._renderSidebar();
            this.renderMap();
          }
        }).catch(() => {});
      }, 150);
    }

    _applyTerrainStyle(style) {
      const mode = style === 'mono' ? 'mono' : 'color';
      if (this.selTerrainStyle) this.selTerrainStyle.value = mode;
      if (this.terrainImg) {
        this.terrainImg.setAttribute(
          'href',
          this._withVer(mode === 'mono' ? 'assets/terrain_relief.webp' : 'assets/terrain_relief_color.webp')
        );
      }
      if (this.grpTerrain) this.grpTerrain.classList.toggle('is-terrain-color', mode === 'color');
      try {
        window.localStorage.setItem('sjz-terrain-style', mode);
      } catch (_) {}
    }

    _renderStaticBase() {
      // 現代省境（参考）: china_geo_data.js の PROVINCE_OUTLINES（polygons -> rings）を描画
      const provs = window.PROVINCE_OUTLINES || window.CHINA_PROVINCES || [];
      let provHtml = '';
      for (const p of provs) {
        let d = '';
        for (const poly of p.rings || []) {
          const rings = Array.isArray(poly) && Array.isArray(poly[0]) && Array.isArray(poly[0][0])
            ? poly
            : [poly];
          for (const ring of rings) {
            if (Array.isArray(ring) && ring.length) d += this.projector.ringToSvgPath(ring);
          }
        }
        if (d) {
          provHtml += `<path class="province-boundary-casing" d="${d}"/>`;
          provHtml += `<path class="province-boundary-interior" d="${d}"/>`;
        }
      }
      this.grpProvinces.innerHTML = provHtml;

      // 背景水系: HydroRIVERS v1.0 オープン現代河網（CC-BY-4.0）＋ 北魏・酈道元期（西暦520年）水系データ
      let hHtml = '';
      const openBg = window.HYDRO_OPEN_RIVERS || [];
      for (const item of openBg) {
        const rk = item[0];
        const ln = item[1];
        const d = this.projector.lineToSvgPath(ln);
        if (!d) continue;
        const sw = rk === 1 ? 1.25 : rk === 2 ? 0.85 : 0.55;
        const op = rk === 1 ? 0.40 : rk === 2 ? 0.30 : 0.22;
        hHtml += `<path d="${d}" fill="none" stroke="rgba(70,122,145,${op})" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
      }
      const hydro = window.HYDRO_DATA;
      if (hydro) {
        const yr = 520;
        const boost = this.hydroBoost !== false;
        for (const l of hydro.lakes || []) {
          if ((l.appear != null && yr < l.appear) || (l.vanish != null && yr >= l.vanish)) continue;
          let d = '';
          for (const r of l.rings || []) d += this.projector.ringToSvgPath(r);
          if (d) {
            hHtml += `<path d="${d}" fill="rgba(116,162,178,${boost ? 0.55 : 0.42})" stroke="rgba(48,108,135,${boost ? 0.8 : 0.55})" stroke-width="${boost ? 0.8 : 0.55}" vector-effect="non-scaling-stroke"/>`;
          }
        }
        for (const r of hydro.rivers || []) {
          if ((r.appear != null && yr < r.appear) || (r.vanish != null && yr >= r.vanish)) continue;
          let d = '';
          for (const ln of r.lines || []) d += this.projector.lineToSvgPath(ln);
          if (d) {
            const isCore = r.rank <= 4;
            const sw = boost
              ? isCore ? (r.rank === 1 ? 1.7 : r.rank === 2 ? 1.3 : r.rank === 3 ? 1.05 : 0.9) : 0.65
              : r.rank === 1 ? 1.15 : 0.7;
            const op = boost
              ? isCore ? (r.rank === 1 ? 0.6 : r.rank === 2 ? 0.5 : 0.44) : 0.22
              : r.rank === 1 ? 0.36 : 0.25;
            if (boost && isCore) {
              hHtml += `<path d="${d}" fill="none" stroke="rgba(250,247,238,0.62)" stroke-width="${(sw + 1.7).toFixed(2)}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
            }
            hHtml += `<path d="${d}" fill="none" stroke="rgba(38,104,136,${op})" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
          }
        }
      }
      this.grpHydroBg.innerHTML = hHtml;
    }

    _renderHydroYangtu() {
      // 『水経注図』白線水系（本図ベクター抽出・ジオリファレンス済み）
      // this._yangtuLines = [[cls, [[lon,lat],...]], ...]
      const lines = this._yangtuLines;
      if (!lines) return;
      let yHtml = '';
      for (const item of lines) {
        const cls = item[0];
        const d = this.projector.lineToSvgPath(item[1]);
        if (!d) continue;
        const sw = cls === 0 ? 1.25 : cls === 1 ? 0.9 : cls === 2 ? 0.6 : 0.45;
        const op = cls === 0 ? 0.62 : cls === 1 ? 0.5 : cls === 2 ? 0.4 : 0.32;
        yHtml += `<path class="yangtu-hydro-line" d="${d}" fill="none" stroke="rgba(196,62,44,${op})" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
      }
      this.grpHydroYangtu.innerHTML = yHtml;
    }

    async _ensureHydroYangtu() {
      if (this._yangtuLines || !this.chkHydroYangtu.checked) return;
      try {
        await this._loadScript('js/suikeichuzu_hydro_lines.js');
      } catch (_) {
        return; // データ読込失敗時はレイヤー非表示のまま
      }
      const raw = window.SUIKEICHUZU_HYDRO_LINES;
      if (!raw) return;
      // 圧縮形式 [cls, 'lon lat,lon lat,...'] を座標ペア配列に一括変換
      this._yangtuLines = raw.map((it) => {
        const pairs = it[1].split(',');
        const coords = new Array(pairs.length);
        for (let i = 0; i < coords.length; i++) {
          const xy = pairs[i].split(' ');
          coords[i] = [+xy[0], +xy[1]];
        }
        return [it[0], coords];
      });
      this._renderHydroYangtu();
    }

    _renderWallYangtu() {
      const lines = this._wallLines;
      if (!lines || !this.grpWallYangtu) return;
      let wHtml = '';
      for (const item of lines) {
        const d = this.projector.lineToSvgPath(item[1]);
        if (!d) continue;
        wHtml += `<path class="yangtu-wall-line" d="${d}" fill="none" stroke="rgba(138,58,42,0.72)" stroke-width="1.05" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`;
      }
      this.grpWallYangtu.innerHTML = wHtml;
    }

    async _ensureWallYangtu() {
      if (this._wallLines || !this.chkWallYangtu || !this.chkWallYangtu.checked) return;
      try {
        await this._loadScript('js/suikeichuzu_wall_lines.js');
      } catch (_) {
        return;
      }
      const raw = window.SUIKEICHUZU_WALL_LINES;
      if (!raw) return;
      this._wallLines = raw.map((it) => {
        const pairs = it[1].split(',');
        const coords = new Array(pairs.length);
        for (let i = 0; i < coords.length; i++) {
          const xy = pairs[i].split(' ');
          coords[i] = [+xy[0], +xy[1]];
        }
        return [it[0], coords];
      });
      this._renderWallYangtu();
    }

    _formatRiverLabel(r) {
      const vLabel = r.vols.length > 1 ? `巻${r.vols[0]}〜${r.vols[r.vols.length - 1]}` : `巻${r.vols[0]}`;
      const dis = RIVER_DISAMBIG[r.id] ? `・${RIVER_DISAMBIG[r.id]}` : '';
      const kind = r.is_point_collection ? '・点集合' : r.node_count === 1 ? '・単一条項' : '';
      return `${r.name}（${vLabel}${dis}・${r.node_count}条${kind}）`;
    }

    _populateTraceSelect() {
      this.selTraceRiver.innerHTML = this.data.rivers
        .map((r) => `<option value="${escHtml(r.id)}">${escHtml(this._formatRiverLabel(r))}</option>`)
        .join('');
      if (this.data.rivers.length && !this.riverById.has(this.traceRiverId)) {
        this.traceRiverId = this.data.rivers[0].id;
      }
      this.selTraceRiver.value = this.traceRiverId;
    }

    _populateCitSelect() {
      const cat = this.data.citation_catalog || [];
      this.selCitBook.innerHTML = [
        '<option value="ALL">全22典籍（引用密度）</option>',
        ...cat.map(
          (c) => `<option value="${escHtml(c.name)}">《${escHtml(c.name)}》（${c.total_passages}条・${escHtml(c.cat)}）</option>`
        ),
      ].join('');
      const curatedCnt = (this.data.meta.stats || {}).curated_zhu_ja_count || 0;
      if (curatedCnt > 0) {
        this.btnCuratedOnly.textContent = `★ 名文・詳説和訳のみ（${curatedCnt}条）`;
      }
    }

    _renderSysDock() {
      const shortLabels = {
        ALL: '全40巻',
        he_all: '河水(1-5)',
        fen_all: '汾水(6)',
        ji_all: '濟水(7-8)',
        haihe_all: '海河(9-12)',
        yanliao_all: '燕遼(13-14)',
        luowei_all: '洛渭(15-19)',
        huanghuai_all: '黄淮(21-24)',
        shandong_all: '山東(25-26)',
        hanhuai_all: '漢淮(20,27-32)',
        jiang_all: '長江・西南(33-39)',
        dongnan_all: '東南・禹貢(40)',
      };
      this.sysDockList.innerHTML = this.data.systems
        .map(
          (s) =>
            `<button type="button" class="sys-dock-btn${s.id === this.activeSysId ? ' is-active' : ''}" data-sys-id="${escHtml(s.id)}">${escHtml(shortLabels[s.id] || s.name)}</button>`
        )
        .join('');
    }

    _nodeMatchesSystem(n, sysId) {
      if (sysId === 'ALL') return true;
      const v = n.vol;
      if (sysId === 'he_all') return v >= 1 && v <= 5;
      if (sysId === 'fen_all') return v === 6;
      if (sysId === 'ji_all') return v === 7 || v === 8;
      if (sysId === 'haihe_all') return v >= 9 && v <= 12;
      if (sysId === 'yanliao_all') return v === 13 || v === 14;
      if (sysId === 'luowei_all') return v >= 15 && v <= 19;
      if (sysId === 'huanghuai_all') return v >= 21 && v <= 24;
      if (sysId === 'shandong_all') return v === 25 || v === 26;
      if (sysId === 'hanhuai_all') return v === 20 || (v >= 27 && v <= 32);
      if (sysId === 'jiang_all') return v >= 33 && v <= 39;
      if (sysId === 'dongnan_all') return v === 40;
      return n.river_id === sysId;
    }

    _nodeMatchesSubFilter(n, subId) {
      if (!subId || subId === 'ALL') return true;
      if (subId.startsWith('vol:')) return n.vol === Number(subId.slice(4));
      if (subId.startsWith('river:')) return n.river_id === subId.slice(6);
      return true;
    }

    _getFilteredNodes() {
      const q = normalizeSearchText(this.searchQuery.trim());
      return this.data.nodes.filter((n) => {
        if (this.curatedOnly && !n.has_curated_zhu_ja) return false;
        if (this.displayMode === 'citations' && this.activeCitBook !== 'ALL') {
          if (!(n.real_citations || []).includes(this.activeCitBook)) return false;
        }
        if (!q && !this._nodeMatchesSystem(n, this.activeSysId)) return false;
        if (!q && !this._nodeMatchesSubFilter(n, this.activeSubId)) return false;
        if (!q) return true;
        let hay = this._searchHayCache.get(n.id);
        if (hay == null) {
          const txt = this.texts[n.id] || {};
          const ner = n.ner || {};
          hay = normalizeSearchText(
            [
              n.label,
              n.river_name,
              n.modern_loc,
              n.jing,
              n.jing_ja,
              n.point_note_ja,
              (ner.cities || []).join(' '),
              (ner.mountains || []).join(' '),
              (ner.passes || []).join(' '),
              (ner.tributaries || []).join(' '),
              (ner.shrines || []).join(' '),
              (ner.citations || []).join(' '),
              txt.zhu || '',
              txt.zhu_ja_full || '',
              txt.zhu_ja_title || '',
              txt.zhu_ja_summary || '',
            ].join(' ')
          );
          this._searchHayCache.set(n.id, hay);
        }
        return hay.includes(q);
      });
    }

    selectSystem(sysId, animate = true) {
      if (!this.sysById.has(sysId)) return;
      this.activeSysId = sysId;
      this.activeSubId = 'ALL';
      this.listLimit = 120;
      const sys = this.sysById.get(sysId);

      for (const btn of this.sysDockList.querySelectorAll('.sys-dock-btn')) {
        btn.classList.toggle('is-active', btn.dataset.sysId === sysId);
      }
      this.lblActiveSys.textContent = sys.name.replace(/（.*）/, '').slice(0, 10);

      this._renderSidebar();
      this.renderMap();
      if (animate && sys.bounds) {
        this.fitBounds(sys.bounds, 0.08);
      }
    }

    selectSubFilter(subId) {
      this.activeSubId = subId || 'ALL';
      const sys = this.sysById.get(this.activeSysId);
      this._renderSidebar();
      this.renderMap();
      if (subId === 'ALL' && sys && sys.bounds) {
        this.fitBounds(sys.bounds, 0.08);
        return;
      }
      const hit = (sys && sys.sub_filters || []).find((sf) => sf.id === subId);
      if (hit && hit.bounds) {
        this.fitBounds(hit.bounds, 0.1);
      }
    }

    _renderSidebar() {
      const sys = this.sysById.get(this.activeSysId);
      const filtered = this._getFilteredNodes();
      const q = this.searchQuery.trim();

      this.sysTitle.textContent = q ? `検索結果：「${q}」` : sys.name;
      this.sysSpan.textContent = q ? `${filtered.length} 件一致` : sys.vols;
      this.sysCourse.textContent = sys.course_overview_ja || '';
      this.sysSummary.textContent = q
        ? `収録全${this.data.nodes.length}条（經文・酈道元注・現代地名・引用典籍）から「${q}」を含む条項を抽出しています。${this._allTextsLoaded ? '' : '（注文全文を読み込み中…）'}`
        : sys.summary_ja;
      this.sysNote.textContent = q ? '' : sys.historical_note_ja || '';

      // サブフィルタ（巻別・支流別）
      const subFilters = !q && sys.sub_filters ? sys.sub_filters : [];
      if (subFilters.length > 0) {
        this.subFilterBar.classList.remove('is-hidden');
        this.subFilterBar.innerHTML = [
          `<button type="button" class="sub-filter-pill${this.activeSubId === 'ALL' ? ' is-active' : ''}" data-sub-id="ALL">すべて</button>`,
          ...subFilters.map(
            (sf) =>
              `<button type="button" class="sub-filter-pill${this.activeSubId === sf.id ? ' is-active' : ''}" data-sub-id="${escHtml(sf.id)}">${escHtml(sf.label)}</button>`
          ),
        ].join('');
      } else {
        this.subFilterBar.classList.add('is-hidden');
        this.subFilterBar.innerHTML = '';
      }

      // 統計
      const zhuChars = filtered.reduce((acc, n) => acc + (n.zhu_len || 0), 0);
      const citCounts = new Map();
      let confCount = 0;
      for (const n of filtered) {
        confCount += (n.tributary_events || []).length;
        for (const c of n.ner.citations || []) {
          citCounts.set(c, (citCounts.get(c) || 0) + 1);
        }
      }
      const lmsCount = filtered.reduce((acc, n) => acc + (n.lm_count || 0), 0);

      this.sysStats.innerHTML = `
        <div class="stat-grid-box">
          <div class="stat-cell"><div class="stat-label">經文条数</div><div class="stat-val">${filtered.length} 条</div></div>
          <div class="stat-cell"><div class="stat-label">注文総字数</div><div class="stat-val">${zhuChars.toLocaleString('ja-JP')} 字</div></div>
          <div class="stat-cell"><div class="stat-label">抽出古跡・支流</div><div class="stat-val">${lmsCount.toLocaleString('ja-JP')} 件</div></div>
          <div class="stat-cell"><div class="stat-label">合流・分流記載</div><div class="stat-val">${confCount} 件</div></div>
        </div>
      `;

      // 典籍分布モード時は地域別横棒グラフを表示
      if (this.displayMode === 'citations') {
        this._renderCitAnalytics();
      } else {
        this.citAnalyticsBox.classList.add('is-hidden');
      }

      const topCits = [...citCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10);
      this.sysCitations.innerHTML = topCits
        .map(
          ([name, cnt]) =>
            `<button type="button" class="cit-chip" data-cit="${escHtml(name)}">《${escHtml(name)}》${cnt}</button>`
        )
        .join('');

      // 經文リスト（大量表示時はページングして軽量維持）
      const shown = filtered.slice(0, this.listLimit);
      const remain = filtered.length - shown.length;
      const itemsHtml = shown
        .map((n) => {
          const river = this.riverById.get(n.river_id);
          const color = river ? river.color : '#1f5f8b';
          const sel = n.id === this.selectedNodeId ? ' is-selected' : '';
          const dis = RIVER_DISAMBIG[n.river_id] ? `・${RIVER_DISAMBIG[n.river_id]}` : '';
          return `
            <button type="button" class="passage-list-item${sel}" data-node-id="${escHtml(n.id)}">
              <div class="pli-head">
                <span>${n.has_curated_zhu_ja ? '<span class="curated-badge">★詳説</span>' : ''}${escHtml(n.label)}</span>
                <span class="pli-badge" style="background:${color}">巻${n.vol}・${escHtml(n.river_name)}${escHtml(dis)}</span>
              </div>
              <div class="pli-jing">${escHtml(n.jing_ja || n.jing)}</div>
            </button>
          `;
        })
        .join('');
      const moreBtn = remain > 0
        ? `<button type="button" class="load-more-btn" id="act-load-more">さらに表示（残り ${remain} 条）</button>`
        : '';
      this.passageList.innerHTML = itemsHtml + moreBtn;
    }

    renderMap() {
      const yangtuOn = this.chkHydroYangtu.checked;
      this.grpTerrain.classList.toggle('is-hidden', !this.chkTerrain.checked);
      this.grpHydroBg.classList.toggle('is-hidden', !this.chkHydroBg.checked);
      // 白線水系ON時は背景水系を自動減光し、原図由来の二重表示を見やすくする
      this.grpHydroBg.classList.toggle('is-muted-for-yangtu', this.chkHydroBg.checked && yangtuOn);
      this.grpHydroYangtu.classList.toggle('is-hidden', !yangtuOn);
      if (yangtuOn) this._ensureHydroYangtu();
      const wallOn = Boolean(this.chkWallYangtu && this.chkWallYangtu.checked);
      if (this.grpWallYangtu) this.grpWallYangtu.classList.toggle('is-hidden', !wallOn);
      if (wallOn) this._ensureWallYangtu();
      this.grpProvinces.classList.toggle('is-hidden', !this.chkProvinces.checked);

      const activeIds = new Set(this._getFilteredNodes().map((n) => n.id));
      const invK = this._computeInvK();

      // 1. 河川流路ライン（全40巻俯瞰時は幹線強調・中小支流を繊細化）
      let riversHtml = '';
      const isOverview = this.activeSysId === 'ALL' && !this.searchQuery.trim();
      const hydroBoost = this.hydroBoost !== false;
      for (const r of this.data.rivers) {
        if (r.is_point_collection || !r.segments || !r.segments.length) continue;
        const isRiverActive = r.node_ids.some((id) => activeIds.has(id));
        const baseW = hydroBoost
          ? r.rank === 1 ? 4.5 : r.rank === 2 ? 3.2 : r.rank === 3 ? 2.1 : 1.5
          : r.rank === 1 ? 3.8 : r.rank === 2 ? 2.6 : r.rank === 3 ? 1.7 : 1.2;
        const w = Math.max(hydroBoost ? 1.15 : 0.95, baseW * (this.displayMode === 'network' ? 0.85 : 1.0));
        const opActive = isOverview && r.rank >= 3 ? (hydroBoost ? 0.8 : 0.62) : 0.96;
        for (const seg of r.segments) {
          if (seg.segment_type === 'myth_subterranean' && !this.chkMyth.checked) continue;
          const d = this.projector.lineToSvgPath(seg.coords);
          if (!d) continue;
          const clsMyth = seg.segment_type === 'myth_subterranean' ? ' is-myth' : '';
          const clsDim = !isRiverActive ? ' is-dimmed' : '';
          if (seg.segment_type === 'real' && isRiverActive && (hydroBoost || r.rank <= 2)) {
            riversHtml += `<path class="river-line-halo" d="${d}" stroke-width="${(w + (hydroBoost ? 2.7 : 2.0)).toFixed(2)}" vector-effect="non-scaling-stroke"/>`;
          }
          const opAttr = isRiverActive && !clsDim ? ` opacity="${opActive}"` : '';
          riversHtml += `<path class="river-line${clsMyth}${clsDim}" d="${d}" stroke="${r.color}" stroke-width="${w.toFixed(2)}"${opAttr} vector-effect="non-scaling-stroke"/>`;
        }
      }
      this.grpRivers.innerHTML = riversHtml;

      // 全ラベルを #grp-labels に集約し、共通の画面空間衝突判定で重なりを解消
      let labelsHtml = '';
      const placedBoxes = [];
      const tryPlaceLabel = (anchorX, anchorY, padR, text, fs, fill, weight, opacity, candidates, force) => {
        const effFs = fs * invK * this.camera.k;
        const w = text.length * effFs * 0.98;
        const h = effFs * 1.18;
        for (const cand of candidates) {
          let lx = anchorX;
          let ly = anchorY;
          let textAnchor = 'start';
          let bx0 = 0;
          if (cand === 'right') {
            lx = anchorX + padR;
            ly = anchorY + fs * 0.34 * invK;
            textAnchor = 'start';
            bx0 = lx * this.camera.k + this.camera.x;
          } else if (cand === 'top') {
            lx = anchorX;
            ly = anchorY - (padR + fs * 0.25 * invK);
            textAnchor = 'middle';
            bx0 = lx * this.camera.k + this.camera.x - w * 0.5;
          } else if (cand === 'bottom') {
            lx = anchorX;
            ly = anchorY + (padR + fs * 0.95 * invK);
            textAnchor = 'middle';
            bx0 = lx * this.camera.k + this.camera.x - w * 0.5;
          } else {
            // left
            lx = anchorX - padR;
            ly = anchorY + fs * 0.34 * invK;
            textAnchor = 'end';
            bx0 = lx * this.camera.k + this.camera.x - w;
          }
          const byBase = ly * this.camera.k + this.camera.y;
          const box = [bx0 - 2, byBase - h * 0.85, bx0 + w + 2, byBase + h * 0.2];
          const collides = placedBoxes.some((b) => !(box[2] < b[0] || box[0] > b[2] || box[3] < b[1] || box[1] > b[3]));
          if (!collides || (force && cand === candidates[0])) {
            placedBoxes.push(box);
            const scaledFs = (fs * invK).toFixed(3);
            const sw = (fs * 0.24 * invK).toFixed(4);
            const opAttr = opacity != null && opacity < 1 ? ` opacity="${opacity}"` : '';
            const anchorAttr = textAnchor !== 'start' ? ` text-anchor="${textAnchor}"` : '';
            labelsHtml += `<text class="zi-label" x="${lx.toFixed(2)}" y="${ly.toFixed(2)}" font-size="${scaledFs}" stroke-width="${sw}" font-weight="${weight}" fill="${fill}"${anchorAttr}${opAttr}>${escHtml(text)}</text>`;
            return true;
          }
        }
        return false;
      };

      // 2. 合流・分流ベクトル
      let confHtml = '';
      const confLabelQueue = [];
      const showConf = this.chkConfluences.checked || this.displayMode === 'network';
      if (showConf) {
        for (const c of this.data.confluences) {
          const isMatch = activeIds.has(c.passage_id) || this.displayMode === 'network';
          const op = this.displayMode === 'network' ? (activeIds.has(c.passage_id) ? 0.96 : 0.3) : (activeIds.has(c.passage_id) ? 0.75 : 0.12);
          const color = c.kind === 'inflow' ? '#1f5f8b' : '#b5452f';
          const marker = c.kind === 'inflow' ? 'url(#arrow-inflow)' : 'url(#arrow-outflow)';
          const [x1, y1] = this.projector.toScreen(c.tail_coord[0], c.tail_coord[1]);
          const [x2, y2] = this.projector.toScreen(c.coord[0], c.coord[1]);
          const path = c.kind === 'inflow' ? `M${x1.toFixed(1)} ${y1.toFixed(1)} L${x2.toFixed(1)} ${y2.toFixed(1)}` : `M${x2.toFixed(1)} ${y2.toFixed(1)} L${x1.toFixed(1)} ${y1.toFixed(1)}`;
          const sw = this.displayMode === 'network' ? 2.1 : 1.3;
          confHtml += `<path class="conf-line" d="${path}" stroke="${color}" stroke-width="${sw}" stroke-dasharray="${c.kind === 'outflow' ? '4 2.5' : 'none'}" opacity="${op}" marker-end="${marker}" vector-effect="non-scaling-stroke" data-conf-id="${escHtml(c.id)}"/>`;
          if (this.displayMode === 'network' && isMatch && this.camera.k >= 1.3) {
            confLabelQueue.push({ x: x1, y: y1, text: c.trib_name, color });
          }
        }
      }
      this.grpConfluences.innerHTML = confHtml;

      // 3. 注文沿線スポット（S4: 同名・同座標を表示側で集約、S3: 遠方言及を二重破線外輪で区別）
      let lmHtml = '';
      const lmLabelQueue = [];
      this._visibleLmGroups.clear();
      const autoShowLm = this.displayMode === 'landmarks' || (this.chkLandmarks.checked && this.camera.k >= 2.2);
      if (autoShowLm && !this._landmarksLoaded) {
        this._ensureLandmarks();
      } else if (autoShowLm) {
        const pad = 25 / Math.max(0.5, this.camera.k);
        const vMinX = -this.camera.x / this.camera.k - pad;
        const vMaxX = (1000 - this.camera.x) / this.camera.k + pad;
        const vMinY = -this.camera.y / this.camera.k - pad;
        const vMaxY = (700 - this.camera.y) / this.camera.k + pad;
        const showInterpLabels =
          (this.displayMode === 'landmarks' && this.camera.k >= 4.2) ||
          (this.chkLandmarks.checked && this.camera.k >= 12);
        const grouped = new Map();
        for (const lm of this.data.landmarks) {
          if (lm._sx < vMinX || lm._sx > vMaxX || lm._sy < vMinY || lm._sy > vMaxY) continue;
          if (this.activeLmCat !== 'ALL' && lm.cat !== this.activeLmCat) continue;
          if (!activeIds.has(lm.passage_id) && this.activeSysId !== 'ALL') continue;
          const gkey = `${lm.name}|${lm.coord[0].toFixed(4)}|${lm.coord[1].toFixed(4)}`;
          let arr = grouped.get(gkey);
          if (!arr) {
            arr = [];
            grouped.set(gkey, arr);
          }
          arr.push(lm);
        }
        const methodRank = { exact: 0, ref_geo: 1, yangtu: 2, interpolated: 3 };
        for (const arr of grouped.values()) {
          arr.sort((a, b) => (methodRank[a.coord_method] ?? 9) - (methodRank[b.coord_method] ?? 9));
          const lm = arr[0];
          this._visibleLmGroups.set(lm.id, arr);
          const color = LM_CAT_COLORS[lm.cat] || '#5d554c';
          const isExact = lm.coord_method === 'exact' || lm.coord_method === 'ref_geo';
          const isYangtu = lm.coord_method === 'yangtu';
          const isDistant = arr.some((x) => x.is_distant_ref);
          const isMulti = arr.length > 1;
          const r = (isExact ? 4.4 : isYangtu ? 3.7 : 3.0) * invK * (this.displayMode === 'landmarks' ? 1.1 : 0.9);
          const stroke = (isExact || isYangtu) ? '#fff' : color;
          const fill = isExact ? color : isYangtu ? color : 'rgba(255,252,245,0.82)';
          const dash = (isExact || isYangtu) ? '' : ' stroke-dasharray="1.5 1"';
          const lmCls = `${isExact ? '' : isYangtu ? ' is-yangtu' : ' is-interpolated'}${isDistant ? ' is-distant-ref' : ''}`;
          const multiRing = isMulti
            ? `<circle cx="${lm._sx.toFixed(2)}" cy="${lm._sy.toFixed(2)}" r="${(r + 2.1 * invK).toFixed(3)}" fill="none" stroke="${color}" stroke-width="${(0.95 * invK).toFixed(4)}" opacity="0.65" pointer-events="none"/>`
            : '';
          const distantRing = isDistant
            ? `<circle cx="${lm._sx.toFixed(2)}" cy="${lm._sy.toFixed(2)}" r="${(r + 3.2 * invK).toFixed(3)}" fill="none" stroke="#5d3f7a" stroke-width="${(1.1 * invK).toFixed(4)}" stroke-dasharray="${(2.2 * invK).toFixed(2)} ${(1.5 * invK).toFixed(2)}" pointer-events="none"/>`
            : '';
          lmHtml += `<g class="lm-marker${lmCls}" data-lm-id="${escHtml(lm.id)}">${distantRing}${multiRing}<circle cx="${lm._sx.toFixed(2)}" cy="${lm._sy.toFixed(2)}" r="${r.toFixed(3)}" fill="${fill}" stroke="${stroke}" stroke-width="${(1.1 * invK).toFixed(4)}"${dash}/></g>`;
          const lblText = isMulti ? `${lm.name}×${arr.length}` : lm.name;
          if (isExact && this.camera.k >= 2.8) {
            lmLabelQueue.push({ x: lm._sx, y: lm._sy, r: r + (isMulti || isDistant ? 2.5 * invK : 0), text: lblText, color: isDistant ? '#5d3f7a' : color, fs: 8.8 * this.fontScale, opacity: 1.0, prio: 1 });
          } else if (isYangtu && this.camera.k >= 4.0) {
            lmLabelQueue.push({ x: lm._sx, y: lm._sy, r: r + (isMulti ? 2.2 * invK : 0), text: lblText, color, fs: 8.2 * this.fontScale, opacity: 0.95, prio: 1 });
          } else if (showInterpLabels) {
            lmLabelQueue.push({ x: lm._sx, y: lm._sy, r, text: lblText, color, fs: 7.8 * this.fontScale, opacity: 0.85, prio: 2 });
          }
        }
      }
      this.grpLandmarks.innerHTML = lmHtml;

      // 3.5 引用典籍分布バブル
      let citHtml = '';
      if (this.displayMode === 'citations') {
        const book = this.activeCitBook;
        const meta = this.citByName.get(book);
        const col = meta ? meta.color : '#6b4f8c';
        for (const n of this.data.nodes) {
          const cits = n.real_citations || [];
          if (book === 'ALL') {
            if (!cits.length) continue;
            const br = Math.min(20, 4.0 + Math.sqrt(cits.length) * 3.8) * invK;
            citHtml += `<circle cx="${n._sx.toFixed(2)}" cy="${n._sy.toFixed(2)}" r="${br.toFixed(3)}" fill="${col}" fill-opacity="0.22" stroke="${col}" stroke-width="${(1.1 * invK).toFixed(4)}" pointer-events="none"/>`;
          } else {
            if (!cits.includes(book)) continue;
            const br = 10.5 * invK;
            citHtml += `<circle cx="${n._sx.toFixed(2)}" cy="${n._sy.toFixed(2)}" r="${br.toFixed(3)}" fill="${col}" fill-opacity="0.28" stroke="${col}" stroke-width="${(1.8 * invK).toFixed(4)}" pointer-events="none"/>`;
          }
        }
      }
      this.grpCitations.innerHTML = citHtml;

      // 4. トレースハイライト（S5: 点集合は線連結せず、単一条項河川は流路セグメントを強調）
      let traceHtml = '';
      if (this.displayMode === 'trace') {
        const r = this.riverById.get(this.traceRiverId);
        if (r && r.node_ids.length) {
          const idx = Math.max(0, Math.min(this.traceIndex, r.node_ids.length - 1));
          if (!r.is_point_collection) {
            if (r.node_ids.length === 1 && r.segments && r.segments.length && r.segments[0].coords) {
              traceHtml += `<path d="${this.projector.lineToSvgPath(r.segments[0].coords)}" fill="none" stroke="#e0532c" stroke-width="5.2" stroke-linecap="round" opacity="0.85" vector-effect="non-scaling-stroke"/>`;
            } else {
              const pts = r.node_ids.slice(0, idx + 1).map((id) => this.nodeById.get(id).coord);
              if (pts.length >= 2) {
                traceHtml += `<path d="${this.projector.lineToSvgPath(pts)}" fill="none" stroke="#e0532c" stroke-width="5.2" stroke-linecap="round" opacity="0.85" vector-effect="non-scaling-stroke"/>`;
              }
            }
          }
          const cur = this.nodeById.get(r.node_ids[idx]);
          if (cur) {
            const pr = 11 * invK;
            traceHtml += `<circle cx="${cur._sx.toFixed(2)}" cy="${cur._sy.toFixed(2)}" r="${pr.toFixed(3)}" fill="rgba(224,83,44,0.18)" stroke="#e0532c" stroke-width="${(2.2 * invK).toFixed(4)}"/>`;
          }
        }
      }
      this.grpTraceHighlight.innerHTML = traceHtml;

      // 5. 經文ノード（最優先でラベル配置：右・上・下・左の4方向探索）
      let nodesHtml = '';
      const showLabels = this.chkNodeLabels.checked;
      const nodeLabelQueue = [];

      for (const n of this.data.nodes) {
        const active = activeIds.has(n.id);
        const river = this.riverById.get(n.river_id);
        const color = river ? river.color : '#1f5f8b';
        const isSel = n.id === this.selectedNodeId;
        const isKey = n.actions.includes('source') || n.actions.includes('mouth') || n.actions.includes('confluence');
        const baseR = isSel ? 6.2 : isKey ? 4.8 : 3.7;
        const nr = baseR * invK;
        const fill = n.segment_type === 'myth_subterranean' ? '#f5ece0' : isSel ? '#b5452f' : '#fffdf9';
        const stroke = isSel ? '#8b2500' : color;
        const isPt = Boolean(n.is_point_collection);
        const isInterpNode = n.precision === 'interpolated' && !isSel;
        const nodeFill = n.segment_type === 'myth_subterranean' ? '#f5ece0' : isSel ? '#b5452f' : isInterpNode ? '#f8f3ea' : '#fffdf9';
        const ptDash = isInterpNode ? ` stroke-dasharray="${(2.0 * invK).toFixed(2)} ${(1.4 * invK).toFixed(2)}"` : '';
        const shapeHtml = isPt
          ? `<rect class="node-core" x="${(n._sx - nr * 0.85).toFixed(2)}" y="${(n._sy - nr * 0.85).toFixed(2)}" width="${(nr * 1.7).toFixed(3)}" height="${(nr * 1.7).toFixed(3)}" transform="rotate(45 ${n._sx.toFixed(2)} ${n._sy.toFixed(2)})" fill="${isSel ? '#b5452f' : '#fdf2ec'}" stroke="${stroke}" stroke-width="${(1.5 * invK).toFixed(4)}"${ptDash}/>`
          : `${n.has_curated_zhu_ja && !isSel ? `<circle cx="${n._sx.toFixed(2)}" cy="${n._sy.toFixed(2)}" r="${(nr + 2.2 * invK).toFixed(3)}" fill="none" stroke="#c6952b" stroke-width="${(1.3 * invK).toFixed(4)}" opacity="0.9" pointer-events="none"/>` : ''}<circle class="node-core" cx="${n._sx.toFixed(2)}" cy="${n._sy.toFixed(2)}" r="${nr.toFixed(3)}" fill="${nodeFill}" stroke="${stroke}" stroke-width="${(1.8 * invK).toFixed(4)}"${ptDash}/>${isKey ? `<circle cx="${n._sx.toFixed(2)}" cy="${n._sy.toFixed(2)}" r="${(nr * 0.42).toFixed(3)}" fill="${stroke}" pointer-events="none"/>` : ''}`;
        nodesHtml += `
          <g class="jing-node-dot${isSel ? ' is-selected' : ''}${isInterpNode ? ' is-interpolated' : ''}${!active ? ' is-dimmed' : ''}" data-node-id="${escHtml(n.id)}">
            ${shapeHtml}
          </g>
        `;

        if (showLabels && active) {
          const alwaysShow = isSel || (this.activeSysId !== 'ALL' && this.activeSysId !== 'he_all') || (isKey && (river && river.rank <= 2 || this.camera.k >= 2.1)) || this.camera.k >= 2.5;
          if (!alwaysShow) continue;
          const shortLbl = n.label.replace(/（.*）/, '');
          const fs = (isSel ? 11.2 : isKey ? 9.8 : 9.0) * this.fontScale;
          nodeLabelQueue.push({
            x: n._sx,
            y: n._sy,
            padR: nr + 3.5 * invK,
            text: shortLbl,
            fs,
            fill: isSel ? '#8b2500' : '#2b2622',
            weight: isSel || isKey ? 700 : 500,
            force: isSel,
            prio: isSel ? 0 : isKey ? 1 : 2,
          });
        }
      }
      this.grpJingNodes.innerHTML = nodesHtml;

      // 優先順: 選択中ノード → 重要經文ノード → 一般經文ノード → 合流ラベル → 確定スポット → 補間スポット
      nodeLabelQueue.sort((a, b) => a.prio - b.prio);
      const dirs4 = ['right', 'top', 'bottom', 'left'];
      for (const item of nodeLabelQueue) {
        tryPlaceLabel(item.x, item.y, item.padR, item.text, item.fs, item.fill, item.weight, 1.0, dirs4, item.force);
      }
      for (const item of confLabelQueue) {
        tryPlaceLabel(item.x, item.y, 4 * invK, item.text, 9.5 * this.fontScale, item.color, 600, 0.95, dirs4, false);
      }
      lmLabelQueue.sort((a, b) => a.prio - b.prio);
      for (const item of lmLabelQueue) {
        tryPlaceLabel(item.x, item.y, item.r + 3 * invK, item.text, item.fs, item.color, 500, item.opacity, dirs4, false);
      }
      this.grpLabels.innerHTML = labelsHtml;

      this._updateLegend();
    }

    _updateLegend() {
      const items = [
        ['#c2590a', '河水(1–5)', false],
        ['#9a2f52', '汾水(6)', false],
        ['#0b7a75', '濟水(7–8)', false],
        ['#2f5d8a', '海河・漳(9–12)', false],
        ['#394d7a', '燕遼・浿(13–14)', false],
        ['#174fa0', '洛・渭(15–19)', false],
        ['#5b3b8c', '黄淮(21–24)', false],
        ['#0e7a5f', '山東(25–26)', false],
        ['#0d5b8c', '漢・淮(20,27–32)', false],
        ['#0b3d7a', '長江・西南(33–39)', false],
        ['#1a685b', '東南・日南(40)', false],
        ['#c2590a', '伏流伝説', true],
      ];
      const yangtuOn = Boolean(this.chkHydroYangtu && this.chkHydroYangtu.checked);
      const wallOn = Boolean(this.chkWallYangtu && this.chkWallYangtu.checked);
      const rows = [
        '<div style="font-weight:700;font-size:11px;margin-bottom:2px;">凡例（全40巻・北魏520年基準）</div>',
        `<div style="display:grid;grid-template-columns:1fr 1fr;gap:2px 8px;">${items
          .map(
            ([col, lbl, dashed]) =>
              `<div style="display:flex;align-items:center;gap:4px;font-size:10px;white-space:nowrap;"><span style="width:11px;${dashed ? `border-top:2px dashed ${col}` : `height:3px;background:${col}`};display:inline-block;"></span>${lbl}</div>`
          )
          .join('')}</div>`,
        `<div style="display:flex;align-items:center;gap:4px;font-size:10px;margin-top:2px;"><span style="width:14px;border-top:2px solid rgba(38,104,136,0.75);display:inline-block;"></span>北魏期水系（520年・背景${yangtuOn ? '／白線水系ON中は減光' : ''}）</div>`,
        `<div style="display:flex;align-items:center;gap:4px;font-size:10px;margin-top:2px;"><span style="width:14px;border-top:2px solid rgba(196,62,44,0.75);display:inline-block;"></span>『水経注図』白線水系（原図抽出）</div>`,
        ...(wallOn ? [`<div style="display:flex;align-items:center;gap:4px;font-size:10px;margin-top:2px;"><span style="width:14px;border-top:2px solid rgba(138,58,42,0.75);display:inline-block;"></span>『水経注図』長城レイヤー（原図抽出・4,864線分）</div>`] : []),
        ...(yangtuOn || wallOn ? ['<div style="font-size:9px;color:#8a3a2a;margin-top:1px;">※原図の歪みを含むため、背景水系と一致しない箇所があります。</div>'] : []),
        `<div style="display:flex;align-items:center;gap:5px;font-size:9.5px;margin-top:2px;flex-wrap:wrap;"><span>經文:</span><span style="width:7px;height:7px;border-radius:50%;border:1.5px solid #1f5f8b;background:#fff;display:inline-block;"></span>確定(anchor) / <span style="width:7px;height:7px;border-radius:50%;border:1.5px dashed #1f5f8b;background:#f8f3ea;display:inline-block;"></span>補間配置 / <span style="width:6px;height:6px;border:1.5px solid #9e3d2b;background:#fdf2ec;transform:rotate(45deg);display:inline-block;"></span>点集合</div>`,
        `<div style="display:flex;align-items:center;gap:5px;font-size:9.5px;margin-top:2px;flex-wrap:wrap;"><span>古跡:</span><span style="width:6px;height:6px;border-radius:50%;background:#1f5f8b;display:inline-block;"></span>確定・CHGIS / <span style="width:6px;height:6px;border-radius:50%;background:#6d9bc0;display:inline-block;"></span>水経注図 / <span style="width:6px;height:6px;border-radius:50%;border:1px dashed #9e3d2b;background:#fff;display:inline-block;"></span>補間 / <span style="width:8px;height:8px;border-radius:50%;border:1px dashed #5d3f7a;background:#fff;display:inline-block;"></span>遠方言及(≥200km)</div>`,
      ];
      const lmStatusNote = this._landmarksLoading
        ? '<div style="font-size:10px;color:#1f5f8b;margin-top:2px;">沿線スポットを読み込み中…</div>'
        : '';
      this.mapKey.innerHTML = rows.join('') + lmStatusNote;
    }

    _computeInvK() {
      const k = Math.max(0.8, this.camera.k);
      const visualBoost = k > 1.0 ? Math.min(1.5, Math.pow(k, 0.2)) : 1.0;
      return visualBoost / Math.max(1.0, k);
    }

    _applyCamera() {
      this.cameraRig.setAttribute(
        'transform',
        `translate(${this.camera.x.toFixed(2)}, ${this.camera.y.toFixed(2)}) scale(${this.camera.k.toFixed(4)})`
      );
      const rawKm = 500 / this.camera.k;
      const kmText = rawKm >= 10 ? Math.round(rawKm) : rawKm >= 1 ? rawKm.toFixed(1) : rawKm.toFixed(2);
      const liText = Math.round(rawKm / NORTH_WEI_LI_KM).toLocaleString('ja-JP');
      this.scaleLabel.textContent = `${kmText} km（約${liText}北魏里）`;
    }

    fitBounds(bounds, padRatio = 0.08) {
      const [x1, y1] = this.projector.toScreen(bounds.west, bounds.north);
      const [x2, y2] = this.projector.toScreen(bounds.east, bounds.south);
      const bw = Math.max(8, x2 - x1);
      const bh = Math.max(8, y2 - y1);
      const availW = 1000 * (1 - padRatio * 2);
      const availH = 700 * (1 - padRatio * 2);
      const k = Math.max(0.95, Math.min(60, Math.min(availW / bw, availH / bh)));
      const cx = (x1 + x2) * 0.5;
      const cy = (y1 + y2) * 0.5;
      this.camera.k = k;
      this.camera.x = 500 - cx * k;
      this.camera.y = 350 - cy * k;
      this._applyCamera();
      this.renderMap();
    }

    panToNode(n, targetK = null) {
      const k = targetK != null ? Math.max(this.camera.k, targetK) : this.camera.k;
      this.camera.k = Math.min(MAX_ZOOM, k);
      this.camera.x = 500 - n._sx * this.camera.k;
      this.camera.y = 350 - n._sy * this.camera.k;
      this._applyCamera();
    }

    highlightGlossaryInHtml(text) {
      if (!text) return '';
      // 長い語を優先してプレースホルダー置換 → HTMLエスケープ後に戻す（XSS安全）
      const tokens = [];
      let work = text;
      const hiBook = this.displayMode === 'citations' && this.activeCitBook !== 'ALL' ? this.activeCitBook : '';
      if (hiBook) {
        const reBook = new RegExp(`《(${hiBook.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}[^》]*)》`, 'g');
        work = work.replace(reBook, (_, inside) => {
          const ph = `\u0000C${tokens.length}\u0000`;
          tokens.push({ kind: 'cit', text: `《${inside}》` });
          return ph;
        });
      }
      for (const term of this.glossarySortedTerms) {
        if (!work.includes(term)) continue;
        const placeholder = `\u0000G${tokens.length}\u0000`;
        tokens.push({ kind: 'gloss', text: term });
        work = work.split(term).join(placeholder);
      }
      let html = escHtml(work);
      tokens.forEach((tok, i) => {
        if (tok.kind === 'cit') {
          html = html.split(`\u0000C${i}\u0000`).join(`<mark class="cit-hit-mark">${escHtml(tok.text)}</mark>`);
        } else {
          const btn = `<button type="button" class="gloss-term" data-term="${escHtml(tok.text)}">${escHtml(tok.text)}</button>`;
          html = html.split(`\u0000G${i}\u0000`).join(btn);
        }
      });
      return html;
    }

    _renderCitAnalytics() {
      const book = this.activeCitBook;
      const sysLabel = (sid) => {
        const s = this.sysById.get(sid);
        return s ? s.name.replace(/（.*）/, '').slice(0, 8) : sid;
      };
      if (book === 'ALL') {
        const top = (this.data.citation_catalog || []).slice(0, 6);
        const maxCnt = Math.max(1, ...top.map((c) => c.total_passages));
        this.citAnalyticsBox.innerHTML = `
          <div style="font-weight:700;color:#6b4f8c;">引用典籍の密度分布（全${(this.data.meta.stats || {}).citing_passages_total || 0}条）</div>
          <div style="font-size:11px;color:var(--text-secondary);margin-top:2px;">各円は引用典籍数（メタ表記「經」「注」除く）に比例。上のボタンで書名別分布に切替できます。</div>
          <div class="cit-bar-chart">
            ${top.map((c) => `
              <div class="cit-bar-row">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">《${escHtml(c.name)}》</span>
                <div class="cit-bar-track"><div class="cit-bar-fill" style="width:${Math.round(c.total_passages / maxCnt * 100)}%;background:${c.color};"></div></div>
                <span style="text-align:right;font-weight:600;">${c.total_passages}</span>
              </div>
            `).join('')}
          </div>
        `;
      } else {
        const c = this.citByName.get(book);
        if (!c) { this.citAnalyticsBox.classList.add('is-hidden'); return; }
        const entries = Object.entries(c.by_system || {}).sort((a, b) => b[1] - a[1]);
        const maxCnt = Math.max(1, ...entries.map((e) => e[1]));
        this.citAnalyticsBox.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:baseline;">
            <strong style="color:${c.color};font-size:12.5px;">《${escHtml(c.name)}》（${escHtml(c.reading)}）</strong>
            <span style="font-size:10px;padding:1px 6px;border-radius:4px;background:rgba(43,38,34,0.08);">${escHtml(c.cat)}</span>
          </div>
          <div style="font-size:11px;color:var(--text-secondary);margin-top:3px;">${escHtml(c.desc)}（全 <strong>${c.total_passages}条</strong>）</div>
          <div class="cit-bar-chart">
            ${entries.map(([sid, cnt]) => `
              <div class="cit-bar-row">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escHtml(sysLabel(sid))}</span>
                <div class="cit-bar-track"><div class="cit-bar-fill" style="width:${Math.round(cnt / maxCnt * 100)}%;background:${c.color};"></div></div>
                <span style="text-align:right;font-weight:600;">${cnt}</span>
              </div>
            `).join('')}
          </div>
        `;
      }
      this.citAnalyticsBox.classList.remove('is-hidden');
    }

    openNodeCard(nodeId, autoPan = true) {
      const n = this.nodeById.get(nodeId);
      if (!n) return;
      this.selectedNodeId = nodeId;
      this.selectedLm = null;
      const needsTextLoad = Boolean(n.has_zhu && !this.texts[nodeId]);
      const txt = this.texts[nodeId] || {};
      const river = this.riverById.get(n.river_id);
      const rNodes = river ? river.node_ids : [];
      const pos = rNodes.indexOf(nodeId);
      const prevId = pos > 0 ? rNodes[pos - 1] : null;
      const nextId = pos >= 0 && pos < rNodes.length - 1 ? rNodes[pos + 1] : null;

      this.cardKicker.textContent = `水經注 · 卷${n.vol} · ${n.river_name}${RIVER_DISAMBIG[n.river_id] ? `（${RIVER_DISAMBIG[n.river_id]}）` : ''}`;
      this.cardTitle.textContent = n.label;
      const precBadge =
        n.segment_type === 'myth_subterranean' || n.precision === 'mythic'
          ? '<span class="precision-pill is-mythic">伝説・伏流区間（mythic）</span>'
          : n.precision === 'region'
          ? '<span class="precision-pill is-mythic">広域区間（region）</span>'
          : n.precision === 'chgis'
          ? '<span class="precision-pill is-anchor">CHGIS突合（chgis）</span>'
          : n.precision === 'interpolated'
          ? '<span class="precision-pill is-interp">補間配置（interpolated）</span>'
          : '<span class="precision-pill is-anchor">確定アンカー（anchor）</span>';
      const curBadge = n.has_curated_zhu_ja ? '<span class="curated-badge">★ 名文・詳説和訳</span>' : '';
      this.cardSub.innerHTML = `${curBadge}${precBadge}<span>現代比定：${escHtml(n.modern_loc)}</span>`;

      const zhuJaType = txt.zhu_ja_type || (txt.zhu ? 'auto_digest' : 'none');
      const hasFullJa = Boolean(txt.zhu_ja_full && txt.zhu_ja_full.trim());
      const hiBook = this.displayMode === 'citations' && this.activeCitBook !== 'ALL' && (n.real_citations || []).includes(this.activeCitBook) ? this.activeCitBook : '';

      const zhuJaHtml =
        zhuJaType === 'none'
          ? ''
          : hasFullJa
          ? `
            ${zhuJaType === 'curated' && txt.zhu_ja_title ? `<div class="zhu-ja-panel"><div class="zhu-ja-title">★ ${escHtml(txt.zhu_ja_title)}</div>${txt.zhu_ja_quote_ja ? `<div class="zhu-quote-box"><div class="zhu-quote-ja">${escHtml(txt.zhu_ja_quote_ja)}</div></div>` : ''}</div>` : ''}
            <div class="zhu-ja-full">${escHtml(txt.zhu_ja_full)}</div>
          `
          : `
            <div class="zhu-ja-panel">
              ${txt.zhu_ja_title ? `<div class="zhu-ja-title">${zhuJaType === 'curated' ? '★ ' : ''}${escHtml(txt.zhu_ja_title)}</div>` : ''}
              <div>${escHtml(txt.zhu_ja_summary || '')}</div>
              ${(txt.zhu_ja_highlights || []).length ? `<ul class="zhu-ja-highlights">${txt.zhu_ja_highlights.map((h) => `<li>${escHtml(h)}</li>`).join('')}</ul>` : ''}
              ${txt.zhu_ja_quote_ja ? `
                <div class="zhu-quote-box">
                  <div class="zhu-quote-ja">${escHtml(txt.zhu_ja_quote_ja)}</div>
                </div>` : ''}
            </div>
          `;

      const zhuOrigHtml = txt.zhu
        ? `<div class="zhu-orig">${this.highlightGlossaryInHtml(txt.zhu)}</div>`
        : `<div style="font-size:12px;color:var(--text-secondary);line-height:1.6;">${escHtml(txt.zhu_ja_summary || '※本条は『水經』本文（經文）のみで、現存諸本でも酈道元注は付されていません。')}</div>`;

      const relList = txt.related_passages || n.related_passages || [];
      const relatedHtml = relList.length
        ? `
          <div class="related-box">
            <div class="related-box-title">📖 本編の詳しい酈道元注へジャンプ</div>
            ${relList.map((r) => `
              <button type="button" class="related-jump-btn" data-goto="${escHtml(r.id)}">
                <span>${r.has_curated ? '<span class="curated-badge">★詳説</span>' : ''}巻${r.vol} ${escHtml(r.river_name)}・${escHtml(r.label)}</span>
                <span class="related-jump-meta">${Number(r.zhu_len).toLocaleString('ja-JP')}字 →</span>
              </button>
            `).join('')}
          </div>`
        : '';

      const zhuBtnLabel = hiBook ? `原文を読む（《${hiBook}》）` : '原文を読む';
      const zhuSectionHtml = needsTextLoad
        ? `<div style="font-size:12px;color:var(--text-secondary);padding:10px 0;">酈道元注・現代日本語訳を読み込み中…</div>${relatedHtml}`
        : txt.zhu
        ? `
          <div id="zhu-pane-ja">${zhuJaHtml}</div>
          <div id="zhu-orig-wrap" class="orig-reveal-wrap is-hidden">
            <div class="orig-reveal-label">漢文原文（${txt.zhu.length.toLocaleString('ja-JP')}字・色付き用語クリックで解説）</div>
            ${zhuOrigHtml}
            <div id="glossary-popup" class="is-hidden"></div>
          </div>
          ${relatedHtml}
        `
        : `${zhuOrigHtml}${relatedHtml}`;

      const nerGroups = [
        ['支流', n.ner.tributaries],
        ['故城・塢亭', n.ner.cities],
        ['山岳・峡谷', n.ner.mountains],
        ['関津・泉澤', n.ner.passes],
        ['祠廟・陵墓', n.ner.shrines],
        ['引用典籍', n.ner.citations.map((c) => `《${c}》`)],
      ].filter(([, arr]) => arr && arr.length);

      const nerHtml = nerGroups
        .map(
          ([title, arr]) => `
          <div class="ner-group-block">
            <div class="ner-group-title">${escHtml(title)}（${arr.length}）</div>
            <div class="ner-tag-row">${arr.map((x) => `<span class="ner-tag">${escHtml(x)}</span>`).join('')}</div>
          </div>`
        )
        .join('');

      this.cardBody.innerHTML = `
        <div class="card-nav-row">
          <button type="button" class="card-nav-btn" id="act-node-prev" ${prevId ? `data-goto="${escHtml(prevId)}"` : 'disabled'}>← 上流（前条）</button>
          <button type="button" class="card-nav-btn" id="act-node-next" ${nextId ? `data-goto="${escHtml(nextId)}"` : 'disabled'}>下流（次条） →</button>
        </div>

        <div class="jing-box">
          <div class="sec-head-row">
            <div class="section-mini-title">【經文】現代日本語訳</div>
            <button type="button" class="read-orig-btn" data-toggle-orig="jing">原文を読む</button>
          </div>
          <div class="jing-ja">${escHtml(n.jing_ja || '（翻訳準備中）')}</div>
          ${n.point_note_ja ? `<div class="jing-note">💡 ${escHtml(n.point_note_ja)}</div>` : ''}
          <div id="jing-orig-wrap" class="orig-reveal-wrap is-hidden">
            <div class="orig-reveal-label">漢文原文</div>
            <div class="jing-orig">${escHtml(txt.jing || n.jing)}</div>
          </div>
        </div>

        <div class="zhu-box">
          <div class="sec-head-row">
            <div class="section-mini-title" style="color:#8a531a;">${txt.zhu ? `【酈道元注】${hasFullJa ? '現代日本語訳' : (zhuJaType === 'curated' ? '詳説和訳' : '要点ガイド')}` : '【酈道元注】なし（經文のみ）'}</div>
            ${txt.zhu ? `<button type="button" class="read-orig-btn is-zhu" data-toggle-orig="zhu" data-label-closed="${escHtml(zhuBtnLabel)}">${escHtml(zhuBtnLabel)}</button>` : ''}
          </div>
          ${zhuSectionHtml}
        </div>

        ${nerHtml}
      `;

      this.card.classList.remove('is-hidden');
      if (autoPan) {
        this.panToNode(n, n.river_id === 'heshui' ? 2.6 : 6.0);
      }
      this.renderMap();
      // サイドバーの選択状態更新
      for (const el of this.passageList.querySelectorAll('.passage-list-item')) {
        el.classList.toggle('is-selected', el.dataset.nodeId === nodeId);
      }
      if (needsTextLoad) {
        this._ensureTextChunk(n.sys_id).then(() => {
          if (this.selectedNodeId === nodeId && !this.card.classList.contains('is-hidden')) {
            this.openNodeCard(nodeId, false);
          }
        }).catch(() => {});
      }
    }

    _lmBadgeHtml(lm) {
      if (lm.coord_method === 'exact') return '<span class="precision-pill is-anchor">確定座標（exact）</span>';
      if (lm.coord_method === 'ref_geo') return '<span class="precision-pill is-anchor">CHGIS突合（ref_geo）</span>';
      if (lm.coord_method === 'yangtu') return '<span class="precision-pill is-yangtu">『水経注図』地名座標（yangtu）</span>';
      return '<span class="precision-pill is-interp">補間配置（interpolated）</span>';
    }

    openLandmarkCard(lmId) {
      const lm = this.landmarkById.get(lmId);
      if (!lm) return;
      this.selectedLm = lm;
      const group = this._visibleLmGroups.get(lmId) || [lm];
      const badge = this._lmBadgeHtml(lm);
      const anyDistant = group.some((x) => x.is_distant_ref);
      const distantTopBadge = anyDistant
        ? '<span class="precision-pill is-distant-ref">遠方言及あり</span>'
        : '';
      this.cardKicker.textContent = `注文抽出スポット · ${lm.cat}${group.length > 1 ? `（${group.length}河川で言及）` : ''}`;
      this.cardTitle.textContent = lm.name;
      this.cardSub.innerHTML = `${badge}${distantTopBadge}<span>${group.length > 1 ? `延べ ${group.length} 件を集約表示` : `所属：卷${lm.vol} ${escHtml(lm.river_name)}${RIVER_DISAMBIG[lm.river_id] ? `（${escHtml(RIVER_DISAMBIG[lm.river_id])}）` : ''}（${escHtml(lm.passage_label)}）`}</span>`;
      const entriesHtml = group
        .map((item) => {
          const itemBadge = group.length > 1 ? this._lmBadgeHtml(item) : '';
          const dis = RIVER_DISAMBIG[item.river_id] ? `（${RIVER_DISAMBIG[item.river_id]}）` : '';
          const distBadge = item.is_distant_ref
            ? `<span class="precision-pill is-distant-ref">遠方言及（親ノードから約${Math.round(item.parent_dist_km).toLocaleString('ja-JP')}km）</span>`
            : '';
          const ytNote = item.coord_method === 'yangtu'
            ? `<div style="font-size:11px;line-height:1.5;color:var(--text-secondary);margin-bottom:6px;">『水経注図』本図の地名「${escHtml(item.yangtu_label || '')}」の位置を採用（一致Lv ${Number.isFinite(item.yangtu_level) ? item.yangtu_level : '-'}・経文線分から約${Number.isFinite(item.yangtu_d_km) ? Math.round(item.yangtu_d_km) : '-'}km${item.yangtu_same_vol ? '・同巻' : ''}${item.yangtu_water_match === 0 ? '・同水系' : ''}）</div>`
            : '';
          return `
            <div class="lm-group-entry">
              ${group.length > 1 || distBadge ? `<div style="margin-bottom:5px;font-size:11.5px;">${itemBadge}${distBadge}<strong>卷${item.vol} ${escHtml(item.river_name)}${escHtml(dis)}</strong>（${escHtml(item.passage_label)}）</div>` : ''}
              ${ytNote}
              <div class="zhu-box">
                <div class="section-mini-title" style="color:#8a531a;">注文内の出現文脈</div>
                <div class="zhu-orig" style="max-height:${group.length > 1 ? '130' : '180'}px;">${this.highlightGlossaryInHtml(item.snippet || '（抜粋なし）')}</div>
                ${item === lm ? '<div id="glossary-popup" class="is-hidden"></div>' : ''}
              </div>
              <button type="button" class="card-nav-btn" style="width:100%;" data-goto="${escHtml(item.passage_id)}">該当の經文ノード「${escHtml(item.passage_label)}」を開く →</button>
            </div>
          `;
        })
        .join('');
      this.cardBody.innerHTML = entriesHtml;
      this.card.classList.remove('is-hidden');
    }

    setMode(mode) {
      this.displayMode = mode;
      for (const b of document.querySelectorAll('.mode-switch-btn')) {
        b.classList.toggle('is-active', b.dataset.mode === mode);
      }
      this.lmCatBar.classList.toggle('is-hidden', mode !== 'landmarks');
      this.citBar.classList.toggle('is-hidden', mode !== 'citations');
      this.traceBar.classList.toggle('is-hidden', mode !== 'trace');

      if (mode === 'trace') {
        this._syncTraceUI();
        this._stepTrace(0, true);
      } else {
        this._stopTraceAuto();
      }
      this._renderSidebar();
      this.renderMap();
    }

    _syncTraceUI() {
      const r = this.riverById.get(this.traceRiverId);
      const total = r ? r.node_ids.length : 0;
      const isSingle = total <= 1;
      if (isSingle) this._stopTraceAuto();
      const prevBtn = document.getElementById('act-trace-prev');
      const nextBtn = document.getElementById('act-trace-next');
      if (prevBtn) prevBtn.disabled = isSingle;
      if (nextBtn) nextBtn.disabled = isSingle;
      if (this.actTracePlay) this.actTracePlay.disabled = isSingle;
      this.lblTraceProgress.textContent = isSingle
        ? `${Math.min(this.traceIndex + 1, total)} / ${total}（単一条項）`
        : `${Math.min(this.traceIndex + 1, total)} / ${total}`;
    }

    _stepTrace(delta, absolute = false) {
      const r = this.riverById.get(this.traceRiverId);
      if (!r || !r.node_ids.length) return;
      if (absolute) this.traceIndex = Math.max(0, Math.min(r.node_ids.length - 1, delta));
      else this.traceIndex = (this.traceIndex + delta + r.node_ids.length) % r.node_ids.length;
      this._syncTraceUI();
      const targetId = r.node_ids[this.traceIndex];
      this.openNodeCard(targetId, true);
    }

    _stopTraceAuto() {
      if (this.traceTimer) {
        clearInterval(this.traceTimer);
        this.traceTimer = null;
      }
      this.actTracePlay.textContent = '▶ 自動流下';
    }

    _openPrefaceModal() {
      const p = this.data.preface;
      const ja = p.ja || {};
      const body = document.getElementById('pref-modal-body');
      body.innerHTML = `
        <div class="jing-box">
          <div class="section-mini-title">現代日本語ガイド</div>
          <div class="jing-ja">${escHtml(ja.summary_ja || '')}</div>
          <ul style="font-size:12px;margin:8px 0 0 18px;line-height:1.6;">
            ${(ja.key_points || []).map((k) => `<li>${escHtml(k)}</li>`).join('')}
          </ul>
        </div>
        <div class="zhu-box">
          <div class="sec-head-row">
            <div class="section-mini-title" style="color:#8a531a;">原序（現代日本語訳）</div>
            <button type="button" class="read-orig-btn is-zhu" id="act-pref-orig">原文を読む</button>
          </div>
          <div class="zhu-ja-full">${escHtml(ja.full_ja || ja.summary_ja || '')}</div>
          <div id="pref-orig-wrap" class="orig-reveal-wrap is-hidden">
            <div class="orig-reveal-label">漢文原文（Wikisource底本）</div>
            <div class="zhu-orig" style="max-height:360px;">${escHtml(p.text || '')}</div>
          </div>
        </div>
      `;
      const btn = document.getElementById('act-pref-orig');
      const wrap = document.getElementById('pref-orig-wrap');
      if (btn && wrap) {
        btn.addEventListener('click', () => {
          const open = wrap.classList.toggle('is-hidden') === false;
          btn.classList.toggle('is-open', open);
          btn.textContent = open ? '原文を閉じる' : '原文を読む';
        });
      }
      document.getElementById('preface-modal').classList.remove('is-hidden');
    }

    _openDataModal() {
      const st = this.data.meta.stats;
      document.getElementById('data-modal-body').innerHTML = `
        <p style="font-size:13px;line-height:1.6;margin-top:0;">
          本アトラスは <strong>Wikisource『水經注』</strong> の主要大水系 <strong>${st.total_volumes}巻・${this.data.rivers.length}川（計${st.total_passages}条）</strong> および原序を対象に、
          Python パイプライン（取得 → 經注分離/NER → 空間同定 → 『水経注図』本図の地名座標割当 → HydroRIVERS v1.0 河川流路ルーティング＋北魏期改道区間の古流路保持 → GeoJSON/JS生成）で構築しています。
        </p>
        <div class="stat-grid-box" style="grid-template-columns:repeat(3,1fr);margin-bottom:14px;">
          <div class="stat-cell"><div class="stat-label">經文アンカー確定率</div><div class="stat-val">${st.anchored_passages}/${st.total_passages} (${st.passage_anchor_rate_pct}%)</div></div>
          <div class="stat-cell"><div class="stat-label">經文ノード補間配置</div><div class="stat-val">${(st.passage_anchor_breakdown && st.passage_anchor_breakdown.interpolated) || 0}/${st.total_passages} (${Math.round(((st.passage_anchor_breakdown && st.passage_anchor_breakdown.interpolated) || 0) / Math.max(1, st.total_passages) * 1000) / 10}%)</div></div>
          <div class="stat-cell"><div class="stat-label">經文日本語訳カバー</div><div class="stat-val">${st.jing_ja_translated}/${st.total_passages} (${st.jing_ja_coverage_pct}%)</div></div>
          <div class="stat-cell"><div class="stat-label">注文・現代日本語全訳</div><div class="stat-val">${st.zhu_ja_full_count || 0}/${st.zhu_with_text_total || 638} (${st.zhu_ja_full_coverage_pct || 0}%)</div></div>
          <div class="stat-cell"><div class="stat-label">グロッサリー用語</div><div class="stat-val">${st.glossary_terms} 語</div></div>
          <div class="stat-cell"><div class="stat-label">注文スポット総数（延べ）</div><div class="stat-val">${st.zhu_landmarks_total.toLocaleString('ja-JP')} 件（ユニーク${(st.zhu_landmarks_unique_name_coord || 0).toLocaleString('ja-JP')}）</div></div>
          <div class="stat-cell"><div class="stat-label">うち『水経注図』地名座標</div><div class="stat-val">${(st.zhu_landmarks_yangtu || 0).toLocaleString('ja-JP')} 件 (${st.zhu_landmarks_yangtu_pct || 0}%)</div></div>
          <div class="stat-cell"><div class="stat-label">残・流路線形補間</div><div class="stat-val">${(st.zhu_landmarks_interpolated || 0).toLocaleString('ja-JP')} 件</div></div>
          <div class="stat-cell"><div class="stat-label">主要引用典籍</div><div class="stat-val">${st.citation_catalog_count || 22} 書（${st.citing_passages_total || 0}条）</div></div>
        </div>
        <h3 style="font-size:13px;margin:10px 0 4px;">生成データ（GeoJSON / レポート）</h3>
        <div class="dl-grid">
          <a class="dl-card" href="geojson/rivers.geojson" target="_blank">📄 rivers.geojson<br><span style="color:var(--text-muted);font-size:11px;">復元流路（${this.data.rivers.length}川・伝説伏流含）</span></a>
          <a class="dl-card" href="geojson/jing_nodes.geojson" target="_blank">📍 jing_nodes.geojson<br><span style="color:var(--text-muted);font-size:11px;">經文通過ノード（全${st.total_passages}条）</span></a>
          <a class="dl-card" href="geojson/zhu_landmarks.geojson" target="_blank">🏷 zhu_landmarks.geojson<br><span style="color:var(--text-muted);font-size:11px;">注文抽出スポット（延べ${st.zhu_landmarks_total.toLocaleString('ja-JP')}件）</span></a>
          <a class="dl-card" href="geojson/confluences.geojson" target="_blank">🔀 confluences.geojson<br><span style="color:var(--text-muted);font-size:11px;">合流・分流ベクトル（${st.confluences_total}件）</span></a>
          <a class="dl-card" href="geojson/citations.geojson" target="_blank">📚 citations.geojson<br><span style="color:var(--text-muted);font-size:11px;">引用典籍分布（${st.citing_passages_total || 0}条）</span></a>
          <a class="dl-card" href="geojson/suikeichuzu_hydro_dense.geojson" target="_blank">🗺 suikeichuzu_hydro_dense.geojson<br><span style="color:var(--text-muted);font-size:11px;">『水経注図』白線水系（2,843線分）</span></a>
          <a class="dl-card" href="geojson/suikeichuzu_wall.geojson" target="_blank">🧱 suikeichuzu_wall.geojson<br><span style="color:var(--text-muted);font-size:11px;">『水経注図』長城レイヤー（4,864線分）</span></a>
          <a class="dl-card" href="data/geo_accuracy_report.json" target="_blank">📊 geo_accuracy_report.json<br><span style="color:var(--text-muted);font-size:11px;">座標精度・統計レポート</span></a>
        </div>
        <div class="jing-box" style="margin-top:10px;font-size:11.5px;line-height:1.6;">
          <div class="section-mini-title">ライセンス・出典・距離換算</div>
          <div>・コード：MIT License ／ 生成データ：CC-BY-4.0（出典継承）</div>
          <div>・底本：Wikisource『水經注』（パブリックドメイン）／ 河川流路：HydroRIVERS v1.0（WWF / HydroSHEDS、CC-BY-4.0）／ 地形：Natural Earth（パブリックドメイン）</div>
          <div>・『水経注図』DB由来座標・白線水系・長城レイヤー：公益財団法人東洋文庫「水経注図データベース」（CC-BY-4.0）</div>
          <div>・スケールバー北魏里換算：1里≒0.415km（漢魏標準里 1里＝300歩×6尺・呉承洛『中国度量衡史』等に基づく参考値。北魏尺では約0.45〜0.53km説あり）</div>
        </div>
        <div class="jing-box" style="margin-top:12px;">
          <div class="section-mini-title">全40巻へ展開する手順</div>
          <pre style="font-size:11.5px;margin:4px 0 0;overflow-x:auto;">python scripts/01_fetch_texts.py --all
python scripts/02_parse_and_ner.py
# アンカー辞書・日本語訳を追加後
python scripts/03_build_geo_and_bundle.py</pre>
        </div>
      `;
      document.getElementById('data-modal').classList.remove('is-hidden');
    }

    _bindEvents() {
      // パン・ズーム
      let dragging = false;
      let moved = false;
      let sx = 0;
      let sy = 0;

      this.svg.addEventListener('mousedown', (e) => {
        if (e.button !== 0) return;
        dragging = true;
        moved = false;
        sx = e.clientX;
        sy = e.clientY;
        this.svg.style.cursor = 'grabbing';
      });
      window.addEventListener('mousemove', (e) => {
        if (!dragging) return;
        const dx = e.clientX - sx;
        const dy = e.clientY - sy;
        if (Math.hypot(dx, dy) > 2) moved = true;
        sx = e.clientX;
        sy = e.clientY;
        const rect = this.svg.getBoundingClientRect();
        this.camera.x += dx * (1000 / rect.width);
        this.camera.y += dy * (700 / rect.height);
        this._applyCamera();
      });
      window.addEventListener('mouseup', () => {
        if (!dragging) return;
        dragging = false;
        this.svg.style.cursor = '';
        if (moved) this.renderMap();
      });
      this.svg.addEventListener(
        'wheel',
        (e) => {
          e.preventDefault();
          const rect = this.svg.getBoundingClientRect();
          const mx = ((e.clientX - rect.left) / rect.width) * 1000;
          const my = ((e.clientY - rect.top) / rect.height) * 700;
          const factor = e.deltaY < 0 ? 1.24 : 1 / 1.24;
          const nk = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, this.camera.k * factor));
          const ratio = nk / this.camera.k;
          this.camera.x = mx - (mx - this.camera.x) * ratio;
          this.camera.y = my - (my - this.camera.y) * ratio;
          this.camera.k = nk;
          this._applyCamera();
          this._scheduleRenderMap(60);
        },
        { passive: false }
      );

      // ダブルクリック拡大（マーカー外でカーソル位置中心に 1.8x ズームイン）
      this.svg.addEventListener('dblclick', (e) => {
        if (e.target.closest('[data-node-id], [data-lm-id]')) return;
        e.preventDefault();
        const rect = this.svg.getBoundingClientRect();
        const mx = ((e.clientX - rect.left) / rect.width) * 1000;
        const my = ((e.clientY - rect.top) / rect.height) * 700;
        const nk = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, this.camera.k * 1.8));
        const ratio = nk / this.camera.k;
        this.camera.x = mx - (mx - this.camera.x) * ratio;
        this.camera.y = my - (my - this.camera.y) * ratio;
        this.camera.k = nk;
        this._applyCamera();
        this.renderMap();
      });

      // SVG クリック・ホバー
      this.svg.addEventListener('click', (e) => {
        if (moved) return;
        const nodeEl = e.target.closest('[data-node-id]');
        if (nodeEl) {
          this.openNodeCard(nodeEl.dataset.nodeId, false);
          return;
        }
        const lmEl = e.target.closest('[data-lm-id]');
        if (lmEl) {
          this.openLandmarkCard(lmEl.dataset.lmId);
        }
      });

      this.svg.addEventListener('mousemove', (e) => {
        if (dragging) return;
        const nodeEl = e.target.closest('[data-node-id]');
        const lmEl = e.target.closest('[data-lm-id]');
        const confEl = e.target.closest('[data-conf-id]');
        if (!nodeEl && !lmEl && !confEl) {
          this.hoverTip.classList.add('is-hidden');
          return;
        }
        let html = '';
        if (nodeEl) {
          const n = this.nodeById.get(nodeEl.dataset.nodeId);
          if (n) {
            const pLbl = n.segment_type === 'myth_subterranean' || n.precision === 'mythic' ? '伝説・伏流' : n.precision === 'region' ? '広域' : n.precision === 'chgis' ? 'CHGIS突合' : n.precision === 'interpolated' ? '補間配置' : '確定アンカー';
            const dis = RIVER_DISAMBIG[n.river_id] ? `・${RIVER_DISAMBIG[n.river_id]}` : '';
            html = `<strong>${escHtml(n.label)}</strong> <span style="opacity:0.75;font-size:10px;">[${pLbl}]</span><br><span style="opacity:0.85;font-size:11px;">巻${n.vol}・${escHtml(n.river_name)}${escHtml(dis)}：${escHtml(n.jing_ja || n.jing)}</span>`;
          }
        } else if (lmEl) {
          const lm = this.landmarkById.get(lmEl.dataset.lmId);
          if (lm) {
            const grp = this._visibleLmGroups.get(lm.id) || [lm];
            const dis = RIVER_DISAMBIG[lm.river_id] ? `・${RIVER_DISAMBIG[lm.river_id]}` : '';
            const mLbl = lm.coord_method === 'exact' ? '確定座標(exact)' : lm.coord_method === 'ref_geo' ? 'CHGIS突合(ref_geo)' : lm.coord_method === 'yangtu' ? `『水経注図』地名(${escHtml(lm.yangtu_label || '')})` : '補間配置(interpolated)';
            const extra = grp.length > 1 ? `・ほか${grp.length - 1}河川` : '';
            const distTxt = lm.is_distant_ref ? `・遠方言及(約${Math.round(lm.parent_dist_km)}km)` : '';
            html = `<strong>${escHtml(lm.name)}</strong>（${escHtml(lm.cat)}${extra}）<br><span style="opacity:0.85;font-size:11px;">巻${lm.vol}・${escHtml(lm.river_name)}${escHtml(dis)} / ${mLbl}${distTxt}</span>`;
          }
        } else if (confEl) {
          const c = this.data.confluences.find((x) => x.id === confEl.dataset.confId);
          if (c) html = `<strong>${escHtml(c.label)}</strong><br><span style="opacity:0.85;font-size:11px;">巻${c.vol}・${escHtml(c.river_name)}</span>`;
        }
        const wrap = this.svg.parentElement.getBoundingClientRect();
        this.hoverTip.innerHTML = html;
        this.hoverTip.style.left = `${Math.min(wrap.width - 250, e.clientX - wrap.left + 12)}px`;
        this.hoverTip.style.top = `${Math.min(wrap.height - 90, e.clientY - wrap.top + 12)}px`;
        this.hoverTip.classList.remove('is-hidden');
      });

      this.svg.addEventListener('mouseleave', () => this.hoverTip.classList.add('is-hidden'));

      // モード切替
      for (const btn of document.querySelectorAll('.mode-switch-btn')) {
        btn.addEventListener('click', () => this.setMode(btn.dataset.mode));
      }

      // カテゴリフィルタ
      this.lmCatBar.addEventListener('click', (e) => {
        const b = e.target.closest('[data-cat]');
        if (!b) return;
        this.activeLmCat = b.dataset.cat;
        for (const p of this.lmCatBar.querySelectorAll('.lm-cat-pill')) {
          p.classList.toggle('is-active', p.dataset.cat === this.activeLmCat);
        }
        this.renderMap();
      });

      // 引用典籍分布フィルタ
      const applyCitBook = (book) => {
        this.activeCitBook = book || 'ALL';
        this.selCitBook.value = this.activeCitBook;
        for (const p of this.citBar.querySelectorAll('.cit-bar-pill')) {
          p.classList.toggle('is-active', p.dataset.citBook === this.activeCitBook);
        }
        this._renderSidebar();
        this.renderMap();
      };
      this.citBar.addEventListener('click', (e) => {
        const b = e.target.closest('[data-cit-book]');
        if (b) applyCitBook(b.dataset.citBook);
      });
      this.selCitBook.addEventListener('change', () => applyCitBook(this.selCitBook.value));

      // 名文・詳説和訳のみトグル
      this.btnCuratedOnly.addEventListener('click', () => {
        this.curatedOnly = !this.curatedOnly;
        this.btnCuratedOnly.classList.toggle('is-active', this.curatedOnly);
        this.listLimit = 120;
        this._renderSidebar();
        this.renderMap();
      });

      // トレース操作
      this.selTraceRiver.addEventListener('change', () => {
        this._stopTraceAuto();
        this.traceRiverId = this.selTraceRiver.value;
        this.traceIndex = 0;
        this._stepTrace(0, true);
      });
      document.getElementById('act-trace-prev').addEventListener('click', () => this._stepTrace(-1));
      document.getElementById('act-trace-next').addEventListener('click', () => this._stepTrace(1));
      this.actTracePlay.addEventListener('click', () => {
        if (this.traceTimer) {
          this._stopTraceAuto();
        } else {
          this.actTracePlay.textContent = '⏸ 停止';
          this.traceTimer = setInterval(() => this._stepTrace(1), 2400);
        }
      });

      // ボトムドック
      this.sysDockList.addEventListener('click', (e) => {
        const b = e.target.closest('[data-sys-id]');
        if (b) this.selectSystem(b.dataset.sysId, true);
      });
      document.getElementById('act-sys-prev').addEventListener('click', () => {
        const idx = this.data.systems.findIndex((s) => s.id === this.activeSysId);
        const prev = (idx - 1 + this.data.systems.length) % this.data.systems.length;
        this.selectSystem(this.data.systems[prev].id, true);
      });
      document.getElementById('act-sys-next').addEventListener('click', () => {
        const idx = this.data.systems.findIndex((s) => s.id === this.activeSysId);
        const next = (idx + 1) % this.data.systems.length;
        this.selectSystem(this.data.systems[next].id, true);
      });

      // サイドバー検索・クリック
      this.inpSearch.addEventListener('input', () => {
        this.searchQuery = this.inpSearch.value;
        this.btnClearSearch.classList.toggle('is-hidden', !this.searchQuery);
        this._renderSidebar();
        this.renderMap();
        this._triggerSearchTextLoad();
      });
      this.btnClearSearch.addEventListener('click', () => {
        this.searchQuery = '';
        this.inpSearch.value = '';
        this.btnClearSearch.classList.add('is-hidden');
        this._renderSidebar();
        this.renderMap();
      });
      this.sysCitations.addEventListener('click', (e) => {
        const c = e.target.closest('[data-cit]');
        if (!c) return;
        this.searchQuery = c.dataset.cit;
        this.inpSearch.value = this.searchQuery;
        this.btnClearSearch.classList.remove('is-hidden');
        this._renderSidebar();
        this.renderMap();
        this._triggerSearchTextLoad();
      });
      this.passageList.addEventListener('click', (e) => {
        const more = e.target.closest('#act-load-more');
        if (more) {
          this.listLimit += 180;
          this._renderSidebar();
          return;
        }
        const item = e.target.closest('[data-node-id]');
        if (item) this.openNodeCard(item.dataset.nodeId, true);
      });
      this.subFilterBar.addEventListener('click', (e) => {
        const p = e.target.closest('[data-sub-id]');
        if (p) this.selectSubFilter(p.dataset.subId);
      });

      // カード内部（上流・下流・原文を読むトグル・グロッサリーチップ）
      this.cardBody.addEventListener('click', (e) => {
        const origBtn = e.target.closest('[data-toggle-orig]');
        if (origBtn) {
          const kind = origBtn.dataset.toggleOrig;
          const wrap = document.getElementById(`${kind}-orig-wrap`);
          if (wrap) {
            const isOpen = wrap.classList.toggle('is-hidden') === false;
            origBtn.classList.toggle('is-open', isOpen);
            const closedLabel = origBtn.dataset.labelClosed || '原文を読む';
            origBtn.textContent = isOpen ? '原文を閉じる' : closedLabel;
          }
          return;
        }
        const goto = e.target.closest('[data-goto]');
        if (goto) {
          const targetId = goto.dataset.goto;
          const targetNode = this.nodeById.get(targetId);
          if (targetNode && !this._nodeMatchesSystem(targetNode, this.activeSysId)) {
            this.selectSystem('ALL', false);
          } else if (targetNode && !this._nodeMatchesSubFilter(targetNode, this.activeSubId)) {
            this.activeSubId = 'ALL';
            this._renderSidebar();
          }
          this.openNodeCard(targetId, true);
          return;
        }
        const termBtn = e.target.closest('.gloss-term');
        if (termBtn) {
          const term = termBtn.dataset.term;
          const entry = this.glossaryByTerm.get(term);
          const pop = document.getElementById('glossary-popup');
          if (!entry || !pop) return;
          for (const b of this.cardBody.querySelectorAll('.gloss-term')) {
            b.classList.toggle('is-active', b === termBtn);
          }
          pop.innerHTML = `
            <div class="gloss-pop-head">
              <div><span class="gloss-pop-term">${escHtml(entry.term)}</span> <span style="color:var(--text-muted);font-size:11px;">（${escHtml(entry.reading)}）</span></div>
              <span class="gloss-pop-cat">${escHtml(entry.cat)}</span>
            </div>
            <div>${escHtml(entry.desc)}</div>
          `;
          pop.classList.remove('is-hidden');
        }
      });

      document.getElementById('act-close-card').addEventListener('click', () => {
        this.card.classList.add('is-hidden');
        this.selectedNodeId = null;
        this.renderMap();
      });
      document.getElementById('act-expand-card').addEventListener('click', () => {
        this.card.classList.toggle('is-expanded');
      });

      // ズームボタン
      document.getElementById('act-zoom-in').addEventListener('click', () => {
        const nk = Math.min(MAX_ZOOM, this.camera.k * 1.35);
        const r = nk / this.camera.k;
        this.camera.x = 500 - (500 - this.camera.x) * r;
        this.camera.y = 350 - (350 - this.camera.y) * r;
        this.camera.k = nk;
        this._applyCamera();
        this.renderMap();
      });
      document.getElementById('act-zoom-out').addEventListener('click', () => {
        const nk = Math.max(MIN_ZOOM, this.camera.k / 1.35);
        const r = nk / this.camera.k;
        this.camera.x = 500 - (500 - this.camera.x) * r;
        this.camera.y = 350 - (350 - this.camera.y) * r;
        this.camera.k = nk;
        this._applyCamera();
        this.renderMap();
      });
      document.getElementById('act-reset-camera').addEventListener('click', () => {
        this.fitBounds(this.sysById.get(this.activeSysId).bounds, 0.08);
      });
      document.getElementById('act-home').addEventListener('click', (e) => {
        e.preventDefault();
        this.searchQuery = '';
        this.inpSearch.value = '';
        this.btnClearSearch.classList.add('is-hidden');
        this.selectSystem('ALL', true);
      });

      // レイヤーポップオーバー
      const layersBtn = document.getElementById('act-layers-menu');
      const layersPop = document.getElementById('layers-popover');
      layersBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        layersPop.classList.toggle('is-hidden');
      });
      document.addEventListener('click', (e) => {
        if (!layersPop.contains(e.target) && e.target !== layersBtn) {
          layersPop.classList.add('is-hidden');
        }
      });
      if (this.selTerrainStyle) {
        let savedStyle = 'color';
        try {
          savedStyle = window.localStorage.getItem('sjz-terrain-style') || 'color';
        } catch (_) {}
        this._applyTerrainStyle(savedStyle);
        this.selTerrainStyle.addEventListener('change', () => this._applyTerrainStyle(this.selTerrainStyle.value));
      } else {
        this._applyTerrainStyle('color');
      }
      if (this.chkHydroBoost) {
        this.chkHydroBoost.addEventListener('change', () => {
          this.hydroBoost = this.chkHydroBoost.checked;
          try {
            window.localStorage.setItem('sjz-hydro-boost', this.hydroBoost ? '1' : '0');
          } catch (_) {}
          this._renderStaticBase();
          this.renderMap();
        });
      }
      for (const chk of [
        this.chkTerrain,
        this.chkHydroBg,
        this.chkHydroYangtu,
        this.chkWallYangtu,
        this.chkProvinces,
        this.chkMyth,
        this.chkConfluences,
        this.chkLandmarks,
        this.chkNodeLabels,
      ].filter(Boolean)) {
        chk.addEventListener('change', () => this.renderMap());
      }

      // 側欄開閉
      document.getElementById('act-toggle-pane').addEventListener('click', () => {
        document.getElementById('workspace-body').classList.toggle('pane-collapsed');
      });

      // 文字サイズ
      const inpFont = document.getElementById('inp-font-scale');
      const lblFont = document.getElementById('lbl-font-scale');
      const setFont = (pct) => {
        const v = Math.max(80, Math.min(150, Math.round(pct / 5) * 5));
        this.fontScale = v / 100;
        inpFont.value = v;
        lblFont.textContent = `${v}%`;
        document.documentElement.style.setProperty('--text-scale', this.fontScale.toFixed(2));
        this.renderMap();
      };
      inpFont.addEventListener('input', () => setFont(Number(inpFont.value)));
      document.getElementById('act-font-dec').addEventListener('click', () => setFont(Number(inpFont.value) - 10));
      document.getElementById('act-font-inc').addEventListener('click', () => setFont(Number(inpFont.value) + 10));
      lblFont.addEventListener('click', () => setFont(100));

      // モーダル
      document.getElementById('act-preface-modal').addEventListener('click', () => this._openPrefaceModal());
      document.getElementById('act-close-preface').addEventListener('click', () => document.getElementById('preface-modal').classList.add('is-hidden'));
      document.getElementById('act-data-modal').addEventListener('click', () => this._openDataModal());
      document.getElementById('act-close-data').addEventListener('click', () => document.getElementById('data-modal').classList.add('is-hidden'));
      for (const m of document.querySelectorAll('.sjw-modal-backdrop')) {
        m.addEventListener('click', (e) => {
          if (e.target === m) m.classList.add('is-hidden');
        });
      }
    }
  }

  const boot = () => {
    window.__SHUIJINGZHU_APP = new ShuijingzhuAtlasApp();
  };
  if (document.readyState === 'loading') {
    window.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
