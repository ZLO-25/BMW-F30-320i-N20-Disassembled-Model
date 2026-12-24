/**
 * R1 光與環境：讓零件像是放在真的修車廠裡。
 *
 *   ┌──────────── 修車廠環境（workshop.ts，載入時算一次）────────────┐
 *   │  真實倉庫的全景照片（載入前先用程式畫的房間）──► 反射、環境光     │
 *   └───────────────────────────────────────────────────────────────┘
 *        │
 *        ├─ 背景：修車廠模式 = 同一張照片投影到四周；簡潔模式 = 原本的深色
 *        ├─ 地面：工作室模式 = 水泥地（有伸縮縫、油漬）；簡潔模式 = 原本的格線
 *        ├─ 接觸陰影：車底、輪胎下那圈柔和的暗影（high / mid）
 *        └─ 工作燈：鏡頭拉近時自動亮起，像技師拿手電筒照進引擎室
 *
 * 圖檔都放在自己的網站（public/env/），不連外網。low（弱手機）不掛接觸陰影。
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { useFrame, useThree } from '@react-three/fiber'
import { Grid } from '@react-three/drei'
import { HorizontalBlurShader, VerticalBlurShader } from 'three-stdlib'
import { redraw } from './redraw'
import { carById } from '../core/cars'
import { useAppStore } from '../store/useAppStore'
import { buildWorkshop, disposeWorkshop, concreteMaterial } from './workshop'
import { applyPaint } from './procedural/registry'

/** 背景與格線顏色（簡潔模式）。開 AO 時最後的 ACES 會把顏色壓暗，所以那組先調亮（U6 的補償，見 CLAUDE.md） */
export const STUDIO_COLORS = {
  plain: { bg: '#15171b', cell: '#262a31', section: '#363c46' },
  ao: { bg: '#27292d', cell: '#36393f', section: '#42474f' },
}

/**
 * B2：真實倉庫的全景照片（HDR，Poly Haven CC0，160 KB，放在自己的網站上）。
 *   車漆映出的是真的燈管和鐵皮牆；同一張照片也投影到四周當背景。
 * 檔案還沒下載完、或下載失敗時，用程式畫的小房間（workshop.ts），畫面不會是黑的。
 */
const ENV_URL = `${import.meta.env.BASE_URL}env/warehouse.exr`
/** 全景照片繞 Y 軸轉的角度；和 scripts/blender/bake_ground_shadow.py 的 TURN 要一樣，影子才對得上 */
export const ENV_TURN = 0
/** 照片拍攝高度（公尺）與投影半徑：決定背景的牆離車多遠 */
const ENV_HEIGHT = 3.2, ENV_RADIUS = 36
let photo: Promise<THREE.DataTexture> | null = null
function loadPhoto() {
  photo ??= import('three/examples/jsm/loaders/EXRLoader.js').then(m => new m.EXRLoader().loadAsync(ENV_URL)).then(t => {
    const tex = t as THREE.DataTexture
    // 壓縮留下的負值會在燈管旁邊變成黑邊：半精度浮點數最高位是正負號，負的一律歸零
    const d = tex.image.data
    if (d instanceof Uint16Array) for (let i = 0; i < d.length; i++) if (d[i] & 0x8000) d[i] = 0
    tex.needsUpdate = true
    tex.mapping = THREE.EquirectangularReflectionMapping
    tex.minFilter = tex.magFilter = THREE.LinearFilter
    return tex
  })
  photo.catch(() => { photo = null })
  return photo
}
function usePhoto() {
  const [tex, setTex] = useState<THREE.DataTexture | null>(null)
  useEffect(() => {
    let on = true
    loadPhoto().then(t => { if (on) setTex(t) }, e => console.warn('[stage] 環境照片載入失敗，改用內建的修車廠', e))
    return () => { on = false }
  }, [])
  return tex
}

