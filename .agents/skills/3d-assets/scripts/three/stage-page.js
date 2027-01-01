// The part of the stage that runs in the browser: build or load the pieces, look at them, export them, look again.
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'

const V = THREE.Vector3, loader = new GLTFLoader(), round = (x, n = 3) => +x.toFixed(n)
const MAPS = ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap', 'alphaMap']

async function texture(url, srgb) {
  const made = await new THREE.TextureLoader().loadAsync(url)
  made.wrapS = made.wrapT = THREE.RepeatWrapping
  made.anisotropy = 8
  if (srgb) made.colorSpace = THREE.SRGBColorSpace
  if (/\.jpe?g$/i.test(url)) made.userData.mimeType = 'image/jpeg'  // Otherwise the exporter stores a large PNG.
  return made
}

async function material(name, given) {
  const { files = {}, ...plain } = given, made = new THREE.MeshStandardMaterial({ name, ...plain })
  for (const [slot, url] of Object.entries(files)) made[slot] = await texture(url, slot === 'map' || slot === 'emissiveMap')
  // One packed picture for both survives the export as it is. Without metal the second use changes nothing.
  if (made.roughnessMap && !made.metalnessMap && made.metalness === 0) made.metalnessMap = made.roughnessMap
  return made
}

// A GLB cannot say how finely its pictures are filtered from the side; the game sets that. Here it is the same for all.
async function load(source) {
  const { scene } = typeof source === 'string' ? await loader.loadAsync(source) : await loader.parseAsync(source, '')
  scene.traverse(o => { if (o.isMesh) for (const m of [o.material].flat()) for (const slot of MAPS) if (m[slot]) m[slot].anisotropy = 8 })
  return scene
}

/** A copy whose relief points the same way in the GLB. Three.js reads the green of a normal map along +v and glTF along -v;
 *  the exporter turns the picture over but leaves the green, so bumps would become dents. Turning v as well sets it right. */
function forGltf(object) {
  const copy = object.clone(), geometries = new Map(), materials = new Map(), textures = new Map()
  const once = (known, key, make) => { if (!known.has(key)) known.set(key, make()); return known.get(key) }
  copy.traverse(o => {
    if (!o.isMesh || ![o.material].flat().some(m => m.normalMap && m.normalScale.y > 0)) return
    o.geometry = once(geometries, o.geometry, () => {
      const g = o.geometry.clone()
      for (const name of ['uv', 'uv1', 'uv2', 'uv3']) { const uv = g.attributes[name]; if (uv) for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i)) }
      return g
    })
    const turned = m => once(materials, m, () => {
      const made = m.clone()
      if (m.normalMap && m.normalScale.y < 0) throw new Error(`${o.name}: its normal maps follow two conventions`)
      for (const slot of MAPS) if (m[slot]) made[slot] = once(textures, m[slot], () => {
        const t = m[slot]
        if (t.repeat.x !== 1 || t.repeat.y !== 1 || t.offset.x || t.offset.y || t.rotation) throw new Error(`${o.name}: scale the UVs instead of texture.repeat, offset or rotation`)
        const other = t.clone()
        other.flipY = !t.flipY
        other.userData = { ...t.userData }
        return other
      })
      return made
    })
    o.material = Array.isArray(o.material) ? o.material.map(turned) : turned(o.material)
  })
  return copy
}

const box = object => { object.updateWorldMatrix(true, true); return new THREE.Box3().setFromObject(object, true) }

function measure(object) {
  const size = box(object), dimensions = size.getSize(new V()), textures = new Map(), warnings = new Set()
  let triangles = 0, draw_calls = 0, meshes = 0
  object.traverse(o => {
    if (o.isLight || o.isCamera) warnings.add(`${o.name || o.type}: lights and cameras do not belong in a piece`)
    if (!o.isMesh) return
    meshes++
    const g = o.geometry, used = [o.material].flat(), { position, uv, color } = g.attributes, count = g.index?.count ?? position.count
    triangles += (count / 3) * (o.isInstancedMesh ? o.count : 1)
    draw_calls += Array.isArray(o.material) ? g.groups.length : 1
    if (!position.array.every(Number.isFinite)) warnings.add(`${o.name}: a position is not a number`)
    for (const m of used) {
      if (color && !m.vertexColors) warnings.add(`${o.name}: has shade and dirt as vertex colours, but material ${m.name} ignores them; set vertexColors`)
      if (!color && m.vertexColors) warnings.add(`${o.name}: material ${m.name} expects vertex colours and will look black`)
      if (!m.isMeshStandardMaterial && !m.isMeshBasicMaterial) warnings.add(`${o.name}: ${m.type} does not survive the GLB export`)
      if (m.onBeforeCompile !== THREE.Material.prototype.onBeforeCompile) warnings.add(`${o.name}: a changed shader does not survive the GLB export`)
      for (const slot of MAPS) if (m[slot]?.image) { textures.set(m[slot].source.uuid, [m[slot].image.width, m[slot].image.height]); if (!uv) warnings.add(`${o.name}: has pictures but no UVs`) }
    }
  })
  if (!meshes) warnings.add('no meshes')
  return { triangles: Math.round(triangles), meshes, draw_calls, size_m: dimensions.toArray().map(x => round(x)), lowest_y: round(size.min.y),
    pictures: [...textures.values()].map(x => x.join('x')), picture_memory_mb: round([...textures.values()].reduce((a, [w, h]) => a + w * h * 4 * 4 / 3, 0) / 1e6, 1), warnings: [...warnings] }
}

