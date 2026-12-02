import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const q = new URLSearchParams(location.search);
const modelUrl = q.get('model') || './models/chest.glb';
const views = (q.get('views') || 'three_quarter,front,right,top').split(',');
const cols = Number(q.get('cols') || (views.length > 1 ? 2 : 1));
const tile = Number(q.get('tile') || 760);
const bg = q.get('bg') || 'dark';
const showFloor = q.get('floor') !== '0';

const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.debug.checkShaderErrors = true;

const rows = Math.ceil(views.length / cols);
const W = tile * cols, H = tile * rows;
renderer.setSize(W, H, false);
canvas.style.width = W + 'px';
canvas.style.height = H + 'px';

const scene = new THREE.Scene();
scene.background = new THREE.Color(bg === 'light' ? 0xdfe6ee : 0x141821);

const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;

const key = new THREE.DirectionalLight(0xfff4e6, 3.1);
key.position.set(3.2, 5.0, 2.4);
key.castShadow = true;
key.shadow.mapSize.set(1024, 1024);
key.shadow.bias = -0.0008;
scene.add(key);

const fill = new THREE.DirectionalLight(0x9fc0ff, 0.9);
fill.position.set(-3.5, 2.2, 1.6);
scene.add(fill);

const rim = new THREE.DirectionalLight(0xffffff, 1.4);
rim.position.set(-1.0, 2.4, -4.0);
scene.add(rim);

// 可选：一盏暖色点光（篝火/魔法光源），?warm=x,y,z
const warmQ = q.get('warm');
if (warmQ) {
  const [wx, wy, wz] = warmQ.split(',').map(Number);
  const warm = new THREE.PointLight(0xff8a3c, 14, 14, 2);
  warm.position.set(wx, wy, wz);
  scene.add(warm);
}

let ground = null;
if (showFloor) {
  ground = new THREE.Mesh(
    new THREE.CircleGeometry(50, 64),
    new THREE.MeshStandardMaterial({ color: bg === 'light' ? 0xc7d2de : 0x232a35, roughness: 0.92, metalness: 0.0 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);
}

// 视角方向 = 从目标指向相机（Y-up：y>0 表示机位高于目标）
const dirs = {
  front: [0, 0.18, 1],
  back: [0, 0.18, -1],
  left: [-1, 0.18, 0],
  right: [1, 0.18, 0],
  top: [0.001, 1, 0.001],
  three_quarter: [1, 0.52, 1],
  hero: [0.75, 0.38, 1],
};

new GLTFLoader().load(modelUrl, (gltf) => {
  const root = gltf.scene;
  root.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = true;
      o.receiveShadow = true;
      const m = o.material;
      if (m && m.map) m.map.colorSpace = THREE.SRGBColorSpace;
    }
  });
  scene.add(root);

  const box = new THREE.Box3().setFromObject(root);
  const center = box.getCenter(new THREE.Vector3());
  const boxRadius = box.getSize(new THREE.Vector3()).length() * 0.5;

  // 可选：手动指定取景中心与距离（大场景里聚焦局部，避免把整块地面塞进画面）
  const focusQ = q.get('focus');
  const distQ = Number(q.get('dist') || 0);
  const focus = focusQ ? new THREE.Vector3(...focusQ.split(',').map(Number)) : center;

  if (ground) ground.position.y = box.min.y - 0.001;

  const fov = 32;
  const cameras = [];
  for (const v of views) {
    const d = dirs[v] || dirs.three_quarter;
    const dir = new THREE.Vector3(...d).normalize();
    const cam = new THREE.PerspectiveCamera(fov, 1, 0.05, 2000);
    const dist = distQ || (boxRadius / Math.sin((fov / 2) * Math.PI / 180) * 1.02);
    cam.position.copy(focus).add(dir.multiplyScalar(dist));
    cam.lookAt(focus);
    cameras.push({ name: v, cam });
  }

  // 标签
  views.forEach((v, i) => {
    const el = document.createElement('div');
    el.className = 'lbl';
    el.textContent = v.replace('_', ' ');
    el.style.left = ((i % cols) * tile + 16) + 'px';
    el.style.top = (Math.floor(i / cols) * tile + 14) + 'px';
    document.body.appendChild(el);
  });

  let meshes = 0, tris = 0, mats = new Set();
  root.traverse((o) => {
    if (o.isMesh) {
      meshes++;
      const g = o.geometry;
      tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
      (Array.isArray(o.material) ? o.material : [o.material]).forEach((m) => mats.add(m.uuid));
    }
  });
  const clips = gltf.animations.map((a) => a.name).join(',') || 'none';
  const size = box.getSize(new THREE.Vector3());
  document.getElementById('meta').textContent =
    `${modelUrl.split('/').pop()}  meshes:${meshes}  tris:${Math.round(tris)}  materials:${mats.size}  clips:${clips}  bbox:${size.x.toFixed(2)}x${size.y.toFixed(2)}x${size.z.toFixed(2)}m`;

  // 四分屏渲染：用动画循环持续出帧。
  // 单次 render 会在贴图还没解码完时截到空白图（实测过），循环可自愈。
  const drawSheets = () => {
    renderer.setScissorTest(true);
    cameras.forEach(({ cam }, i) => {
      const x = (i % cols) * tile;
      const y = H - (Math.floor(i / cols) + 1) * tile;
      renderer.setViewport(x, y, tile, tile);
      renderer.setScissor(x, y, tile, tile);
      cam.aspect = 1;
      cam.updateProjectionMatrix();
      renderer.render(scene, cam);
    });
  };
  renderer.setAnimationLoop(drawSheets);

  window.__ready = true;
  console.log('SHEET_READY', JSON.stringify({ meshes, tris: Math.round(tris), clips: gltf.animations.length }));
}, undefined, (e) => {
  document.getElementById('meta').textContent = 'LOAD_FAILED ' + (e && e.message);
  console.error('LOAD_FAILED', e);
});
