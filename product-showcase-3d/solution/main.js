import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import {
  CONFIG,
  COLOR_ORDER,
  MATERIAL_ORDER,
  resolveAssetUrl,
  resolveDefaults,
} from './config.js';
import {
  computeErrorRate,
  evaluateMetrics,
  formatMetrics,
  nextBreakpoint,
  summarizeFrameTimes,
} from './metrics.js';

const bootTime = performance.now();

const state = {
  ready: false,
  failed: false,
  webgl: false,
  material: CONFIG.defaults.material,
  color: CONFIG.defaults.color,
  layout: 'wide',
  modelLoaded: false,
  textureLoaded: false,
  modelNodes: [],
  handlersBound: {
    materialButtons: false,
    colorButtons: false,
    resetButton: false,
    orbitControls: false,
    keyboard: false,
    resize: false,
    errorListeners: false,
  },
  interactions: 0,
  errors: 0,
  firstFrameMs: null,
  frameTimes: [],
  renderer: null,
  scene: null,
  camera: null,
  controls: null,
  model: null,
  texture: null,
  lampLight: null,
  ambientLight: null,
  bulbMaterials: [],
  bodyMaterials: [],
  accentMaterials: [],
};

let els = {};
let stopLoop = false;
let lastFrameTime = 0;
let lastHudAt = 0;
let loadingTimer = null;

function $(id) {
  return document.getElementById(id);
}

function countInteraction() {
  state.interactions += 1;
}

function updateStatus() {
  if (!els.status) return;
  if (state.failed) return;
  const material = CONFIG.materials[state.material];
  const color = CONFIG.colors[state.color];
  els.status.textContent = state.ready
    ? `当前材质：${material.label} · 当前色温：${color.label}`
    : '正在加载 3D 模型…';
}

function showError(message, detail) {
  if (state.failed && els.errorPanel && !els.errorPanel.classList.contains('is-hidden')) {
    return;
  }
  state.failed = true;
  state.errors += 1;
  stopLoop = true;
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }
  document.body.dataset.state = 'error';
  if (els.loading) els.loading.classList.add('is-hidden');
  if (els.errorPanel) els.errorPanel.classList.remove('is-hidden');
  if (els.errorMessage) els.errorMessage.textContent = message;
  if (els.errorDetail) els.errorDetail.textContent = detail || '';
  if (els.status) els.status.textContent = message;
  window.dispatchEvent(new CustomEvent('showcase:error', { detail: { message, detail } }));
}

function markReady() {
  document.body.dataset.state = 'ready';
  if (els.loading) els.loading.classList.add('is-hidden');
  if (els.errorPanel) els.errorPanel.classList.add('is-hidden');
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }
  updateStatus();
  window.dispatchEvent(new CustomEvent('showcase:ready'));
}

function updateLoading(loaded, total) {
  if (!els.loadingText || state.ready || state.failed) return;
  if (total > 0) {
    els.loadingText.textContent = `正在加载 3D 模型… ${loaded}/${total}`;
  } else {
    els.loadingText.textContent = '正在加载 3D 模型…';
  }
}

function getMetrics() {
  const frames = summarizeFrameTimes(state.frameTimes);
  const errorRate = computeErrorRate(state.errors, state.interactions);
  const metrics = {
    firstFrameMs: state.firstFrameMs,
    medianFrameMs: frames.medianMs,
    p95FrameMs: frames.p95Ms,
    fpsP95: frames.fpsP95,
    frameSamples: frames.samples,
    errors: state.errors,
    interactions: state.interactions,
    errorRate,
  };
  return { ...metrics, thresholds: CONFIG.metrics, evaluation: evaluateMetrics(metrics, CONFIG.metrics) };
}

