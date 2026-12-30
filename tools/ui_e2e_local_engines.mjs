/* 浏览器判题引擎断流回归。运行 node tools/ui_e2e_local_engines.mjs。
   在随机回环端口以正确 MIME、长度和真实资源前缀返回 HTTP 200，然后断开。
   Python 首次加载失败、Clang 自动重试两次仍失败时，均须能在同一页面从任务
   列表恢复。验证旧进度、提交记录和复习计划不被环境错误改写。 */
import fs from 'node:fs';
import http from 'node:http';
import { gzipSync } from 'node:zlib';
import path from 'node:path';
import { createRequire } from 'node:module';

function loadDep(name, extra) {
  const tries = [createRequire(import.meta.url)];
  const dirs = [process.env.NODE_MODULES_DIR, ...(extra || [])].filter(Boolean);
  for (const d of dirs) tries.push(createRequire(path.join(d, 'noop.js')));
  for (const req of tries) { try { return req(name); } catch (e) { /* 下一个 */ } }
  console.error('找不到 ' + name + '（NODE_MODULES_DIR 或 experiments/pyodide-judge/node_modules）');
  process.exit(3);
}
const puppeteer = loadDep('puppeteer-core', [path.join(process.cwd(), 'experiments', 'pyodide-judge', 'node_modules')]);

const CHROME_PATHS = [process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium',
];
const CHROME = CHROME_PATHS.find(p => p && fs.existsSync(p));
if (!CHROME) { console.error('找不到系统 Chrome/Edge'); process.exit(3); }

const DOCS = path.join(process.cwd(), 'docs');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.json': 'application/json', '.wasm': 'application/wasm', '.gz': 'application/gzip',
  '.zip': 'application/zip', '.py': 'text/plain', '.css': 'text/css' };

let PASS = 0; const FAIL = []; const SKIP = [];
const check = (name, ok, extra) => {
  if (ok) { PASS++; console.log('  [PASS] ' + name + (extra ? '  ' + extra : '')); }
  else { FAIL.push(name); console.log('  [FAIL] ' + name + (extra !== undefined ? '  ' + extra : '')); }
};
const skip = (name, why) => { SKIP.push(name); console.log('  [SKIP] ' + name + (why ? '  ' + why : '')); };
const scope = '/my-pta/';
let cutting = null, errorPage = null;
const downloads = new Map();

function serveDir(root) {
  const srv = http.createServer((req, res) => {
    const urlPath = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (!urlPath.startsWith(scope)) return res.writeHead(404).end();
    const base = path.resolve(root, urlPath.slice(scope.length) || 'index.html');
    if (!base.startsWith(root + path.sep)) return res.writeHead(404).end();
    const name = path.basename(base);
    fs.readFile(base, (err, data) => {
      if (err) return res.writeHead(404).end();
      if (name === errorPage) {
        const body = Buffer.from('<html><body>upstream error</body></html>');
        // WASM 和 gzip 保留原 MIME，模拟只校验长度或 MIME 都无法发现的错误。
        res.writeHead(200, { 'Content-Type': name.endsWith('.zip') ? 'text/html' : MIME[path.extname(base)],
          'Content-Length': body.length, 'Cache-Control': 'max-age=600' });
        console.log('  [错误页] HTTP 200 ' + name + ' ' + body.length + ' 字节');
        res.end(body);
        return;
      }
      // 同时覆盖 HTTP gzip 传输的 WASM 与未二次压缩的 .gz 文件。
      const gzip = name === 'pyodide.asm.wasm';
      if (gzip) data = gzipSync(data, { level: 1 });
      res.writeHead(200, { 'Content-Type': MIME[path.extname(base)] || 'application/octet-stream',
        'Content-Length': data.length, 'Cache-Control': 'no-store',
        ...(gzip ? { 'Content-Encoding': 'gzip' } : {}) });
      if (name === cutting) {
        const bytes = data.subarray(0, 128 * 1024);
        res.write(bytes, () => setTimeout(() => {
          res.destroy();
          downloads.get(name).cuts++;
          console.log('  [断流] ' + name + '  HTTP 200  ' + bytes.length + '/' + data.length + ' 字节');
        }, 50));
        return;
      }
      if (downloads.has(name)) downloads.get(name).full++;
      res.end(data);
    });
  });
  return new Promise(resolve => srv.listen(0, '127.0.0.1', () => resolve(srv)));
}

const snapshot = page => page.evaluate(() => ({
  progress: localProgress(), submissions: localSubmissions(), review: Learning.data().review || {}
}));

