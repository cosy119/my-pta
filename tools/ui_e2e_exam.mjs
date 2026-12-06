/* ===================================================================
   组卷 + 考试历史（#/exam、#/exam/<id>、首页三块卡）—— 真 Chrome 端到端

   为什么要有这一份
   ----------------
   组卷这块最容易「看着对、实际错」的三件事：
     ① 抽出来的卷子**份数对不上**（去重、按考点轮转出错都会少题或多题）；
     ② 交卷后分数还在变 —— 那就不是快照，历史就没意义了；
     ③ 交卷后作答按钮还留着 —— 点了没反应，纯骗人。
   所以断言压在「数量 / 分数不变 / 控件消失」这三处。

   两轮
   ----
   ① **在线**（真 uvicorn + 测试库）：首页三块卡、组卷台可抽题、出 5 题卷、
      答一题、交卷定分、交卷后再刷同题分数不变、历史里能翻到、能删。
   ② **离线**（只服务 docs/，没有后端）：组卷台给说明、按钮禁用，不假装能出卷。

   用法（仓库根目录）：
     NODE_MODULES_DIR=<含 puppeteer-core 的目录> node tools/ui_e2e_exam.mjs
   =================================================================== */
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';

function loadDep(name, extra) {
  const tries = [createRequire(import.meta.url)];
  const dirs = [process.env.NODE_MODULES_DIR, ...(extra || [])].filter(Boolean);
  for (const d of dirs) tries.push(createRequire(path.join(d, 'noop.js')));
  for (const req of tries) {
    try { return req(name); } catch (e) { /* 试下一个 */ }
  }
  console.error('找不到 ' + name + '。\n'
    + '  装：npm install ' + name + '\n'
    + '  然后：NODE_MODULES_DIR=<含它的目录> node tools/ui_e2e_exam.mjs');
  process.exit(3);
}
const puppeteer = loadDep('puppeteer-core',
  [path.join(process.cwd(), 'experiments', 'pyodide-judge', 'node_modules')]);

const CHROME_PATHS = [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
];
const CHROME = CHROME_PATHS.find(p => fs.existsSync(p));
if (!CHROME) { console.error('找不到系统 Chrome/Edge'); process.exit(3); }

const ROOT = process.cwd();
const PY = process.env.PTA_PY || 'D:/Pythontools/Python/python.exe';
const LIVE_PORT = 8821;
const LIVE_WEB_PORT = 8822;   // docs/ + /api 反代
const STATIC_PORT = 8823;     // docs/ 纯静态（无后端）

let passed = 0, failed = 0;
const fails = [];
function ok(name, cond, extra) {
  if (cond) { passed++; console.log('  [OK]   ' + name + (extra ? '  -- ' + extra : '')); }
  else { failed++; fails.push(name); console.log('  [FAIL] ' + name + (extra ? '  -- ' + extra : '')); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

const MIME = { '.html':'text/html; charset=utf-8', '.js':'text/javascript; charset=utf-8',
  '.json':'application/json; charset=utf-8', '.css':'text/css; charset=utf-8',
  '.wasm':'application/wasm', '.txt':'text/plain; charset=utf-8', '.mjs':'text/javascript; charset=utf-8' };

/* 两种模式都服务 docs/（发布产物）；在线模式把 /api/ 反代到 uvicorn，
   这正是「Pages 静态前端 + Render 后端」的真实形态。 */
function serveStatic(dir, port, apiProxy) {
  return new Promise((resolve, reject) => {
    const srv = http.createServer((req, res) => {
      const pathname = decodeURIComponent(String(req.url || '/').split('?')[0]);
      if (apiProxy && pathname.startsWith('/api/')) {
        const up = http.request({
          host: '127.0.0.1', port: apiProxy, path: req.url, method: req.method, headers: req.headers,
        }, ur => { res.writeHead(ur.statusCode || 502, ur.headers); ur.pipe(res); });
        up.on('error', () => { res.writeHead(502); res.end('bad gateway'); });
        req.pipe(up);
        return;
      }
      const p = pathname === '/' ? '/index.html' : pathname;
      const f = path.join(dir, p.replace(/^\/+/, ''));
      if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
        res.writeHead(404); res.end('not found'); return;
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(f).toLowerCase()] || 'application/octet-stream' });
      fs.createReadStream(f).pipe(res);
    });
    srv.on('error', reject);
    srv.listen(port, '127.0.0.1', () => resolve(srv));
  });
}

async function waitApp(page, sel, timeout = 90000) {
  await page.waitForFunction(() => {
    const a = document.getElementById('app');
    return !!a && a.innerHTML.length > 0 && !/class="loading"/.test(a.innerHTML);
  }, { timeout });
  if (sel) await page.waitForSelector(sel, { timeout });
}

