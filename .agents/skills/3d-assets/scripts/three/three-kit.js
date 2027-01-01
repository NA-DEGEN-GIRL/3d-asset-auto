// Worn stone, plaster and timber for pieces that numbers decide: walls, steps, kerbs, piers, fences.
// Needs only `three`. The same arguments always give the same result.
//
// It cannot cut recesses, join solids into one closed skin or reduce a finished mesh; Blender does that.
// Every function returns a BufferGeometry in metres, Y up. One geometry with one material is one draw call.
import { Box3, BoxGeometry, BufferAttribute, BufferGeometry, Vector3 } from 'three'
import { ImprovedNoise } from 'three/addons/math/ImprovedNoise.js'

const field = new ImprovedNoise(), CELL = 0.5
const REST = 0.035, RIM = 0.05  // Faces this close together count as touching; this far from the rim no broken corner shows them.
const noise = (p, scale, seed, add = 0) =>
  field.noise(p.x * scale + (seed % 89) * 1.37 + add, p.y * scale + 3.1 + (seed % 53) * 0.71, p.z * scale + 7.7 + add)

function positive(values) {
  for (const [name, value] of Object.entries(values)) {
    if (!(Number.isFinite(value) && value > 0)) throw new RangeError(`${name} must be a number above zero, not ${value}`)
  }
}

/** A repeatable random source. `between(a, b)` draws a number; any whole seed works, also 0. */
export function random(seed = 0) {
  let state = (Math.trunc(seed) ^ 0x9e3779b9) >>> 0
  const next = () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  return { next, between: (a, b) => a + (b - a) * next() }
}

/** Uneven widths between `low` and `high` that fill `length` exactly; at least one, whatever the length. */
export function widths(length, low, high, rng) {
  positive({ length, low, high })
  const row = Array.from({ length: Math.max(1, Math.round((2 * length) / (low + high))) }, () => rng.between(low, high))
  const sum = row.reduce((a, b) => a + b, 0)
  return row.map(width => (width * length) / sum)
}

/** A block of `size` [x, y, z] that stands on `at`. A `core` fills a wall behind its stones, so that no light falls
 *  through the joints: it stays plain, and has to be some centimetres smaller than the stones on every side that is seen. */
export function block(size, at = [0, 0, 0], { turn = 0, core = false } = {}) {
  positive({ width: size[0], height: size[1], depth: size[2] })
  return { size: new Vector3(...size), at: new Vector3(at[0], at[1] + size[1] / 2, at[2]), turn, core }
}

/** Blocks as worn stones: rounded, corners broken off, skin uneven, with a texture that covers `metres` laid on.
 *  Faces that lie inside the core or flat against a neighbour are left out.
 *  `cell` is the distance between points on flat faces: .1 to .14 from a game's distance, .06 close up. */
export function wornBlocks(blocks, { metres = 1.5, cell = 0.12, chip = 1, rough = 1, round = 0.016, seed = 0 } = {}) {
  positive({ metres, cell, round })
  const rng = random(seed), boxes = blocks.map(b => new Box3().setFromCenterAndSize(b.at, b.size))
  const v = new Vector3(), inner = new Vector3(), off = new Vector3(), low = new Vector3()
  return joined(blocks.map(({ size, at, turn, core }, own) => {
    const half = size.clone().multiplyScalar(0.5), edge = Math.min(round, half.x / 2, half.y / 2, half.z / 2)
    // One narrow ring of points along every edge, and wide cells between.
    const count = size.toArray().map(length => core ? 1 : Math.max(1, Math.round((length - 2 * edge) / cell)) + 2)
    const g = new BoxGeometry(size.x, size.y, size.z, ...count), p = g.attributes.position, uv = g.attributes.uv
    const place = (value, n, h) => {
      const k = Math.round(((value + h) / (2 * h)) * n)
      return k === 0 ? -h : k === n ? h : -h + edge + ((k - 1) / (n - 2)) * 2 * (h - edge)
    }
    const cuts = core ? [] : Array.from({ length: 7 }, () => {
      const corner = new Vector3(rng.next() < 0.5 ? -1 : 1, rng.next() < 0.35 ? -1 : 1, rng.next() < 0.5 ? -1 : 1)
      const way = new Vector3(corner.x * rng.between(0.25, 1), corner.y * rng.between(0.35, 1), corner.z * rng.between(0.25, 1)).normalize()
      return [way, way.dot(corner.multiply(half)) - chip * rng.between(0.006, Math.min(0.05, 0.3 * Math.min(size.x, size.y, size.z)))]
    })
    const cos = Math.cos(turn), sin = Math.sin(turn)
    low.copy(half).subScalar(edge)
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i)
      if (!core) {
        v.set(place(v.x, count[0], half.x), place(v.y, count[1], half.y), place(v.z, count[2], half.z))
        inner.set(Math.max(-low.x, Math.min(low.x, v.x)), Math.max(-low.y, Math.min(low.y, v.y)), Math.max(-low.z, Math.min(low.z, v.z)))
        off.copy(v).sub(inner)
        if (off.lengthSq() > 1e-12) v.copy(inner).addScaledVector(off.normalize(), edge)
        for (const [way, far] of cuts) v.addScaledVector(way, -Math.max(0, v.dot(way) - far))
        off.copy(v).divide(half).normalize()
        v.addScaledVector(off, rough * 0.009 * noise(inner.copy(v).add(at), 8, seed))
      }
      p.setXYZ(i, v.x * cos + v.z * sin + at.x, v.y + at.y, v.z * cos - v.x * sin + at.z)
    }
    // The six faces of the box decide the direction of the texture, so a broken corner does not tear it.
    for (const group of g.groups) {
      for (let k = group.start; k < group.start + group.count; k++) {
        const i = g.index.getX(k), [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)]
        const [s, t] = [[-z, y], [z, y], [x, -z], [x, z], [x, y], [-x, y]][group.materialIndex]
        uv.setXY(i, s / metres, t / metres)
      }
    }
    if (!core) {
      const index = g.index.array, kept = [], close = boxes[own].clone().expandByScalar(REST)
      const others = boxes.flatMap((box, i) => i !== own && box.intersectsBox(close) ? [{ box, core: blocks[i].core }] : [])
      for (const group of g.groups) {
        const axis = group.materialIndex >> 1, sign = group.materialIndex % 2 ? -1 : 1
        for (let k = group.start; k < group.start + group.count; k += 3) {
          const three = [index[k], index[k + 1], index[k + 2]]
          if (!others.some(other => three.every(i => hides(other, v.fromBufferAttribute(p, i), axis, sign)))) kept.push(...three)
        }
      }
      g.setIndex(kept)
    }
    g.clearGroups()
    return softNormals(g)
  }))
}

