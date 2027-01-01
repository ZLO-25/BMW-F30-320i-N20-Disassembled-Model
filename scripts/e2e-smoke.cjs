/**
 * npm run e2e — 打包後的冒煙測試（審查 S6）。
 * 用 headless Chromium 開 `vite preview`，讀 ?stats=1 寫到 window.__n20perf 的數據，檢查：
 *   1. 沒有 console error / page error
 *   2. draw calls 在合理範圍（< 600）
 *   3. 切換手排／自排 4 次後 geometry 數量不會一直漲（審查 S1 的記憶體漏洞回歸測試）
 *   4. 拆一個零件（引擎飾蓋）「已拆 1 件」會出現
 *   5. E2 畫質第 3 級與手動切換畫質
 *   6. E1 按需渲染：靜止時不重畫；每種操作（拖曳、爆炸圖、剖面、背景、車殼模式、拆下、動畫）都會讓畫面「真的變」，然後停下來
 * 用法：先 `npm run build`，再 `node scripts/e2e-smoke.cjs`（會自己開 preview）。
 * 環境變數 PW_CHROMIUM 可指定瀏覽器執行檔（例如容器內預裝的 /opt/pw-browsers/chromium）。
 */
const { chromium } = require('playwright')
const { spawn } = require('node:child_process')

const PORT = 4173
const URL = `http://localhost:${PORT}/?stats=1&quality=mid`

async function waitForServer(url, ms = 30000) {
  const t0 = Date.now()
  while (Date.now() - t0 < ms) {
    try { const r = await fetch(url); if (r.ok) return } catch { /* 還沒起來 */ }
    await new Promise(r => setTimeout(r, 300))
  }
  throw new Error('preview server did not start')
}

const sleep = ms => new Promise(r => setTimeout(r, ms))

/** E1：按需渲染的回歸測試用小工具。frames() = 累計畫了幾格（PerfStats 每格更新） */
const makeHelpers = (page) => {
  const frames = () => page.evaluate(() => window.__n20frames ?? 0)
  const shot = () => page.locator('canvas').first().screenshot()
  // 等到連續 2.5 秒沒有新畫面（軟體繪圖一格要好幾百毫秒，所以用「穩定」而不是固定秒數），最多等 maxMs
  const settle = async (maxMs = 40000) => {
    const t0 = Date.now()
    let last = await frames(), since = Date.now()
    while (Date.now() - t0 < maxMs) {
      await sleep(400)
      const f = await frames()
      if (f !== last) { last = f; since = Date.now() }
      else if (Date.now() - since > 2500) return true
    }
    return false
  }
  return { frames, shot, settle }
}