async function errorPageRecovery(page, resource) {
  errorPage = path.basename(resource);
  const url = resource + '?probe=error';
  const expected = fs.statSync(path.join(DOCS, resource)).size;
  const bad = await page.evaluate(async url => {
    try { await (await fetch(url)).arrayBuffer(); return false; }
    catch { return true; }
  }, url);
  check(resource + ' 拒绝 HTTP 200 错误页且未写入缓存',
    bad && !await page.evaluate(async url => !!await caches.match(url), url));
  errorPage = null;
  const got = await page.evaluate(async url => (await (await fetch(url)).arrayBuffer()).byteLength, url);
  check(resource + ' 忽略未过期的 HTTP 错误页并重新下载', got === expected);
  const restored = await page.evaluate(async ({ url, type }) => {
    const cache = await caches.open('pta-engine-v1');
    const stale = url + '-old';
    await cache.put(stale, new Response('<html>cached error</html>', { headers: { 'Content-Type': type } }));
    return (await (await fetch(stale)).arrayBuffer()).byteLength;
  }, { url, type: MIME[path.extname(resource)] });
  await page.waitForFunction(async (url, size) => {
    const saved = await caches.match(url);
    return Number(saved?.headers.get('content-length')) === size;
  }, { timeout: 10000 }, url + '-old', expected);
  check(resource + ' 旧缓存中的伪装错误页可恢复', restored === expected);
}

async function exercise(page, p, code, asset, expectedCuts, verdict) {
  console.log('\n[' + p.line + '] #' + p.id + ' ' + p.title);
  await page.evaluate(id => { location.hash = '#/p/' + id; }, p.id);
  await page.waitForFunction(id => CUR?.id === id && document.querySelector('#btnSubmit:enabled')
    && document.querySelector('.cm-content'), {}, p.id);
  await page.click('.cm-content');
  await page.keyboard.sendCharacter(code);
  await page.waitForFunction(source => codeValue() === source, {}, code);

  const before = await snapshot(page);
  const resource = (p.line === 'python' ? 'pyodide/' : 'clang/bin/') + asset;
  const size = fs.statSync(path.join(DOCS, resource)).size;
  const stats = { cuts: 0, full: 0 };
  downloads.set(asset, stats);
  cutting = asset;
  await page.click('#btnSubmit');
  // 断流应立刻可重试，不能等到 90 秒的引擎总超时才结束。
  await page.waitForFunction(pid => Object.values(Learning.data().jobs || {})
    .some(j => j.pid === pid && ['failed','done'].includes(j.status)), { timeout: 30000 }, p.id);
  cutting = null;
  const failed = await page.evaluate(pid => ({
    job: Object.values(Learning.data().jobs).find(j => j.pid === pid),
    hint: document.getElementById('resultBox').innerText
  }), p.id);
  check('真实资源中途断流且未完整下载', stats.cuts === expectedCuts && stats.full === 0, JSON.stringify(stats));
  check('断流未留下缓存残片', !await page.evaluate(async url => !!await caches.match(url), resource));
  check('评测任务进入可重试状态', failed.job.status === 'failed' && /重试/.test(failed.hint)
    && failed.job.error?.includes(asset), failed.job.error);
  check('环境错误未写入成绩、提交或复习进度', JSON.stringify(await snapshot(page)) === JSON.stringify(before));

  await page.evaluate(() => { location.hash = '#/learn/tasks'; });
  const retry = 'button[onclick*="' + failed.job.id + '"]';
  await page.waitForSelector(retry);
  if (p.line === 'python') {
    errorPage = asset;
    await page.click(retry);
    await page.waitForFunction(id => Learning.data().jobs[id]?.status === 'failed', {}, failed.job.id);
    errorPage = null;
    check('重试遇到 200 错误页仍可再次重试，未产生答题记录',
      JSON.stringify(await snapshot(page)) === JSON.stringify(before) &&
      !await page.evaluate(async url => !!await caches.match(url), resource));
    await page.waitForSelector(retry);
  }
  await page.click(retry);
  await page.waitForFunction(id => ['done','failed'].includes(Learning.data().jobs[id]?.status),
    { timeout: 120000 }, failed.job.id);
  const jobs = await page.evaluate(pid => Object.values(Learning.data().jobs).filter(j => j.pid === pid), p.id);
  const after = await snapshot(page);
  const submitted = after.submissions[0];
  const progress = after.progress[p.id];
  check('放行后重新下载并完成原任务', stats.full === 1 && jobs.length === 1
    && jobs[0].id === failed.job.id && jobs[0].status === 'done', jobs[0]?.error || JSON.stringify(stats));
  check('真实判题结果 ' + verdict, jobs[0]?.verdict === verdict && submitted?.problem_id === p.id
    && submitted.verdict === verdict && submitted.total === p.cases.length
    && submitted.passed === (verdict === 'AC' ? p.cases.length : 0)
    && submitted.score === (verdict === 'AC' ? p.total_score : 0), JSON.stringify(submitted));
  check('只计一次提交，保留旧成绩和记录', progress?.attempts === (before.progress[p.id]?.attempts || 0) + 1
    && progress.best_score === p.total_score && after.review[p.id]?.res === verdict
    && (!before.progress[p.id]?.solved_at || progress.solved_at === before.progress[p.id].solved_at)
    && JSON.stringify(after.submissions.slice(1)) === JSON.stringify(before.submissions));
  await page.waitForFunction(async url => !!await caches.match(url), { timeout: 10000 }, resource);
  const bytes = await page.evaluate(async url => (await (await fetch(url)).arrayBuffer()).byteLength, resource);
  check('子路径引擎缓存完整复用，未重复下载', bytes === size && stats.full === 1, bytes + '/' + size);
}