function daylight(scene, renderer, { ground = '#4f5236', sky = '#9aa7b4' } = {}) {
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  scene.background = new THREE.Color(sky)
  scene.add(new THREE.HemisphereLight(0xcfdcf0, 0x4b4a3c, 1.5))
  const around = new THREE.PMREMGenerator(renderer)  // Metal shows its surroundings and is black without any.
  scene.environment = around.fromScene(new RoomEnvironment(), 0.04).texture
  scene.environmentIntensity = 0.35
  around.dispose()
  const sun = new THREE.DirectionalLight(0xfff0d8, 3.2)
  sun.name = 'stage sun'
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.normalBias = 0.02
  scene.add(sun, sun.target)
  if (ground) {
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.MeshStandardMaterial({ color: ground, roughness: 1 }))
    floor.rotation.x = -Math.PI / 2
    floor.receiveShadow = true
    scene.add(floor)
  }
}

function aimSun(scene, all) {
  const sun = scene.getObjectByName('stage sun')
  if (!sun) return
  const middle = all.getCenter(new V()), reach = Math.max(2, all.getSize(new V()).length() / 2 + 1)
  sun.target.position.copy(middle)
  sun.position.copy(middle).add(new V(-3.2, 5, 4.2).normalize().multiplyScalar(reach * 3))
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 0.1, far: reach * 6 })
  sun.shadow.camera.updateProjectionMatrix()
}

const camera = (at, look, fov, aspect) => { const c = new THREE.PerspectiveCamera(fov, aspect, 0.05, 1000); c.position.set(...at); c.lookAt(...look); return c }
// Files go to the local server one by one instead of in one huge answer.
const keep = async (name, data) => { const answer = await fetch(`./out/${name}`, { method: 'PUT', body: data }); if (!answer.ok) throw new Error(`could not store ${name}`) }
const png = (name, canvas) => new Promise(done => canvas.toBlob(done, 'image/png')).then(data => keep(`${name}.png`, data))
function pixels(canvas) { const c = new OffscreenCanvas(canvas.width, canvas.height).getContext('2d', { willReadFrequently: true }); c.drawImage(canvas, 0, 0); return c.getImageData(0, 0, canvas.width, canvas.height).data }