/** Whether a point of a stone is out of sight: in the core, or on a face that rests well within a neighbour's. */
function hides({ box, core }, point, axis, sign) {
  if (core) return box.containsPoint(point)
  return [0, 1, 2].every(i => {
    const value = point.getComponent(i) + (i === axis ? sign * REST : 0), rim = i === axis ? 0 : RIM
    return value > box.min.getComponent(i) + rim && value < box.max.getComponent(i) - rim
  })
}

/** Normals shared by all points at the same place, so that no edge between two sides of a stone shows. */
function softNormals(geometry) {
  const { position } = geometry.attributes, index = geometry.index.array, sums = new Map()
  const keys = Array.from({ length: position.count }, (_, i) =>
    `${Math.round(position.getX(i) * 1e4)},${Math.round(position.getY(i) * 1e4)},${Math.round(position.getZ(i) * 1e4)}`)
  const a = new Vector3(), b = new Vector3(), c = new Vector3()
  for (let k = 0; k < index.length; k += 3) {
    a.fromBufferAttribute(position, index[k])
    b.fromBufferAttribute(position, index[k + 1]).sub(a)
    c.fromBufferAttribute(position, index[k + 2]).sub(a)
    b.cross(c)
    for (let n = 0; n < 3; n++) {
      const key = keys[index[k + n]]
      if (!sums.has(key)) sums.set(key, new Vector3())
      sums.get(key).add(b)
    }
  }
  for (const sum of sums.values()) sum.normalize()
  const up = new Vector3(0, 1, 0)
  keys.forEach((key, i) => geometry.attributes.normal.setXYZ(i, ...(sums.get(key) ?? up)))
  return geometry
}

/** Several indexed geometries as one. It remembers the parts, which `weathered` needs for the shade between them. */
export function joined(geometries) {
  if (!geometries.length) throw new RangeError('joined needs at least one geometry')
  const names = ['position', 'normal', 'uv', 'color'].filter(name => geometries.every(g => g.attributes[name]))
  const out = new BufferGeometry(), index = [], parts = []
  let start = 0
  for (const g of geometries) {
    const count = g.attributes.position.count
    for (const i of g.index ? g.index.array : Array(count).keys()) index.push(i + start)
    for (const part of g.userData.parts ?? [{ start: 0, count }]) parts.push({ start: part.start + start, count: part.count })
    start += count
  }
  for (const name of names) {
    const size = geometries[0].attributes[name].itemSize, all = new Float32Array(start * size)
    let at = 0
    for (const g of geometries) { all.set(g.attributes[name].array, at); at += g.attributes[name].array.length }
    out.setAttribute(name, new BufferAttribute(all, size))
  }
  for (const g of geometries) g.dispose()
  out.setIndex(index)
  out.userData.parts = parts
  return out
}

/** Lay a repeating texture that covers `metres` on flat-sided geometry such as bars and planks. */
export function boxUv(geometry, metres = 1) {
  positive({ metres })
  const { position: p, normal: n } = geometry.attributes, uv = new Float32Array(p.count * 2)
  for (let i = 0; i < p.count; i++) {
    const [x, y, z] = [Math.abs(n.getX(i)), Math.abs(n.getY(i)), Math.abs(n.getZ(i))]
    uv.set(y > x && y > z ? [p.getX(i) / metres, p.getZ(i) / metres] : x > z ? [p.getZ(i) / metres, p.getY(i) / metres]
      : [p.getX(i) / metres, p.getY(i) / metres], i * 2)
  }
  geometry.setAttribute('uv', new BufferAttribute(uv, 2))
  return geometry
}