/** 環境光 + 背景。反射用的貼圖只在載入時算一次，切換背景模式不會重算。 */
export function WorkshopEnvironment({ intensity, bg }: { intensity: number; bg: string }) {
  const { gl, scene } = useThree()
  const stage = useAppStore(s => s.stage)
  const tex = usePhoto()
  const [env, setEnv] = useState<THREE.Texture | null>(null)
  useEffect(() => {
    const pmrem = new THREE.PMREMGenerator(gl)
    let out: THREE.Texture
    if (tex) out = pmrem.fromEquirectangular(tex).texture
    else {
      const room = buildWorkshop()
      out = pmrem.fromScene(room, 0.02).texture
      disposeWorkshop(room)
    }
    pmrem.dispose()
    setEnv(out)
    return () => { out.dispose() }
  }, [gl, tex])
  useEffect(() => {
    if (!env) return
    scene.environment = env
    scene.environmentRotation.set(0, ENV_TURN, 0)
    scene.environmentIntensity = intensity
    redraw()
    return () => { scene.environment = null }
  }, [scene, env, intensity])
  useEffect(() => {
    scene.background = new THREE.Color(stage === 'workshop' ? '#3a3a37' : bg)
    redraw()
  }, [scene, stage, bg])
  return stage === 'workshop' && tex ? <PhotoBackdrop /> : null
}

/** 背景：把全景照片投影到地面 + 四周（遠處的牆、柱子、燈）。圖檔由 scripts/blender/make_backdrop.py 產生 */
const BACKDROP_GAIN = 4   // = make_backdrop.py 的 WHITE
function PhotoBackdrop() {
  const [obj, setObj] = useState<THREE.Mesh | null>(null)
  useEffect(() => {
    let sky: THREE.Mesh | null = null, tex: THREE.Texture | null = null, on = true
    Promise.all([
      import('three/examples/jsm/objects/GroundedSkybox.js'),
      new THREE.TextureLoader().loadAsync(`${import.meta.env.BASE_URL}env/warehouse_bg.webp`),
    ]).then(([{ GroundedSkybox }, t]) => {
      if (!on) { t.dispose(); return }
      t.colorSpace = THREE.SRGBColorSpace
      t.wrapS = THREE.RepeatWrapping
      tex = t
      sky = new GroundedSkybox(t, ENV_HEIGHT, ENV_RADIUS, 48)
      sky.position.y = ENV_HEIGHT - 0.02
      sky.rotation.y = ENV_TURN
      sky.renderOrder = -10
      sky.raycast = () => {}
      ;(sky.material as THREE.MeshBasicMaterial).color.setScalar(BACKDROP_GAIN)
      setObj(sky)
      redraw()
    }, e => console.warn('[stage] 背景照片載入失敗，用單色背景', e))
    return () => { on = false; sky?.geometry.dispose(); (sky?.material as THREE.Material | undefined)?.dispose(); tex?.dispose() }
  }, [])
  return obj ? <primitive object={obj} /> : null
}

/** 地面：修車廠 = 水泥地（近處清楚、遠處淡進照片裡的地面）；簡潔 = 原本的格線 + 只畫陰影的透明地板 */
export function StageFloor({ shadows, colors }: { shadows: boolean; colors: { cell: string; section: string } }) {
  const stage = useAppStore(s => s.stage)
  const whole = useWholeCar()   // 整車時影子已經烘在貼圖裡，地面不再疊平行光的硬影子
  const concrete = useMemo(() => concreteMaterial(FLOOR_R), [])
  useEffect(() => () => { concrete.map?.dispose(); concrete.roughnessMap?.dispose(); concrete.dispose() }, [concrete])
  // 兩種地板要有不同的 key：不然切換時 React 會沿用同一個 mesh，材質變成預設的白色
  if (stage === 'workshop') {
    return (
      <mesh key="concrete" rotation={[-Math.PI / 2, 0, 0]} receiveShadow={shadows && !whole} material={concrete} renderOrder={-5}>
        <circleGeometry args={[FLOOR_R, 64]} />
      </mesh>
    )
  }
  return (
    <>
      {shadows && (
        <mesh key="shadow" rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.0005, 0]} receiveShadow>
          <planeGeometry args={[12, 12]} />
          <shadowMaterial opacity={0.35} />
        </mesh>
      )}
      <Grid args={[20, 20]} position={[0, 0.001, 0]} cellColor={colors.cell} sectionColor={colors.section} fadeDistance={16} infiniteGrid />
    </>
  )
}
const FLOOR_R = 8.5

/**
 * 車子完整、實體顯示時的地面陰影：Blender 用同一張倉庫照片當光源算好的（bake_ground_shadow.py）。
 * 拆了零件、透視、爆炸圖時影子會不一樣，改用即時算的接觸陰影（SoftContactShadows）。
 */