async function waitJson(url, tries = 200) {
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url);
      if (r.ok) return await r.json();
    } catch (e) { /* 还没起来 */ }
    await sleep(400);
  }
  return null;
}

/* 卷面统计里的「得分 / 满分」原样取出来做前后对比 */
function statText(page) {
  return page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('#exStats .setStats > div'))
      .find(x => /得分/.test(x.textContent));
    return b ? b.textContent.trim() : '';
  });
}

/* ---------- 一、在线（真后端 + 测试库） ---------- */
async function runOnline(browser) {
  console.log('\n[1] 在线模式（真 uvicorn + 测试库）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
  // 交卷有 confirm()，不接管对话框会一直卡住
  page.on('dialog', d => d.accept());

  const base = `http://127.0.0.1:${LIVE_WEB_PORT}`;

  /* --- 首页三块卡（P2 加的聚合层） --- */
  await page.goto(base + '/#/', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await waitApp(page, '#homeCards .hcard');
  const cards = await page.evaluate(() => Array.from(document.querySelectorAll('#homeCards .hcard'))
    .map(c => ((c.querySelector('.hcardT') || {}).textContent || '').trim()));
  ok('首页三块卡都在（今天 / 待复习 / 考点或最弱考点）', cards.length === 3, cards.join(' | '));
  ok('第一块是「今天」', cards[0] === '今天', cards[0]);
  ok('第二块是「待复习」', cards[1] === '待复习', cards[1]);
  ok('第三块是「最弱考点」或「考点」', ['最弱考点', '考点'].includes(cards[2]), cards[2]);
  ok('「最弱考点」卡对新用户不显示 0%（只从练过的考点里挑）',
    cards[2] !== '最弱考点' || await page.evaluate(() =>
      !/^0%/.test(((document.querySelector('#homeCards .hcard') || {}).textContent || '').trim())));

  /* --- 组卷台 --- */
  await page.goto(base + '/#/exam', { waitUntil: 'domcontentloaded' });
  await waitApp(page, '.exPanel');
  ok('组卷台渲染出「范围 / 难度 / 题量」三行', await page.evaluate(() =>
    document.querySelectorAll('.exPanel .exRow').length === 3));
  ok('顶栏「组卷」高亮', await page.evaluate(() =>
    (document.getElementById('navExam') || {}).className === 'on'));

  // 等「可抽题数」算完（先显示「正在算…」）
  await page.waitForFunction(() => {
    const p = document.getElementById('exPool');
    return !!p && !/正在算/.test(p.textContent);
  }, { timeout: 30000 });
  const poolTxt = await page.evaluate(() => document.getElementById('exPool').textContent);
  ok('可抽题数算出来了（不是「正在算…」）', /\d/.test(poolTxt), poolTxt.trim().slice(0, 30));
  ok('「生成试卷」按钮可点', await page.evaluate(() => !document.getElementById('exGo').disabled));

  // 选 5 题再出卷（默认 10 题，抽 5 条断言起来快、失败信息也短）
  await page.evaluate(() => {
    const sels = document.querySelectorAll('.exPanel select');
    const cnt = sels[sels.length - 1];
    cnt.value = '5';
    cnt.dispatchEvent(new Event('change', { bubbles: true }));
  });
  await sleep(800);
  await page.evaluate(() => document.getElementById('exGo').click());
  await page.waitForFunction(() => /^#\/exam\/\d+/.test(location.hash), { timeout: 30000 });
  await waitApp(page, '#exItems .exItem');

  /* --- 卷面 --- */
  const paper = await page.evaluate(() => ({
    title: (document.querySelector('.setTitle') || {}).textContent || '',
    n: document.querySelectorAll('#exItems .exItem').length,
    no: Array.from(document.querySelectorAll('#exItems .exNo')).map(x => x.textContent),
    ans: document.querySelectorAll('#exItems .exAns').length,
    hasClose: Array.from(document.querySelectorAll('button')).some(b => b.textContent.trim() === '交卷'),
  }));
  ok('卷子正好 5 题', paper.n === 5, 'got=' + paper.n);
  ok('卷面序号是 01…05（抽题顺序定了）',
    paper.no.join(',') === '01,02,03,04,05', paper.no.join(','));
  ok('题目不重复（5 个不同 pid）', await page.evaluate(() => {
    const ids = Array.from(document.querySelectorAll('#exItems a[href^="#/p/"]'))
      .map(a => a.getAttribute('href'));
    return new Set(ids).size === 5;
  }));
  ok('还开着的卷子有「交卷」按钮', paper.hasClose);
  ok('还开着的卷子，理论题带作答区', paper.ans > 0, 'ans=' + paper.ans);

  /* --- 答一道理论题 --- */
  const answered = await page.evaluate(() => {
    const box = document.querySelector('#exItems .exAns');
    if (!box) return 0;
    const pid = parseInt(box.getAttribute('data-ex'), 10);
    const c = box.querySelector('.choice');
    if (c) {
      c.querySelector('input').checked = true;
      if (typeof exPick === 'function') exPick(c.querySelector('input'));
      return pid;
    }
    const inp = document.querySelector('#exIn' + pid);
    if (inp) { inp.value = 'x'; return pid; }
    return 0;
  });
  ok('找到一道能直接作答的题', answered > 0, 'pid=' + answered);
  if (answered) {
    await page.evaluate(pid => {
      const box = document.querySelector('#exItems .exAns[data-ex="' + pid + '"]');
      const btn = Array.from(document.querySelectorAll('#exItems button'))
        .find(b => /提交答案/.test(b.textContent) && b.closest('details')
          .querySelector('.exAns[data-ex="' + pid + '"]'));
      (btn || { click: () => {} }).click();
    }, answered);
    // 等到「正在判题…」结束
    await page.waitForFunction(pid => {
      const m = document.getElementById('exMsg' + pid);
      return !!m && m.textContent && !/正在判题/.test(m.textContent);
    }, { timeout: 30000 }, answered).catch(() => {});
    const msg = await page.evaluate(pid =>
      ((document.getElementById('exMsg' + pid) || {}).textContent || '').trim(), answered);
    ok('提交答案后这一题有判定结果', !!msg && !/正在判题/.test(msg), msg.slice(0, 40));
  }

  /* --- 交卷 --- */
  await page.evaluate(() => {
    Array.from(document.querySelectorAll('button'))
      .find(b => b.textContent.trim() === '交卷').click();
  });
  await page.waitForFunction(() => !!document.querySelector('.banner.modeNotice'),
    { timeout: 30000 });
  const closedState = await page.evaluate(() => ({
    banner: (document.querySelector('.banner.modeNotice') || {}).textContent || '',
    ans: document.querySelectorAll('#exItems .exAns').length,
    submitBtns: Array.from(document.querySelectorAll('#exItems button'))
      .filter(b => /提交答案|刷新状态/.test(b.textContent)).length,
    msgs: Array.from(document.querySelectorAll('#exItems .exMsg'))
      .map(m => m.textContent.trim()).filter(Boolean).length,
    opened: document.querySelectorAll('#exItems details[open]').length,
  }));
  ok('交卷后顶部出现「已交卷」横幅', /已交卷/.test(closedState.banner), closedState.banner.slice(0, 30));
  ok('★★ 交卷后作答区全部收掉（按钮不骗人）', closedState.ans === 0, 'ans=' + closedState.ans);
  ok('交卷后每题都提示「已交卷」', closedState.msgs >= 5, 'msgs=' + closedState.msgs);
  ok('交卷后折叠块默认收起', closedState.opened === 0, 'open=' + closedState.opened);

  /* --- ★★ 快照：交卷后再刷同一题，这次分数不许变 --- */
  const before = await statText(page);
  await page.evaluate(async () => {
    const pid = parseInt(document.querySelector('#exItems a[href^="#/p/"]')
      .getAttribute('href').split('/').pop(), 10);
    const tok = localStorage.getItem('pta.userToken') || '';
    await fetch('/api/submissions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-User-Token': tok },
      body: JSON.stringify({ problem_id: pid, code: 'A', lang: 'text', interpreter: 'text' }),
    });
  });
  await sleep(1500);
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitApp(page, '#exItems .exItem');
  const after = await statText(page);
  ok('★★ 交卷后再提交同题，卷面分数不变（快照生效）',
    before === after && !!before, 'before=' + before + ' after=' + after);

  /* --- 历史 --- */
  await page.goto(base + '/#/exam', { waitUntil: 'domcontentloaded' });
  await waitApp(page, '#exHist');
  const hist = await page.evaluate(() => {
    const rows = document.querySelectorAll('#exHist table tbody tr');
    const first = rows[0];
    return {
      n: rows.length,
      text: first ? first.textContent : '',
      status: first ? (first.querySelector('.pill') || {}).textContent : '',
      hasLink: !!(first && first.querySelector('a[href^="#/exam/"]')),
    };
  });
  ok('考试历史里能看到这份卷子', hist.n === 1, 'rows=' + hist.n);
  ok('历史行状态是「已交卷」', /已交卷/.test(hist.status || ''), hist.status);
  ok('历史行的试卷名可点进去', hist.hasLink);
  ok('历史行显示得分', /\d+\s*分/.test(hist.text));

  /* --- 删除 --- */
  await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('#exHist button'))
      .find(x => x.textContent.trim() === '删除');
    if (b) b.click();
  });
  await sleep(1200);
  const left = await page.evaluate(() => document.querySelectorAll('#exHist table tbody tr').length);
  ok('删除后历史清空', left === 0, 'rows=' + left);

  ok('全程没有 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));
  await page.close();
}

