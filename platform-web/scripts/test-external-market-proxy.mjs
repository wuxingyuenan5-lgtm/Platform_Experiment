import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createServer, loadConfigFromFile } from 'vite';
import http from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import { resolve } from 'node:path';
const ip = '127.0.0.1';
const open = async (s) => {
  s.listen(0, ip);
  await once(s, 'listening');
  return 'http://' + ip + ':' + s.address().port;
};
const fake = {
  Cookie: 'vg_session=synthetic',
  Authorization: 'Bearer dummy',
  'X-CSRF-Token': 'synthetic',
  'X-Api-Key': 'synthetic',
  'Proxy-Authorization': 'Basic test',
};
let hits = 0;
const backend = http.createServer((req, res) => {
  hits++;
  res.writeHead(200, {
    'Content-Type': 'application/json',
    'Set-Cookie': ['mock=1; Path=/', 'mock2=2; Path=/'],
  });
  res.end(JSON.stringify({ path: req.url, headers: req.headers }));
});
const dest = await open(backend);
function probe(origin, path, headers = fake) {
  return new Promise((ok, no) => {
    const request = http.get(origin + path, { headers, agent: false }, (res) => {
      let body = '';
      res.on('data', (d) => (body += d));
      res.on('end', () => ok({ status: res.statusCode, cookies: res.headers['set-cookie'], body }));
    });
    request.setTimeout(3000, () => request.destroy(new Error('timeout')));
    request.on('error', no);
  });
}
async function check(name, origin) {
  for (const [src, expected] of [
    ['/external-market/okx?test=1', '/v3/c2c/tradingOrders/books?test=1'],
    ['/external-market/barker/list?test=1', '/api/list?test=1'],
    ['/api/v1/mock', '/api/v1/mock'],
  ]) {
    const out = await probe(origin, src);
    assert.equal(out.status, 200);
    const data = JSON.parse(out.body);
    assert.equal(data.path, expected);
    const inner = src.startsWith('/api/v1');
    for (const [key, value] of Object.entries(fake)) {
      if (inner && key === 'Proxy-Authorization') continue;
      assert.equal(data.headers[key.toLowerCase()], inner ? value : undefined, key);
    }
    assert.equal(out.cookies?.length, inner ? 2 : undefined);
    console.log(name, src, 'OK');
  }
  const prev = hits;
  await probe(origin, '/external-market/usd', {});
  assert.equal(hits, prev);
  console.log(name, 'USD route absent');
}
let server,
  vite,
  caddy,
  stderr = '';
try {
  const loaded = await loadConfigFromFile(
    { command: 'serve', mode: 'development' },
    resolve('vite.config.ts'),
  );
  const proxy = loaded.config.server.proxy;
  assert.deepEqual(
    Object.keys(proxy)
      .filter((k) => k.startsWith('/external-market/'))
      .sort(),
    ['/external-market/barker', '/external-market/okx'],
  );
  for (const p of Object.values(proxy)) p.target = dest;
  vite = await createServer({
    configFile: false,
    logLevel: 'error',
    server: { middlewareMode: true, hmr: false, proxy, watch: null },
    appType: 'custom',
    optimizeDeps: { disabled: true },
  });
  server = http.createServer((req, res) =>
    vite.middlewares(req, res, () => {
      res.writeHead(404);
      res.end();
    }),
  );
  await check('Vite', await open(server));
  const reserved = http.createServer(),
    origin = await open(reserved);
  await new Promise((r) => reserved.close(r));
  const template = readFileSync('../deploy/Caddyfile.windows', 'utf8');
  assert.doesNotMatch(template, /open\.er-api\.com|external-market\/usd/);
  const cfg = template
    .replace('admin 127.0.0.1:2019', 'admin off\n persist_config off')
    .replace('http://127.0.0.1:4373', origin)
    .replace(/reverse_proxy (https?:\/\/\S+|127\.0\.0\.1:\d+)/g, 'reverse_proxy ' + dest)
    .replaceAll('{$PLATFORM_WEB_ASSET_DIR}', '"dist"')
    .replaceAll('{$PLATFORM_WEB_RELEASE_DIR}', '"dist"');
  assert.doesNotMatch(
    cfg,
    /admin 127|http:\/\/127\.0\.0\.1:4373|reverse_proxy (?!http:\/\/127\.0\.0\.1:)/,
  );
  assert.ok(cfg.split('reverse_proxy ' + dest).length === 6);
  caddy = spawn(
    resolve('../.codex/tools/caddy/caddy.exe'),
    ['run', '--adapter', 'caddyfile', '--config', '-'],
    { windowsHide: true, stdio: ['pipe', 'ignore', 'pipe'] },
  );
  caddy.stderr.on('data', (d) => (stderr += d));
  caddy.stdin.end(cfg);
  for (let i = 0; i < 60; i++) {
    if (caddy.exitCode !== null) throw new Error(stderr);
    try {
      await probe(origin, '/api/v1/ready', {});
      break;
    } catch {
      await sleep(80);
    }
  }
  await check('Caddy', origin);
} finally {
  if (caddy && caddy.exitCode === null) caddy.kill();
  if (server) server.close();
  if (vite) await vite.close();
  backend.close();
}
