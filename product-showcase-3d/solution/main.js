/**
 * KERN 01 手摇咖啡磨豆机 · 3D 产品展示 场景与交互入口。
 * 所有可调参数来自 ./config.js；纯函数口径来自 ./logic.js。
 *
 * 关键状态通过 window.__showcase 暴露，供 rubric 定量复核：
 *   window.__showcase.state()    → 材质 / 研磨档位 / 旋转角 / 缩放 / 布局 / 节点与材质槽
 *   window.__showcase.snapshot() → 旋转延迟中位数 / 帧 P95 / 错误率 / 是否达标
 *   window.__showcase.rotateProduct(dx, dy) / zoomProduct(delta) / switchMaterial(id)
 */
import * as THREE from 'three';
import { GLTFLoader } from './vendor/addons/loaders/GLTFLoader.js';
import { CONFIG } from './config.js';
import {
  applyDragRotation,
  clampGrindSetting,
  clampPolarDeg,
  clampZoom,
  grindDialDegrees,
  isAbnormalFrame,
  isCompactLayout,
  materialAfterTextureError,
  resolveMaterial,
  resolveRuntimeOverrides,
  shouldDisableAutoRotate,
  summarizePerformance,
  wrapDegrees,
  zoomBy,
  zoomToDistance,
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
const grindSliderEl = document.getElementById('grind-slider');
const grindValueEl = document.getElementById('grind-value');
const autoRotateToggleEl = document.getElementById('auto-rotate-toggle');
const autoRotateTextEl = document.getElementById('auto-rotate-text');
const resetViewEl = document.getElementById('reset-view');
const telemetryAngleEl = document.getElementById('telemetry-angle');
const telemetryZoomEl = document.getElementById('telemetry-zoom');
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
  materialId: runtimeOverrides.materialId,
  requestedMaterialId: runtimeOverrides.materialId,
  materialLoading: false,
  textureFallback: null,
  autoRotate: runtimeOverrides.autoRotate,
  reducedMotion: false,
  compact: false,
  grindSetting: runtimeOverrides.grindSetting,
  zoom: runtimeOverrides.zoom,
  zoomTarget: runtimeOverrides.zoom,
  azimuthDeg: CONFIG.camera.initialAzimuthDeg,
  polarDeg: CONFIG.camera.initialPolarDeg,
  targetAzimuthDeg: CONFIG.camera.initialAzimuthDeg,
  targetPolarDeg: CONFIG.camera.initialPolarDeg,
  meshMaterialNames: [],
  nodeNames: [],
};

const perf = {
  frames: [],
  dragLatencies: [],
  totalFrames: 0,
  abnormalFrames: 0,
  consoleErrors: 0,
  lastFrameTime: null,
  pendingPointerTime: null,
  dragging: false,
};

let renderer = null;
let scene = null;
let camera = null;
let product = null;
let dialNode = null;
let keyLight = null;
let motionQuery = null;
let textureLoader = null;
let materialRequestSeq = 0;
let loadedTextures = null;
let lastPinchDistance = null;
const textureCache = new Map();
const pointerState = new Map();

function pointerIdOf(event) {
  return event && event.pointerId !== undefined ? event.pointerId : 'primary';
}

function currentMaterial() {
  return resolveMaterial(CONFIG.materials.options, state.materialId, CONFIG.materials.defaultId);
}

function effectiveAutoRotate() {
  return Boolean(state.autoRotate && !shouldDisableAutoRotate(state.reducedMotion, CONFIG));
}

function formatLatency(value) {
  if (value === null || value === undefined) return '—';
  return `${value.toFixed(CONFIG.format.decimals)} ms`;
}

function formatPercent(value) {
  if (value === null || value === undefined) return '—';
  return `${(value * CONFIG.format.percentScale).toFixed(CONFIG.format.decimals)}%`;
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
    `研磨档位：${state.grindSetting} / ${CONFIG.grind.max}`,
    `自动旋转：${effectiveAutoRotate() ? '开' : '关'}`,
    `布局：${state.compact ? `紧凑 ≤${CONFIG.responsive.compactBreakpointPx}px` : '宽屏'}`,
  ];
  if (state.reducedMotion) parts.push('减少动态：已命中');
  if (state.textureFallback) {
    parts.push(`贴图回退：${state.textureFallback.from}→${state.textureFallback.to}`);
  }
  statusEl.textContent = parts.join(' · ');
}