const GROUND_SHADOW: [number, number] = [3.6, 2.2]
export function useWholeCar(): boolean {
  return useAppStore(s => s.bodyMode === 'solid' && s.explode === 0 && s.removedIds.size === 0 && Object.values(s.sysVis).every(v => v === 'show'))
}
/** 主光。整車時車身的明暗已經烘在模型裡（body_light.py），再加平行光會多一塊後視鏡的硬影子，所以關掉 */
export function KeyLight({ shadows, size }: { shadows: boolean; size: number }) {
  const whole = useWholeCar()
  return (
    <directionalLight key={size} position={[3, 7, 2.5]} intensity={whole ? 0 : 0.7} castShadow={shadows}
      shadow-mapSize={[size || 1024, size || 1024]} shadow-bias={-0.0004} shadow-normalBias={0.01}
      shadow-camera-left={-2.5} shadow-camera-right={2.5} shadow-camera-top={2.5} shadow-camera-bottom={-2.5} shadow-camera-near={1} shadow-camera-far={16} />
  )
}
export function BakedGroundShadow() {
  const whole = useWholeCar()
  const file = useAppStore(s => carById(s.car).groundShadow)
  const [loaded, setLoaded] = useState<{ file: string; map: THREE.Texture } | null>(null)
  const map = loaded?.file === file ? loaded.map : null   // 換車時影子也換一張
  useEffect(() => {
    if (!whole || map) return
    let on = true
    new THREE.TextureLoader().load(`${import.meta.env.BASE_URL}env/${file}`, t => { if (on) { setLoaded({ file, map: t }); redraw() } else t.dispose() }, undefined, () => {})
    return () => { on = false }
  }, [whole, map, file])
  useEffect(() => () => { map?.dispose() }, [map])
  if (!whole || !map) return null
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.004, 0]} renderOrder={-4} raycast={() => null}>
      <planeGeometry args={[GROUND_SHADOW[0] * 2, GROUND_SHADOW[1] * 2]} />
      <meshBasicMaterial map={map} transparent blending={THREE.MultiplyBlending} premultipliedAlpha toneMapped={false} depthWrite={false} />
    </mesh>
  )
}

/**
 * 車子完整、實體顯示時，車底和輪拱裡的零件被車身擋著，實際上只照得到一點點光。
 * 環境光不會自己算遮擋（車底的零件會亮得像在發光），所以這時把它們吃到的環境光調暗；
 * 一打開引擎蓋、透視或拆零件就恢復。
 */
const UNDER_LIGHT = 0.16
const BRAKE_LIGHT = 0.5    // 煞車碟盤、卡鉗從輻條縫看得到，沒有車底那麼暗
export function UnderbodyShade({ rebuild }: { rebuild: string }) {
  const scene = useThree(s => s.scene)
  const whole = useWholeCar()
  const variant = useAppStore(s => s.variant)
  const car = useAppStore(s => s.car)
  useEffect(() => {
    if (!whole) return
    const touched: { m: THREE.MeshStandardMaterial; k: number }[] = []
    const dim = () => {
      const env = scene.environment
      if (!env) return
      const walk = (o: THREE.Object3D, skip: boolean) => {
        if (/^[a-z]+\.[a-z0-9_.]+$/.test(o.name)) skip = o.name.startsWith('body.') || o.name.startsWith('chs.wheel_')
        const mm = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined
        if (!skip && partOf(o) && mm && !Array.isArray(mm) && typeof mm.metalness === 'number' && mm.envMap !== env) {
          if (!mm.envMap) touched.push({ m: mm, k: mm.envMapIntensity })
          mm.envMap = env; mm.envMapIntensity = /(^|\.)brk\.[fr]_(rotor|caliper)/.test(nameOf(o)) ? BRAKE_LIGHT : UNDER_LIGHT
        }
        for (const c of o.children) walk(c, skip)
      }
      walk(scene, false)
      redraw()
    }
    dim()
    const ids = [400, 1500, 4000].map(ms => setTimeout(dim, ms))   // GLB 與環境照片是後來才載入的
    return () => {
      ids.forEach(clearTimeout)
      for (const { m, k } of touched) { m.envMap = null; m.envMapIntensity = k }
      redraw()
    }
  }, [scene, whole, variant, car, rebuild])
  return null
}
/** 這個 mesh 屬於哪個零件 */
function nameOf(o: THREE.Object3D | null): string {
  for (let q = o; q; q = q.parent) if (/^[a-z]+\.[a-z0-9_.]+$/.test(q.name)) return q.name
  return ''
}
/** 往上找得到零件 id（car.root 底下）才算車子的零件；地面、背景不算 */
function partOf(o: THREE.Object3D | null): boolean {
  for (let q = o; q; q = q.parent) if (q.name === 'car.root') return true
  return false
}

