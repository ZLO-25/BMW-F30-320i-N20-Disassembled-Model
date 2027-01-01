# CLAUDE.md — 專案慣例

BMW F30 320i（N20）互動式拆解教學模擬器。需求原文在 `PROMPT.md`，計畫在 `docs/PLAN.md`。

## 工作方式

- **一次只做一個階段**（見 `docs/PLAN.md`）。階段結束要回報：做了什麼、怎麼測、已知問題，然後停下來等確認。
- 有不清楚的地方先問，不要自己假設規格。

## 資料不准瞎編（最重要）

- 扭力、容量、尺寸、料號、週期：每個數值都要有 `source` 與 `confidence`。
- 查不到就填 `null` + `"confidence": "unverified"`，介面顯示「待查證」。**錯誤的扭力值比沒有扭力值更危險。**
- 不准憑記憶填數字。來源要是網址或文件名稱，登記在 `data/sources.json`。
- 新增資料後跑 `npm run validate`。

## 程式與資料分離

- 零件、步驟、規格、測驗、情境、保養全部在 `data/`。新增零件**只改資料，不改程式**。
- 格式定義在 `src/core/schema.ts`（Zod），說明文件在 `docs/DATA_SCHEMA.md`，兩者要同步。
- 零件 `id` 用點分隔：`<system>.<subsystem>.<part>`，例如 `eng.timing.chain`。全小寫、底線分字。

## 模型

- `modelRef` 兩種格式：`procedural:<name>_v<n>` 或 `glb:/models/<file>.glb#<node>`。
- 程式化零件產生器放在 `src/scene/procedural/`，在 `registry.ts` 註冊，必須接受 `detail: 'high'|'mid'|'low'`。
- 外部模型只能用 CC0 / CC-BY，記錄在 `CREDITS.md`（「關於」頁會讀它）。
- 單位：場景 1 單位 = 1 公尺。座標系（右手）：+X 車頭方向、+Y 向上、**+Z 車身右側（左駕車的副駕駛座側）**。

```
          +Y（上）
           │
           │    +X（車頭）
           │   ╱
           │  ╱
           │ ╱
           └──────── +Z（右側 / 副駕側）
```

- 拆裝語意（詳見 docs/PLAN.md「拆裝的三條規則」）：拆父件子件跟著走；`requires` 是必須先單獨拆掉的例外清單；裝回順序是拆下的反順序。

## 程式碼

- TypeScript strict。React 函式元件 + hooks。狀態放 Zustand（`src/store/`）。
- `src/core/` 是純邏輯，不 import React 或 three，要有 Vitest 測試。
- 動畫在 `useFrame` 裡直接改物件，不要每格 setState。
- localStorage 讀寫一律包 try/catch，讀不到時 App 要能正常運作。
- 介面文字一律走 `t()`，不寫死中文或英文。零件名稱顯示為「中文 / English」。

## 目錄

```
data/            JSON 資料（parts/ procedures/ quizzes/ scenarios/ maintenance/ tools.json sources.json）
public/models/   外部 GLB
src/core/        schema、相依圖、拆裝邏輯、進度
src/scene/       R3F 場景、ModelResolver、procedural/、動畫
src/ui/          介面元件
src/store/       Zustand
docs/            PLAN、DATA_SCHEMA、MODEL_SOURCES
```

## 指令（P1 起生效）

- `npm run dev` 開發
- `npm test` 單元測試
- `npm run validate` 驗證 data/
- `npm run report:verify` 待查證比例報表
- `npm run build` 打包到 `dist/`（GitHub Pages）

## P2 之後
- 拆裝規則：`src/core/disassembly.ts`（純 TS，有 Vitest）。新增零件後一定要跑 `npm test`，裡面會檢查「拆到曲軸再裝回」不會卡住。
- 零件位置要和 `src/scene/procedural/engineParts.ts` 的座標註解一致。
- 材質一律用 `registry.ts` 的 `M.*` 預設（PBR），不要每個零件自己調金屬度。
- 環境光用 `src/scene/workshop.ts` 的程式化「修車廠」房間（R1，不連網、不用圖檔），不要改回 drei `<Environment preset>`（會連外網抓 HDR）。

## P3 之後
- 變速箱變體：零件用 `transmissionVariant`，相依用 `removal.requiresVariant`；載入一律走 `buildGraph(parts, variant)`，UI 不要自己過濾。
- 動畫定義在 `src/scene/animations.ts`，靠產生器子物件的命名慣例（見 DATA_SCHEMA「動畫怎麼接到模型」）；新增會動的零件時照慣例取名。
- 變速箱產生器在 `src/scene/procedural/transParts.ts`；`grp()` 之類的小幫手在那個檔案最上面。
- 手排齒比目前是示意值（`MANUAL_RATIOS`，有註明），查到 GS6-17BG 官方齒比再換；自排齒比與接合表來自 Wikipedia ZF 8HP（community）。
- 對照模式（`CompareView.tsx`）用自己的 Canvas 與自己的 PartRegistry，和主畫面互不干擾。

## P4 之後
- 零件資料分檔：`data/parts/{car,engine,transmission,driveline,exhaust,chassis,brakes,steering,electrical}.json`，載入時依系統順序排序（loadData 的 ORDER），不是依檔名。
- 底盤等產生器在 `src/scene/procedural/chassisParts.ts`；桿件一律沿 +X 畫，方向用資料的 `rotation`（gen 裡的 `arm()` 會從兩端座標算中點與角度）。
- 左右對稱零件用同一個產生器，左側加 `rotation.y = 180`。
- 輪子是獨立零件（`chs.wheel_*`），車身模型不畫輪子。
- 網址 `?quality=low|mid|high` 可強制畫質；Playwright 測試用 `mid` 才跑得動。
- 新系統的零件加進來後，`npm test` 的「整車從外拆到內只剩 car.root 與 body.shell」會自動涵蓋。


