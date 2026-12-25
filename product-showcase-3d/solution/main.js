/**
 * AURA Mini 3D 产品展示 · 场景与交互入口。
 * 所有可调参数来自 ./config.js；纯函数口径来自 ./logic.js。
 * 关键状态通过 window.__showcase 暴露，供 rubric 定量复核：
 *   window.__showcase.state()    → 材质 / 光照 / 布局 / 相机 / 材质 slot 名
 *   window.__showcase.snapshot() → 旋转延迟中位数 / 帧 P95 / 错误率 / 是否达标
 */
import * as THREE from 'three';
import { OrbitControls } from './vendor/addons/controls/OrbitControls.js';
import { GLTFLoader } from './vendor/addons/loaders/GLTFLoader.js';
import { CONFIG } from './config.js';
import {
  isAbnormalFrame,
  isCompactLayout,
  resolveMaterial,
  resolveRuntimeOverrides,
  shouldDisableAutoRotate,
  summarizePerformance,
} from './logic.js';

const embedded = globalThis.__SHOWCASE_EMBEDDED__ || null;
const moduleUrl = (import.meta && import.meta.url) || (globalThis.location ? globalThis.location.href : '');
const assetBase = embedded ? '' : new URL('../assets/', moduleUrl).href;

function assetUrl(relPath) {
  if (embedded && embedded[relPath]) return embedded[relPath];
  if (embedded && embedded[`assets/${relPath}`]) return embedded[`assets/${relPath}`];
  return new URL(relPath, assetBase).href;
}

const canvas = document.getElementById('showcase-canvas');
const loadingEl = document.getElementById('loading');
const statusEl = document.getElementById('status-text');
const materialButtonsEl = document.getElementById('material-buttons');
const lightToggleEl = document.getElementById('light-toggle');
const lightToggleTextEl = document.getElementById('light-toggle-text');
const resetViewEl = document.getElementById('reset-view');
const telemetryRotateEl = document.getElementById('telemetry-rotate');
const telemetryP95El = document.getElementById('telemetry-p95');
const telemetryErrorEl = document.getElementById('telemetry-error');

const runtimeOverrides = resolveRuntimeOverrides(
  CONFIG,
  new URLSearchParams(globalThis.location ? globalThis.location.search : ''),
);

const state = {
  loaded: false,
  failed: false,
  lastError: null,
  materialId: null,
  lightOn: CONFIG.lighting.defaultOn,
  autoRotate: runtimeOverrides.autoRotate,
  reducedMotion: false,
  compact: false,
  meshMaterialNames: [],
};

const perf = {
  frames: [],
  dragLatencies: [],
  totalFrames: 0,
  abnormalFrames: 0,
  lastFrameTime: null,
  dragging: false,
  pendingPointerTime: null,
};

let renderer = null;
let scene = null;
let camera = null;
let controls = null;
let product = null;
let keyLight = null;
let motionQuery = null;
const textureCache = new Map();

function formatLatency(value) {
  if (value === null || value === undefined) return '—';
  return `${value.toFixed(CONFIG.performance.latencyDecimals)} ms`;
}

function formatPercent(value) {
  if (value === null || value === undefined) return '—';
  return `${(value * CONFIG.performance.percentScale).toFixed(CONFIG.performance.percentDecimals)}%`;
}

function currentMaterial() {
  return resolveMaterial(CONFIG.materials.options, state.materialId, CONFIG.materials.defaultId);
}

function effectiveAutoRotate() {
  const disabled = shouldDisableAutoRotate(state.reducedMotion, CONFIG);
  return Boolean(state.autoRotate && !disabled);
}

function updateStatus() {
  if (!statusEl) return;
  if (state.failed) {
    statusEl.textContent = `加载失败：${state.lastError || 'unknown error'}`;
    return;
  }
  const option = currentMaterial();
  const parts = [
    `材质：${option ? option.label : '—'}`,
    `光照：${state.lightOn ? '开' : '关'}`,
    `自动旋转：${effectiveAutoRotate() ? '开' : '关'}`,
    `布局：${state.compact ? `紧凑 ≤${CONFIG.responsive.compactBreakpointPx}px` : '宽屏'}`,
  ];
  if (state.reducedMotion) parts.push('减少动态：已命中');
  statusEl.textContent = parts.join(' · ');
}

function updateMaterialButtons() {
  if (!materialButtonsEl) return;
  const buttons = materialButtonsEl.querySelectorAll('button[data-material]');
  for (const button of buttons) {
    const active = button.dataset.material === state.materialId;
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
  }
}