function getState() {
  const ui = {
    bodyState: document.body ? document.body.dataset.state || null : null,
    status: els.status ? els.status.textContent : '',
    loadingHidden: els.loading ? els.loading.classList.contains('is-hidden') : null,
    errorPanelVisible: els.errorPanel ? !els.errorPanel.classList.contains('is-hidden') : null,
    errorMessage: els.errorMessage ? els.errorMessage.textContent : '',
    materialPressed: Array.from(
      document.querySelectorAll('button[data-material][aria-pressed="true"]'),
    ).map((button) => button.dataset.material),
    colorPressed: Array.from(
      document.querySelectorAll('button[data-color][aria-pressed="true"]'),
    ).map((button) => button.dataset.color),
  };
  return {
    ready: state.ready,
    failed: state.failed,
    webgl: state.webgl,
    material: state.material,
    color: state.color,
    layout: state.layout,
    modelLoaded: state.modelLoaded,
    textureLoaded: state.textureLoaded,
    modelNodes: [...state.modelNodes],
    handlersBound: { ...state.handlersBound },
    interactions: state.interactions,
    errors: state.errors,
    firstFrameMs: state.firstFrameMs,
    camera: state.camera
      ? {
          position: state.camera.position.toArray(),
          fov: state.camera.fov,
          aspect: state.camera.aspect,
        }
      : null,
    controls: state.controls
      ? {
          enabled: state.controls.enabled,
          damping: state.controls.enableDamping,
          minDistance: state.controls.minDistance,
          maxDistance: state.controls.maxDistance,
          target: state.controls.target.toArray(),
        }
      : null,
    ui,
    metrics: getMetrics(),
  };
}

function updateHud(now) {
  if (!els.hud || document.body.dataset.hud === 'off') return;
  if (now - lastHudAt < CONFIG.metrics.uiRefreshMs) return;
  lastHudAt = now;
  const summary = formatMetrics(getMetrics());
  if (els.metricFirstFrame) els.metricFirstFrame.textContent = summary.firstFrame;
  if (els.metricFps) els.metricFps.textContent = summary.fpsP95;
  if (els.metricErrorRate) els.metricErrorRate.textContent = summary.errorRate;
  if (els.metricFrameCount) els.metricFrameCount.textContent = String(state.frameTimes.length);
}

function setPressed(selector, attr, activeId) {
  document.querySelectorAll(selector).forEach((button) => {
    const active = button.dataset[attr] === activeId;
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
    button.classList.toggle('is-active', active);
  });
}

function applyMaterial(id) {
  if (!Object.prototype.hasOwnProperty.call(CONFIG.materials, id)) {
    return false;
  }
  const preset = CONFIG.materials[id];
  state.material = id;
  for (const material of state.bodyMaterials) {
    material.map = state.texture;
    material.color.setHex(preset.color);
    material.roughness = preset.roughness;
    material.metalness = preset.metalness;
    material.needsUpdate = true;
  }
  for (const material of state.accentMaterials) {
    material.map = state.texture;
    material.color.setHex(preset.accentColor);
    material.roughness = preset.accentRoughness;
    material.metalness = preset.accentMetalness;
    material.needsUpdate = true;
  }
  if (state.texture) {
    state.texture.repeat.set(preset.textureRepeat, preset.textureRepeat);
    state.texture.needsUpdate = true;
  }
  setPressed('button[data-material]', 'material', id);
  if (document.body) document.body.dataset.material = id;
  updateStatus();
  window.dispatchEvent(new CustomEvent('showcase:material', { detail: { id } }));
  return true;
}

function applyColor(id) {
  if (!Object.prototype.hasOwnProperty.call(CONFIG.colors, id)) {
    return false;
  }
  const preset = CONFIG.colors[id];
  state.color = id;
  for (const material of state.bulbMaterials) {
    material.color.setHex(preset.hex);
    material.emissive.setHex(preset.hex);
    material.emissiveIntensity = preset.bulbEmissive;
    material.needsUpdate = true;
  }
  if (state.lampLight) {
    state.lampLight.color.setHex(preset.hex);
    state.lampLight.intensity = preset.intensity;
  }
  if (state.ambientLight) {
    state.ambientLight.color.setHex(preset.ambientTint);
  }
  document.documentElement.style.setProperty('--glow-color', preset.cssVar);
  setPressed('button[data-color]', 'color', id);
  if (document.body) document.body.dataset.color = id;
  updateStatus();
  window.dispatchEvent(new CustomEvent('showcase:color', { detail: { id } }));
  return true;
}

function resetView() {
  if (!state.camera || !state.controls) return;
  state.camera.position.set(...CONFIG.camera.position);
  state.controls.target.set(...CONFIG.camera.target);
  state.controls.update();
}

function resize() {
  if (!state.renderer || !state.camera) return;
  const viewport = els.viewport || document.body;
  const width = Math.max(1, viewport.clientWidth || window.innerWidth || 1);
  const height = Math.max(1, viewport.clientHeight || window.innerHeight || 1);
  const layout = nextBreakpoint(width, CONFIG.breakpoints);
  state.layout = layout;
  document.documentElement.dataset.layout = layout;
  if (document.body) document.body.dataset.layout = layout;
  state.camera.aspect = width / height;
  state.camera.fov = layout === 'narrow' ? CONFIG.camera.narrowFov : CONFIG.camera.fov;
  state.camera.updateProjectionMatrix();
  state.renderer.setPixelRatio(
    Math.min(window.devicePixelRatio || 1, CONFIG.renderer.maxPixelRatio),
  );
  state.renderer.setSize(width, height, false);
}