window.stage = async spec => {
  const report = { three: THREE.REVISION, pieces: {}, views: {}, errors: [] }
  const canvas = document.body.appendChild(document.createElement('canvas')), renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true })
  renderer.shadowMap.enabled = true
  renderer.setPixelRatio(1)
  const look = spec.look && await import(spec.look.url)
  const fresh = async options => { const scene = new THREE.Scene(); if (look) await look[spec.look.export]({ THREE, scene, renderer }); else daylight(scene, renderer, options); return scene }
  const materials = {}
  for (const [name, given] of Object.entries(spec.materials)) materials[name] = await material(name, given)
  const built = {}
  for (const piece of spec.pieces) {
    try {
      const began = performance.now()
      let object
      if (piece.glb) object = await load(piece.glb)
      else {
        const make = (await import(piece.module))[piece.export], start = performance.now()
        if (typeof make !== 'function') throw new Error(`the module has no exported function ${piece.export}`)
        object = await make(piece.params, materials)
        if (!object?.isObject3D) throw new Error(`${piece.export} must return an Object3D, for example a Mesh`)
        piece.build_ms = round(performance.now() - start, 1)
      }
      object.name = piece.name
      if (piece.height) {  // A raw generated model: put it on the floor at its height.
        const size = box(object), scale = piece.height / (size.max.y - size.min.y), middle = size.getCenter(new V()), holder = new THREE.Group()
        object.scale.multiplyScalar(scale)
        object.position.set(-middle.x * scale, -size.min.y * scale, -middle.z * scale)
        object = holder.add(object)
        object.name = piece.name
      }
      built[piece.name] = object
      report.pieces[piece.name] = { ...(piece.glb ? { load_ms: round(performance.now() - began, 1) } : { params: piece.params, build_ms: piece.build_ms }), ...measure(object) }
    } catch (error) { report.errors.push(`${piece.name}: ${error.message}`) }
  }
  const shown = spec.pieces.filter(piece => built[piece.name])
  if (!shown.length) return report
  const assemble = async source => {
    const scene = await fresh(spec.light), all = new THREE.Group()
    for (const piece of shown) for (const [x, y, z, turn = 0] of piece.places) {
      const copy = source[piece.name].clone()
      const holder = new THREE.Group().add(copy)
      holder.position.set(x, y, z)
      holder.rotation.y = THREE.MathUtils.degToRad(turn)
      holder.traverse(o => { if (o.isMesh) o.castShadow = o.receiveShadow = true })
      all.add(holder)
    }
    scene.add(all)
    aimSun(scene, box(all))
    return [scene, box(all)]
  }
  const [width, height] = spec.size, [scene, all] = await assemble(built), middle = all.getCenter(new V()).toArray(), far = all.getSize(new V()).length()
  const views = Object.keys(spec.views).length ? spec.views : { overview: { at: [middle[0] + far * 0.35, middle[1] + far * 0.45, middle[2] + far * 1.05], look: middle, fov: 38 } }
  const shoot = (from, view) => { renderer.setSize(width, height); renderer.render(from, camera(view.at, view.look, view.fov ?? 40, width / height)) }
  const before = {}
  for (const [name, view] of Object.entries(views)) {
    shoot(scene, view)
    await png(name, canvas)
    before[name] = pixels(canvas)
    report.views[name] = { draw_calls: renderer.info.render.calls, triangles: renderer.info.render.triangles }
  }
  // Every piece alone from four sides: gaps, missing backs and floating parts hide in the common scene.
  for (const piece of shown) {
    const alone = await fresh({ ...spec.light, sky: '#b9c0c7' }), object = built[piece.name].clone()
    object.traverse(o => { if (o.isMesh) o.castShadow = o.receiveShadow = true })
    alone.add(object)
    const size = box(object), at = size.getCenter(new V()), reach = size.getSize(new V()).length() * 1.05, tile = [640, 440]
    aimSun(alone, size)
    renderer.setSize(tile[0] * 2, tile[1] * 2)
    renderer.setScissorTest(true)
    ;[[0.15, 0.25, 1.4], [-0.15, 0.25, -1.4], [0.95, 0.7, 0.95], [0.02, 1.5, 0.35]].forEach((way, i) => {
      const corner = [(i % 2) * tile[0], i < 2 ? tile[1] : 0, ...tile]
      renderer.setViewport(...corner)
      renderer.setScissor(...corner)
      renderer.render(alone, camera(at.clone().addScaledVector(new V(...way), reach).toArray(), at.toArray(), 34, tile[0] / tile[1]))
    })
    await png(`piece-${piece.name}`, canvas)
    renderer.setScissorTest(false)
    renderer.setViewport(0, 0, width, height)
  }
  // The GLB is what gets delivered, so look at it instead of trusting the exporter.
  const made = shown.filter(piece => piece.module)
  if (spec.glb !== false && made.length) {
    const again = { ...built }, sets = spec.glb ? { [spec.glb]: made } : Object.fromEntries(made.map(piece => [piece.name, [piece]]))
    for (const [name, pieces] of Object.entries(sets)) {
      try {
        const root = new THREE.Scene(), all = new THREE.Group()
        for (const piece of pieces) all.add(built[piece.name])  // Together, so that they share their pictures.
        root.add(...forGltf(all).children)
        const glb = new Uint8Array(await new GLTFExporter().parseAsync(root, { binary: true }))
        await keep(`${name}.glb`, glb)
        const loaded = await load(glb.buffer)
        for (const piece of pieces) again[piece.name] = loaded.getObjectByName(piece.name.replace(/\s/g, '_')) ?? loaded
        ;(report.glb ??= {})[`${name}.glb`] = { bytes: glb.length, pieces: pieces.map(piece => piece.name), ...measure(loaded) }
      } catch (error) { report.errors.push(`${name}.glb: ${error.message}`) }
    }
    const [second] = await assemble(again)
    for (const [name, view] of Object.entries(views)) {
      shoot(second, view)
      const now = pixels(canvas), old = before[name]
      let changed = 0
      for (let i = 0; i < now.length; i += 4) if (Math.max(Math.abs(now[i] - old[i]), Math.abs(now[i + 1] - old[i + 1]), Math.abs(now[i + 2] - old[i + 2])) > 16) changed++
      report.views[name].changed_by_glb_percent = round(changed / (now.length / 4) * 100, 2)
      if (changed / (now.length / 4) > 0.01) { report.errors.push(`${name}: the exported GLB looks different; compare ${name}.png with ${name}-glb.png`); await png(`${name}-glb`, canvas) }
    }
  }
  return report
}
window.stageReady = true