## P5 之後
- 教學資料：`data/procedures/*.json`（導覽）、`data/quizzes/*.json`（題目）、`data/levels.json`（學習路徑）；格式在 DATA_SCHEMA「P5 定稿」各節，`npm run validate` 會檢查引用。
- 學習進度邏輯在 `src/core/progress.ts`（純邏輯，有測試）：建議順序 `suggestedLevel`、計分、錯誤觸發 `mistakesFor`。介面只呼叫它，不要在元件裡算分。
- 錯誤示範寫在零件的 `removal.mistakes`，trigger 只有 `remove_without_tool:<tool>` 與 `remove_before:<part>` 兩種；加新零件有危險操作時順手寫。
- `tryRemove(g, id, { skipMistakes })`：導覽與「故意做錯」會跳過錯誤檢查；一般點拆下不要跳過。
- 側欄分頁「學習」= `LearnPanel`，裡面依狀態切成等級清單 / `GuidePanel` / `QuizPanel`；錯誤示範是 `MistakeModal`。
- 新 UI 字串一律加進 `src/core/i18n.ts` 的 UI 物件（中英都要）。

## P6 之後
- 保養在 `data/maintenance/*.json`、情境在 `data/scenarios/*.json`，格式見 DATA_SCHEMA「P6 定稿」。保養週期沒有來源就 km / months 留 null，text 寫要看什麼。
- 每一種變速箱都要看得到 14 項保養、至少 5 個情境，題目至少 50 題：validate 與 `src/core/p6.test.ts` 都會擋。
- 加新情境時，`p6.test.ts` 會自動驗證它在對應變體裡拆得到、裝得回；`replace` 只能放兩種變體都有的零件，除非情境本身限定變體。
- 拆解提示用 `nextRemovalStep` / `removalPlan`（`src/core/disassembly.ts`），不要在 UI 自己寫找路邏輯。
- 側欄分頁：見「UX2 之後」。

## P7 之後
- 程式化零件載入時會「合併同材質的 mesh」（`src/scene/procedural/optimize.ts`）。**動畫要單獨動的子物件一定要取名字**（`obj.name = '...'`），有名字的節點會保留下來；沒名字的會被合併掉。`optimize.test.ts` 會檢查名字與外形不變。
- `?merge=0` 關掉合併（除錯用）、`?stats=1` 顯示 FPS / draw calls，並把場景放在 `window.__n20scene` 給自動測試讀。
- （E2 起）畫質與像素比由 `src/core/quality.ts` 的畫質設定檔決定，自動降級是 `Scene.tsx` 的 `QualityGovernor`；`PerformanceMonitor` 已拿掉。
- 部署：推到 main 就由 `.github/workflows/deploy.yml` 驗證、測試、打包、發佈到 GitHub Pages。
- 查證回顧的修改寫在產生器 `p7.py`（每筆都有來源）；來源互相矛盾的數值（例：N20 放油螺絲 8 Nm vs 25 Nm）維持 null，並在警告文字裡寫明矛盾。
- **子件的 `position` 是相對父件的**（3D 裡是巢狀 group）。在產生器裡用整車座標寫子件時，要先減掉父件位置（例：`p4.py` 的 `rs_local()`）。`src/core/positions.test.ts` 會擋下整車座標跑到車外的零件。
- 桌機側欄寬度可拖曳（`SideResizer`，存在 localStorage `n20.sideWidth.v1`，雙擊恢復 380px）；手機版仍是下方抽屜拖高度。

## U6 之後（材質與光影）
- 表面紋理在 `src/scene/procedural/grain.ts`：程式產生、三面投影（不靠 UV），`M.*` 透過 `registry.ts` 的 `grained()` 接上。強度只改 `GRAIN_SETTINGS`。新材質要有質感就用 `grained(kind, ...)`，不要自己加 bumpMap。
- AO 用 `@react-three/postprocessing` 的 N8AO（`PostFX.tsx`，延遲載入），開不開、全／半解析度、Bloom、取樣數都由畫質設定檔（`core/quality.ts`）決定。`?ao=0` 強制關。
- 掛後處理時色調映射由最後的 `<ToneMapping>` 做；背景 / 格線顏色與透視透明度（`PartNode.ghostTuning`）在 AO 開啟時有補償，改這些顏色要兩組一起改。
- GLB 材質載入時用 `materialMatch.ts` 的 `presetForMaterial` 換成 `M.*`。

## 審查後（2026-11-02，見 docs/REVIEW_REPORT.md）
- **N20 正時鏈在引擎前方**（皮帶盤後面），不是變速箱側；VANOS 在凸輪軸前端、正時鎖從後端固定。資料與產生器都已照這個改，不要再改回去。
- 煞車倍力器真空來自缸頭後方的機械真空泵（`eng.head.vacuum_pump`），不是節氣門、也不是電動泵。
- 用 `<primitive>` 掛上去的物件 R3F 不會自動釋放：零件卸載時一律呼叫 `disposeObject()`（`ModelResolver.tsx`），不然切換變速箱會漏 GPU 記憶體。
- `PartNode` 用 `useShallow` 一次訂閱 store；新增欄位時加進那個 selector，不要再另外 `useAppStore(s => ...)`。
- 只有點到才需要的面板用 `React.lazy`（CompareView / LearnPanel / MaintenancePanel）；被首包元件共用的小幫手放 `learnHelpers.ts`，不要從面板檔 import。
- `npm run e2e`：打包後的 headless 冒煙測試（console error、draw calls、切換變體記憶體、拆一個零件），CI 會跑；本機沒裝瀏覽器時 `npx playwright install chromium`。
- `npm run report:claims`：列出散文裡標「待查證／示意」的句子（docs/CLAIMS_REPORT.md）。查到來源後改句子並登記 sources.json。
- 來源互相矛盾的數值（放油螺絲 8 vs 25 Nm、機油 4.5 vs 5.0 L）維持 null，矛盾寫在說明文字裡。