function textureFor(option) {
  if (textureCache.has(option.id)) return textureCache.get(option.id);
  const loader = new THREE.TextureLoader();
  const texture = loader.load(assetUrl(option.texture));
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  if (renderer) {
    texture.anisotropy = Math.min(CONFIG.renderer.maxAnisotropy, renderer.capabilities.getMaxAnisotropy());
  }
  textureCache.set(option.id, texture);
  return texture;
}

function applyMaterialToProduct(option) {
  if (!product) return;
  const texture = textureFor(option);
  product.traverse((obj) => {
    if (!obj.isMesh) return;
    const materials = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of materials) {
      if (!mat) continue;
      if (mat.name === 'body') {
        mat.map = texture;
        mat.color.set(option.bodyColor);
        mat.roughness = option.roughness;
        mat.metalness = option.metalness;
        mat.needsUpdate = true;
      } else if (mat.name === 'accent') {
        mat.color.set(option.accentColor);
        mat.roughness = option.accentRoughness;
        mat.metalness = option.accentMetalness;
        mat.needsUpdate = true;
      }
    }
  });
}

function selectMaterial(id) {
  const option = resolveMaterial(CONFIG.materials.options, id, CONFIG.materials.defaultId);
  if (!option) return null;
  state.materialId = option.id;
  applyMaterialToProduct(option);
  updateMaterialButtons();
  updateStatus();
  return option.id;
}

function setLight(on) {
  state.lightOn = Boolean(on);
  if (keyLight) keyLight.visible = state.lightOn;
  if (lightToggleEl) lightToggleEl.setAttribute('aria-pressed', state.lightOn ? 'true' : 'false');
  if (lightToggleTextEl) lightToggleTextEl.textContent = `主光：${state.lightOn ? '开' : '关'}`;
  updateStatus();
}

function applyReducedMotion(matches) {
  state.reducedMotion = Boolean(matches);
  if (globalThis.document && globalThis.document.body) {
    globalThis.document.body.classList.toggle('reduced-motion', state.reducedMotion);
  }
  if (controls) controls.autoRotate = effectiveAutoRotate();
  updateStatus();
}

function handleResize() {
  if (!renderer || !camera) return;
  const width = globalThis.innerWidth || (canvas ? canvas.clientWidth : 0);
  const height = globalThis.innerHeight || (canvas ? canvas.clientHeight : 0);
  if (!width || !height) return;
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
  renderer.setSize(width, height, false);
  state.compact = isCompactLayout(width, CONFIG.responsive.compactBreakpointPx);
  if (globalThis.document && globalThis.document.body) {
    globalThis.document.body.classList.toggle('is-compact', state.compact);
    globalThis.document.body.dataset.layout = state.compact ? 'compact' : 'wide';
  }
  updateStatus();
}

function resetView() {
  if (!controls) return;
  controls.reset();
  controls.update();
}

function collectMaterialNames() {
  const names = [];
  if (!product) return names;
  product.traverse((obj) => {
    if (!obj.isMesh) return;
    const materials = Array.isArray(obj.material) ? obj.material : [obj.material];
    for (const mat of materials) {
      if (mat && mat.name && !names.includes(mat.name)) names.push(mat.name);
    }
  });
  return names;
}

function snapshot() {
  const summary = summarizePerformance({
    frameIntervals: perf.frames,
    dragLatencies: perf.dragLatencies,
    config: CONFIG,
    totalFrames: perf.totalFrames,
    abnormalFrames: perf.abnormalFrames,
  });
  return {
    ...summary,
    totalFrames: perf.totalFrames,
    abnormalFrames: perf.abnormalFrames,
    budgets: {
      rotateLatencyMedianMs: CONFIG.performance.rotateLatencyMedianBudgetMs,
      frameP95Ms: CONFIG.performance.frameP95BudgetMs,
      errorRate: CONFIG.performance.errorRateBudget,
    },
    state: getState(),
  };
}

function getState() {
  const offset = camera ? camera.position.clone().sub(controls ? controls.target : new THREE.Vector3()) : null;
  const option = currentMaterial();
  return {
    loaded: state.loaded,
    failed: state.failed,
    error: state.lastError,
    materialId: state.materialId,
    materialLabel: option ? option.label : null,
    lightOn: state.lightOn,
    keyLightVisible: keyLight ? keyLight.visible : null,
    autoRotate: controls ? controls.autoRotate : false,
    reducedMotion: state.reducedMotion,
    compact: state.compact,
    layout: state.compact ? 'compact' : 'wide',
    innerWidth: globalThis.innerWidth,
    breakpointPx: CONFIG.responsive.compactBreakpointPx,
    cameraDistance: offset ? offset.length() : null,
    azimuthRad: controls && typeof controls.getAzimuthalAngle === 'function' ? controls.getAzimuthalAngle() : null,
    polarRad: controls && typeof controls.getPolarAngle === 'function' ? controls.getPolarAngle() : null,
    minDistance: CONFIG.camera.minDistance,
    maxDistance: CONFIG.camera.maxDistance,
    meshMaterialNames: state.meshMaterialNames,
    webgl: Boolean(renderer),
  };
}

