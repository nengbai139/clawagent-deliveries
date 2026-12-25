/**
 * HALO 01 product showcase — single source of truth for every tunable value.
 *
 * Modify a value here and reload the page (no build step, no restart needed).
 * URL query parameters override `defaults` only: ?material=metal&color=cool
 * Rollback = restore the value listed in `DEFAULTS_ROLLBACK` / solution/README.build.md.
 */
export const CONFIG = Object.freeze({
  product: Object.freeze({
    name: 'HALO 01',
    title: 'HALO 01 桌面氛围灯',
    brand: 'Lumen Atelier',
    topicId: '#03803',
  }),

  assets: Object.freeze({
    model: '../assets/product-model.glb',
    texture: '../assets/texture-diffuse.png',
  }),

  camera: Object.freeze({
    fov: 36,
    narrowFov: 44,
    near: 0.1,
    far: 60,
    position: Object.freeze([0.85, 1.55, 3.55]),
    target: Object.freeze([0.28, 0.92, 0.0]),
    minDistance: 2.2,
    maxDistance: 6.2,
  }),

  renderer: Object.freeze({
    antialias: true,
    maxPixelRatio: 2,
    shadowMapSize: 1024,
    background: 0x0f141d,
  }),

  scene: Object.freeze({
    groundRadius: 2.0,
    groundColor: 0x131a24,
    hemisphereSky: 0xdfe9ff,
    hemisphereGround: 0x0c1017,
    hemisphereIntensity: 0.75,
    keyLightColor: 0xffffff,
    keyLightIntensity: 1.55,
    keyLightPosition: Object.freeze([2.6, 4.2, 3.0]),
    fillLightColor: 0x8fb4ff,
    fillLightIntensity: 0.45,
    fillLightPosition: Object.freeze([-3.0, 2.0, -2.2]),
    lampLightPosition: Object.freeze([0.83, 0.88, 0.0]),
    lampLightDistance: 4.5,
    lampLightDecay: 2.0,
  }),

  interaction: Object.freeze({
    enableDamping: true,
    dampingFactor: 0.08,
    rotateSpeed: 0.85,
    zoomSpeed: 0.8,
    autoRotate: false,
    autoRotateSpeed: 0.9,
    keyRotateStep: 0.16,
    keyZoomFactor: 0.9,
  }),

  materials: Object.freeze({
    matte: Object.freeze({
      label: '哑光白',
      color: 0xece9e1,
      roughness: 0.62,
      metalness: 0.04,
      accentColor: 0xb6bec8,
      accentRoughness: 0.42,
      accentMetalness: 0.55,
      textureRepeat: 2.0,
    }),
    metal: Object.freeze({
      label: '阳极银',
      color: 0xb9c2cc,
      roughness: 0.26,
      metalness: 0.92,
      accentColor: 0x7f8a97,
      accentRoughness: 0.24,
      accentMetalness: 0.95,
      textureRepeat: 2.0,
    }),
    walnut: Object.freeze({
      label: '胡桃木',
      color: 0x8a5a3b,
      roughness: 0.72,
      metalness: 0.02,
      accentColor: 0x4a3527,
      accentRoughness: 0.55,
      accentMetalness: 0.18,
      textureRepeat: 3.0,
    }),
  }),

  colors: Object.freeze({
    warm: Object.freeze({
      label: '暖白 2700K',
      kelvin: 2700,
      hex: 0xffb46b,
      intensity: 2.4,
      bulbEmissive: 1.35,
      ambientTint: 0x3a2a1c,
      cssVar: '#ffb46b',
    }),
    neutral: Object.freeze({
      label: '中性 4000K',
      kelvin: 4000,
      hex: 0xfff1d6,
      intensity: 2.0,
      bulbEmissive: 1.15,
      ambientTint: 0x2d2f33,
      cssVar: '#fff1d6',
    }),
    cool: Object.freeze({
      label: '冷白 6500K',
      kelvin: 6500,
      hex: 0xdcebff,
      intensity: 1.8,
      bulbEmissive: 1.05,
      ambientTint: 0x222a36,
      cssVar: '#dcebff',
    }),
  }),

  defaults: Object.freeze({
    material: 'matte',
    color: 'warm',
  }),

  breakpoints: Object.freeze({
    compact: 768,
    narrow: 480,
  }),

  metrics: Object.freeze({
    firstFrameMedianMsMax: 2000,
    fpsP95Min: 30,
    errorRateMax: 0.05,
    coldLoadSamples: 5,
    fpsSampleSeconds: 60,
    uiRefreshMs: 250,
  }),

  loading: Object.freeze({
    timeoutMs: 15000,
  }),
});

/** Values to restore when rolling back an experiment (documented in README.build.md). */
export const DEFAULTS_ROLLBACK = Object.freeze({
  material: 'matte',
  color: 'warm',
  autoRotate: false,
  maxPixelRatio: 2,
  firstFrameMedianMsMax: 2000,
  fpsP95Min: 30,
  errorRateMax: 0.05,
});

export const MATERIAL_ORDER = Object.freeze(['matte', 'metal', 'walnut']);
export const COLOR_ORDER = Object.freeze(['warm', 'neutral', 'cool']);

/**
 * Apply URL query overrides on top of CONFIG.defaults.
 * Only known material/color ids are accepted; anything else is ignored (fail-safe).
 */
export function resolveDefaults(search) {
  const defaults = { ...CONFIG.defaults };
  let params;
  try {
    params = new URLSearchParams(search || '');
  } catch {
    return defaults;
  }
  const material = params.get('material');
  if (material && Object.prototype.hasOwnProperty.call(CONFIG.materials, material)) {
    defaults.material = material;
  }
  const color = params.get('color');
  if (color && Object.prototype.hasOwnProperty.call(CONFIG.colors, color)) {
    defaults.color = color;
  }
  return defaults;
}

/** Resolve an asset key to an absolute URL; standalone bundles inject data: URIs. */
export function resolveAssetUrl(key, moduleUrl) {
  const overrides = globalThis.__SHOWCASE_ASSET_OVERRIDES__;
  if (overrides && typeof overrides[key] === 'string' && overrides[key]) {
    return overrides[key];
  }
  const raw = CONFIG.assets[key];
  if (!raw) {
    throw new Error(`unknown asset key: ${key}`);
  }
  return new URL(raw, moduleUrl).href;
}