## 查核後（2026-11-02，見 docs/AUDIT_REPORT.md）
- **冷氣濾網在車內副駕腳部空間**（手套箱下，T20），不在引擎室；E90 才在進氣飾蓋下。
- 缸頭後端：**高壓油泵在排氣側（右）**（排氣凸輪軸驅動，ST1111）、**真空泵在進氣側（左）**（進氣凸輪軸尾端帶動，ST1111 p.53–54）。高壓油管產生器 `hp_line_v1` 是照這個走的。
- 機油泵在平衡軸殼體飛輪側、由平衡軸齒輪帶動；平衡軸才是曲軸鏈條帶的（ST1111 p.73）。
- **前軸 x=+1.5、後軸 x=−1.31（軸距 2.81 m）**，輪距前 1.543 / 後 1.583 m；車殼後輪拱、傳動軸長度（`driveshaft_v1` 約 1.1 m）都照這個。動後軸相關零件時十個都要一起動。
- 透視時 `PartNode.applyGhostSpecular` 會把材質改成霧面（關 clearcoat／金屬度／環境反射），切回實體還原；新增會透視的材質不用自己處理。
- **不要把 drei / three-stdlib 另外分 chunk**：和 `@react-three/postprocessing` 循環載入會讓整頁白掉（forwardRef undefined）。`npm run e2e` 會抓到。
- `?stats=1` 另外提供 `window.__n20cam(px,py,pz,tx,ty,tz)` 給自動截圖擺鏡頭。
- ZL 實車照片（`sources.json` 的 `zl_owner_photos_2026`）確認：**機油加注蓋在氣門室蓋前端右側（排氣側）**、**320i 單支尾管在左**。照片含車牌，不放進 repo。


## R1 之後（光與環境，2026-11-12）
- 場景舞台在 `src/scene/Stage.tsx`：`WorkshopEnvironment`（反射 + 背景）、`StageFloor`（水泥地 / 格線）、`SoftContactShadows`、`WorkLight`。修車廠房間與水泥地貼圖在 `workshop.ts`（純 three，有測試）。
- 背景模式 `stage`：`workshop`（預設）/ `studio`（原本的深色格線），設定裡切換，存在 localStorage `n20.stage.v1`。簡潔模式的顏色補償在 `STUDIO_COLORS`。
- 接觸陰影不是每格更新：store 的拆裝、爆炸、顯示、車殼模式、變體改變後停 0.65 秒再重畫 2 格。新增會改變外形的 store 欄位時，加進 `SoftContactShadows` 的相依清單。
- 工作燈跟著鏡頭，距離 target < 2.4 m 才亮（E1 起一直在場景裡、遠處強度 0，不要改回切 visible）；Bloom 只在 L5。
- `cylX/cylY/cylZ` 在 high 會產生有倒角的圓柱（`cylinderY`，半徑 ≥ 8 mm）；外形範圍不變，mid / low 照舊。要刀口邊的特殊零件直接用 `new THREE.CylinderGeometry`。

## R2 之後（引擎室寫實化，2026-11-12）
- 零件可寫 `shape: { basis: schematic|photo|scan|cad, source }`（外形依據）；不寫 = 示意。非 schematic 一定要有 source（validate 會擋），資訊卡會顯示這一行。照 ZL 實車照片重畫的零件標 `photo` + `zl_owner_photos_2026`。
- 連接件小幫手在 `registry.ts`：`hexHead(d, af, h)`（六角螺栓頭，底部在 y=0）、`hoseClamp(d, r)`（管束，沿 Y 軸）；`engineParts.ts` 的 `clampLike()` 把沿 Y 的環轉到管子端點方向。low 會自動退成簡單形狀。
- 照片確認的位置（不要改回去）：**空濾盒是車頭中間、水箱上方的 T 字形盒**（`AIRBOX` 常數，`eng.intake.airbox` 在 (1.8, 0.82, −0.04)）；**副水箱 `eng.cooling.expansion_tank` 在引擎室左前角**（1.72, 0.68, −0.58，掛在 car.root）；引擎飾蓋右前有缺口讓機油加注蓋露出來。
- 進氣管路徑點 `P_AIRBOX_OUT` → `P_COMP_IN`，改空濾盒位置時兩端一起改。

## R3–R5 之後（車殼、引擎運轉、螺栓級拆裝，2026-11-12）
- 車殼：B2 起改用 Blender 做（見「B2 之後」）；`bodyShell.ts` 已刪除。
- 前避震器 `chs.front_strut_*` 降到 y 0.36（上座頂 0.94），避震塔在車殼裡；不要再把它們調高，會穿出引擎蓋。
- 車色（清單與選擇見「B4 之後」）：`M.paint()` 會帶 `userData.paint`，`PaintSync` 換色時直接改材質。預設是 ZL 實車的白（近似色，不是色號）。
- **引擎運轉**：純邏輯在 `src/core/engineCycle.ts`（行程、點火順序、氣門開度、曲柄連桿，有測試）；動畫 `engine_running`（control `'rpm'`）在 `animations.ts` 的 `poseEngine()`。會動的節點：`piston_i` / `rod_i`（piston_rod_set）、`vi_i` / `ve_i`（valve_set）、`bal_0/1`（balance_shafts），其餘整個零件繞 X 轉。幾何常數在 `procedural/engineGeom.ts`，CYL_X 索引 3 = 1 缸（車頭）。
- 點火順序 1-3-4-2 來自 ST1111 p.106（排氣門打開順序圖）；轉速上限 7,000 rpm 來自 wiki_n20 / bmwtuning_n20。
- 引擎外殼（缸體、缸頭、氣門室蓋、油底殼…）與車皮都標 `userData.shell`，播放任何動畫時自動半透明。
- 引擎聲 `src/scene/engineSound.ts`：Web Audio 即時合成（不是錄音），要使用者按下才出聲。
- **螺栓級拆裝**：純邏輯 `src/core/boltSteps.ts`，介面 `BoltDialog.tsx`，開關在設定（localStorage `n20.boltMode.v1`，預設關）。store 的 `tryRemove/tryInstall` 在 boltMode 時先設 `pendingBolt`；導覽、故意做錯、全部裝回都會跳過（`skipBolts`）。扭力只在 fastener 有 source 時顯示數字。