/**
 * 接觸陰影：從車底往上拍一張深度圖再模糊，得到輪胎、底盤正下方那圈柔和的暗影
 * （平行光的陰影做不出這種「貼地才有」的效果）。
 *
 * 每畫一次等於多畫一遍整台車，所以不每格更新：零件拆裝、爆炸圖、顯示設定改變後，
 * 等最後一次變動過了 SETTLE_MS（零件飛出去的動畫大約 0.6 秒）再重畫 FRAMES 格，之後就停住。
 * 動畫進行中陰影會晚一點跟上，換來手機上幾乎不花效能。
 */
const FRAMES = 2
const SETTLE_MS = 650
export function SoftContactShadows({ resolution }: { resolution: 0 | 512 | 1024 }) {
  const removed = useAppStore(s => s.removedIds)
  const explode = useAppStore(s => s.explode)
  const sysVis = useAppStore(s => s.sysVis)
  const bodyMode = useAppStore(s => s.bodyMode)
  const variant = useAppStore(s => s.variant)
  const car = useAppStore(s => s.car)
  const [trigger, setTrigger] = useState(0)
  // 拖爆炸圖滑桿時每一格都會改值：只在停下來之後重畫一次
  useEffect(() => {
    const id = setTimeout(() => setTrigger(k => k + 1), SETTLE_MS)
    return () => clearTimeout(id)
  }, [removed, explode, sysVis, bodyMode, variant, car])
  const whole = useWholeCar()
  if (resolution === 0 || whole) return null
  return <ContactShadowPlane trigger={trigger} resolution={resolution} />
}

/**
 * 接觸陰影的繪製本體（照 drei ContactShadows 的做法改寫）。
 * 為什麼不直接用 drei 的：它要重畫只能靠換 key 重新掛載，而且卸載時不會釋放兩張渲染目標
 * （實測切換變速箱 6 次貼圖 +24，E0 的 F12）。這裡用 trigger 數字重畫，卸載時一定 dispose。
 */
const CS_SCALE: [number, number] = [6.4, 3.4]
function ContactShadowPlane({ trigger, resolution }: { trigger: number; resolution: number }) {
  const { gl, scene } = useThree()
  const group = useRef<THREE.Group>(null)
  const cam = useRef<THREE.OrthographicCamera>(null)
  const pending = useRef(FRAMES)
  const blur = 3.4
  const res = useMemo(() => {
    const target = new THREE.WebGLRenderTarget(resolution, resolution)
    const targetBlur = new THREE.WebGLRenderTarget(resolution, resolution)
    target.texture.generateMipmaps = targetBlur.texture.generateMipmaps = false
    const plane = new THREE.PlaneGeometry(CS_SCALE[0], CS_SCALE[1]).rotateX(Math.PI / 2)
    const blurPlane = new THREE.Mesh(plane)
    const depth = new THREE.MeshDepthMaterial()
    depth.depthTest = depth.depthWrite = false
    depth.onBeforeCompile = (shader) => {
      shader.uniforms = { ...shader.uniforms, ucolor: { value: new THREE.Color('#000000') } }
      shader.fragmentShader = shader.fragmentShader
        .replace('void main() {', 'uniform vec3 ucolor;\n void main() {')
        .replace('vec4( vec3( 1.0 - fragCoordZ ), opacity );', 'vec4( ucolor * fragCoordZ * 2.0, ( 1.0 - fragCoordZ ) * 1.0 );')
    }
    const hBlur = new THREE.ShaderMaterial(HorizontalBlurShader)
    const vBlur = new THREE.ShaderMaterial(VerticalBlurShader)
    vBlur.depthTest = hBlur.depthTest = false
    const mat = new THREE.MeshBasicMaterial({ map: target.texture, transparent: true, opacity: 0.8, depthWrite: false })
    return { target, targetBlur, plane, blurPlane, depth, hBlur, vBlur, mat }
  }, [resolution])
  useEffect(() => () => {
    res.target.dispose(); res.targetBlur.dispose(); res.plane.dispose(); res.depth.dispose()
    res.hBlur.dispose(); res.vBlur.dispose(); res.mat.dispose()
  }, [res])
  useEffect(() => { pending.current = FRAMES; redraw() }, [trigger, res])

  const blurPass = (amount: number) => {
    const c = cam.current!
    res.blurPlane.visible = true
    res.blurPlane.material = res.hBlur
    res.hBlur.uniforms.tDiffuse.value = res.target.texture
    res.hBlur.uniforms.h.value = amount / 256
    gl.setRenderTarget(res.targetBlur); gl.render(res.blurPlane, c)
    res.blurPlane.material = res.vBlur
    res.vBlur.uniforms.tDiffuse.value = res.targetBlur.texture
    res.vBlur.uniforms.v.value = amount / 256
    gl.setRenderTarget(res.target); gl.render(res.blurPlane, c)
    res.blurPlane.visible = false
  }
  useFrame(() => {
    const c = cam.current, g = group.current
    if (!c || !g || pending.current <= 0) return
    pending.current--
    const bg = scene.background, ov = scene.overrideMaterial
    g.visible = false
    scene.background = null
    scene.overrideMaterial = res.depth
    gl.setRenderTarget(res.target)
    gl.render(scene, c)
    blurPass(blur)
    blurPass(blur * 0.4)
    gl.setRenderTarget(null)
    g.visible = true
    scene.overrideMaterial = ov
    scene.background = bg
    if (pending.current > 0) redraw()
  })
  return (
    <group ref={group} position={[0, 0.003, 0]} rotation-x={Math.PI / 2}>
      <mesh geometry={res.plane} material={res.mat} scale={[1, -1, 1]} rotation={[-Math.PI / 2, 0, 0]} />
      <orthographicCamera ref={cam} args={[-CS_SCALE[0] / 2, CS_SCALE[0] / 2, CS_SCALE[1] / 2, -CS_SCALE[1] / 2, 0, 1.4]} />
    </group>
  )
}