async function main() {
  const server = spawn(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['vite', 'preview', '--port', String(PORT), '--strictPort'], { stdio: 'ignore' })
  const fails = []
  try {
    await waitForServer(`http://localhost:${PORT}/`)
    const browser = await chromium.launch({
      executablePath: process.env.PW_CHROMIUM || undefined,
      args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
    })
    const page = await browser.newPage({ viewport: { width: 960, height: 600 } })
    const errors = []
    page.on('pageerror', e => errors.push(`pageerror: ${e}`))
    page.on('console', m => { if (m.type() === 'error') errors.push(`console: ${m.text()} ${m.location()?.url ?? ''}`) })
    page.on('response', r => { if (r.status() >= 400) errors.push(`http ${r.status()}: ${r.url()}`) })
    await page.goto(URL, { waitUntil: 'load' })
    await page.waitForFunction(() => window.__n20perf, null, { timeout: 90000 })
    // R1：接觸陰影在畫面靜止 0.65 秒後才重畫 2 格；軟體繪圖一秒才 1–2 格，要多等一下才是「靜止時」的數字
    await page.waitForTimeout(6000)
    const read = () => page.evaluate(() => window.__n20perf)
    const p0 = await read()
    console.log('initial', p0)

    const { frames, shot, settle } = makeHelpers(page)

    // E1-a：靜止時不重畫
    if (!(await settle())) fails.push('never became idle after load (still rendering continuously)')
    const idle0 = await frames()
    await sleep(3000)
    const idle1 = await frames()
    console.log('idle frames in 3s:', idle1 - idle0)
    if (idle1 - idle0 > 0) fails.push(`idle re-render: ${idle1 - idle0} frames in 3 s`)

    // E1-b：每種操作都要讓畫面真的變，而且之後會停下來
    const act = async (label, fn, { expectChange = true, expectIdle = true, maxMs = 40000 } = {}) => {
      const before = await shot()
      const f0 = await frames()
      await fn()
      await sleep(600)
      const ok = await settle(maxMs)
      const after = await shot()
      const f1 = await frames()
      const changed = !before.equals(after)
      console.log(`  ${label}: frames +${f1 - f0}, canvas ${changed ? 'changed' : 'SAME'}, ${ok ? 'idle' : 'STILL RENDERING'}`)
      if (expectChange && !changed) fails.push(`[E1] ${label}: canvas did not change`)
      if (expectChange && f1 === f0) fails.push(`[E1] ${label}: no frame was rendered`)
      if (expectIdle && !ok) fails.push(`[E1] ${label}: never went idle`)
    }
    // UX2：背景、畫質等偏好在「設定」；按外面會收起來，所以每次都先打開
    const setting = async (pg, sel) => { if (!(await pg.$('.settings-panel'))) await pg.click('.settings-btn'); await pg.click(`.settings-panel ${sel}`) }
    // 換變速箱：頂列「自排 ▾」→ 選卡片
    const gearbox = async (name) => { await page.click('.variant-btn'); await page.click(`.variant-card:has-text("${name}")`) }
    if ((await page.$$('.start-menu [data-start]')).length !== 3) fails.push('[UX3] first visit: start menu with three choices is missing')
    await page.click('.tools-fab')
    await act('orbit drag', async () => {
      const box = await page.locator('canvas').first().boundingBox()
      await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.4)
      await page.mouse.down(); await page.mouse.move(box.x + box.width * 0.35, box.y + box.height * 0.45, { steps: 6 }); await page.mouse.up()
    }, { maxMs: 150000 })   // 慣性滑行約 60 格；軟體繪圖一格近 1 秒
    // draw call 要在「普通畫面」上量：載入後前幾格都在畫接觸陰影（多畫一遍整台車），中位數要等轉過鏡頭才準
    const pOrbit = await read()
    console.log('draw calls after orbit (median of last 20 frames):', pOrbit.calls)
    if (pOrbit.calls > 600) fails.push(`draw calls too high: ${pOrbit.calls}`)
    await act('explode slider', () => page.locator('.tools-panel input[type=range]').first().fill('0.8'))
    await act('explode back', () => page.locator('.tools-panel input[type=range]').first().fill('0'))
    await act('section cut (cross)', () => page.click('.tools-panel .seg:has-text("橫切") button:has-text("橫切")'))
    await act('section off', () => page.click('.tools-panel .seg:has-text("橫切") button:has-text("關")'))
    await act('background plain grid', () => setting(page, 'button:has-text("簡潔格線")'))
    await act('background workshop', () => setting(page, 'button:has-text("修車廠")'))
    await act('body x-ray', () => page.click('.view-bar button:has-text("透視")'))
    await act('body hidden', () => page.click('.view-bar button:has-text("隱藏")'))
    await act('body solid', () => page.click('.view-bar button:has-text("實體")'))
    // B4：左上角的車款與車色
    await page.click('.car-fab')
    await act('pick a paint', () => page.click('.car-pop .paints button:has-text("埃斯托藍")'))
    await act('switch to F32', () => page.click('.car-pop .cars button:has-text("F32")'), { maxMs: 90000 })
    if (!(await page.textContent('.car-fab')).includes('F32')) fails.push('[B4] car button does not say F32 after switching')
    await act('switch back to F30', () => page.click('.car-pop .cars button:has-text("F30")'), { maxMs: 90000 })
    if (!(await page.textContent('.car-fab')).includes('埃斯托藍')) fails.push('[B4] F30 forgot its paint after switching cars')
    await page.keyboard.press('Escape')
    await act('reset camera after orbit', async () => {
      const box = await page.locator('canvas').first().boundingBox()
      await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.4)
      await page.mouse.down(); await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.3, { steps: 4 }); await page.mouse.up()
      await settle()
      await page.click('.reset-view')
    })

    // UX1（2026-12-24 操作簡化第一階段）：教學不能被車殼擋住、做到一半不能不見。讀的是 3D 場景與介面本身，不是 store
    {
      // 車殼材質是不是半透明 = 現在是不是透視
      const xray = () => page.evaluate(() => {
        let n = 0, ghost = 0
        window.__n20scene.getObjectByName('body.hood')?.traverse(o => { if (o.isMesh) for (const m of [o.material].flat()) { n++; if (m.transparent && m.opacity < 0.6) ghost++ } })
        return n > 0 && ghost === n
      })
      const tab = () => page.$eval('.side-tabs [aria-selected=true]', e => e.id)
      const check = (label, ok) => { console.log(`  [UX1] ${label}: ${ok ? 'ok' : 'FAIL'}`); if (!ok) fails.push(`[UX1] ${label}`) }
      if (await xray()) fails.push('[UX1] body should be solid before the test')

      // 資訊卡「看這個零件」→ 自動透視；「還原畫面」→ 車殼、爆炸圖都回來
      await page.fill('input.search', 'spark_plug_set')
      await page.click('.tree .node.match .label')
      await page.click('.actions button:has-text("看這個零件")'); await settle()
      check('look at a covered part switches the body to x-ray', await xray())
      // 被別的零件擋住的部分用橘色透出來（SelectedThrough）：數橘色像素，和關掉這一層時比
      //（不比整張圖一不一樣：鏡頭慣性會留下不到一個像素的位移，左下角 FPS 數字也一直變）
      const through = v => page.evaluate(v => { window.__n20scene.getObjectByName('selected_through').visible = v }, v)
      const repaint = async () => { await setting(page, 'button:has-text("簡潔格線")'); await settle(); await setting(page, 'button:has-text("修車廠")'); await settle() }
      const cb = await page.locator('canvas').first().boundingBox()
      const orange = async () => {
        const png = await page.screenshot({ clip: { x: cb.x + cb.width * 0.45, y: cb.y + cb.height * 0.2, width: cb.width * 0.5, height: cb.height * 0.6 } })
        return page.evaluate(async b64 => {
          const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode()
          const c = document.createElement('canvas'); c.width = img.width; c.height = img.height
          const g = c.getContext('2d'); g.drawImage(img, 0, 0)
          const d = g.getImageData(0, 0, c.width, c.height).data
          let n = 0
          for (let i = 0; i < d.length; i += 4) if (d[i] > d[i + 1] + 15 && d[i + 1] > d[i + 2] + 30) n++
          return n
        }, png.toString('base64'))
      }
      await repaint(); const withLayer = await orange()
      await through(false); await repaint(); const without = await orange(); await through(true)
      check(`covered part shows through what is in front of it (orange pixels ${without} → ${withLayer})`, withLayer - without > 500)
      await page.locator('.tools-panel input[type=range]').first().fill('0.8'); await settle()
      await page.click('.reset-view'); await settle()
      check('reset view: body solid again', !(await xray()))
      check('reset view: explode back to 0', (await page.locator('.tools-panel input[type=range]').first().inputValue()) === '0')

      // 導覽：開始就透視；點 3D 零件不換頁；離開後點 3D 也不會拆東西
      await page.click('#tab-learn')
      // UX3：等級不上鎖，全新的瀏覽器直接點 Lv4 就能開始導覽
      await page.click('.level:nth-child(4) .level-head')
      await page.click('.procs li:has-text("火星塞") button'); await settle()
      check('guide starts in x-ray', await xray())
      await page.click('.guide-steps li:nth-child(2)'); await settle()
      const box = await page.locator('canvas').first().boundingBox()
      const sel0 = await page.evaluate(() => window.__n20frames)
      await page.mouse.click(box.x + box.width * 0.6, box.y + box.height * 0.5); await settle()
      check('clicking 3D during a guide changes the picture', (await frames()) > sel0)
      check('clicking 3D during a guide keeps the guide open', (await tab()) === 'tab-learn' && !!(await page.$('.guide-steps')))
      check('the 3D view shows the selected part but no remove button during a guide', !!(await page.$('.selected-bar')) && !(await page.$('.selected-bar button.primary')))
      await page.click('.guide-head button.link')
      check('clicking 3D during a guide removes nothing', !(await page.$('.tray-fab')))
      // 以前檢查「回到檢視模式」；模式拿掉後，等同的保證是：離開導覽再點 3D 也只會選取，不會拆掉
      await page.mouse.click(box.x + box.width * 0.6, box.y + box.height * 0.5); await settle()
      check('after leaving a guide, clicking 3D still removes nothing', !(await page.$('.tray-fab')))
      await page.click('#tab-learn')

      // 自排按「踩離合器」：取消 = 不動；確定 = 切手排並播放
      await page.click('.level:nth-child(3) .level-head')
      const goal = '.goals li:has-text("踩離合器") .goal-go'
      let asked = ''
      page.once('dialog', d => { asked = d.message(); d.dismiss() })
      await page.click(goal)
      check('manual-only animation on automatic asks first', /手排/.test(asked) && (await tab()) === 'tab-learn')
      page.once('dialog', d => d.accept())
      await page.click(goal); await sleep(1500)
      check('accepting switches to manual and opens the animation', (await tab()) === 'tab-anim' && !!(await page.$('.anim-item.on:has-text("離合器")')))
      const color = await page.$eval('.anim-item.on', e => getComputedStyle(e).color)
      check(`selected animation is light text (${color})`, (color.match(/\d+/g) ?? []).slice(0, 3).every(v => Number(v) > 150))
      await page.click('.anim-close')
      await page.click('#tab-learn')
      await gearbox('自排')
      await page.click('#tab-parts'); await page.fill('input.search', '')
      await page.click('.reset-view'); await settle()
    }

    // 動畫播放中：持續在畫（frames 一直增加）；停止後要停下來
    await page.click('.side-tabs button:has-text("動畫")')
    await page.click('.anim-list .anim-item >> nth=0')
    await sleep(1500)
    const a0 = await frames(); await sleep(2500); const a1 = await frames()
    console.log('animation running, frames in 2.5s:', a1 - a0)
    if (a1 - a0 < 1) fails.push('[E1] animation selected but nothing is rendering')
    // F3：引擎運轉時場景裡有燃燒特效（combustion_fx，兩個 InstancedMesh），畫面會變；關掉動畫後節點消失
    const fxInfo = () => page.evaluate(() => {
      let f = null
      window.__n20scene.traverse(n => { if (n.name === 'combustion_fx') f = { visible: n.visible, meshes: n.children.filter(c => c.isInstancedMesh).length } })
      return f
    })
    let fx0 = null
    for (let i = 0; i < 20 && !fx0; i++) { fx0 = await fxInfo(); if (!fx0) await sleep(500) }
    console.log('combustion fx while engine running:', fx0)
    if (!fx0) fails.push('[F] engine running but no combustion_fx node in the scene')
    else if (fx0.meshes !== 2) fails.push(`[F] combustion_fx should have 2 instanced meshes, has ${fx0.meshes}`)
    else if (!fx0.visible) fails.push('[F] combustion_fx is hidden while the engine is running')
    const fxShotA = await shot(); await sleep(2500); const fxShotB = await shot()
    if (fxShotA.equals(fxShotB)) fails.push('[F] engine running: canvas did not change')
    // 2026-12-25 ZL：播過動畫、切到別的分頁再按「實體」，車殼還是透明。現在車皮只聽按鈕：
    // 播動畫時按鈕自動切到「透視」，按「實體」就真的變回實體（動畫照播）。
    // 2027-01-01 ZL：離開「動畫」分頁就停掉動畫，車殼回到實體
    {
      const hoodGhost = () => page.evaluate(() => {
        let n = 0, ghost = 0
        window.__n20scene.getObjectByName('body.hood')?.traverse(o => { if (o.isMesh) for (const m of [o.material].flat()) { n++; if (m.transparent && m.opacity < 0.6) ghost++ } })
        return n > 0 && ghost === n
      })
      const pressed = () => page.$eval('.view-bar .seg button.on', e => e.textContent)
      if (!(await hoodGhost()) || (await pressed()) !== '透視') fails.push('[body] animation running: body should be x-ray and the button should say so')
      await page.click('#tab-parts'); await sleep(1500)
      if (await fxInfo()) fails.push('[anim] leaving the animation tab did not stop the animation (combustion_fx still there)')
      if ((await hoodGhost()) || (await pressed()) !== '實體') fails.push('[anim] leaving the animation tab: body should be solid again')
      await page.click('.side-tabs button:has-text("動畫")')
      if (await page.$('.anim-close')) fails.push('[anim] animation still selected after leaving the tab')
      await page.click('.anim-list .anim-item >> nth=0'); await sleep(1000)
      await page.click('.view-bar button:has-text("實體")'); await sleep(800)
      if (await hoodGhost()) fails.push('[body] animation running: choosing 實體 did not make the body solid')
      if (!(await page.$('.anim-close'))) fails.push('[body] choosing 實體 should not stop the animation')
    }
    await page.click('.anim-close')
    if (!(await settle())) fails.push('[E1] still rendering after animation stopped')
    const fx1 = await fxInfo()
    if (fx1) fails.push('[F] combustion_fx still in the scene after the animation was closed')
    await page.click('#tab-parts')

    // G4：手排換檔台。切到手排 → 動畫 → 手排換檔台 → 點 1 檔 → 同步器套筒要離開中間 → 關閉動畫要全部回原位
    await gearbox('手排')
    await sleep(1500)
    await page.click('.side-tabs button:has-text("動畫")')
    await page.click('.anim-list .anim-item:has-text("手排換檔台")')
    await sleep(1500)
    const sleeves = () => page.evaluate(() => { const o = []; window.__n20scene.traverse(n => { if (n.name === 'sleeve') o.push(n.position.x) }); return o })
    if (!(await page.evaluate(() => { const y = s => document.querySelector(s).getBoundingClientRect(); return y('.pedals').bottom <= y('.shift-panel .rpm-row').top && y('.gate').bottom <= y('.shift-panel .rpm-row').top }))) fails.push('[UX3] shift bench: gears and pedals should come before the readouts')
    await page.click('.shift-panel .gate-btn:text-is("1")')
    let moved = false
    for (let i = 0; i < 90 && !moved; i++) { await sleep(1000); moved = (await sleeves()).some(x => Math.abs(x) > 0.005) }
    console.log('shift bench: sleeve moved after selecting 1st:', moved)
    if (!moved) fails.push('[G] manual shift bench: no sleeve moved after selecting 1st gear')
    await page.click('.anim-close')
    await sleep(1500)
    const back = await sleeves()
    if (back.length === 0 || back.some(x => x !== 0)) fails.push(`[G] sleeves not back at 0 after closing the animation: ${back}`)
    if (!(await settle())) fails.push('[G] still rendering after closing the shift bench')
    await page.click('#tab-parts')

    // 切換變體 4 次：geometry 數量不該一直漲（允許少量快取差異）
    // 基準在這裡才量：剛開頁時（p0）模型檔可能還沒載完，慢的機器會量到 43 個，誤判成漏記憶體
    const g0 = await read()
    console.log('geometries before variant switches:', g0.geometries)
    if (g0.geometries < 200) fails.push(`models not loaded before the leak check: ${g0.geometries} geometries`)
    for (let i = 0; i < 4; i++) {
      await gearbox(i % 2 === 0 ? '手排' : '自排')
      await page.waitForTimeout(1200)
    }
    await page.waitForTimeout(6000)
    const p1 = await read()
    console.log('after 4 variant switches', p1)
    if (p1.geometries > g0.geometries * 1.1 + 20) fails.push(`geometry leak: ${g0.geometries} → ${p1.geometries}`)

    // 拆引擎飾蓋：點零件樹的搜尋 → 選零件 → 按「拆下」，畫面右上角應出現「已拆 1 件」
    await page.fill('input.search', 'engine_cover')
    await page.click('.tree .node.match .label')
    await act('remove a part', () => page.click('.actions button.primary'))
    const chip = await page.$eval('.tray-fab', el => el.textContent).catch(() => '')
    if (!/已拆 1 件/.test(chip)) fails.push(`removed-parts chip expected 1, got "${chip}": ${(await page.textContent('.pane.show').catch(() => '')).slice(0, 300)}`)

    // UX2（2026-12-25 操作簡化第二階段）：四個分頁、頂列四顆按鈕、點 3D 只選取、畫面上就能拆下與裝回
    {
      const check = (label, ok) => { console.log(`  [UX2] ${label}: ${ok ? 'ok' : 'FAIL'}`); if (!ok) fails.push(`[UX2] ${label}`) }
      if (await page.$('.tools-panel')) await page.click('.tools-fab')
      // 新手引導曾經蓋住「拆下」：開場選單在選到零件後要自己收掉，按鈕上面不能有東西
      check('nothing covers the remove button', await page.evaluate(() => { const b = document.querySelector('.selected-bar button.primary').getBoundingClientRect(); return !document.querySelector('.start-menu') && !!document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)?.closest('.selected-bar') }))
      check('four tabs', (await page.$$('.side-tabs [role=tab]')).length === 4)
      check('four buttons on the top bar', (await page.$$('.topbar-actions button')).length === 4)
      await page.click('.tray-fab')
      check('chip opens the list with the removed part', /引擎飾蓋/.test(await page.textContent('.tray-pop')))
      await act('refit from the list', () => page.click('.tray-pop .tray-main'))
      check('chip disappears when everything is refitted', !(await page.$('.tray-fab')))
      await act('remove from the bar on the 3D view', () => page.click('.selected-bar button.primary'))
      check('chip shows 1 after removing from the bar', /已拆 1 件/.test(await page.$eval('.tray-fab', e => e.textContent).catch(() => '')))
      // 點 3D：換選別的零件，但不拆
      const box = await page.locator('canvas').first().boundingBox()
      const name0 = await page.textContent('.selected-bar strong')
      await page.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.5); await settle()
      check('clicking 3D selects another part', (await page.textContent('.selected-bar strong').catch(() => name0)) !== name0)
      check('clicking 3D removes nothing', /已拆 1 件/.test(await page.textContent('.tray-fab')))
      check('selected part shows its description', !!(await page.$('#pane-parts .card h2')))
      await page.click('.parts-toggle')
      check('"all parts" brings the list back', await page.isVisible('#pane-parts .tree'))
      // 拆了東西時換變速箱要先問；取消 = 什麼都不變
      let asked = ''
      page.once('dialog', d => { asked = d.message(); d.dismiss() })
      const now = await page.textContent('.variant-btn')
      await gearbox(/自排/.test(now) ? '手排' : '自排')
      check('switching gearbox with parts removed asks first', /裝回/.test(asked) && (await page.textContent('.variant-btn')) === now)
      await page.click('.variant-modal > button')
      // 設定：Esc 收起
      await page.click('.settings-btn'); await page.keyboard.press('Escape')
      check('Esc closes settings', !(await page.$('.settings-panel')))
    }

    // UX3（2026-12-25 操作簡化第三階段）：開場三選一、等級不上鎖、選好動畫後清單收起
    {
      const check = (label, ok) => { console.log(`  [UX3] ${label}: ${ok ? 'ok' : 'FAIL'}`); if (!ok) fails.push(`[UX3] ${label}`) }
      const tab = () => page.$eval('.side-tabs [aria-selected=true]', e => e.id)
      const start = async id => { await setting(page, 'button:has-text("開場選單")'); await page.click(`.start-menu [data-start=${id}]`) }
      await start('learn')
      check('"learn by doing" opens the learning tab', (await tab()) === 'tab-learn')
      await page.waitForSelector('.level')
      check('no level is locked', !(await page.textContent('.levels')).includes('🔒') && (await page.$$('.level-head[disabled]')).length === 0)
      check('exactly one level is suggested next', (await page.$$('.level-next')).length === 1)
      await start('parts'); await settle()
      check('"know the parts" shows the parts tab in x-ray', (await tab()) === 'tab-parts' && (await page.textContent('.view-bar .seg button.on')).includes('透視'))
      await start('anim'); await sleep(1500)
      check('"see it move" starts the engine', (await tab()) === 'tab-anim' && !!(await page.$('.anim-item.on:has-text("引擎運轉")')) && (await page.textContent('.engine-run button')).includes('熄火'))
      check('start menu is gone after choosing', !(await page.$('.start-menu')))
      check('animation list folds away after choosing', !(await page.$('.anim-list')))
      await page.click('.anim-now .anim-item'); check('animation list can be reopened', await page.isVisible('.anim-list'))
      await page.click('.anim-close'); await settle()
    }

    // E2：畫質第 3 級（後處理 + 半解析度 AO + 2x 取樣）也要能按需渲染；設定裡的畫質切換要生效（含重建畫布）
    {
      const p2 = await browser.newPage({ viewport: { width: 960, height: 600 } })
      p2.on('pageerror', e => errors.push(`pageerror(L3): ${e}`))
      p2.on('console', m => { if (m.type() === 'error') errors.push(`console(L3): ${m.text()}`) })
      await p2.goto(`http://localhost:${PORT}/?stats=1&level=3`, { waitUntil: 'load' })
      await p2.waitForFunction(() => window.__n20perf, null, { timeout: 90000 })
      const h2 = makeHelpers(p2)
      if (!(await h2.settle(60000))) fails.push('[E2] L3: never went idle after load')
      const q0 = await h2.frames(); await sleep(3000)
      if ((await h2.frames()) - q0 > 0) fails.push('[E2] L3: re-rendering while idle')
      await p2.click('.settings-btn')
      const note0 = await p2.textContent('.tools-note')
      if (!/3/.test(note0 ?? '')) fails.push(`[E2] quality note should show level 3, got: ${note0}`)
      const shotA = await h2.shot()
      await p2.click('.view-bar button:has-text("隱藏")')
      await sleep(600)
      if (!(await h2.settle(60000))) fails.push('[E2] L3: never went idle after body hidden')
      if (shotA.equals(await h2.shot())) fails.push('[E2] L3: canvas did not change after hiding the body')
      // ?level= 強制時按「流暢」會解鎖並套用 L2（原生抗鋸齒，需要重建畫布）
      await setting(p2, '.seg:has-text("流暢") button:has-text("流暢")')
      await sleep(800)
      if (!(await h2.settle(90000))) fails.push('[E2] L2: never went idle after switching quality')
      const note1 = await p2.textContent('.tools-note')
      if (!/2/.test(note1 ?? '')) fails.push(`[E2] quality note should show level 2, got: ${note1}`)
      const saved = await p2.evaluate(() => localStorage.getItem('n20.quality.v1'))
      if (!saved || !saved.includes('"smooth"')) fails.push(`[E2] quality choice not saved: ${saved}`)
      await p2.close()
    }

    // R6-B 實車照片疊圖：開面板 → 選一張圖（記憶體裡的 4×3 PNG）→ 照片蓋上畫面 → 按標準視角不出錯
    await setting(page, 'button:has-text("實車照片疊圖")')
    const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAFElEQVR4nGM8YWTEAANMDEgAhQMALI4BMuWTJ7wAAAAASUVORK5CYII=', 'base64')
    await page.setInputFiles('.photo-panel input[type=file]', { name: 'test.png', mimeType: 'image/png', buffer: png })
    await page.waitForSelector('.photo-overlay', { timeout: 10000 }).catch(() => fails.push('photo overlay image did not appear'))
    await page.click('.photo-panel .seg button:has-text("左側")')
    await page.waitForTimeout(800)
    await page.click('.photo-panel button[aria-label=close]')
    if (await page.$('.photo-overlay')) fails.push('photo overlay still shown after closing the panel')

    if (errors.length) fails.push(...errors.slice(0, 5))
    await browser.close()
  } finally {
    server.kill()
  }
  if (fails.length) { console.error('✗ e2e smoke failed:\n  ' + fails.join('\n  ')); process.exit(1) }
  console.log('✓ e2e smoke passed')
}

main().catch(e => { console.error(e); process.exit(1) })
