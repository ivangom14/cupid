// Servidor estático mínimo (sin dependencias) para el prototipo de rediseño.
// Sirve este directorio y expone las fotos de demo de la app en /photos sin copiarlas.
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const photosDir = resolve(here, '../../apps/mobile/assets/demo-photos');
const PORT = Number(process.env.PORT ?? 5180);
const HOST = process.env.HOST ?? '127.0.0.1';
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.md': 'text/markdown; charset=utf-8',
  '.json': 'application/json', '.webp': 'image/webp', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.svg': 'image/svg+xml', '.woff2': 'font/woff2',
};

function safeJoin(root, urlPath) {
  const p = normalize(join(root, decodeURIComponent(urlPath)));
  return p === root || p.startsWith(root + sep) ? p : null;
}

createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://x');
  let file;
  if (url.pathname.startsWith('/photos/')) file = safeJoin(photosDir, url.pathname.slice(8));
  else file = safeJoin(resolve(here), url.pathname === '/' ? 'index.html' : url.pathname.slice(1));
  try {
    if (!file || !(await stat(file)).isFile()) throw new Error('404');
    res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream', 'Cache-Control': 'no-cache' });
    res.end(await readFile(file));
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('No encontrado');
  }
}).listen(PORT, HOST, () => {
  console.log(`\n  Prototipo de rediseño de cupii → http://${HOST}:${PORT}\n`);
});
