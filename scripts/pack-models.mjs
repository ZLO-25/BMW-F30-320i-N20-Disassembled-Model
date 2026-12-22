/**
 * 壓縮 Blender 匯出的 GLB（meshopt）：npm run models:pack
 * 已經壓過的檔案會跳過，所以重複執行沒關係。解壓縮由 drei 的 useGLTF 內建處理，不連外網。
 */
import { execFileSync } from 'node:child_process'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

const DIR = 'public/models'
for (const f of readdirSync(DIR).filter((n) => n.endsWith('.glb'))) {
  const p = join(DIR, f)
  const buf = readFileSync(p)
  const json = JSON.parse(buf.subarray(20, 20 + buf.readUInt32LE(12)).toString('utf8'))
  if (json.extensionsUsed?.includes('EXT_meshopt_compression')) { console.log(`${f}：已壓縮，跳過`); continue }
  execFileSync('npx', ['-y', '@gltf-transform/cli@4', 'meshopt', p, p, '--level', 'high'], { stdio: ['ignore', 'ignore', 'inherit'] })
  console.log(`${f}：${Math.round(buf.length / 1024)} KB → ${Math.round(statSync(p).size / 1024)} KB`)
}