## E0–E5 之後（效能與 UIUX，2026-11-12，見 docs/E0–E5_REPORT 與 docs/PERF_BASELINE.md）
- **按需渲染**：Canvas 是 `frameloop="demand"`，靜止就不畫。任何會讓畫面改變的事都要讓它重畫：store 改變由 `InvalidateOnStore` 自動處理；**不經過 store 的改變**（計時器、材質、環境貼圖、effect 裡改場景）要自己呼叫 `redraw()`（`src/scene/redraw.ts`）；會讓外形改變的（移動、顯示／隱藏）呼叫 `redraw(true)` 連陰影圖一起更新。不要直接用 `invalidate(n)`（n 會累加到 60 格，見 redraw.ts 註解）。持續移動的東西在 `useFrame` 裡每格 `redraw(true)` 續命。
- 陰影圖不每格重畫（`RedrawDriver` + `shadowMap.autoUpdate = false`）；只轉鏡頭不會更新。新增會動的東西記得 `redraw(true)`。
- `npm run e2e` 現在會檢查：閒置 3 秒 0 格、每種操作（拖曳、爆炸、剖面、背景、車殼模式、拆下、動畫）畫面真的變、之後會停、L3 畫質、手動切換畫質。新增會影響畫面的操作時，在 `scripts/e2e-smoke.cjs` 加一條 `act(...)`。
- **畫質**：`src/core/quality.ts` 六級階梯（L0–L5），`?quality=low|mid|high` 對應 L0/L1/L5，`?level=0..5` 直接指定；網址指定時不自動降級。設定裡有「畫質：自動／流暢／均衡／精緻」，選擇存 localStorage `n20.quality.v1`。新增特效要加進 `QualityProfile`，不要在元件裡自己判斷裝置。
- AO 可以在執行中關掉：store 的 `postfx` 旗標會讓 `PartNode` 重套透視透明度（`ghostTuning`）。
- **載入**：`index.html` 只有一個純文字載入畫面（沒有進度條、沒有分階段），第一格畫出來就收（`FirstFrame`），最久 6 秒保險收掉。**不要再加進度條或 compileAsync 閘門**（ZL 2026-11-14 覺得更糟）。`PostFX.tsx` 與教學資料（`core/learnData.ts`，用 `loadLearnData()` / `useFullData()`）是動態載入，**不要從首包會用到的檔案直接 import 它們**。vite 的 `postfx` chunk 只能單向依賴 vendor / three；改分包後一定跑 `npm run e2e`。
- 射線：每個夠大的 mesh 建 BVH（three-mesh-bvh，`ModelResolver.tsx`，`?bvh=0` 可關），拖曳超過 4 px 時 `DragGuard` 暫停偵測；`disposeObject()` 會一併 `disposeBoundsTree()`。
- 量測：`?bench=1`（一鍵跑分，結果可複製）、`?stats=1`、`npm run perf`（headless，輸出 docs/perf/latest.json）、`npm run ui`（版面與按鈕大小，輸出 docs/e5/）。改效能相關的東西前後都跑一次，數字寫進報告。
- 介面：手機按鈕最小 44 px、桌機 24 px（`styles.css`）；側欄分頁是 `role=tablist`，左右鍵切換；預設視角依畫面長寬比算（`defaultView()`），資訊卡有「看這個零件」。
- low 畫質的輪圈、碟盤用 16 邊（`chassisParts.ts` 的 `roundZ`）。

## R6-B 之後（實車照片疊圖，2026-11-12）
- 設定 →「📷 實車照片疊圖」：純邏輯 `src/core/photoOverlay.ts`（焦距 → 視角、標準視角、讀 EXIF 35mm 等效焦距，有測試），狀態 `src/store/useOverlayStore.ts`（調整值存 localStorage `n20.overlay.v1`），介面 `src/ui/PhotoOverlay.tsx`（React.lazy），鏡頭 `src/scene/OverlayCamera.tsx`。
- **照片只用 `URL.createObjectURL` 放在記憶體**，不上傳、不存 localStorage；ZL 的照片含車牌，仍然不能放進 repo（截圖也不行）。
- 有照片且面板開著時，3D 鏡頭的視角 = 照片的視角（`cameraVfov(vfovFromFocal35(...), scale)`），只暫時隱藏照片時視角不變；關掉面板回到 42°。
- `CAR`（photoOverlay.ts）是車身外形常數，要和 Blender 車身一致，`src/scene/bodyModels.test.ts` 會檢查。
- 手機照片 EXIF 的焦距不一定可信：ZL 側面照記 24 mm，反推實際約 45 mm（裁切 / 變焦），而且畫面中心往下偏（`dy ≈ −23%`）。
- **前後懸用官方值**（`bmw_press_f30_us_2017`）：前 790、後 1,044 mm，車長 4,643 mm。


## R7 之後（外觀：輪胎、車漆、燈具，2026-11-12，見 docs/R7_EXTERIOR_REPORT.md）
- 輪子 B2 起是 Blender 模型（`scripts/blender/build_wheel.py`）；輪面朝 +Z，所以**左側輪 `rotation.y = 180`**。輪心 0.345 是照片量的，輪子在零件內下移貼地。
- 白漆是素色漆：`PAINTS.zl_white` 金屬度 0（有金屬度會把暖色燈染成粉橘）。