const WAYS = [[0, 1, 0], [0.7, 0.7, 0], [-0.7, 0.7, 0], [0, 0.7, 0.7], [0, 0.7, -0.7], [0.9, 0.3, 0.5], [-0.9, 0.3, 0.5],
  [0.9, 0.3, -0.5], [-0.9, 0.3, -0.5], [0.3, 0.1, 0.95], [-0.3, 0.1, -0.95], [0, -0.5, 0.85], [0, -0.5, -0.85]]
  .map(way => new Vector3(...way).normalize())

/** Shade between the parts, dirt near the ground at Y = 0 and moss where rain stays, as colours of the points.
 *  `tone` lets every stone differ a little in brightness and warmth.
 *  They only show in a material with `vertexColors: true`, where they multiply its colour and picture. */
export function weathered(geometry, { dirt = 1, moss = 0, tone = 0.12, seed = 0, reach = 0.35 } = {}) {
  positive({ reach })
  const rng = random(seed + 101)
  const { position: p, normal: n } = geometry.attributes, colours = new Float32Array(p.count * 3)
  const parts = geometry.userData.parts ?? [{ start: 0, count: p.count }]
  const at = new Vector3(), normal = new Vector3(), from = new Vector3()
  const boxes = parts.map(({ start, count }) => {
    const box = new Box3()
    for (let i = start; i < start + count; i++) box.expandByPoint(at.fromBufferAttribute(p, i))
    return box.expandByScalar(-0.012)  // A worn stone is smaller than the box around it.
  })
  // Only parts within reach can shade a point, so a long wall costs no more per metre than a short one.
  const near = new Map(), cell = value => Math.floor(value / CELL), key = (x, y, z) => `${x},${y},${z}`
  boxes.forEach((box, i) => {
    if (box.isEmpty()) return
    for (let x = cell(box.min.x - reach); x <= cell(box.max.x + reach); x++)
      for (let y = cell(box.min.y - reach); y <= cell(box.max.y + reach); y++)
        for (let z = cell(box.min.z - reach); z <= cell(box.max.z + reach); z++) {
          if (!near.has(key(x, y, z))) near.set(key(x, y, z), [])
          near.get(key(x, y, z)).push(i)
        }
  })
  parts.forEach(({ start, count }, own) => {
    const bright = 1 - tone * rng.next(), warm = tone * rng.between(-0.3, 0.3)
    for (let i = start; i < start + count; i++) {
      at.fromBufferAttribute(p, i)
      normal.fromBufferAttribute(n, i)
      from.copy(at).addScaledVector(normal, 0.012)
      const around = near.get(key(cell(at.x), cell(at.y), cell(at.z))) ?? []
      let seen = 0, hidden = 0
      for (const way of WAYS) {
        const share = way.dot(normal)
        if (share < 0.05) continue
        seen += share
        let free = way.y < 0 ? Math.min(reach, Math.max(0, from.y) / -way.y) : reach  // The ground shades too.
        for (const other of around) if (other !== own) free = Math.min(free, distance(boxes[other], from, way))
        hidden += share * (1 - free / reach)
      }
      const shade = 1 - 0.75 * Math.min(1, (hidden / Math.max(seen, 1e-6)) * 1.2)
      const foot = Math.max(0, 1 - at.y / 0.38) * (0.6 + 0.5 * noise(at, 6.5, seed))
      const value = Math.min(1, Math.max(0, bright * shade * (0.93 + 0.14 * noise(at, 1.7, seed)) * (1 - 0.4 * Math.min(1, dirt) * Math.max(0, foot))))
      const wet = Math.max(0, normal.y) ** 1.5 * 0.85 + Math.max(0, 1 - at.y / 0.5) * 0.55 + noise(at, 1.9, seed, 5) * 0.9 + noise(at, 7, seed, 9) * 0.5 - 0.5
      const green = Math.min(1, Math.max(0, moss)) * Math.min(1, Math.max(0, wet * 1.9))
      colours.set([Math.min(1, value * (1 + warm)) * (1 - 0.64 * green), value * (1 - 0.4 * green), Math.min(1, value * (1 - warm)) * (1 - 0.83 * green)], i * 3)
    }
  })
  geometry.setAttribute('color', new BufferAttribute(colours, 3))
  return geometry
}

/** How far a ray runs before it meets the box: 0 from inside, Infinity when it misses. */
function distance(box, from, way) {
  let enter = 0, leave = Infinity
  for (const axis of ['x', 'y', 'z']) {
    if (Math.abs(way[axis]) < 1e-9) {
      if (from[axis] < box.min[axis] || from[axis] > box.max[axis]) return Infinity
      continue
    }
    const a = (box.min[axis] - from[axis]) / way[axis], b = (box.max[axis] - from[axis]) / way[axis]
    enter = Math.max(enter, Math.min(a, b))
    leave = Math.min(leave, Math.max(a, b))
  }
  return enter <= leave ? enter : Infinity
}