function handleKeyboard(event) {
  if (!state.camera || !state.controls) return;
  const key = event.key;
  const offset = state.camera.position.clone().sub(state.controls.target);
  let handled = false;
  if (key === 'ArrowLeft' || key === 'a' || key === 'A') {
    offset.applyAxisAngle(new THREE.Vector3(0, 1, 0), CONFIG.interaction.keyRotateStep);
    handled = true;
  } else if (key === 'ArrowRight' || key === 'd' || key === 'D') {
    offset.applyAxisAngle(new THREE.Vector3(0, 1, 0), -CONFIG.interaction.keyRotateStep);
    handled = true;
  } else if (key === 'ArrowUp' || key === 'w' || key === 'W' || key === '+' || key === '=') {
    offset.multiplyScalar(CONFIG.interaction.keyZoomFactor);
    handled = true;
  } else if (key === 'ArrowDown' || key === 's' || key === 'S' || key === '-') {
    offset.multiplyScalar(1 / CONFIG.interaction.keyZoomFactor);
    handled = true;
  } else if (key === 'r' || key === 'R') {
    event.preventDefault();
    resetView();
    countInteraction();
    return;
  }
  if (!handled) return;
  event.preventDefault();
  const distance = Math.min(
    CONFIG.camera.maxDistance,
    Math.max(CONFIG.camera.minDistance, offset.length()),
  );
  offset.setLength(distance);
  state.camera.position.copy(state.controls.target).add(offset);
  state.controls.update();
  countInteraction();
}

function bindUi() {
  document.querySelectorAll('button[data-material]').forEach((button) => {
    button.addEventListener('click', () => {
      countInteraction();
      applyMaterial(button.dataset.material);
    });
  });
  state.handlersBound.materialButtons = els.materialGroup
    ? els.materialGroup.querySelectorAll('button[data-material]').length > 0
    : false;

  document.querySelectorAll('button[data-color]').forEach((button) => {
    button.addEventListener('click', () => {
      countInteraction();
      applyColor(button.dataset.color);
    });
  });
  state.handlersBound.colorButtons = els.colorGroup
    ? els.colorGroup.querySelectorAll('button[data-color]').length > 0
    : false;

  if (els.resetButton) {
    els.resetButton.addEventListener('click', () => {
      countInteraction();
      resetView();
    });
    state.handlersBound.resetButton = true;
  }
  if (els.retryButton) {
    els.retryButton.addEventListener('click', () => window.location.reload());
  }
  if (els.canvas) {
    els.canvas.addEventListener('keydown', handleKeyboard);
    state.handlersBound.keyboard = true;
  }
  window.addEventListener('resize', resize);
  if (typeof ResizeObserver !== 'undefined' && els.viewport) {
    new ResizeObserver(resize).observe(els.viewport);
  }
  state.handlersBound.resize = true;

  window.addEventListener('error', () => {
    state.errors += 1;
  });
  window.addEventListener('unhandledrejection', () => {
    state.errors += 1;
  });
  state.handlersBound.errorListeners = true;
}

