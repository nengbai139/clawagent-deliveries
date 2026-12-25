/**
 * 唯一可调参数载体（单源配置）。
 *
 * - 改在哪：本文件。修改后**刷新页面**即生效——无构建步骤，静态服务器不用重启。
 * - 运行时覆盖（不用改文件）：URL 查询参数 `?autorotate=0&light=0&material=ceramic`。
 * - 回滚：把本文件恢复为分支已提交版本
 *   `git checkout order-12808 -- product-showcase-3d/solution/config.js`；
 *   各键默认值见 docs/orders/12808.md 的「参数载体与回滚」表。
 *
 * 除本文件外，main.js / logic.js 不含任何业务阈值数字字面量
 * （由 scripts/check_config_single_source.py 扫描证明）。
 */
export const CONFIG = Object.freeze({
  product: {
    id: 'aura-mini',
    name: 'AURA Mini 智能桌面音箱',
    model: 'product.glb',
  },
  camera: {
    fov: 40,
    near: 0.1,
    far: 100,
    position: [2.6, 1.9, 3.4],
    target: [0, 0.42, 0],
    minDistance: 2.2,
    maxDistance: 6.5,
  },
  renderer: {
    antialias: true,
    maxPixelRatio: 2,
    maxAnisotropy: 4,
  },
  scene: {
    background: '#101418',
  },
  ground: {
    radius: 3.2,
    segments: 64,
    y: 0,
    shadowOpacity: 0.28,
  },
  controls: {
    rotateSpeed: 0.8,
    zoomSpeed: 0.9,
    dampingFactor: 0.08,
    autoRotateSpeed: 0.9,
    enablePan: false,
  },
  lighting: {
    ambientColor: '#dfe7f2',
    ambientIntensity: 0.35,
    keyColor: '#fff4e0',
    keyIntensity: 2.4,
    keyPosition: [3.2, 4.6, 3.0],
    fillColor: '#bcd4ff',
    fillIntensity: 0.7,
    fillPosition: [-3.4, 2.2, -2.4],
    shadowMapSize: 1024,
    shadowCameraBounds: 3.2,
    shadowNear: 0.5,
    shadowFar: 14,
    shadowBias: -0.0005,
    defaultOn: true,
  },
  materials: {
    defaultId: 'ceramic',
    options: [
      {
        id: 'ceramic',
        label: '陶瓷白',
        texture: 'textures/ceramic.png',
        bodyColor: '#F4F1EA',
        accentColor: '#B08D57',
        roughness: 0.55,
        metalness: 0.05,
        accentRoughness: 0.3,
        accentMetalness: 0.8,
      },
      {
        id: 'metal',
        label: '拉丝铝',
        texture: 'textures/brushed-metal.png',
        bodyColor: '#C9CDD3',
        accentColor: '#2F3A47',
        roughness: 0.32,
        metalness: 0.85,
        accentRoughness: 0.28,
        accentMetalness: 0.9,
      },
      {
        id: 'terrazzo',
        label: '水磨石',
        texture: 'textures/terrazzo.png',
        bodyColor: '#E8E2D6',
        accentColor: '#6E7F6A',
        roughness: 0.7,
        metalness: 0.02,
        accentRoughness: 0.45,
        accentMetalness: 0.1,
      },
    ],
  },
  responsive: {
    compactBreakpointPx: 768,
  },
  reducedMotion: {
    query: '(prefers-reduced-motion: reduce)',
    disableAutoRotate: true,
  },
  performance: {
    frameSampleCount: 100,
    p95Rank: 95,
    dragSampleCount: 5,
    maxFrameIntervalMs: 250,
    rotateLatencyMedianBudgetMs: 50,
    frameP95BudgetMs: 33.4,
    errorRateBudget: 0.01,
    telemetryIntervalMs: 400,
    latencyDecimals: 1,
    percentScale: 100,
    percentDecimals: 2,
  },
  keyboard: {
    light: 'l',
    reset: 'r',
    materialKeys: ['1', '2', '3'],
  },
  queryOverrides: {
    autoRotate: 'autorotate',
    light: 'light',
    material: 'material',
  },
});

export default CONFIG;
