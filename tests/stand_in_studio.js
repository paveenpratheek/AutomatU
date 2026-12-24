/* A stand-in for CanvasX Studio in test_servers.py: a page with a token, two
 * engines it starts and stops when asked with that token, and a CanvasX it
 * serves itself. Each engine is a process of its own that ends when told to. */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const me = fileURLToPath(import.meta.url);
const root = path.dirname(path.dirname(me));
const { ports } = JSON.parse(fs.readFileSync(path.join(root, 'studio.config.json'), 'utf8'));
const TOKEN = 'made-up';
const serve = (port, answer) => {
  const s = http.createServer((req, res) => { const [code, body] = answer(req); res.writeHead(code); res.end(typeof body === 'string' ? body : JSON.stringify(body)); });
  s.on('error', (e) => { console.error(`the port ${port} is in use (${e.code})`); process.exit(1); });
  s.listen(port, '127.0.0.1');
};

if (process.argv[2] === 'engine') {
  const [id, folder] = [process.argv[3], process.argv[4]];
  const runtime = path.join(root, folder, 'plugin', 'runtime.json');
  fs.mkdirSync(path.dirname(runtime), { recursive: true });
  fs.writeFileSync(runtime, JSON.stringify({ url: `http://127.0.0.1:${ports[folder]}`, token: `${id}-word` }));
  serve(ports[folder], (req) => {
    if (req.method === 'POST' && req.url === '/api/shutdown' && req.headers[`x-${id}-token`] === `${id}-word`) { setTimeout(() => process.exit(0), 50); return [200, {}]; }
    return [404, {}];
  });
} else {
  if (fs.existsSync(path.join(root, 'broken'))) { console.error('Port 7781 is in use by something else'); process.exit(1); }
  const state = {}, kids = {}, folders = { notex: 'notex', rag: 'ragx' };
  const start = (id) => {
    state[id] = 'starting';
    kids[id] = spawn(process.execPath, [me, 'engine', id, folders[id]], { stdio: 'ignore' });
    kids[id].on('exit', () => { state[id] = 'stopped'; });
    setTimeout(() => { state[id] = 'running'; }, 300);
  };
  serve(ports.studio, (req) => {
    if (req.url === '/') return [200, `<meta name="studio-token" content="${TOKEN}">`];
    if (req.headers['x-studio-token'] !== TOKEN) return [401, {}];
    if (req.url === '/api/host/status') return [200, { engines: ['notex', 'rag'].map((id) => ({ id, state: state[id] || 'stopped' })) }];
    const [, id, verb] = req.url.match(/^\/api\/host\/engines\/(\w+)\/(start|stop)$/) || [];
    if (req.method !== 'POST' || !id) return [404, {}];
    if (verb === 'start') start(id); else kids[id].kill();
    return [200, {}];
  });
  serve(ports.canvasx, () => [200, 'CanvasX']);
  console.log('the stand-in is up');
  if (!fs.existsSync(path.join(root, 'first-run'))) { start('rag'); start('notex'); }
}
