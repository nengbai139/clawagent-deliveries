/**
 * KERN 01 3D 产品展示 · 唯一可调参数载体（单源配置）。
 *
 * - 改在哪：本文件。修改后**刷新页面**即生效——无构建步骤，静态服务器不用重启。
 * - 运行时覆盖（不改文件）：URL 查询参数
 *   `?autorotate=0&material=walnut&grind=18&zoom=1.4`
 *   （`autorotate=0/false` 关自动旋转；`material=<id>` 选材质；`grind=<1..24>` 档位；`zoom=<0.5..2.0>`。）
 * - 回滚：恢复本文件到已提交版本
 *   `git checkout order-12811 -- product-showcase-3d/solution/config.js`；
 *   各键默认值见 docs/orders/12811.md 的「参数载体与回滚」表。
 *
 * 除本文件外，main.js / logic.js 不含业务阈值数字字面量
 * （由 scripts/check_config_single_source.py 扫描证明）。
 */
export const CONFIG = Object.freeze({
  product: {
    id: 'kern-01',
    name: 'KERN 01 手摇咖啡磨豆机',
    model: 'model.glb',
  },
  camera: {
    fov: 38,
    near: 0.1,
    far: 100,
    target: [0, 1.05, 0],
    baseDistance: 5.2,
    minDistance: 2.6,
    maxDistance: 10.4,
    initialAzimuthDeg: 35,
    initialPolarDeg: 74,
    polarMinDeg: 20,
    polarMaxDeg: 150,
  },
  zoom: {
    min: 0.5,
    max: 2.0,
    default: 1.0,
    wheelSensitivity: 0.0008,
    pinchScale: 0.004,
    keyStep: 0.1,
    ease: 0.18,
  },
  rotation: {
    degreesPerPixel: 0.45,
    polarDegreesPerPixel: 0.3,
    ease: 0.2,
    autoRotateDefault: true,
    autoRotateDegPerSecond: 18,
    keyboardStepDeg: 15,
    wrapAtDeg: 360,
    dragLatencySampleCount: 5,
  },
  renderer: {
    antialias: true,
    maxPixelRatio: 2,
    maxAnisotropy: 4,
  },
  time: {
    msPerSecond: 1000,
    telemetryIntervalMs: 1000,
  },
  format: {
    decimals: 2,
    percentScale: 100,
  },
  scene: {
    background: '#14110f',
    fogColor: '#14110f',
    fogNear: 9,
    fogFar: 18,
  },
  lighting: {
    ambientColor: '#f3e6d6',
    ambientIntensity: 0.38,
    keyColor: '#fff1dc',
    keyIntensity: 2.6,
    keyPosition: [3.4, 5.0, 3.2],
    fillColor: '#b9d3ff',
    fillIntensity: 0.75,
    fillPosition: [-3.6, 2.4, -2.6],
    shadowMapSize: 1024,
    shadowCameraBounds: 3.4,
    shadowNear: 0.5,
    shadowFar: 15,
    shadowBias: -0.0005,
  },
  ground: {
    radius: 3.6,
    segments: 64,
    y: 0,
    shadowOpacity: 0.34,
  },
  materials: {
    defaultId: 'ceramic',
    options: [
      {
        id: 'ceramic',
        label: '晨雾白',
        bodyTexture: 'textures/ceramic-mist.png',
        accentTexture: 'textures/walnut-grain.png',
        metalTexture: 'textures/brushed-steel.png',
        bodyColor: '#EFE7D8',
        accentColor: '#8B5E3C',
        metalColor: '#C9CED3',
        bodyRoughness: 0.58,
        bodyMetalness: 0.04,
        accentRoughness: 0.62,
        accentMetalness: 0.05,
        metalRoughness: 0.28,
        metalMetalness: 0.88,
        textureRepeat: [2, 2],
      },
      {
        id: 'walnut',
        label: '胡桃木',
        bodyTexture: 'textures/walnut-grain.png',
        accentTexture: 'textures/ceramic-mist.png',
        metalTexture: 'textures/brushed-steel.png',
        bodyColor: '#8B5E3C',
        accentColor: '#E8DFCF',
        metalColor: '#C9CED3',
        bodyRoughness: 0.64,
        bodyMetalness: 0.05,
        accentRoughness: 0.55,
        accentMetalness: 0.04,
        metalRoughness: 0.28,
        metalMetalness: 0.88,
        textureRepeat: [2, 2],
      },
      {
        id: 'steel',
        label: '拉丝钢',
        bodyTexture: 'textures/brushed-steel.png',
        accentTexture: 'textures/ceramic-mist.png',
        metalTexture: 'textures/brushed-steel.png',
        bodyColor: '#C9CED3',
        accentColor: '#E8DFCF',
        metalColor: '#9AA1A8',
        bodyRoughness: 0.30,
        bodyMetalness: 0.86,
        accentRoughness: 0.55,
        accentMetalness: 0.04,
        metalRoughness: 0.34,
        metalMetalness: 0.86,
        textureRepeat: [2, 2],
      },
    ],
  },
  grind: {
    min: 1,
    max: 24,
    default: 12,
    dialDegreesPerStep: 9,
  },
  responsive: {
    compactBreakpointPx: 720,
  },
  reducedMotion: {
    query: '(prefers-reduced-motion: reduce)',
    disableAutoRotate: true,
  },
  performance: {
    frameSampleCount: 120,
    p95Rank: 95,
    dragSampleCount: 5,
    rotateLatencyMedianBudgetMs: 50,
    frameP95BudgetMs: 33.4,
    errorRateBudget: 0.01,
    maxFrameIntervalMs: 250,
  },
  keyboard: {
    autoRotate: 'a',
    reset: 'r',
    zoomIn: '+',
    zoomOut: '-',
    rotateLeft: 'arrowleft',
    rotateRight: 'arrowright',
    rotateUp: 'arrowup',
    rotateDown: 'arrowdown',
    materialKeys: ['1', '2', '3'],
  },
});