/* ---------- 二、离线（发布产物 docs/，没有后端） ---------- */
async function runOffline(browser) {
  console.log('\n[2] 离线模式（只服务 docs/，没有后端）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('dialog', d => d.accept());
  const base = `http://127.0.0.1:${STATIC_PORT}`;

  await page.goto(base + '/#/exam', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await waitApp(page, '.exPanel');

  ok('离线也能打开组卷台（不白屏）', await page.evaluate(() =>
    !!document.querySelector('.exPanel')));
  ok('离线时「生成试卷」是禁用的（不假装能出卷）', await page.evaluate(() =>
    document.getElementById('exGo').disabled === true));
  ok('离线时给了「要连后端」的说明', await page.evaluate(() => {
    const t = document.getElementById('app').textContent;
    return /离线|后端/.test(t);
  }), await page.evaluate(() => {
    const b = document.querySelector('.banner, .hintline, .empty');
    return (b ? b.textContent : '').trim().slice(0, 40);
  }));
  ok('离线时考试历史区说明存在服务端', await page.evaluate(() => {
    const h = document.getElementById('exHist');
    return !!h && /离线|后端|服务端/.test(h.textContent);
  }));
  ok('离线全程没有 JS 抛错', errs.length === 0, errs.slice(0, 2).join(' | '));
  await page.close();
}

/* ---------- main ---------- */
console.log('='.repeat(72));
console.log('组卷 / 考试历史 / 首页三块卡 —— 真 Chrome 端到端');
console.log('='.repeat(72));
console.log('Chrome:', CHROME);

const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'pta-ex-'));

