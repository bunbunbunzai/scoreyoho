// 3D の選手モデルの見本（隠しページ /lab/player/）。/3d/player.glb を読み、動き（idle・run・dribble・shoot・pass）と
// ユニフォームの色（青・橙）を切り替えて確かめる。
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const box = document.querySelector(".lab-view");
const msg = document.querySelector(".lab-msg");
const btns = document.querySelector(".lab-btns");

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
box.append(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color("#dfe7ef");
scene.fog = new THREE.Fog("#dfe7ef", 12, 30);
const camera = new THREE.PerspectiveCamera(35, 1.6, 0.1, 100);
camera.position.set(2.1, 1.55, 3.1);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0.95, 0);
controls.enableDamping = true;

scene.add(new THREE.HemisphereLight(0xffffff, 0x8796a8, 1.3));
const sun = new THREE.DirectionalLight(0xffffff, 2.4);
sun.position.set(3, 7, 4);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
scene.add(sun);

// 床（コートの板）と、白い線を少し
const floor = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshStandardMaterial({ color: "#d8ae78", roughness: 0.65 }));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);
const lineMat = new THREE.MeshBasicMaterial({ color: "#ffffff" });
const ring = new THREE.Mesh(new THREE.RingGeometry(1.75, 1.8, 64), lineMat);
ring.rotation.x = -Math.PI / 2;
ring.position.set(0, 0.002, -2.5);
scene.add(ring);

function resize() {
  const w = box.clientWidth || 600, h = Math.round(w * 0.62);
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
resize();

const timer = new THREE.Timer();
let mixer = null;
const actions = {};
const uniforms = [];

function button(label, onClick) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  b.addEventListener("click", onClick);
  btns.append(b);
  return b;
}

function play(name) {
  Object.values(actions).forEach((a) => a.stop());
  const a = actions[name];
  if (!a) return;
  a.reset();
  a.setLoop(THREE.LoopRepeat, Infinity);
  a.play();
}

new GLTFLoader().load("/3d/player.glb", (gltf) => {
  const model = gltf.scene;
  model.traverse((o) => {
    if (o.isMesh || o.isSkinnedMesh) {
      o.castShadow = true;
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      mats.forEach((m) => { if (m && m.name === "Uniform" && !uniforms.includes(m)) uniforms.push(m); });
    }
  });
  scene.add(model);
  mixer = new THREE.AnimationMixer(model);
  gltf.animations.forEach((clip) => { actions[clip.name] = mixer.clipAction(clip); });
  ["idle", "run", "dribble", "shoot", "pass"].forEach((n) => { if (actions[n]) button(n, () => play(n)); });
  button("ユニフォーム：青", () => uniforms.forEach((m) => m.color.set("#0b5cad")));
  button("ユニフォーム：橙", () => uniforms.forEach((m) => m.color.set("#f26b1d")));
  play("idle");
  msg.textContent = "動き：" + Object.keys(actions).join("・") + "。ドラッグで回して見られる。";
}, undefined, () => {
  msg.textContent = "選手のモデルは準備中。";
});

renderer.setAnimationLoop(() => {
  timer.update();
  const dt = timer.getDelta();
  if (mixer) mixer.update(dt);
  controls.update();
  renderer.render(scene, camera);
});