## G 之後（手排換檔台，2026-11-14，見 docs/G_REPORT.md）
- 純邏輯在 `src/core/gearbox.ts`（狀態機、轉速模型、拒絕規則；有測試）。**「能不能換檔」的判斷只能寫在這裡**，元件與動畫只呼叫 `requestShift` / `stepGearbox`。換檔挑戰判定在 `src/core/shiftChallenges.ts`（純函式，完成紀錄存 localStorage `n20.shiftChallenges.v1`）。
- 動畫 `manual_shift`（control `'shift'`）在 `animations.ts`：模組裡一個 `box`（GearboxState）與累加轉角 `ang`，`resetAnim` 會重設；介面用 `shiftStatus()`（唯讀）和 `shiftRequest()`。控制值在 store：`clutchHeld / brakeHeld / autoClutch / shiftSlow`，油門用 `animT`。
- 會動的新節點都有名字：`fork_1_2 / fork_3_4 / fork_5_6`（shift_forks_v1）、`stick`（shift_lever_v1）。撥叉的區域 X = 同步器 X + 0.30（零件 position.x = −0.30）。
- `ShiftPanel.tsx`：125 ms 輪詢讀 `shiftStatus()`，不每格 setState；按住型按鈕用 pointer 事件，鍵盤只掛在面板根元素；面板卸載會放開離合器與煞車並關掉引擎聲。
- **手排齒比（`MANUAL_RATIOS`）仍是示意值**。官方候選：BMW 新聞稿「BMW 320i, Media Information 1/2012」4.551 / 2.548 / 1.659 / 1.230 / 1.000 / 0.830、R 4.138（尚未核對，實作時 PDF 開不到）。核對後只改 gearbox.ts 那一個常數並登記 sources.json。
- 倒檔在 H 型圖 1 檔左邊只是介面排版，實車位置與倒檔構造都待確認。

## S1 之後（引擎聲，2026-11-15）
- 引擎聲兩種來源自動選：`public/sounds/engine/manifest.json` 的 `samples` 有東西 → 實車錄音交叉淡化 + 變速；空的 → 合成（每兩圈四次排氣脈衝的波形表）。純邏輯在 `src/core/engineSoundMix.ts`（有測試），播放在 `src/scene/engineSound.ts`（對外介面不變）。
- **錄音只能是自己錄的或 CC0 / CC-BY**，登記在 `CREDITS.md`。YouTube 影片（例如 BIMMERPOST N20 改裝排氣）不能放。錄法與處理見 `docs/ENGINE_SOUND.md`，切循環用 `scripts/prep_engine_loops.py`（m4a 64 kbps 單聲道，前後留緩衝避開解碼空白）。
- 目前錄音是 ZL 實車兩段（冷車怠速 1,428、補油 2,802 rpm，轉速由頻譜反推，見 docs/ENGINE_SOUND.md）；最高那段往上最多推 `RATE_TOP_MAX` = 2.6 倍撐到紅線。

## 離合器總泵 v2 之後（2026-11-15）
- `trans.manual.master_cylinder` 改用 `clutch_master_v2`（`transParts.ts`）：座艙側的支架 + 總泵 + 踏板，供油管穿過防火牆接到 `brk.master_cylinder` 的油壺頂，壓力管沿防火牆往下接鐘形殼上方。位置 (0.6, 0.8, −0.5) 是示意（`positionApproximate`），原點在防火牆座艙側表面。
- 踏板臂 + 踏板墊在命名 group `pedal`（原點在樞軸，繞 Z 轉），之後要做踩踏動畫就轉它；目前沒有動畫。
- 供油管 / 壓力管終點用整車座標寫（`W2L()`）：`brk.master_cylinder` 或手排鐘形殼（`gearbox_manual_v1`）移動時，要一起改這兩條管的終點。

## 動畫合併（手排換檔台 + 動力路徑）之後
- 手排的「各檔位動力路徑」已併進 `manual_shift`（換檔台裡的 `PowerPath` 元件，`ShiftPanel.tsx`）；`power_path` 動畫在手排清單隱藏（`AnimDef.hiddenIn`），自排與對照模式（`CompareView`）照舊使用。舊的 `power_path` 選擇或學習目標在手排會經 `resolveAnim()` 轉到 `manual_shift`。

## 排氣車底段改線之後（2026-11-15）
- 排氣三件（`downpipe_v1` / `exhaust_mid_v1` / `muffler_v1`）的零件原點、接點 J0–J2、各段中心線都在 `src/scene/procedural/exhaustGeom.ts`；產生器用「世界座標 − 原點」算區域座標。**改原點時 `exhaustGeom.ts` 與 `data/parts/exhaust.json` 要一起改**。
- 車底段走 **y 0.15 / z 0.20**，從副車架與後軸（底面 y ≥ 0.215）下方穿過，到 x −1.67 才爬升進消音器箱體；不要再把進口抬到 y 0.25（會穿過差速器法蘭、傳動軸防塵套、後下臂、後束桿與副車架橫樑）。
- `src/scene/procedural/exhaust.test.ts` 守住三件事：資料座標 = 原點常數、兩個零件的開口在接點上且全程連續、車底段不穿過 `drv.*` / `chs.rear_*` / `chs.trans_crossmember` 的任何 mesh（逐 mesh AABB）。動後軸或排氣之後一定要跑。

## 三踏板之後（2026-11-15）
- 離合 / 煞車 / 油門都在防火牆～地板的座艙側，z 由左到右 −0.50 / −0.38 / −0.27（間距約 11 cm）。離合 `trans.manual.master_cylinder`、煞車 `brk.pedal`（`brake_pedal_v1`，推桿穿防火牆插進倍力器）、油門 `elec.accel_pedal`（`accel_pedal_v1`，地板鉸鏈式電子油門，電線接 DME）。
- 倍力器改 `master_cylinder_v2`，position.x 0.695（後面貼防火牆車頭側）；離合器供油管終點用到它的油壺頂，**移動倍力器時 `clutch_master_v2` 的供油管終點要一起改**。油門電線終點用 DME 座標（`accel_pedal_v1` 的 `W2A`），DME 移動時也要改。
- 踏板動畫在 `animations.ts` 的 `posePedals()`（手排換檔台才會動）：吊掛式 `pedal` group 繞 Z +0.18 rad，油門 −0.22 rad，煞車另有 `pushrod` group 沿 X 平移。自排沒有接動畫。
- 「F30 油門是地板鉸鏈式」沒查到原廠資料，資料裡寫明示意；電子油門（無拉線）是通則，來源 `hella_accel_pedal`。
- 模型沒有方向盤（只有轉向柱），尚未做。