const dbPath = path.join(ROOT, 'data', '_bank_test.db');
const procs = [];
const be = spawn(PY, ['-m', 'uvicorn', 'app.main:app',
  '--host', '127.0.0.1', '--port', String(LIVE_PORT), '--log-level', 'warning'], {
  cwd: ROOT, env: Object.assign({}, process.env, { PTA_DB: dbPath }),
  stdio: ['ignore', 'ignore', 'pipe'],
});
procs.push(be);
be.stderr.on('data', d => { const s = String(d); if (/Traceback|Error/.test(s)) console.error('[uvicorn] ' + s.slice(0, 400)); });

let srv1 = null, srv2 = null, browser = null;
try {
  const health = await waitJson(`http://127.0.0.1:${LIVE_PORT}/api/health`);
  if (!health) throw new Error('后端没起来（uvicorn 启动失败？）');
  console.log('后端就绪：' + health.db);

  srv1 = await serveStatic(path.join(ROOT, 'docs'), LIVE_WEB_PORT, LIVE_PORT);
  srv2 = await serveStatic(path.join(ROOT, 'docs'), STATIC_PORT);
  console.log('在线前端：http://127.0.0.1:' + LIVE_WEB_PORT + '   离线前端：http://127.0.0.1:' + STATIC_PORT);

  browser = await puppeteer.launch({
    executablePath: CHROME,
    headless: 'new',
    userDataDir,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--no-first-run',
           '--disable-features=Translate', '--lang=zh-CN'],
    defaultViewport: { width: 1280, height: 900 },
  });

  await runOnline(browser);
  await runOffline(browser);
} catch (e) {
  failed++;
  fails.push('异常：' + String(e && e.message || e));
  console.error('\n[异常] ' + (e && e.stack || e));
} finally {
  if (browser) { try { await browser.close(); } catch (e) {} }
  if (srv1) { try { srv1.close(); } catch (e) {} }
  if (srv2) { try { srv2.close(); } catch (e) {} }
  for (const p of procs) { try { p.kill(); } catch (e) {} }
  try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch (e) {}
}

console.log('\n' + '='.repeat(72));
console.log(`通过 ${passed} 项 / 失败 ${failed} 项`);
if (fails.length) console.log('失败项：\n  - ' + fails.join('\n  - '));
console.log('='.repeat(72));
process.exit(failed ? 1 : 0);
