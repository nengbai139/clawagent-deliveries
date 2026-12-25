import modelUrl from '../assets/product-model.glb';
import textureUrl from '../assets/texture-diffuse.png';

globalThis.__SHOWCASE_ASSET_OVERRIDES__ = Object.freeze({
  model: modelUrl,
  texture: textureUrl,
});

await import('../solution/main.js');