## F 之後（四行程燃燒特效，2026-11-15，見 docs/F_REPORT.md）
- 純邏輯 `src/core/combustion.ts`（有測試）：提前角、Wiebe 燃燒曲線、溫度、相對壓力、逐次 / 平均混合、`sparksBetween`。**所有數字都是教科書示意模型**，常數集中在檔案最上面；找到可登記的 N20 來源前不要改成規格。壓縮比 10 來自 `bmw_st1111_n20`。
- `animations.ts` 的 `fx` 物件每格算一次四缸燃燒狀態（已混合），活塞橘光、特效、面板、點火聲都讀它；不要在元件裡另外算。
- 特效 `src/scene/CombustionFx.tsx`（React.lazy，只有 `anim === 'engine_running'` 才掛載）：場景層級群組 `combustion_fx`，兩個 InstancedMesh = +2 draw call、0 燈、0 貼圖。**不要掛到零件模型底下**（applyVisibility 會覆寫透明度）。活塞組或缸頭拆下 / 隱藏時不畫。
- 畫面上每秒點火 ≤ 2 次 → 逐次（看得到跳火、火球、降溫）；≥ 4 次 → 平均輝光（避開每秒 3 次以上閃光）；暫停 = 逐次；`prefers-reduced-motion` 一律平均。
- 畫質：`QualityProfile.combustion`（L0 `simple` = 4 步一層雜訊，其餘 `full` = 7 步兩層）。
- 火星塞 `eng.ignition.spark_plug_set` 的 position.y 是 0.04（F0 從 0.09 降下來），電極在燃燒室頂；燃燒室常數在 `engineGeom.ts`（`ROOF_Y` / `SPARK_Y` / `CROWN_ABOVE_PIN`）。動火星塞、氣門、活塞時一起看。
- `?stats=1` 另外提供 `window.__n20crank(deg)` 把曲軸擺到指定角度（截圖用）。
- 點火順序 1-3-4-2 已查到（ST1111 p.106，B4）。

## B1 之後（Blender 引擎室，2026-12-22，見 docs/B1_BAY_REPORT.md）
- 引擎室外觀件（飾蓋、加油蓋、空濾盒、濾清器座、機油冷卻器、副水箱、雨刷飾板、膠條、水箱上支架、鈑金、線束）是 Blender 做的 GLB：原始碼 `scripts/blender/build_bay.py`（pip 的 `bpy`，不用裝 Blender 程式），輸出 `public/models/bay.{high,mid,low}.glb`。**改外形改這支 Python，不要手改 GLB**；重跑後一定要 `npm run models:pack` 壓縮，再跑 `npm test`（`bayModels.test.ts` 檢查節點齊全、面數與檔案大小）。
- `modelRef` 寫 `glb:/models/bay.lod.glb#<零件 id>`，載入器依畫質換成 high / mid / low。節點名稱 = 零件 id。
- 腳本用整車座標寫，匯出時減掉零件原點（原點從 `data/parts/*.json` 讀）。**改 JSON 的 position 之後要重跑腳本**，不然零件會跟著移位。
- 材質名稱對應 `materialMatch.ts`：`paint_inner` = 引擎室鈑金（跟著車色、較霧較暗），`dark`、`filter` 也有對應；`red_cap`、`label_yellow`、`tank_shell` 等保留 GLB 自己的顏色。
- `body.inner_structure`（避震塔、縱樑）焊死、不可拆。
- 新零件要低於引擎蓋內面約 2 公分（z=0：x 0.9 → 1.072、x 1.5 → 0.996、x 2.0 → 0.898）。
- GLB 載入失敗時只少那個零件（`GlbBoundary`），App 不會掛掉。
- 照片上左避震塔前方的黑色大盒子還沒做：用途沒有確認，不要憑猜測命名。

## B2 之後（Blender 車身與輪子、真實環境光，2026-12-23，見 docs/B2_BODY_REPORT.md）
- **車身**：`scripts/blender/build_body.py`（組裝）+ `body_surface.py`（曲面）+ `body_curves.json`（從 ZL 照片描的線）→ `public/models/body.{high,mid,low}.glb`，五個節點 `body.shell / hood / front_bumper / rear_bumper / trunk_lid`。**輪子**：`build_wheel.py` → `wheel.{high,mid,low}.glb`（`wheel_front` 225/45 R18、`wheel_rear` 255/40 R18）。改外形改 Python，不要手改 GLB。
- 重做的順序（後面吃前面的結果）：

```
make_backdrop.py ─► build_body.py ─────► bake_ground_shadow.py ─► npm run models:pack ─► npm test
（環境光照片）      （外形 + 把光算進      （地面陰影）             （壓縮）
                     車漆的頂點顏色）
```