function updateMaterialButtons() {
  if (!materialButtonsEl) return;
  const buttons = materialButtonsEl.querySelectorAll('button[data-material]');
  for (const button of buttons) {
    const active = button.dataset.material === state.materialId;
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
    if (button.classList) button.classList.toggle('is-active', active);
  }
}

function updateAutoRotateUi() {
  if (autoRotateToggleEl) {
    autoRotateToggleEl.setAttribute('aria-pressed', state.autoRotate ? 'true' : 'false');
  }
  if (autoRotateTextEl) {
    autoRotateTextEl.textContent = `自动旋转：${state.autoRotate ? '开' : '关'}`;
  }
}

function configureTexture(texture, option) {
  if (!texture) return null;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  if (option.textureRepeat) {
    texture.repeat.set(option.textureRepeat[0], option.textureRepeat[1]);
  }
  if (renderer && renderer.capabilities) {
    texture.anisotropy = Math.min(CONFIG.renderer.maxAnisotropy, renderer.capabilities.getMaxAnisotropy());
  }
  texture.needsUpdate = true;
  return texture;
}

function applyMaterialToProduct(option, textures) {
  if (!product || !option) return;
  const bodyMap = configureTexture(textures && textures.body, option);
  const accentMap = configureTexture(textures && textures.accent, option);
  const metalMap = configureTexture(textures && textures.metal, option);
  product.traverse((object) => {
    if (!object.isMesh) return;
    const materials = Array.isArray(object.material) ? object.material : [object.material];
    for (const material of materials) {
      if (!material) continue;
      if (material.name === 'body') {
        material.map = bodyMap;
        material.color.set(option.bodyColor);
        material.roughness = option.bodyRoughness;
        material.metalness = option.bodyMetalness;
        material.needsUpdate = true;
      } else if (material.name === 'accent') {
        material.map = accentMap;
        material.color.set(option.accentColor);
        material.roughness = option.accentRoughness;
        material.metalness = option.accentMetalness;
        material.needsUpdate = true;
      } else if (material.name === 'metal') {
        material.map = metalMap;
        material.color.set(option.metalColor);
        material.roughness = option.metalRoughness;
        material.metalness = option.metalMetalness;
        material.needsUpdate = true;
      }
    }
  });
}

function loadTexture(relativePath) {
  const url = assetUrl(relativePath);
  if (textureCache.has(url)) return textureCache.get(url);
  const promise = new Promise((resolve, reject) => {
    if (!textureLoader) textureLoader = new THREE.TextureLoader();
    textureLoader.load(
      url,
      (texture) => resolve(texture),
      undefined,
      (error) => reject(error instanceof Error ? error : new Error(`贴图加载失败：${relativePath}`)),
    );
  });
  textureCache.set(url, promise);
  promise.catch(() => textureCache.delete(url));
  return promise;
}

async function loadMaterialTextures(option) {
  const [body, accent, metal] = await Promise.all([
    loadTexture(option.bodyTexture),
    loadTexture(option.accentTexture),
    loadTexture(option.metalTexture),
  ]);
  return { body, accent, metal };
}

async function switchMaterial(id) {
  const option = resolveMaterial(CONFIG.materials.options, id, CONFIG.materials.defaultId);
  if (!option) return null;
  const requestSeq = ++materialRequestSeq;
  state.requestedMaterialId = option.id;
  state.materialLoading = true;
  try {
    const textures = await loadMaterialTextures(option);
    if (requestSeq !== materialRequestSeq) return state.materialId;
    loadedTextures = textures;
    state.textureFallback = null;
    state.materialId = option.id;
    state.materialLoading = false;
    applyMaterialToProduct(option, textures);
    updateMaterialButtons();
    updateStatus();
    return option.id;
  } catch (error) {
    if (requestSeq !== materialRequestSeq) return state.materialId;
    state.materialLoading = false;
    const fallback = materialAfterTextureError(option.id, CONFIG.materials.defaultId);
    const reason = {
      from: option.id,
      to: fallback.id,
      message: String(error && error.message ? error.message : error),
    };
    state.textureFallback = reason;
    if (fallback.id !== option.id) {
      const result = await switchMaterial(fallback.id);
      state.textureFallback = reason;
      updateStatus();
      return result;
    }
    loadedTextures = null;
    state.materialId = option.id;
    applyMaterialToProduct(option, null);
    updateMaterialButtons();
    updateStatus();
    return option.id;
  }
}