/**
 * 工作燈：跟著鏡頭的聚光燈，從鏡頭右上方照向畫面中心（OrbitControls 的 target）。
 * 離得遠（> 2.4 m）完全不亮；越靠近越亮，照進引擎室深處，像技師拿手電筒。
 * 強度乘上距離平方，所以照到東西上的亮度不會因為拉近而爆掉。
 */
const NEAR = 0.7, FAR = 2.4
export function WorkLight() {
  const light = useRef<THREE.SpotLight>(null)
  const target = useMemo(() => new THREE.Object3D(), [])
  const { camera, controls, scene } = useThree()
  useEffect(() => { scene.add(target); return () => { scene.remove(target) } }, [scene, target])
  const right = useMemo(() => new THREE.Vector3(), [])
  const up = useMemo(() => new THREE.Vector3(), [])
  useFrame(() => {
    const l = light.current
    const c = controls as unknown as { target?: THREE.Vector3 } | null
    if (!l || !c?.target) return
    const dist = camera.position.distanceTo(c.target)
    const k = THREE.MathUtils.clamp((FAR - dist) / (FAR - NEAR), 0, 1)
    // E1：燈一直在場景裡（visible 不切換），遠的時候強度 0。切換 visible 會改變場景的燈數，
    // three 會讓所有材質重新編譯著色器（E0 實測第一次拉近 +17 支，會頓一下）。
    l.intensity = k * k * 3.2 * dist * dist
    if (k <= 0.001) return
    right.setFromMatrixColumn(camera.matrixWorld, 0)
    up.setFromMatrixColumn(camera.matrixWorld, 1)
    l.position.copy(camera.position).addScaledVector(right, 0.12).addScaledVector(up, 0.1)
    target.position.copy(c.target)
    l.target = target
  })
  return <spotLight ref={light} angle={0.5} penumbra={0.85} decay={2} distance={0} color="#fff4e6" castShadow={false} />
}

/** R3 車漆：選單換顏色時直接改場景裡所有車漆材質（之後新載入的零件也會用新顏色） */
export function PaintSync() {
  const paint = useAppStore(s => s.paint)
  const scene = useThree(s => s.scene)
  applyPaint(paint)   // 先設好，之後才產生的零件就會是這個顏色（放在零件之前渲染）
  useEffect(() => { applyPaint(paint, scene) }, [paint, scene])
  return null
}