- **車漆的明暗烘在頂點顏色裡**（`body_light.py`）：`M.paintLit()` 用它乘上環境光，縫邊、後視鏡下方才會自然變暗。`GAIN`（Python）和 `LIGHT_GAIN`（registry.ts）要一樣。車漆格子不減面，頂點太少光會糊掉。`LIGHT_CONTRAST` 是補 ACES 把白漆壓平的對比，照實車照片調的。
- 折線（肩線、腰線、霧燈框、保桿平台…）寫在 `CREASE`：線上和兩側各補一排頂點，法線由 `ring_disp` 的斜率直接算。新增折線要三件事一起做：描線、加進 `CREASE`、在 `ring_disp` 給高度。
- 環境：`public/env/warehouse.exr`（反射與光，Poly Haven CC0）、`warehouse_bg.webp`（背景）、`ground_shadow.webp`（整車時的地面陰影）。整車、實體、沒拆東西時（`useWholeCar()`）主光關掉、用烘好的影子；一拆、透視或爆炸就換回即時光影。
- 預設車殼模式是「實體」（`useAppStore` 的 `bodyMode`），不再是透視。
- 不放廠牌標誌與字樣：徽章座、車牌、輪圈蓋都是素面。`KEEP`（materialMatch.ts）列的前綴保留 GLB 自己的顏色。
- 引擎蓋縫、頭燈上緣的位置是用斜前照片反投影校正過的（`body_surface.py` 的 `R[8]`、`build_body.py` 的 `hl`）；縫底下有一條黑膠條（在 `body.hood`），縫才看得出來。
- `PostFX.tsx` 在色調映射之後多做一次 SMAA：msaa 是在映射之前平均的，白漆太亮，細縫會斷成虛線。不要拿掉。
- 車尾的亮黑小尾翼（`spoiler()`）是 ZL 實車加裝的，屬於行李廂蓋。
- 照片只能描線，不能放進 repo；並排比較圖只放專案檔案。

## B3 之後（機械零件與車內改用 Blender，2026-12-24，見 docs/B3_REALISM_REPORT.md）
- 底盤、煞車、轉向、傳動、排氣、變速箱外殼：`scripts/blender/build_chassis.py` → `chassis.{high,mid,low}.glb`。引擎外部零件、冷卻、增壓、電瓶 / DME / ABS / 倍力器 / 轉向柱：`build_engine.py` → `engine.{high,mid,low}.glb`。車內：`interior.py`（由 `build_body.py` 呼叫，放在 `body.shell`）。改外形改 Python，跑完 `npm run models:pack` 再 `npm test`。
- 鑄件用距離場做（`sdf_kit.py`）：形狀聯集時接縫自動長出圓角。`mech_kit.py` 有螺栓、管束、彈簧、薄板等小工具。先看效果可用環境變數 `ONLY=brakes,front`（只做幾組）和 `BODY_OUT=<資料夾>`（輸出到別處）。
- 腳本一律寫**整車座標**，匯出時減掉零件原點；所以這兩包零件的 `rotation` 都是 0，改 JSON 的 position 後要重跑腳本。右邊零件（`_r`）自動鏡射出左邊（`_l`），左右原點要對稱。
- **會動的零件留在程式裡**（`engineParts.ts` / `transParts.ts` / 踏板）。GLB 裡要單獨轉的東西寫成 `'零件 id#節點名'`，例如 `eng.acc.alternator#spin_alternator`（發電機只有皮帶盤轉）。
- 缸體的四個缸孔與曲軸通道要保持空的（活塞和燃燒特效在裡面），`mechModels.test.ts` 會檢查；也會擋下伸出車外、離地不到 8.5 公分的零件。
- 材質：`keep_*` 保留 GLB 自己的顏色；`cabin_*` 是車內，只在車殼「實體」且沒播動畫時畫（`PartNode.applyVisibility`）。
- 車窗是半透明（`M.tintGlass` 0.86、前擋 `M.clearGlass` 0.66），所以車頂和柱子要有內襯（`build_body.py` 的 `lining`），不然會看穿。
- 這些機械零件的外形是**示意**（照這類零件的常見構造），不是掃描，不要標 `shape`；有實物照片再升級成 `photo`。
- 皮帶的圓心（`BELT_CIRCLES`）要和發電機、壓縮機的 position 一致。
- 整車關著（實體、沒拆、沒爆炸、沒剖開、沒動畫）時，外殼裡的程式化零件不畫：`PartNode.tsx` 的 `isEnclosed` / `isSealed`。新增「會讓內部露出來」的狀態時要加進 `isSealed`。
- 對照模式（`CompareView.tsx`）的 `StaticPart` 程式化與 GLB 零件都要畫；把零件改成 GLB 後要開對照模式看一眼。

## B4 之後（F32 420i、選車色、N20 手冊修正，2026-12-25，見 docs/B4_F32_REPORT.md）
- **兩台車共用 `data/parts`**：車款只在 `data/cars.json` 換模型檔（`models`）與少數文字；載入走 `loadData(variant, car)` → `applyCar()`。不要為 F32 另外複製零件資料，也不要在元件裡判斷 `car === 'f32'`。網址 `?car=f32` 可直接指定。
- 車色在 `data/paints.json`（色名、色碼要有來源，`color` 是螢幕近似色）。金屬度不要超過 0.3：再高，深色車會變成全黑。
- F32 模型重做（F30 照舊）：

```
build_wheel_f32.py ─┐
build_body_f32.py  ─┼─► CAR=f32 bake_ground_shadow.py ─► npm run models:pack ─► npm test
CAR=f32 build_bay.py┘
```

- `build_body_f32.py` 是把 `build_body.py` 當模組用，先設 `CAR=f32` 再蓋掉最上面那些大寫常數（`HANDLES`、`NOTCH`、`WSEND`、`DOORS`…）和 `ring_disp / lamps / front / rear / extras`。改 `build_body.py` 時，只適用 F30 的數字要放進 `CAR == 'f30'`。
- F32 的縫壁不能用 `planar` 減面（會長出穿過車漆的尖刺）。
- **DME 在進氣歧管上**（ST1111 p.102–103），不在引擎室右後方；它是 `eng.intake.manifold` 的子件，`accel_pedal_v1` 的電線終點跟著它。
- F32 參考照片來自 BMW 新聞中心，只能描線與比對，不能放進 repo 或網站。