function updateTelemetry() {
  const summary = snapshot();
  if (telemetryRotateEl) telemetryRotateEl.textContent = formatLatency(summary.medianDragLatencyMs);
  if (telemetryP95El) telemetryP95El.textContent = formatLatency(summary.p95FrameMs);
  if (telemetryErrorEl) telemetryErrorEl.textContent = formatPercent(summary.errorRate);
}

function showFailure(message, error) {
  state.failed = true;
  state.lastError = String(message || (error && error.message) || 'unknown error');
  if (loadingEl) {
    loadingEl.hidden = false;
    loadingEl.textContent = `加载失败：${state.lastError}`;
    loadingEl.classList.add('is-error');
  }
  updateStatus();
}

function buildRenderer() {
  try {
    const instance = new THREE.WebGLRenderer({
      canvas,
      antialias: CONFIG.renderer.antialias,
    });
    instance.setPixelRatio(
      Math.min(globalThis.devicePixelRatio || 1, CONFIG.renderer.maxPixelRatio),
    );
    instance.outputColorSpace = THREE.SRGBColorSpace;
    instance.shadowMap.enabled = true;
    instance.shadowMap.type = THREE.PCFSoftShadowMap;
    instance.setClearColor(CONFIG.scene.background);
    return instance;
  } catch (error) {
    showFailure('WebGL 不可用，无法渲染 3D 场景', error);
    return null;
  }
}

function buildScene() {
  scene = new THREE.Scene();
  scene.background = new THREE.Color(CONFIG.scene.background);

  camera = new THREE.PerspectiveCamera(
    CONFIG.camera.fov,
    (globalThis.innerWidth || 1) / Math.max(globalThis.innerHeight || 1, 1),
    CONFIG.camera.near,
    CONFIG.camera.far,
  );
  camera.position.set(...CONFIG.camera.position);

  const ambient = new THREE.AmbientLight(CONFIG.lighting.ambientColor, CONFIG.lighting.ambientIntensity);
  scene.add(ambient);

  keyLight = new THREE.DirectionalLight(CONFIG.lighting.keyColor, CONFIG.lighting.keyIntensity);
  keyLight.position.set(...CONFIG.lighting.keyPosition);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(CONFIG.lighting.shadowMapSize, CONFIG.lighting.shadowMapSize);
  const bounds = CONFIG.lighting.shadowCameraBounds;
  keyLight.shadow.camera.left = -bounds;
  keyLight.shadow.camera.right = bounds;
  keyLight.shadow.camera.top = bounds;
  keyLight.shadow.camera.bottom = -bounds;
  keyLight.shadow.camera.near = CONFIG.lighting.shadowNear;
  keyLight.shadow.camera.far = CONFIG.lighting.shadowFar;
  keyLight.shadow.camera.updateProjectionMatrix();
  keyLight.shadow.bias = CONFIG.lighting.shadowBias;
  scene.add(keyLight);
  scene.add(keyLight.target);

  const fill = new THREE.DirectionalLight(CONFIG.lighting.fillColor, CONFIG.lighting.fillIntensity);
  fill.position.set(...CONFIG.lighting.fillPosition);
  scene.add(fill);

  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(CONFIG.ground.radius, CONFIG.ground.segments),
    new THREE.ShadowMaterial({ opacity: CONFIG.ground.shadowOpacity }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = CONFIG.ground.y;
  ground.receiveShadow = true;
  scene.add(ground);

  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = CONFIG.controls.dampingFactor;
  controls.enablePan = CONFIG.controls.enablePan;
  controls.rotateSpeed = CONFIG.controls.rotateSpeed;
  controls.zoomSpeed = CONFIG.controls.zoomSpeed;
  controls.minDistance = CONFIG.camera.minDistance;
  controls.maxDistance = CONFIG.camera.maxDistance;
  controls.autoRotateSpeed = CONFIG.controls.autoRotateSpeed;
  controls.target.set(...CONFIG.camera.target);
  controls.autoRotate = effectiveAutoRotate();
  controls.saveState();
  controls.update();
}

function buildMaterialButtons() {
  if (!materialButtonsEl) return;
  materialButtonsEl.textContent = '';
  for (const option of CONFIG.materials.options) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn material-btn';
    button.dataset.material = option.id;
    button.textContent = option.label;
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => selectMaterial(option.id));
    materialButtonsEl.appendChild(button);
  }
}

