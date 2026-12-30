/* ===================================================================
   考点层（#/kp、#/kp/<id>）—— 真 Chrome 端到端测试

   为什么要有这一份
   ----------------
   P1 把 1807 个零散标签归成 76 个考点，前端全靠一层聚合：卡片按科目筛、
   点进去按「分节教学路径 → 难度」列题、做完题回来进度要跟着动。
   这三件事有任何一件断了，页面看着都正常 —— 只是数字不对。
   所以断言必须落在「数字」和「顺序」上，不能只验「页面有内容」。

   两轮
   ----
   ① **在线**（真 uvicorn + 测试库）：卡片数字、tab 筛选、进考点后题序
      与 `/api/kp/<id>` 完全一致、标一道已掌握后卡片进度不再显示「—」。
   ② **离线**（只服务 docs/，没有后端）：`bank/kp.json` 兜底能出 76 张卡，
      进度一律「—」，进考点照样有题表。

   用法（仓库根目录）：
     NODE_MODULES_DIR=<含 puppeteer-core 的目录> node tools/ui_e2e_kp.mjs

   默认用系统 Chrome/Edge，不下载浏览器；用独立 user-data-dir，不碰你日常 profile。
   =================================================================== */
import fs from 'node:fs';
import { executablePath as CHROME } from './ui_browser.mjs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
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
    + '  然后：NODE_MODULES_DIR=<含它的目录> node tools/ui_e2e_kp.mjs');
  process.exit(3);
}
const puppeteer = loadDep('puppeteer-core',
  [path.join(process.cwd(), 'experiments', 'pyodide-judge', 'node_modules')]);

const ROOT = process.cwd();
const PY = process.env.PTA_PY || (process.platform === 'win32' ? 'python' : 'python3');
const LIVE_PORT = 8811;
const LIVE_WEB_PORT = 8812;   // docs/ + /api 反代
const STATIC_PORT = 8813;     // docs/ 纯静态（无后端）