function setupRenderer() {
  const canvas = els.canvas;
  if (!canvas) {
    showError('页面缺少画布元素，无法渲染 3D 产品展示。');
    return false;
  }
  let gl = null;
  try {
    const attrs = {
      alpha: false,
      antialias: CONFIG.renderer.antialias,
      powerPreference: 'high-performance',
    };
    gl = canvas.getContext('webgl2', attrs) || canvas.getContext('webgl', attrs);
  } catch (error) {
    gl = null;
  }
  if (!gl) {
    showError(
      '当前浏览器或设备不支持 WebGL，无法显示 3D 产品展示。',
      '请使用支持 WebGL 2 的浏览器（Chrome 115+ / Firefox 115+），或启用硬件加速后重试。',
    );
    return false;
  }
  state.webgl = true;

  try {
    const renderer = new THREE.WebGLRenderer({
      canvas,
      context: gl,
      antialias: CONFIG.renderer.antialias,
      powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(
      Math.min(window.devicePixelRatio || 1, CONFIG.renderer.maxPixelRatio),
    );
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    state.renderer = renderer;
  } catch (error) {
    showError('WebGL 渲染器初始化失败。', error && error.message ? error.message : '');
    return false;
  }

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(CONFIG.renderer.background);
  state.scene = scene;

  const camera = new THREE.PerspectiveCamera(
    CONFIG.camera.fov,
    1,
    CONFIG.camera.near,
    CONFIG.camera.far,
  );
  camera.position.set(...CONFIG.camera.position);
  state.camera = camera;

  const hemisphere = new THREE.HemisphereLight(
    CONFIG.scene.hemisphereSky,
    CONFIG.scene.hemisphereGround,
    CONFIG.scene.hemisphereIntensity,
  );
  scene.add(hemisphere);

  const ambient = new THREE.AmbientLight(CONFIG.colors[state.color].ambientTint, 0.5);
  state.ambientLight = ambient;
  scene.add(ambient);

  const keyLight = new THREE.DirectionalLight(
    CONFIG.scene.keyLightColor,
    CONFIG.scene.keyLightIntensity,
  );
  keyLight.position.set(...CONFIG.scene.keyLightPosition);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(
    CONFIG.renderer.shadowMapSize,
    CONFIG.renderer.shadowMapSize,
  );
  keyLight.shadow.camera.near = 0.5;
  keyLight.shadow.camera.far = 12;
  keyLight.shadow.camera.left = -3;
  keyLight.shadow.camera.right = 3;
  keyLight.shadow.camera.top = 3;
  keyLight.shadow.camera.bottom = -2;
  keyLight.shadow.bias = -0.0005;
  scene.add(keyLight);

  const fillLight = new THREE.DirectionalLight(
    CONFIG.scene.fillLightColor,
    CONFIG.scene.fillLightIntensity,
  );
  fillLight.position.set(...CONFIG.scene.fillLightPosition);
  scene.add(fillLight);

  const lampLight = new THREE.PointLight(
    CONFIG.colors[state.color].hex,
    CONFIG.colors[state.color].intensity,
    CONFIG.scene.lampLightDistance,
    CONFIG.scene.lampLightDecay,
  );
  lampLight.position.set(...CONFIG.scene.lampLightPosition);
  state.lampLight = lampLight;
  scene.add(lampLight);

  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(CONFIG.scene.groundRadius, 64),
    new THREE.MeshStandardMaterial({
      color: CONFIG.scene.groundColor,
      roughness: 0.92,
      metalness: 0.08,
    }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = 0.001;
  ground.receiveShadow = true;
  scene.add(ground);

  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = CONFIG.interaction.enableDamping;
  controls.dampingFactor = CONFIG.interaction.dampingFactor;
  controls.enablePan = false;
  controls.rotateSpeed = CONFIG.interaction.rotateSpeed;
  controls.zoomSpeed = CONFIG.interaction.zoomSpeed;
  controls.minDistance = CONFIG.camera.minDistance;
  controls.maxDistance = CONFIG.camera.maxDistance;
  controls.target.set(...CONFIG.camera.target);
  controls.autoRotate = CONFIG.interaction.autoRotate;
  controls.autoRotateSpeed = CONFIG.interaction.autoRotateSpeed;
  controls.update();
  controls.addEventListener('start', countInteraction);
  state.controls = controls;
  state.handlersBound.orbitControls = true;

  canvas.addEventListener('webglcontextlost', (event) => {
    event.preventDefault();
    showError('WebGL 上下文丢失，3D 展示已停止。', '请刷新页面或检查显卡驱动后重试。');
  });

  const reduceMotion =
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduceMotion) {
    controls.autoRotate = false;
  }
  return true;
}

function loadAssets() {
  const manager = new THREE.LoadingManager();
  manager.onProgress = (_url, loaded, total) => updateLoading(loaded, total);

  const textureLoader = new THREE.TextureLoader(manager);
  const gltfLoader = new GLTFLoader(manager);
  const modelUrl = resolveAssetUrl('model', import.meta.url);
  const textureUrl = resolveAssetUrl('texture', import.meta.url);

  if (loadingTimer) clearTimeout(loadingTimer);
  loadingTimer = setTimeout(() => {
    if (!state.ready && !state.failed) {
      showError(
        '加载超时：未能在预期时间内完成模型与贴图加载。',
        `超过 ${CONFIG.loading.timeoutMs} ms，请检查本地静态服务器是否可访问 assets/ 目录。`,
      );
    }
  }, CONFIG.loading.timeoutMs);

  const texturePromise = new Promise((resolve, reject) => {
    textureLoader.load(textureUrl, resolve, undefined, (error) => reject(error));
  });
  const modelPromise = new Promise((resolve, reject) => {
    gltfLoader.load(modelUrl, resolve, undefined, (error) => reject(error));
  });

  Promise.all([texturePromise, modelPromise])
    .then(([texture, gltf]) => {
      if (state.failed) return;
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.wrapS = THREE.RepeatWrapping;
      texture.wrapT = THREE.RepeatWrapping;
      const maxAniso = state.renderer.capabilities.getMaxAnisotropy();
      texture.anisotropy = Math.min(8, maxAniso || 1);
      state.texture = texture;
      state.textureLoaded = true;

      const root = gltf.scene;
      const names = [];
      root.traverse((object) => {
        if (object.name) names.push(object.name);
        if (!object.isMesh) return;
        object.castShadow = true;
        object.receiveShadow = true;
        const source = Array.isArray(object.material) ? object.material[0] : object.material;
        const material = source.clone();
        material.side = THREE.DoubleSide;
        material.map = texture;
        material.needsUpdate = true;
        object.material = material;
        if (material.name === 'body') state.bodyMaterials.push(material);
        else if (material.name === 'accent') state.accentMaterials.push(material);
        else if (material.name === 'bulb') state.bulbMaterials.push(material);
      });
      state.modelNodes = names;
      state.model = root;
      state.modelLoaded = true;
      state.scene.add(root);
      root.updateMatrixWorld(true);

      const bulbObject = root.getObjectByName('Bulb');
      if (bulbObject && state.lampLight) {
        const world = new THREE.Vector3();
        bulbObject.getWorldPosition(world);
        state.lampLight.position.copy(world);
      }

      applyMaterial(state.material);
      applyColor(state.color);
      state.ready = true;
      if (els.loadingText) els.loadingText.textContent = '正在渲染首屏…';
    })
    .catch((error) => {
      if (state.failed) return;
      const detail =
        error && (error.message || error.type)
          ? `${error.message || error.type}`
          : '请确认 assets/ 目录完整，并通过本地静态服务器访问页面。';
      showError('模型或贴图加载失败，无法显示 3D 产品展示。', detail);
    });
}

function animate(now) {
  if (stopLoop) return;
  requestAnimationFrame(animate);
  if (state.controls) state.controls.update();
  if (state.renderer && state.scene && state.camera) {
    state.renderer.render(state.scene, state.camera);
  }
  if (state.ready && state.firstFrameMs === null) {
    state.firstFrameMs = performance.now() - bootTime;
    lastFrameTime = now;
    markReady();
  } else if (state.ready && lastFrameTime > 0) {
    const delta = now - lastFrameTime;
    lastFrameTime = now;
    if (delta > 0) {
      state.frameTimes.push(delta);
      if (state.frameTimes.length > 6000) state.frameTimes.shift();
    }
  }
  if (state.ready) updateHud(now);
}

function init() {
  els = {
    canvas: $('scene-canvas'),
    viewport: $('viewport'),
    loading: $('loading'),
    loadingText: $('loading-text'),
    errorPanel: $('error-panel'),
    errorMessage: $('error-message'),
    errorDetail: $('error-detail'),
    retryButton: $('retry-button'),
    status: $('status'),
    materialGroup: $('material-group'),
    colorGroup: $('color-group'),
    resetButton: $('reset-view'),
    hud: $('hud'),
    metricFirstFrame: $('metric-first-frame'),
    metricFps: $('metric-fps'),
    metricErrorRate: $('metric-error-rate'),
    metricFrameCount: $('metric-frame-count'),
  };

  const defaults = resolveDefaults(window.location.search);
  state.material = defaults.material;
  state.color = defaults.color;
  document.body.dataset.state = 'loading';
  document.body.dataset.material = state.material;
  document.body.dataset.color = state.color;
  document.documentElement.style.setProperty('--glow-color', CONFIG.colors[state.color].cssVar);

  bindUi();
  setPressed('button[data-material]', 'material', state.material);
  setPressed('button[data-color]', 'color', state.color);

  if (!setupRenderer()) return;
  resize();
  loadAssets();
  requestAnimationFrame(animate);
}

window.__showcase = Object.freeze({
  config: CONFIG,
  orders: Object.freeze({ materials: MATERIAL_ORDER, colors: COLOR_ORDER }),
  getState,
  getMetrics,
  setMaterial(id) {
    countInteraction();
    return applyMaterial(id);
  },
  setColor(id) {
    countInteraction();
    return applyColor(id);
  },
  resetView() {
    countInteraction();
    resetView();
  },
});

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
  init();
}
