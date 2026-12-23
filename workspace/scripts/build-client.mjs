import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const outdir = path.join(root, 'client', 'dist');

await build({
  entryPoints: [path.join(root, 'client', 'src', 'main.jsx')],
  outfile: path.join(outdir, 'app.js'),
  bundle: true,
  format: 'iife',
  jsx: 'automatic',
  platform: 'browser',
  target: ['es2020'],
  define: { 'process.env.NODE_ENV': '"production"' },
  logLevel: 'warning',
});
console.log('built client/dist/app.js');