let passed = 0, failed = 0;
const fails = [];
function ok(name, cond, extra) {
  if (cond) { passed++; console.log('  [OK]   ' + name + (extra ? '  -- ' + extra : '')); }
  else { failed++; fails.push(name); console.log('  [FAIL] ' + name + (extra ? '  -- ' + extra : '')); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* ---------- 静态服务（只用 node，不引额外依赖） ----------
   ★ 不能直接访问 uvicorn 的 `/`：页面里的 judge_text.js 等是相对路径，
     后端只把 web/ 挂在 /static，`/judge_text.js` 会 404 → 脚本全灭。
   所以两种模式都服务 docs/（发布产物），在线模式把 /api/ 反代到 uvicorn
   —— 这正是「Pages 静态前端 + Render 后端」的真实形态。 */
const MIME = { '.html':'text/html; charset=utf-8', '.js':'text/javascript; charset=utf-8',
  '.json':'application/json; charset=utf-8', '.css':'text/css; charset=utf-8',
  '.wasm':'application/wasm', '.txt':'text/plain; charset=utf-8', '.mjs':'text/javascript; charset=utf-8' };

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

/* 等「真渲染完」，不是等「网络闲了」。判据：不再有 loading 骨架 + 目标元素出现。 */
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

/* 把一道题标成「真的通过了」（mastery.solved_at 非空）。

   ★ 为什么直接写测试库，而不是走界面：这里唯一要验的是
     「后端数据变了 → 卡片进度跟着变」这条链（kpLoad 曾因缓存不动）。
     真提交要猜到某道题的正确答案，跟这条链无关，反而更脆。
     真实提交→AC→solved_at 的路径由 tools/httptest_mastery.py 覆盖。
   ★ 也不能用 PATCH /api/mastery {level:2} 代替：那是「自评掌握度」，
     界面文案就写着「与答题成绩独立」，考点进度按 solved_at 算，两者不通。 */
function seedSolved(dbPath, token, pid) {
  const code = `
import sqlite3, sys
db, tok, pid = sys.argv[1], sys.argv[2], int(sys.argv[3])
c = sqlite3.connect(db)
row = c.execute("SELECT id FROM users WHERE token=?", (tok,)).fetchone()
if not row:
    sys.exit("no such user: " + tok)
c.execute("""INSERT INTO mastery (user_id, problem_id, attempts, ac_count, best_score,
                                 last_verdict, last_at, solved_at)
             VALUES (?, ?, 1, 1, 100, 'AC', '2026-12-06 16:00:00', '2026-12-06 16:00:00')
             ON CONFLICT(user_id, problem_id) DO UPDATE SET
               solved_at = excluded.solved_at, best_score = excluded.best_score""", (row[0], pid))
c.commit()
print("seeded", row[0], pid)
`;
  const p = spawnSync(PY, ['-', dbPath, token, String(pid)], { input: code, encoding: 'utf-8' });
  if (p.status !== 0) throw new Error('seeding 失败：' + (p.stderr || p.stdout));
  return String(p.stdout || '').trim();
}

/* 在线库和发布版的题号可能不同。各自核对题序，跨版本核对完整题名集合。 */
function tableTitles(page) {
  return page.evaluate(() => Array.from(document.querySelectorAll('table.ptable tbody .c-tt a'),
    a => a.textContent).sort());
}

function tablePids(page) {
  return page.evaluate(() => Array.from(document.querySelectorAll('table.ptable tbody tr'))
    .map(tr => {
      const a = tr.querySelector('a[href^="#/p/"]');
      return a ? parseInt(a.getAttribute('href').split('/').pop(), 10) : 0;
    }).filter(Boolean));
}

async function checkCoverage(page, mode) {
  const state = await page.evaluate(() => ({
    caption: document.querySelector('.kpSub')?.textContent || '',
    footer: !!document.querySelector('.kpFoot'),
    total: PROBLEMS.length,
  }));
  ok(mode + '全部题目已归入考点且隐藏未归类提示',
    state.total === 1986 && state.caption.includes('覆盖 ' + state.total + ' / ' + state.total + ' 道题')
    && !state.footer, state.caption);
}

/* ---------- 一、在线（真后端 + 测试库） ---------- */
async function runOnline(browser) {
  console.log('\n[1] 在线模式（真 uvicorn + 测试库）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });

  const base = `http://127.0.0.1:${LIVE_WEB_PORT}`;
  await page.goto(base + '/#/kp', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await waitApp(page, '.kpGrid .kpCard');

  ok('顶栏有「考点」入口且高亮', await page.evaluate(() => {
    const a = document.getElementById('navKp');
    return !!a && a.textContent.trim() === '考点' && a.classList.contains('on');
  }));
  ok('页面标题是「考点」', await page.evaluate(() =>
    (document.querySelector('.kpTitle') || {}).textContent === '考点'));

  const allN = await page.evaluate(() => document.querySelectorAll('.kpGrid .kpCard').length);
  ok('全部考点卡片 76 张', allN === 76, 'got=' + allN);
  await checkCoverage(page, '在线');
  ok('tab「全部」上的数字与卡片数一致', await page.evaluate(n => {
    const t = document.querySelector('.kpTab.on') || document.querySelector('.kpTab');
    return !!t && new RegExp('\\b' + n + '\\b').test(t.textContent);
  }, allN));

  // 新用户：一张卡都没练过 → 进度位显示「—」而不是 0%
  const zeroN = await page.evaluate(() =>
    document.querySelectorAll('.kpGrid .kpCard .kpPct.zero').length);
  ok('新用户卡片进度显示「—」（不显示 0%）', zeroN === allN, zeroN + '/' + allN);

  // 按科目筛：卡片数、tab 高亮、localStorage 记住选择
  const pyTab = await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('.kpTab')).find(x => /Python/i.test(x.textContent));
    return b ? b.textContent.trim() : '';
  });
  ok('有 Python 科目的 tab', !!pyTab, pyTab);
  await page.evaluate(() => {
    Array.from(document.querySelectorAll('.kpTab')).find(x => /Python/i.test(x.textContent)).click();
  });
  await sleep(500);
  const pyN = await page.evaluate(() => document.querySelectorAll('.kpGrid .kpCard').length);
  ok('筛 Python 后卡片 19 张', pyN === 19, 'got=' + pyN);
  ok('选中的 tab 高亮在 Python 上', await page.evaluate(() => {
    const on = document.querySelector('.kpTab.on');
    return !!on && /Python/i.test(on.textContent);
  }));
  ok('科目选择写进 localStorage（pta.kpSubject）', await page.evaluate(() =>
    localStorage.getItem('pta.kpSubject') === 'python'));

  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitApp(page, '.kpGrid .kpCard');
  ok('刷新后仍停在 Python tab', await page.evaluate(() => {
    const on = document.querySelector('.kpTab.on');
    return !!on && /Python/i.test(on.textContent);
  }));

  // 记下第一张卡的「名字 + 题数」，进考点后必须对得上
  const card = await page.evaluate(() => {
    const c = document.querySelector('.kpGrid .kpCard');
    const meta = c.querySelector('.kpMeta').textContent;
    return {
      href: c.getAttribute('href'),
      name: c.querySelector('.kpName').textContent.trim(),
      total: parseInt((meta.match(/(\d+)\s*题/) || [])[1] || '0', 10),
    };
  });
  ok('卡片带名字和题数', !!card.name && card.total > 0, card.name + ' / ' + card.total + ' 题');

  await page.goto(base + '/' + card.href, { waitUntil: 'domcontentloaded' });
  await waitApp(page, 'table.ptable tbody tr');
  ok('考点详情页标题与卡片同名', await page.evaluate(n =>
    (document.querySelector('.setTitle') || {}).textContent === n, card.name));
  const rows = await tablePids(page);
  const titles = await tableTitles(page);
  ok('详情页题数 = 卡片上的题数', rows.length === card.total, rows.length + ' vs ' + card.total);
  ok('详情页有四格统计（已解决/已尝试/未开始/得分）',
    await page.evaluate(() => document.querySelectorAll('.setStats > div').length) === 4);

  /* ★ 核心回归：题序必须是后端给的顺序。
     P1 早期按 id 排，题目在分节教学路径里乱跳；后来改成
     「section_order.rank_of → 难度 → id」。前端若自己再排一次，这里就红。 */
  const kpId = card.href.split('/').pop();
  const apiOrder = await page.evaluate(async id => {
    const r = await fetch('/api/kp/' + encodeURIComponent(id), {
      headers: { 'X-User-Token': localStorage.getItem('pta.userToken') || '' } });
    const d = await r.json();
    return (d.items || []).map(x => x.id);
  }, kpId);
  ok('★★ 页面题序与 /api/kp 完全一致（前端没自己排）',
    JSON.stringify(rows) === JSON.stringify(apiOrder),
    'page=' + rows.slice(0, 5).join(',') + ' api=' + apiOrder.slice(0, 5).join(','));

  /* ★ 第二个核心回归：后端进度变了，考点卡片必须跟着动。
     kpLoad() 有缓存，做完题回列表页曾经因为缓存不动 —— 这里直接改库再重开页面，
     只要前端没重新取数，数字就还是「—」。 */
  const firstPid = rows[0];
  const tok = await page.evaluate(() => localStorage.getItem('pta.userToken') || '');
  seedSolved(dbPath, tok, firstPid);
  await page.goto(base + '/#/kp', { waitUntil: 'domcontentloaded' });
  await waitApp(page, '.kpGrid .kpCard');
  const afterCell = await page.evaluate(name => {
    const c = Array.from(document.querySelectorAll('.kpGrid .kpCard'))
      .find(x => x.querySelector('.kpName').textContent.trim() === name);
    return c ? { pct: c.querySelector('.kpPct').textContent.trim(),
                 zero: c.querySelector('.kpPct').classList.contains('zero') } : null;
  }, card.name);
  ok('★★ 库里记了一道通过后，该考点进度不再是「—」',
    !!afterCell && !afterCell.zero && /\d+%/.test(afterCell.pct),
    afterCell ? afterCell.pct : 'null');

  ok('全程没有 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));
  await page.close();
  return { kpId, name: card.name, firstPid, titles };
}

/* ---------- 二、离线（发布产物 docs/，没有后端） ---------- */
async function runOffline(browser, ctx) {
  console.log('\n[2] 离线模式（只服务 docs/，没有后端）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  const base = `http://127.0.0.1:${STATIC_PORT}`;

  await page.goto(base + '/#/kp', { waitUntil: 'domcontentloaded', timeout: 60000 });
  await waitApp(page, '.kpGrid .kpCard');
  const n = await page.evaluate(() => document.querySelectorAll('.kpGrid .kpCard').length);
  ok('离线靠 bank/kp.json 也能出 76 张卡', n === 76, 'got=' + n);
  ok('离线进度一律「—」（没有后端就没有进度）',
    await page.evaluate(() => document.querySelectorAll('.kpGrid .kpCard .kpPct.zero').length) === n);
  ok('离线页面标注了离线', await page.evaluate(() => {
    const t = document.getElementById('offlineTag');
    return !!t && t.style.display !== 'none';
  }));
  await checkCoverage(page, '离线');
  ok('离线旧题库仍正确显示未归类题数', await page.evaluate(async () => {
    // 只替换本页内存里的覆盖率，模拟旧版离线包。
    const saved = KP_DATA.coverage;
    try {
      KP_DATA.coverage = { total: saved.total, unmapped: 106 };
      await viewKp();
      return /106\s*道题/.test(document.querySelector('.kpFoot')?.textContent || '')
        && document.querySelector('.kpSub').textContent.includes('1880 / 1986');
    } finally {
      KP_DATA.coverage = saved;
      await viewKp();
    }
  }));

  await page.goto(base + '/#/kp/' + ctx.kpId, { waitUntil: 'domcontentloaded' });
  await waitApp(page, 'table.ptable tbody tr');
  const rows = await tablePids(page);
  ok('离线进考点也有题表', rows.length > 0, rows.length + ' 题');
  const expected = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs/bank/kp.json'), 'utf8')).map[ctx.kpId];
  ok('离线题序与发布的全部题号一致', JSON.stringify(rows) === JSON.stringify(expected));
  const titles = await tableTitles(page);
  ok('离线与在线同一考点的全部题目一致',
    titles.length === rows.length && JSON.stringify(titles) === JSON.stringify(ctx.titles));
  ok('当前考点离线首题题号与在线一致',
    rows[0] === ctx.firstPid, 'offline=' + rows[0] + ' online=' + ctx.firstPid);

  ok('离线全程没有 JS 抛错', errs.length === 0, errs.slice(0, 2).join(' | '));
  await page.close();
}

/* ---------- main ---------- */
console.log('='.repeat(72));
console.log('考点层 —— 真 Chrome 端到端');
console.log('='.repeat(72));
console.log('Chrome:', CHROME);

// 每轮用独立的浏览器、数据库和判题目录，保留其他测试及日常使用的记录。
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'pta-kp-'));
const userDataDir = path.join(tmp, 'profile');
const dbPath = path.join(tmp, '_bank_test.db');
const procs = [];
const be = spawn(PY, ['-m', 'uvicorn', 'app.main:app',
  '--host', '127.0.0.1', '--port', String(LIVE_PORT), '--log-level', 'warning'], {
  cwd: ROOT, env: { ...process.env, PTA_DB: dbPath, PTA_TMP_JUDGE: path.join(tmp, 'judge') },
  stdio: ['ignore', 'ignore', 'pipe'],
});
procs.push(be);
be.stderr.on('data', d => { const s = String(d); if (/Traceback|Error/.test(s)) console.error('[uvicorn] ' + s.slice(0, 400)); });

let srv1 = null, srv2 = null, browser = null;
try {
  const health = await waitJson(`http://127.0.0.1:${LIVE_PORT}/api/health`);
  if (!health) throw new Error('后端没起来（uvicorn 启动失败？）');
  if (!health.db || path.resolve(health.db) !== path.resolve(dbPath)) {
    throw new Error('测试端口 ' + LIVE_PORT + ' 未连接本轮临时库，已停止测试');
  }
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

  const ctx = await runOnline(browser);
  await runOffline(browser, ctx);
} catch (e) {
  failed++;
  fails.push('异常：' + String(e && e.message || e));
  console.error('\n[异常] ' + (e && e.stack || e));
} finally {
  if (browser) { try { await browser.close(); } catch (e) {} }
  if (srv1) { try { srv1.close(); } catch (e) {} }
  if (srv2) { try { srv2.close(); } catch (e) {} }
  for (const p of procs) { try { p.kill(); } catch (e) {} }
  try { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); } catch (e) {}
}

console.log('\n' + '='.repeat(72));
console.log(`通过 ${passed} 项 / 失败 ${failed} 项`);
if (fails.length) console.log('失败项：\n  - ' + fails.join('\n  - '));
console.log('='.repeat(72));
process.exit(failed ? 1 : 0);