function bindEvents() {
  if (lightToggleEl) {
    lightToggleEl.addEventListener('click', () => setLight(!state.lightOn));
  }
  if (resetViewEl) {
    resetViewEl.addEventListener('click', () => resetView());
  }
  if (canvas) {
    canvas.addEventListener('pointerdown', () => {
      perf.dragging = true;
    });
    canvas.addEventListener('pointermove', () => {
      if (perf.dragging) perf.pendingPointerTime = performance.now();
    });
    globalThis.addEventListener('pointerup', () => {
      perf.dragging = false;
      perf.pendingPointerTime = null;
    });
    globalThis.addEventListener('pointercancel', () => {
      perf.dragging = false;
      perf.pendingPointerTime = null;
    });
  }
  globalThis.addEventListener('resize', handleResize);

  document.addEventListener('keydown', (event) => {
    const tag = event.target && event.target.tagName ? event.target.tagName.toUpperCase() : '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    const key = String(event.key || '').toLowerCase();
    if (key === CONFIG.keyboard.light) {
      setLight(!state.lightOn);
      return;
    }
    if (key === CONFIG.keyboard.reset) {
      resetView();
      return;
    }
    const index = CONFIG.keyboard.materialKeys.indexOf(key);
    if (index >= 0 && CONFIG.materials.options[index]) {
      selectMaterial(CONFIG.materials.options[index].id);
    }
  });

  motionQuery = globalThis.matchMedia ? globalThis.matchMedia(CONFIG.reducedMotion.query) : null;
  if (motionQuery) {
    const onChange = (event) => applyReducedMotion(event.matches);
    if (typeof motionQuery.addEventListener === 'function') {
      motionQuery.addEventListener('change', onChange);
    } else if (typeof motionQuery.addListener === 'function') {
      motionQuery.addListener(onChange);
    }
  }
}

function loadProduct() {
  const loader = new GLTFLoader();
  loader.load(
    assetUrl(CONFIG.product.model),
    (gltf) => {
      product = gltf.scene;
      product.traverse((obj) => {
        if (obj.isMesh) {
          obj.castShadow = true;
          obj.receiveShadow = true;
        }
      });
      scene.add(product);
      state.meshMaterialNames = collectMaterialNames();
      state.loaded = true;
      selectMaterial(state.materialId || CONFIG.materials.defaultId);
      if (loadingEl) loadingEl.hidden = true;
      if (globalThis.document && globalThis.document.body) {
        globalThis.document.body.classList.add('is-ready');
      }
      updateStatus();
    },
    undefined,
    (error) => showFailure('模型加载失败，请通过静态服务器打开页面', error),
  );
}

function tick(now) {
  const timestamp = Number.isFinite(now) ? now : performance.now();
  if (perf.lastFrameTime !== null) {
    const delta = timestamp - perf.lastFrameTime;
    perf.frames.push(delta);
    if (perf.frames.length > CONFIG.performance.frameSampleCount) perf.frames.shift();
    perf.totalFrames += 1;
    if (isAbnormalFrame(delta, CONFIG.performance.maxFrameIntervalMs)) perf.abnormalFrames += 1;
  }
  perf.lastFrameTime = timestamp;
  if (perf.dragging && perf.pendingPointerTime !== null) {
    perf.dragLatencies.push(timestamp - perf.pendingPointerTime);
    if (perf.dragLatencies.length > CONFIG.performance.dragSampleCount) perf.dragLatencies.shift();
    perf.pendingPointerTime = null;
  }
  if (controls) controls.update();
  if (renderer && scene && camera) renderer.render(scene, camera);
  globalThis.requestAnimationFrame(tick);
}

function init() {
  buildMaterialButtons();
  bindEvents();

  renderer = canvas ? buildRenderer() : null;
  if (renderer) {
    buildScene();
    handleResize();
    setLight(runtimeOverrides.lightOn);
    applyReducedMotion(motionQuery ? motionQuery.matches : false);
    selectMaterial(runtimeOverrides.materialId);
    loadProduct();
    updateTelemetry();
    globalThis.setInterval(updateTelemetry, CONFIG.performance.telemetryIntervalMs);
    globalThis.requestAnimationFrame(tick);
  } else {
    updateStatus();
  }

  globalThis.__showcase = {
    config: CONFIG,
    state: getState,
    snapshot,
    selectMaterial,
    setLight,
    resetView,
    setAutoRotate(enabled) {
      state.autoRotate = Boolean(enabled);
      if (controls) controls.autoRotate = effectiveAutoRotate();
      updateStatus();
    },
  };
}

init();
