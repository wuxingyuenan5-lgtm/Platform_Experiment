const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const port = Number(process.env.PLATFORM_VISUAL_FRONTEND_PORT);
const upstream = Number(process.env.PLATFORM_VISUAL_BACKEND_PORT);
const releases = path.resolve('../.codex/releases/web');
const release = JSON.parse(fs.readFileSync(path.join(releases, 'current.json'), 'utf8').replace(/^\uFEFF/, '')).release;
const shared = path.join(releases, 'shared');
assert.ok(port !== 4373 && upstream !== 8000 && port > 1024 && upstream > 1024);
const types = {'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css','.png':'image/png','.svg':'image/svg+xml','.woff2':'font/woff2','.json':'application/json'};
http.createServer((request, response) => {
  const url = new URL(request.url, 'http://127.0.0.1');
  if (url.pathname.startsWith('/api/')) {
    const api = http.request({hostname:'127.0.0.1',port:upstream,path:request.url,method:request.method,headers:request.headers}, result => {
      response.writeHead(result.statusCode,result.headers);
      result.pipe(response);
    });
    api.on('error',()=>{response.writeHead(502).end();});
    request.pipe(api);
    return;
  }
  const relative = decodeURIComponent(url.pathname).replace(/^\/+/, '') || 'index.html';
  const directory = relative.startsWith('assets/') ? shared : release;
  const file = path.resolve(directory,relative);
  if (!file.startsWith(directory+path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
    response.writeHead(404).end();
    return;
  }
  response.writeHead(200,{'Content-Type':types[path.extname(file)] || 'application/octet-stream'});
  fs.createReadStream(file).pipe(response);
}).listen(port,'127.0.0.1');
