// Headless adapter for the locked Three.js GLTFExporter. Run trusted modelling
// scripts only. The caller snapshots this file alongside build.mjs and params.json.
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { crc32, deflateSync } from 'node:zlib';

const packageDir = join(process.argv[2], 'web', 'node_modules', 'three');
const THREE = await import(pathToFileURL(join(packageDir, 'build/three.module.js')));
const addon = name => import(pathToFileURL(join(packageDir, 'examples/jsm', name)));
const { GLTFExporter } = await addon('exporters/GLTFExporter.js');

// Binary export uses FileReader asynchronously, even for scenes without maps.
globalThis.FileReader = class {
  async readAsArrayBuffer(blob) {
    this.result = await blob.arrayBuffer();
    this.onloadend();
  }
};

// The DataTexture path only puts RGBA bytes into a canvas and saves a PNG.
// Each scanline starts with filter 0. Preserve the top row and the alpha channel.
function chunk(type, bytes) {
  const data = Buffer.concat([Buffer.from(type), bytes]);
  const out = Buffer.alloc(data.length + 8);
  out.writeUInt32BE(bytes.length);
  data.copy(out, 4);
  out.writeUInt32BE(crc32(data), 4 + data.length);
  return out;
}

globalThis.ImageData = class {
  constructor(data, width, height) {
    Object.assign(this, { data, width, height });
  }
};

globalThis.OffscreenCanvas = class {
  getContext() {
    return { putImageData: image => { this.image = image; } };
  }

  async convertToBlob({ type }) {
    if (type !== 'image/png') throw new Error('Use PNG for embedded DataTexture images.');
    const { data, width, height } = this.image;
    const header = Buffer.alloc(13);
    header.writeUInt32BE(width);
    header.writeUInt32BE(height, 4);
    header.set([8, 6], 8); // 8-bit RGBA
    const stride = 4 * width;
    const rows = Buffer.alloc((stride + 1) * height);
    for (let y = 0; y < height; ++y) {
      rows.set(data.subarray(y * stride, (y + 1) * stride), y * (stride + 1) + 1);
    }
    return new Blob([
      Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10),
      chunk('IHDR', header), chunk('IDAT', deflateSync(rows)), chunk('IEND', Buffer.alloc(0))
    ], { type });
  }
};

function checkMaterial(material, geometry) {
  if (!material?.isMeshStandardMaterial || material.isMeshPhysicalMaterial ||
      material.onBeforeCompile !== THREE.Material.prototype.onBeforeCompile) {
    throw new Error('Use MeshStandardMaterial without custom shaders.');
  }
  if (material.metalnessMap !== material.roughnessMap) {
    throw new Error('Use one packed DataTexture for both roughness (G) and metalness (B).');
  }
  for (const [slot, texture] of Object.entries(material)) {
    if (!texture?.isTexture) continue;
    const { data, width, height } = texture.image ?? {};
    if (!texture.isDataTexture || texture.format !== THREE.RGBAFormat || texture.type !== THREE.UnsignedByteType ||
        texture.flipY || !(data instanceof Uint8Array) || data.length !== 4 * width * height ||
        !Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1) {
      throw new Error(slot + ': use an RGBA Uint8Array DataTexture with flipY=false.');
    }
    if (!geometry.hasAttribute(texture.channel ? 'uv' + texture.channel : 'uv')) {
      throw new Error(slot + ': missing UVs for the requested texture channel.');
    }
    if (['map', 'emissiveMap'].includes(slot) && texture.colorSpace !== THREE.SRGBColorSpace) {
      throw new Error(slot + ': set colorSpace to THREE.SRGBColorSpace for colour maps.');
    }
    if (['alphaMap', 'bumpMap', 'displacementMap', 'envMap', 'lightMap'].includes(slot)) {
      throw new Error(slot + ': bake relief into geometry or a normal map and opacity into map alpha.');
    }
  }
}

function checkTriangles(geometry, material, name) {
  const { attributes, index, drawRange } = geometry;
  const count = attributes.position?.count;
  const total = index?.count ?? count;
  if (!count || attributes.position.itemSize !== 3 || !total || total % 3 ||
      index?.array.some(i => !Number.isInteger(i) || i < 0 || i >= count)) {
    throw new Error('Invalid triangles: ' + name);
  }
  // GLTFExporter reads the whole buffer, even if only a prefix is drawn.
  if (drawRange.start !== 0 || drawRange.count < total) {
    throw new Error('Trim geometry to its active drawRange before export: ' + name);
  }
  for (const [key, attr] of Object.entries(attributes)) {
    if (attr.count !== count || !attr.array.every(Number.isFinite)) {
      throw new Error('Invalid ' + key + ' values: ' + name);
    }
  }
  if (!Array.isArray(material)) return checkMaterial(material, geometry);
  // Missing or partial groups silently drop faces in a multi-material export.
  let covered = 0;
  for (const group of [...geometry.groups].sort((a, b) => a.start - b.start)) {
    if (group.start !== covered || group.count <= 0 || group.count % 3 || !material[group.materialIndex]) {
      throw new Error('Invalid material group: ' + name);
    }
    checkMaterial(material[group.materialIndex], geometry);
    covered += group.count;
  }
  if (covered !== total) throw new Error('Material groups must cover every triangle: ' + name);
}

const file = name => new URL(name, import.meta.url);
const params = JSON.parse(readFileSync(file('params.json'), 'utf8').replace(/^\uFEFF/, ''));
const { default: build } = await import('./build.mjs');
const scene = await build({ THREE, params, addon });
if (!scene?.isScene) throw new Error('build({ THREE, params, addon }) must return a THREE.Scene.');
scene.updateMatrixWorld(true);
// glTF scenes only contain root nodes. The scene itself has no transform.
if (!scene.matrix.equals(new THREE.Matrix4())) {
  throw new Error('Apply positioning and scale to a child Group. A Scene transform is lost in glTF.');
}
let meshes = 0;
scene.traverseVisible(object => {
  if (!object.matrixWorld.elements.every(Number.isFinite)) throw new Error('Non-finite transform: ' + object.name);
  if (object.isCamera || object.isLight) throw new Error('Remove cameras and lights: ' + object.name);
  if (object.isInstancedMesh || object.isBatchedMesh || object.isSkinnedMesh ||
      object.isLine || object.isPoints || object.isSprite) {
    throw new Error('Use ordinary static triangle meshes: ' + object.name);
  }
  if (!object.isMesh) return;
  ++meshes;
  checkTriangles(object.geometry, object.material, object.name);
});
if (!meshes) throw new Error('The scene has no visible meshes.');
const glb = await new GLTFExporter().parseAsync(scene, { binary: true });
writeFileSync(file('asset.glb'), new Uint8Array(glb));
const { version } = JSON.parse(readFileSync(join(packageDir, 'package.json'), 'utf8'));
writeFileSync(file('author.json'), JSON.stringify({
  author: 'three', three_version: version, node_version: process.versions.node, meshes
}, null, 2) + '\n');
console.log('LOG Three.js ' + version + ', ' + meshes + ' visible meshes.');