## UX1 之後（操作簡化第一階段，2026-12-24，見 docs/UX1_REPORT.md）
- 帶使用者去看某個零件之前一律呼叫 store 的 `revealPart(part)`：被車殼蓋住就切透視。規則在 `src/core/reveal.ts`（純邏輯，有測試）；新增「從車外直接看得到」的車身件時，把 id 加進 `OUTSIDE_BODY`。
- 選到的零件被其他零件擋住時，`src/scene/SelectedThrough.tsx` 用橘色透出來（只畫被擋住的像素）。它借用零件的幾何，不能 dispose，也不要掛到零件底下。
- 導覽 / 小考 / 情境開著時，點 3D 零件不換分頁（`select()`）；導覽裡拆裝只靠「做這一步」。
- 「還原畫面」= `resetView()`（鏡頭、車殼、爆炸、剖面、系統顯示全部回預設，已拆零件不動）；只想移鏡頭用 `resetCamera()`。

## UX2 之後（操作簡化第二階段，2026-12-25，見 docs/UX2_REPORT.md）
- **沒有「檢視 / 拆裝」模式**：點 3D 零件一律只選取。拆下 / 裝回的按鈕只有一份實作：`PartActions.tsx`（資訊卡與畫面上的 `SelectedBar` 共用）。導覽與小考進行中 `SelectedBar` 不給「拆下」。
- 側欄四個分頁（`DrawerTab`）：零件 `parts` / 動畫 `anim` / 學習 `learn` / 保養 `maint`。「零件」= `PartsPanel`：搜尋框固定在上，下面是清單或選到的零件說明（store `partsList`）。
- 新控制項放哪裡，照這個分：

```
設一次就好的偏好（背景、畫質、螺栓級、疊圖、語言、關於） → SettingsMenu（頂列 ⚙ 設定）
改變「怎麼看」（爆炸圖、剖面、只看某系統）                     → ViewTools（畫面左下「更多檢視」）
對選到的零件做的事                                           → PartActions
已拆的零件                                                   → TrayChip（畫面右上，拆了才出現，store `trayOpen`）
```

- 頂列維持四顆按鈕（變速箱、復原、重做、設定），e2e 會檢查數量；不要再往頂列加。
- **3D 畫面左上角保留給車款與車色選擇（`CarPicker`）**，不要放別的東西。
- `.view-dock` 容器是 `pointer-events: none`，裡面的子元素才接滑鼠；新增浮在畫面上的東西照做，不然會擋住轉畫面。

## UX3 之後（操作簡化第三階段，2026-12-25，見 docs/UX3_REPORT.md）
- 開場選單 `StartMenu.tsx`（三選一，看過存 localStorage `n20.start.v1`，`openStart()` 可再打開）；選到零件就自己收掉。
- **學習等級不上鎖**，只有建議順序；不要再加「考過才能做」的條件。
- 選動畫一律走 `startAnim(data, id)`（`src/ui/startAnim.ts`，含鏡頭與標示零件）。動畫面板的順序：控制項 → 狀態 → 說明；長說明放 `<details className="fold">`。
- 資訊卡順序：它在做什麼 → 拆下 → 規格與拆裝 → 這張卡的依據（外形、位置示意、id）。「待查證」標示不能收進摺疊區。

## T1 之後（烘焙貼圖試做，2026-12-25，見 docs/T1_TEXTURE_REPORT.md）
- 只有引擎飾蓋、氣門室蓋、前後煞車碟有 UV 和貼圖。貼圖由 `scripts/blender/wear_kit.py` 烘（`build_bay / build_engine / build_chassis` 的 `export()` 會自動呼叫），輸出 `public/textures/wear/<零件 id>.<high|mid>.webp`；R = 自己的 AO、G = 磨邊、B = 灰塵或磨痕。要加零件：在 `wear_kit.PARTS` 加一行，重跑那支腳本與 `npm run models:pack`。
- **只能烘零件自己擋自己的影子**，不能把鄰居一起烘進去（鄰居拆掉後影子還在，會像髒污）。零件之間交給 N8AO。
- 網頁端在 `src/scene/procedural/wear.ts`：GLB 有 UV 就貼，沒有就照舊；`?wear=0` 關掉。強度改那裡的著色器常數，不用重烘。
- GLB 和貼圖要同一次輸出：只換其中一個，UV 會對不上。
- 目前用 WebP；貼圖超過約十張時改 KTX2（省顯示卡記憶體，但要多下載約 254 KB 解碼器）。

## M1 之後（引擎飾蓋去皺、N20 教材補資料，2026-12-25，見 docs/M1_REPORT.md）
- 高度圖零件有清楚折線的用 `Build.contour()`（`build_bay.py`）：網格沿著折線排、法線由高度函式直接算。`Build.field()`（先鋪方格再減面）只適合沒有銳利階梯的面，折線會起皺。新增折線時，兩側各給幾條等距線（`rings`）或直接給線（`lines`）。
- ST1111 **不含維修扭力**，不要再去裡面找扭力；頁碼一律用印刷頁碼（= PDF 頁 − 6），內容以 N20B20O0（240 hp）為準，規格的 `note` 要寫明。
- **油底殼：後驅塑膠、xDrive 鑄鋁**（p.24）；**濾芯座是塑膠**（p.84），鋁的只有旁邊的冷卻器。

## 車殼按鈕 vs 動畫（2026-12-25）
- **車皮（`system === 'body'`）只聽「車殼」按鈕**，不跟著動畫變透明；動畫只讓引擎 / 變速箱外殼（`userData.shell`）半透明。開始播動畫時 store 的 `setAnim` 會把「實體」切成「透視」（`animBodyAuto` 記住），停掉動畫再切回來；使用者自己按了按鈕就不再自動切。規則在 `core/reveal.ts` 的 `bodyForAnim`（有測試）。
- 「還原」（`resetView`）也會停掉動畫。
- **離開「動畫」分頁就停掉動畫**（ZL 2027-01-01）：寫在 store 的 `setDrawer`（和 `setAnim` 共用 `animPatch`，車殼照 `bodyForAnim` 恢復）。動畫播放中點 3D 零件只選取、不換到「零件」頁（`select()` 的 `busy`），不然點一下動畫就停了。