function updateGrindUi() {
  const rotationDeg = grindDialDegrees(state.grindSetting, CONFIG.grind);
  if (dialNode) dialNode.rotation.z = THREE.MathUtils.degToRad(rotationDeg);
  if (grindSliderEl) {
    grindSliderEl.value = String(state.grindSetting);
    grindSliderEl.setAttribute('aria-valuetext', `研磨档位 ${state.grindSetting} / ${CONFIG.grind.max}`);
  }
  if (grindValueEl) grindValueEl.textContent = `${state.grindSetting} / ${CONFIG.grind.max}`;
}

function setGrindSetting(value) {
  state.grindSetting = clampGrindSetting(value, CONFIG.grind);
  updateGrindUi();
  updateStatus();
  return state.grindSetting;
}

function setAutoRotate(enabled) {
  state.autoRotate = Boolean(enabled);
  updateAutoRotateUi();
  updateStatus();
  return state.autoRotate;
}

function rotateProduct(deltaX, deltaY) {
  const result = applyDragRotation(
    { azimuthDeg: state.targetAzimuthDeg, polarDeg: state.targetPolarDeg },
    Number(deltaX || 0),
    Number(deltaY || 0),
    CONFIG.rotation,
    CONFIG.camera,
  );
  state.targetAzimuthDeg = result.azimuthDeg;
  state.targetPolarDeg = result.polarDeg;
  return result;
}

function zoomProduct(delta) {
  state.zoomTarget = zoomBy(state.zoomTarget, delta, CONFIG.zoom);
  return state.zoomTarget;
}

function resetView() {
  state.targetAzimuthDeg = CONFIG.camera.initialAzimuthDeg;
  state.targetPolarDeg = CONFIG.camera.initialPolarDeg;
  state.zoomTarget = CONFIG.zoom.default;
  return {
    azimuthDeg: state.targetAzimuthDeg,
    polarDeg: state.targetPolarDeg,
    zoom: state.zoomTarget,
  };
}