async function run() {
  console.log('== 浏览器判题引擎 · 下载失败重试回归 ==');
  const BANK = JSON.parse(fs.readFileSync(path.join(DOCS, 'problems.json'), 'utf8'));
  const py = BANK.items.find(x => x.line === 'python' && x.title === 'A+B 问题');
  const ds = BANK.items.find(x => x.line === 'cpp' && x.title === '顺序表的建立及遍历');
  console.log('夹具：Python #' + py.id + ' / 数据结构 #' + ds.id + '\n');

  const srv = await serveDir(DOCS);
  const BASE = 'http://127.0.0.1:' + srv.address().port + scope;
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true,
    args: ['--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost', '--disable-dev-shm-usage'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1400, height: 900 });

  try {
    await page.goto(BASE, { waitUntil: 'load' });
    await page.waitForFunction(() => {
      const a = document.getElementById('app');
      return a && a.innerHTML && !a.innerHTML.includes('正在加载');
    }, { timeout: 30000 });

    await page.waitForFunction(() => !!navigator.serviceWorker.controller);
    await page.evaluate(p => {
      document.getElementById('judgeNoticeDismiss')?.click();
      // 在隔离的临时浏览器中模拟已有的满分成绩。
      setLocalProgress(p.id, p.total_score, p.total_score);
      saveLocalSubmission(p, { verdict:'AC', score:p.total_score, passed:p.cases.length,
        total:p.cases.length }, 'old answer', 'cpp');
    }, ds);

    await errorPageRecovery(page, 'clang/bin/memfs.wasm.gz');
    // 个别浏览器会阻止 zip 下载，明确标注跳过 Python 的原因，仍执行 C++。
    const zipWant = fs.statSync(path.join(DOCS, 'pyodide', 'python_stdlib.zip')).size;
    const zipGot = await page.evaluate(async () => {
      try {
        const r = await fetch('pyodide/python_stdlib.zip');
        return { status: r.status, bytes: (await r.arrayBuffer()).byteLength };
      } catch (error) { return { error: String(error) }; }
    });
    if (zipGot.status === 200 && zipGot.bytes === zipWant) {
      console.log('[0] Python 标准库完整到达浏览器（' + zipGot.bytes + ' 字节）');
      await errorPageRecovery(page, 'pyodide/python_stdlib.zip');
      await errorPageRecovery(page, 'pyodide/pyodide.asm.wasm');
      await exercise(page, py, 'print(sum(map(int,input().split())))', 'pyodide.asm.wasm', 1, 'AC');
    } else skip('Python 引擎断流恢复', '标准库未完整下载 ' + JSON.stringify(zipGot));
    // Clang 首次请求和两轮自动重试均断开，手动重试应正常编译并判错。
    await exercise(page, ds, 'int main(void){return 0;}', 'clang.wasm.gz', 3, 'WA');
  } finally {
    await browser.close(); srv.close();
  }

  console.log('\n==================================================================');
  console.log('通过 ' + PASS + ' 项，失败 ' + FAIL.length + ' 项' +
    (SKIP.length ? '，跳过 ' + SKIP.length + ' 项（环境）' : '') +
    (!FAIL.length && !SKIP.length ? '，全部通过 ✅' : ''));
  if (SKIP.length) { console.log('跳过项：'); SKIP.forEach(f => console.log('  - ' + f)); }
  if (SKIP.length) process.exitCode = 1;
  if (FAIL.length) { console.log('失败项：'); FAIL.forEach(f => console.log('  - ' + f)); process.exit(1); }
}

run().catch(e => { console.error(e); process.exit(2); });
