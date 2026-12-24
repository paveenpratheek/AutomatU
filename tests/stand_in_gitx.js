/* A stand-in for GitX's server in test_servers.py: it says who it is, as GitX's does. */
import http from 'node:http';

const port = Number(process.env.GITX_BROKER_PORT);
http.createServer((req, res) => {
  res.writeHead(req.url === '/health' ? 200 : 404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ ok: true, service: 'gitx-broker', port, activeRepoName: 'a project' }));
}).listen(port, '127.0.0.1', () => console.log('the stand-in for GitX is up'));