function applyReducedMotion(matches) {
  state.reducedMotion = Boolean(matches);
  if (globalThis.document && globalThis.document.body) {
    globalThis.document.body.classList.toggle('reduced-motion', state.reducedMotion);
  }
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

function updateCamera() {
  if (!camera) return;
  const distance = zoomToDistance(state.zoom, CONFIG.camera, CONFIG.zoom);
  const polarRad = THREE.MathUtils.degToRad(state.polarDeg);
  const azimuthRad = THREE.MathUtils.degToRad(state.azimuthDeg);
  const sinPolar = Math.sin(polarRad);
  camera.position.set(
    CONFIG.camera.target[0] + distance * sinPolar * Math.sin(azimuthRad),
    CONFIG.camera.target[1] + distance * Math.cos(polarRad),
    CONFIG.camera.target[2] + distance * sinPolar * Math.cos(azimuthRad),
  );
  camera.lookAt(CONFIG.camera.target[0], CONFIG.camera.target[1], CONFIG.camera.target[2]);
}

function collectMaterialNames() {
  const names = [];
  if (!product) return names;
  product.traverse((object) => {
    if (!object.isMesh) return;
    const materials = Array.isArray(object.material) ? object.material : [object.material];
    for (const material of materials) {
      if (material && material.name && !names.includes(material.name)) names.push(material.name);
    }
  });
  return names;
}

function collectNodeNames() {
  const names = [];
  if (!product) return names;
  product.traverse((object) => {
    if (object.name && !names.includes(object.name)) names.push(object.name);
  });
  return names;
}

function getState() {
  const option = currentMaterial();
  return {
    loaded: state.loaded,
    failed: state.failed,
    error: state.lastError,
    materialId: state.materialId,
    requestedMaterialId: state.requestedMaterialId,
    materialLabel: option ? option.label : null,
    materialLoading: state.materialLoading,
    textureFallback: state.textureFallback,
    autoRotate: state.autoRotate,
    effectiveAutoRotate: effectiveAutoRotate(),
    reducedMotion: state.reducedMotion,
    compact: state.compact,
    layout: state.compact ? 'compact' : 'wide',
    innerWidth: globalThis.innerWidth,
    breakpointPx: CONFIG.responsive.compactBreakpointPx,
    grindSetting: state.grindSetting,
    grindMin: CONFIG.grind.min,
    grindMax: CONFIG.grind.max,
    dialRotationDeg: grindDialDegrees(state.grindSetting, CONFIG.grind),
    rotationDeg: state.azimuthDeg,
    azimuthDeg: state.azimuthDeg,
    targetAzimuthDeg: state.targetAzimuthDeg,
    polarDeg: state.polarDeg,
    targetPolarDeg: state.targetPolarDeg,
    zoom: state.zoom,
    zoomTarget: state.zoomTarget,
    zoomMin: CONFIG.zoom.min,
    zoomMax: CONFIG.zoom.max,
    cameraDistance: zoomToDistance(state.zoom, CONFIG.camera, CONFIG.zoom),
    minDistance: CONFIG.camera.minDistance,
    maxDistance: CONFIG.camera.maxDistance,
    meshMaterialNames: state.meshMaterialNames,
    nodeNames: state.nodeNames,
    webgl: Boolean(renderer),
    consoleErrors: perf.consoleErrors,
  };
}

function snapshot() {
  const summary = summarizePerformance({
    frameIntervals: perf.frames,
    dragLatencies: perf.dragLatencies,
    config: CONFIG,
    totalFrames: perf.totalFrames,
    abnormalFrames: perf.abnormalFrames,
    consoleErrors: perf.consoleErrors,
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

function updateTelemetry() {
  const snap = snapshot();
  if (telemetryAngleEl) telemetryAngleEl.textContent = `${Math.round(snap.state.azimuthDeg)}°`;
  if (telemetryZoomEl) telemetryZoomEl.textContent = `${snap.state.zoom.toFixed(CONFIG.format.decimals)}×`;
  if (telemetryP95El) telemetryP95El.textContent = formatLatency(snap.p95FrameMs);
  if (telemetryErrorEl) {
    const pct = formatPercent(snap.errorRate);
    telemetryErrorEl.textContent = snap.consoleErrors > 0 ? `${pct} / 控制台异常 ${snap.consoleErrors}` : pct;
  }
}

function showFailure(message, error) {
  state.failed = true;
  state.lastError = String(message || (error && error.message) || 'unknown error');
  if (loadingEl) {
    loadingEl.hidden = false;
    loadingEl.textContent = `加载失败：${state.lastError}`;
    if (loadingEl.classList) loadingEl.classList.add('is-error');
  }
  updateStatus();
}

function buildRenderer() {
  try {
    const instance = new THREE.WebGLRenderer({ canvas, antialias: CONFIG.renderer.antialias });
    instance.setPixelRatio(Math.min(globalThis.devicePixelRatio || 1, CONFIG.renderer.maxPixelRatio));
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
  scene.fog = new THREE.Fog(CONFIG.scene.fogColor, CONFIG.scene.fogNear, CONFIG.scene.fogFar);

  camera = new THREE.PerspectiveCamera(
    CONFIG.camera.fov,
    (globalThis.innerWidth || 1) / Math.max(globalThis.innerHeight || 1, 1),
    CONFIG.camera.near,
    CONFIG.camera.far,
  );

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
  keyLight.target.position.set(...CONFIG.camera.target);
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

  updateCamera();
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
    button.setAttribute('aria-pressed', option.id === state.materialId ? 'true' : 'false');
    button.addEventListener('click', () => switchMaterial(option.id));
    materialButtonsEl.appendChild(button);
  }
}

function syncGrindControls() {
  if (grindSliderEl) {
    grindSliderEl.min = String(CONFIG.grind.min);
    grindSliderEl.max = String(CONFIG.grind.max);
    grindSliderEl.step = '1';
    grindSliderEl.value = String(state.grindSetting);
    grindSliderEl.setAttribute('aria-valuetext', `研磨档位 ${state.grindSetting} / ${CONFIG.grind.max}`);
  }
  if (grindValueEl) grindValueEl.textContent = `${state.grindSetting} / ${CONFIG.grind.max}`;
}

function onPointerDown(event) {
  const id = pointerIdOf(event);
  pointerState.set(id, { x: Number(event.clientX || 0), y: Number(event.clientY || 0) });
  if (canvas && typeof canvas.setPointerCapture === 'function' && event.pointerId !== undefined) {
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch (_err) {
      // pointer capture is best-effort
    }
  }
  if (pointerState.size === 1) {
    perf.dragging = true;
    lastPinchDistance = null;
  }
  if (canvas && typeof canvas.focus === 'function') canvas.focus();
}

function onPointerMove(event) {
  const id = pointerIdOf(event);
  if (!pointerState.has(id)) return;
  const prev = pointerState.get(id);
  const x = Number(event.clientX || 0);
  const y = Number(event.clientY || 0);
  pointerState.set(id, { x, y });
  if (pointerState.size >= 2) {
    const points = Array.from(pointerState.values());
    const dx = points[0].x - points[1].x;
    const dy = points[0].y - points[1].y;
    const distance = Math.sqrt(dx * dx + dy * dy);
    if (lastPinchDistance !== null) {
      zoomProduct((distance - lastPinchDistance) * CONFIG.zoom.pinchScale);
    }
    lastPinchDistance = distance;
  } else {
    rotateProduct(x - prev.x, y - prev.y);
  }
  perf.pendingPointerTime = performance.now();
}

function onPointerUp(event) {
  const id = pointerIdOf(event);
  pointerState.delete(id);
  lastPinchDistance = null;
  if (pointerState.size === 0) {
    perf.dragging = false;
    perf.pendingPointerTime = null;
  }
}

function onWheel(event) {
  if (event.preventDefault) event.preventDefault();
  zoomProduct(-Number(event.deltaY || 0) * CONFIG.zoom.wheelSensitivity);
  perf.pendingPointerTime = performance.now();
}

function onKeyDown(event) {
  const target = event.target;
  const tag = target && target.tagName ? String(target.tagName).toUpperCase() : '';
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (target && target.isContentEditable)) {
    return;
  }
  const key = String(event.key || '').toLowerCase();
  const kb = CONFIG.keyboard;
  const materialIndex = kb.materialKeys.indexOf(key);
  if (materialIndex >= 0 && CONFIG.materials.options[materialIndex]) {
    if (event.preventDefault) event.preventDefault();
    switchMaterial(CONFIG.materials.options[materialIndex].id);
    return;
  }
  if (key === kb.autoRotate) {
    setAutoRotate(!state.autoRotate);
    return;
  }
  if (key === kb.reset) {
    resetView();
    return;
  }
  if (key === kb.zoomIn || key === '=') {
    zoomProduct(CONFIG.zoom.keyStep);
    return;
  }
  if (key === kb.zoomOut) {
    zoomProduct(-CONFIG.zoom.keyStep);
    return;
  }
  const rotation = CONFIG.rotation;
  if (key === kb.rotateLeft) {
    if (event.preventDefault) event.preventDefault();
    rotateProduct(-rotation.keyboardStepDeg / rotation.degreesPerPixel, 0);
  } else if (key === kb.rotateRight) {
    if (event.preventDefault) event.preventDefault();
    rotateProduct(rotation.keyboardStepDeg / rotation.degreesPerPixel, 0);
  } else if (key === kb.rotateUp) {
    if (event.preventDefault) event.preventDefault();
    rotateProduct(0, rotation.keyboardStepDeg / rotation.polarDegreesPerPixel);
  } else if (key === kb.rotateDown) {
    if (event.preventDefault) event.preventDefault();
    rotateProduct(0, -rotation.keyboardStepDeg / rotation.polarDegreesPerPixel);
  }
}

function bindEvents() {
  if (materialButtonsEl) {
    // buttons are attached individually in buildMaterialButtons()
  }
  if (grindSliderEl) {
    grindSliderEl.addEventListener('input', (event) => {
      const value = event && event.target ? event.target.value : grindSliderEl.value;
      setGrindSetting(value);
    });
  }
  if (autoRotateToggleEl) {
    autoRotateToggleEl.addEventListener('click', () => setAutoRotate(!state.autoRotate));
  }
  if (resetViewEl) {
    resetViewEl.addEventListener('click', () => resetView());
  }
  if (canvas) {
    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('pointerleave', onPointerUp);
    canvas.addEventListener('wheel', onWheel, { passive: false });
  }
  globalThis.addEventListener('pointerup', onPointerUp);
  globalThis.addEventListener('pointercancel', onPointerUp);
  globalThis.addEventListener('resize', handleResize);
  globalThis.addEventListener('keydown', onKeyDown);
  globalThis.addEventListener('error', () => {
    perf.consoleErrors += 1;
    updateTelemetry();
  });
  globalThis.addEventListener('unhandledrejection', () => {
    perf.consoleErrors += 1;
    updateTelemetry();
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
      product.traverse((object) => {
        if (object.isMesh) {
          object.castShadow = true;
          object.receiveShadow = true;
        }
        if (object.name === 'Dial') dialNode = object;
      });
      scene.add(product);
      state.nodeNames = collectNodeNames();
      state.meshMaterialNames = collectMaterialNames();
      state.loaded = true;
      applyMaterialToProduct(currentMaterial(), loadedTextures);
      updateGrindUi();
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
  let deltaMs = null;
  if (perf.lastFrameTime !== null) {
    deltaMs = timestamp - perf.lastFrameTime;
    perf.frames.push(deltaMs);
    if (perf.frames.length > CONFIG.performance.frameSampleCount) perf.frames.shift();
    perf.totalFrames += 1;
    if (isAbnormalFrame(deltaMs, CONFIG.performance.maxFrameIntervalMs)) perf.abnormalFrames += 1;
  }
  perf.lastFrameTime = timestamp;

  if (perf.pendingPointerTime !== null) {
    perf.dragLatencies.push(timestamp - perf.pendingPointerTime);
    if (perf.dragLatencies.length > CONFIG.rotation.dragLatencySampleCount) perf.dragLatencies.shift();
    perf.pendingPointerTime = null;
  }

  if (deltaMs !== null) {
    const dtSeconds = deltaMs / CONFIG.time.msPerSecond;
    if (effectiveAutoRotate() && pointerState.size === 0) {
      state.targetAzimuthDeg = wrapDegrees(
        state.targetAzimuthDeg + CONFIG.rotation.autoRotateDegPerSecond * dtSeconds,
        CONFIG.rotation.wrapAtDeg,
      );
    }
    const rotationEase = state.reducedMotion ? 1 : CONFIG.rotation.ease;
    const wrap = CONFIG.rotation.wrapAtDeg;
    const half = wrap / 2;
    const diff = ((state.targetAzimuthDeg - state.azimuthDeg + half + wrap) % wrap) - half;
    state.azimuthDeg = wrapDegrees(state.azimuthDeg + diff * rotationEase, wrap);
    state.polarDeg = clampPolarDeg(
      state.polarDeg + (state.targetPolarDeg - state.polarDeg) * rotationEase,
      CONFIG.camera,
    );
    const zoomEase = state.reducedMotion ? 1 : CONFIG.zoom.ease;
    state.zoom = clampZoom(state.zoom + (state.zoomTarget - state.zoom) * zoomEase, CONFIG.zoom);
  }

  updateCamera();
  if (renderer && scene && camera) renderer.render(scene, camera);
  if (globalThis.requestAnimationFrame) globalThis.requestAnimationFrame(tick);
}

function init() {
  syncGrindControls();
  buildMaterialButtons();
  bindEvents();

  renderer = canvas ? buildRenderer() : null;
  if (renderer) {
    buildScene();
    handleResize();
    applyReducedMotion(motionQuery ? motionQuery.matches : false);
    setAutoRotate(runtimeOverrides.autoRotate);
    setGrindSetting(runtimeOverrides.grindSetting);
    updateCamera();
    switchMaterial(runtimeOverrides.materialId);
    loadProduct();
    updateTelemetry();
    globalThis.setInterval(updateTelemetry, CONFIG.time.telemetryIntervalMs);
    if (globalThis.requestAnimationFrame) globalThis.requestAnimationFrame(tick);
  } else {
    updateAutoRotateUi();
    updateGrindUi();
    updateStatus();
  }

  globalThis.__showcase = {
    config: CONFIG,
    state: getState,
    snapshot,
    rotateProduct,
    zoomProduct,
    switchMaterial,
    setAutoRotate,
    setGrindSetting,
    resetView,
  };
}

init();
