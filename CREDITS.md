# CREDITS

本專案使用的外部 3D 模型與資料來源。App 的「關於」頁會顯示這份清單。

## 3D 模型

目前沒有使用任何外部模型。零件是程式化建模（procedural），引擎室外觀件（`public/models/bay.*.glb`）是本專案用 Blender 自己建的，原始檔是 `scripts/blender/build_bay.py`。
候選清單見 `docs/MODEL_SOURCES.md`。

| 模型 | 作者 | 授權 | 網址 | 用途 |
|---|---|---|---|---|
| （尚無） | | | | |

## 聲音

引擎聲用 ZL 自己錄的實車錄音；沒有錄音時退回程式即時合成（`src/scene/engineSound.ts`）。實車錄音（`public/sounds/engine/`）只能是自己錄的或 CC0 / CC-BY，登記在下表。

| 錄音 | 作者 | 授權 | 網址 | 用途 |
|---|---|---|---|---|
| `public/sounds/engine/zl_idle_1430.m4a`、`zl_rev_2800.m4a` | ZL（車主自錄，F30 320i N20） | 專案作者自有，授權本專案使用 | — | 引擎運轉 / 換檔台的引擎聲 |
