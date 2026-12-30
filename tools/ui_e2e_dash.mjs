/* ===================================================================
   工作台（#/dash）—— 真 Chrome 端到端测试

   验的不是「页面能开」，而是「图上的数字跟后端算出来的一样」：
   KPI、环形图三段、四科雷达、7 日柱图、最近动态，全都来自不同数据源，
   任何一处拼装错了页面照样好看，所以必须拿 /api 的原始值对拍。

   数据直接写测试库（与 ui_e2e_kp.mjs 同一思路）：要验的是
   「数据 → 聚合 → 图形」这条链，不是判题本身。

   用法（仓库根目录）：
     NODE_MODULES_DIR=<含 puppeteer-core 的目录> node tools/ui_e2e_dash.mjs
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
  for (const req of tries) { try { return req(name); } catch (e) {} }
  console.error('找不到 ' + name + '，先 npm install ' + name);
  process.exit(3);
}
const puppeteer = loadDep('puppeteer-core',
  [path.join(process.cwd(), 'experiments', 'pyodide-judge', 'node_modules')]);

const ROOT = process.cwd();
const PY = process.env.PTA_PY || (process.platform === 'win32' ? 'python' : 'python3');
const LIVE_PORT = 8821, LIVE_WEB_PORT = 8822, STATIC_PORT = 8823;
const SHOT_DIR = process.env.PTA_SHOT_DIR || os.tmpdir();

let passed = 0, failed = 0;
const fails = [];
function ok(name, cond, extra) {
  if (cond) { passed++; console.log('  [OK]   ' + name + (extra ? '  -- ' + extra : '')); }
  else { failed++; fails.push(name); console.log('  [FAIL] ' + name + (extra ? '  -- ' + extra : '')); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* 新浏览器 profile 第一次进来会弹「首次在线判题，请稍等」，截图前先关掉，
   否则整张图都是遮罩 —— 它是每次新 profile 必现的，不属于被测内容。 */
async function dismissNotice(page) {
  await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('button')).find(x => x.textContent.trim() === '知道了');
    if (b) b.click();
    const x = document.querySelector('.modalHead .x');
    if (x) x.click();
  });
  await sleep(250);
}

const MIME = { '.html':'text/html; charset=utf-8', '.js':'text/javascript; charset=utf-8',
  '.json':'application/json; charset=utf-8', '.css':'text/css; charset=utf-8',
  '.svg':'image/svg+xml', '.wasm':'application/wasm', '.txt':'text/plain; charset=utf-8', '.mjs':'text/javascript; charset=utf-8' };

function serveStatic(dir, port, apiProxy) {
  return new Promise((resolve, reject) => {
    const srv = http.createServer((req, res) => {
      const pathname = decodeURIComponent(String(req.url || '/').split('?')[0]);
      if (apiProxy && pathname.startsWith('/api/')) {
        const up = http.request({ host:'127.0.0.1', port:apiProxy, path:req.url,
          method:req.method, headers:req.headers },
          ur => { res.writeHead(ur.statusCode || 502, ur.headers); ur.pipe(res); });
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
    try { const r = await fetch(url); if (r.ok) return await r.json(); } catch (e) {}
    await sleep(400);
  }
  return null;
}

/* 造一个「有练习痕迹」的账号：四科都有已解决题，另有只做没过的题，
   提交记录散落在最近 5 天里（今天一定有），这样四张图都不是空的。 */
function seed(dbPath, token) {
  const code = `
import sqlite3, sys, datetime
db, tok = sys.argv[1], sys.argv[2]
c = sqlite3.connect(db)
row = c.execute("SELECT id FROM users WHERE token=?", (tok,)).fetchone()
if not row: sys.exit("no such user: " + tok)
uid = row[0]
def pick(subj, n, off=0):
    return [r[0] for r in c.execute(
        "SELECT id FROM problems WHERE subject=? ORDER BY id LIMIT ? OFFSET ?", (subj, n, off))]
solved = pick('python', 4) + pick('cpp', 2) + pick('ds', 1) + pick('linux', 1)
pract  = pick('python', 3, 20) + pick('cpp', 1, 20)
now = datetime.datetime.now()
for i, pid in enumerate(solved):
    total = c.execute("SELECT total_score FROM problems WHERE id=?", (pid,)).fetchone()[0]
    ts = (now - datetime.timedelta(days=i % 5)).strftime('%Y-%m-%d %H:%M:%S')
    c.execute("""INSERT INTO mastery(user_id,problem_id,attempts,ac_count,best_score,last_verdict,last_at,solved_at)
                 VALUES(?,?,2,1,?,'AC',?,?)
                 ON CONFLICT(user_id,problem_id) DO UPDATE SET best_score=excluded.best_score,
                   attempts=2, ac_count=1, last_verdict='AC', last_at=excluded.last_at,
                   solved_at=excluded.solved_at""", (uid, pid, total, ts, ts))
    c.execute("""INSERT INTO submissions(user_id,problem_id,lang,code,verdict,score,max_score,passed,total,created_at)
                 VALUES(?,?,'python','print(1)','AC',?,?,1,1,?)""", (uid, pid, total, total, ts))
for i, pid in enumerate(pract):
    ts = (now - datetime.timedelta(days=i)).strftime('%Y-%m-%d %H:%M:%S')
    c.execute("""INSERT INTO mastery(user_id,problem_id,attempts,ac_count,best_score,last_verdict,last_at,solved_at)
                 VALUES(?,?,1,0,0,'WA',?,'')
                 ON CONFLICT(user_id,problem_id) DO UPDATE SET attempts=1, ac_count=0,
                   best_score=0, last_verdict='WA', last_at=excluded.last_at, solved_at=''""", (uid, pid, ts))
    c.execute("""INSERT INTO submissions(user_id,problem_id,lang,code,verdict,score,max_score,passed,total,created_at)
                 VALUES(?,?,'python','print(1)','WA',0,10,0,1,?)""", (uid, pid, ts))
c.commit()
print("solved=" + str(len(solved)) + " practicing=" + str(len(pract)))
`;
  const p = spawnSync(PY, ['-', dbPath, token], { input: code, encoding: 'utf-8' });
  if (p.status !== 0) throw new Error('seeding 失败：' + (p.stderr || p.stdout));
  return String(p.stdout || '').trim();
}

async function runOnline(browser) {
  console.log('\n[1] 在线模式（真 uvicorn + 测试库）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
  const base = `http://127.0.0.1:${LIVE_WEB_PORT}`;

  // 先开一次首页：让前端生成通行证、后端首见注册
  await page.goto(base + '/#/', { waitUntil: 'domcontentloaded' });
  await waitApp(page, null);
  const tok = await page.evaluate(() => localStorage.getItem('pta.userToken') || '');
  /* 本机（localhost）用的是后端默认账号 `local-default-user` —— 这是有意的：
     这台机器的真实做题记录全挂在它名下，前端以前把它当非法值换成随机 hex，
     等于每次开页面都换一个空账号。线上 Pages 仍必须是随机 hex。 */
  ok('前端拿到了可用通行证（本机默认账号或随机 hex）',
    /^[0-9a-f]{16,64}$/.test(tok) || tok === 'local-default-user', tok.slice(0, 12) + '…');
  console.log('  seed: ' + seed(dbPath, tok));

  /* seed 之后必须整页重载：只改 hash 不会重新拉 /api/catalog，
     KPI 和雷达图读的是启动时的 CATALOG，不重载就一直在跟旧数据对拍。 */
  await page.goto(base + '/#/dash', { waitUntil: 'domcontentloaded' });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitApp(page, '.dashKpis .kpi');

  const api = p => page.evaluate(async u => {
    const r = await fetch(u, { headers: { 'X-User-Token': localStorage.getItem('pta.userToken') || '' } });
    return r.json();
  }, p);
  const cat = await api('/api/catalog');
  const expectSolved = (cat.subjects || []).reduce((a, s) => a + (s.solved || 0), 0);
  const expectAtt = (cat.subjects || []).reduce((a, s) => a + (s.attempted || 0), 0);
  const expectTotal = (cat.subjects || []).reduce((a, s) => a + (s.total || 0), 0);
  const today = (await api('/api/stats/daily?days=1')).items[0];

  page.on('response', r => { if (r.url().includes('/api/')) console.log('  API ' + r.status() + ' ' + r.url().replace(base, '')); });
  page.on('requestfailed', r => console.log('  REQFAIL ' + r.url().replace(base, '')));
  await page.goto(base + '/#/dash', { waitUntil: 'domcontentloaded' });
  try {
    await waitApp(page, '.dashKpis .kpi', 25000);
  } catch (e) {
    console.log('  [诊断] ' + JSON.stringify(await page.evaluate(() => ({
      view: (typeof SET !== 'undefined' ? SET.view : '?'),
      head: document.getElementById('app').innerHTML.slice(0, 300),
      kpis: document.querySelectorAll('.kpi').length,
      cat: (typeof CATALOG !== 'undefined' && CATALOG) ? 'yes' : 'no',
    }))));
    console.log('  [诊断] JS 错误：' + errs.slice(0, 4).join(' | '));
    throw e;
  }

  ok('顶栏「工作台」存在且高亮', await page.evaluate(() => {
    const a = document.getElementById('navDash');
    return !!a && a.classList.contains('on');
  }));
  ok('KPI 正好 4 张', await page.evaluate(() => document.querySelectorAll('.dashKpis .kpi').length) === 4);
  ok('KPI 都是可点的链接', await page.evaluate(() =>
    Array.from(document.querySelectorAll('.dashKpis .kpi')).every(a => (a.getAttribute('href') || '').startsWith('#/'))));
  ok('KPI 图标用上了内联 sprite', await page.evaluate(() =>
    document.querySelectorAll('.dashKpis .kpi use').length === 4));

  const kpiSolved = await page.evaluate(() =>
    parseInt((document.querySelectorAll('.kpiN')[0] || {}).textContent || '0', 10));
  ok('★ KPI「已解决」与 /api/catalog 一致', kpiSolved === expectSolved, kpiSolved + ' vs ' + expectSolved);

  const legend = await page.evaluate(() =>
    Array.from(document.querySelectorAll('.lgRow')).map(x => ({
      name: x.textContent.replace(/[\d\s]/g, ''),
      n: parseInt((x.querySelector('b') || {}).textContent || '0', 10) })));
  ok('环形图有已解决/在练/未开始三段', legend.length === 3 && legend.every(x => x.n >= 0),
    legend.map(x => x.name + x.n).join(' '));
  ok('★ 环形图三段加起来 = 题目总数', legend.reduce((a, x) => a + x.n, 0) === expectTotal,
    legend.reduce((a, x) => a + x.n, 0) + ' vs ' + expectTotal);
  ok('★ 环形图「已解决」与 KPI 一致', legend[0] && legend[0].n === expectSolved);
  ok('★ 环形图「在练」= 已尝试 − 已解决', legend[1] && legend[1].n === expectAtt - expectSolved,
    (legend[1] || {}).n + ' vs ' + (expectAtt - expectSolved));
  ok('环形图圆弧真的是三段 path', await page.evaluate(() =>
    document.querySelectorAll('.donutSvg circle.seg').length) === 3);

  const radar = await page.evaluate(() => ({
    labels: Array.from(document.querySelectorAll('.radarSvg .lb')).map(x => x.textContent.trim()),
    vals: Array.from(document.querySelectorAll('.radarSvg .lbv')).map(x => x.textContent.trim()),
    shape: !!document.querySelector('.radarSvg .shape'),
    pts: document.querySelectorAll('.radarSvg .pt').length,
  }));
  ok('雷达图四科标签齐全', radar.labels.join('/') === 'Python/C++/数据结构/Linux', radar.labels.join('/'));
  ok('雷达图四科都有百分比与顶点', radar.vals.length === 4 && radar.pts === 4 && radar.shape,
    radar.vals.join(' '));
  ok('雷达图 Python 完成度与 catalog 算的一致', await page.evaluate(exp => {
    const v = (document.querySelector('.radarSvg .lbv') || {}).textContent || '';
    return v === exp + '%';
  }, (() => { const s = (cat.subjects || []).find(x => x.key === 'python') || { total: 1, solved: 0 };
              return Math.round((s.solved || 0) / s.total * 100); })()));

  ok('柱图 7 根', await page.evaluate(() => document.querySelectorAll('.barCol').length) === 7);
  const todayBar = await page.evaluate(() =>
    ((document.querySelector('.barCol.today .barVal') || {}).textContent || '').trim());
  ok('★ 今天那根柱子的数字 = /api/stats/daily 的今天', todayBar === String(today.submissions),
    todayBar + ' vs ' + today.submissions);

  const recentN = await page.evaluate(() => document.querySelectorAll('.rcItem').length);
  ok('最近动态有内容且不超过 5 条', recentN > 0 && recentN <= 5, recentN + ' 条');
  ok('最近动态每条都链到题目页', await page.evaluate(() =>
    Array.from(document.querySelectorAll('.rcItem')).every(a => (a.getAttribute('href') || '').startsWith('#/p/'))));

  ok('底部复用了「待复习 / 最弱考点」聚合卡', await page.evaluate(() =>
    document.querySelectorAll('#homeCards .hcard').length > 0));

  ok('配色 token 补齐（--info/--purple/--course-cpp）', await page.evaluate(() => {
    const cs = getComputedStyle(document.documentElement);
    return ['--info', '--purple', '--course-cpp', '--chart-track', '--ease']
      .every(k => cs.getPropertyValue(k).trim().length > 0);
  }));
  ok('全站只剩一份 :root 配色定义', await page.evaluate(() => {
    let n = 0;
    for (const s of document.styleSheets) {
      let rules; try { rules = s.cssRules; } catch (e) { continue; }
      for (const r of rules) {
        if (r.selectorText === ':root' && /--bg\s*:/.test(r.cssText)) n++;
      }
    }
    return n === 1;
  }));

  await dismissNotice(page);
  await page.screenshot({ path: path.join(SHOT_DIR, 'dash-online-light.png'), fullPage: true });

  /* 深色：变量必须整套切换，不能只改背景 */
  await page.evaluate(() => localStorage.setItem('pta.appearance', JSON.stringify({ theme: 'dark' })));
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitApp(page, '.dashKpis .kpi');
  ok('深色主题真的生效（body 背景 = 夜读色）', await page.evaluate(() =>
    getComputedStyle(document.body).backgroundColor === 'rgb(21, 27, 29)'),
    await page.evaluate(() => getComputedStyle(document.body).backgroundColor));
  ok('深色下图表仍然渲染', await page.evaluate(() =>
    document.querySelectorAll('.donutSvg circle.seg').length === 3
    && document.querySelectorAll('.radarSvg .pt').length === 4));
  await dismissNotice(page);
  await page.screenshot({ path: path.join(SHOT_DIR, 'dash-online-dark.png'), fullPage: true });
  await page.evaluate(() => localStorage.setItem('pta.appearance', JSON.stringify({ theme: 'light' })));

  ok('在线全程没有 JS 报错', errs.length === 0, errs.slice(0, 3).join(' | '));
  await page.close();
}

// 只在临时离线浏览器中构造排期，验证页面按出题规则展示真实进度。
async function checkReviewViews(page, base) {
  const go = async (view, selector) => {
    await page.goto(base + '/#/' + view);
    await waitApp(page, selector);
  };
  const panel = () => page.$eval('.learnToday', el => el.innerText);
  ok('新用户可以从工作台去题集', await page.$eval('.learnToday a', a => a.hash === '#/'));
  await go('learn', '#lStart');
  ok('空进度不显示已完成', !(await panel()).includes('已完成'));
  ok('组题数量、操作与六个工具链接都保留', await page.evaluate(() =>
    document.querySelector('#lMatch').textContent.includes('匹配 ' + PROBLEMS.length + ' 题')
    && !document.querySelector('#lStart').disabled && document.querySelectorAll('.learnLinks a').length === 6));
  await page.evaluate(() => {
    const id = PROBLEMS[0].id;
    Learning.update(s => { s.review = { [id]: { due:'2099-01-01', at:Date.now() } }; });
    Learning.home();
  });
  ok('只延后排期不算完成复习', (await panel()).includes('没有到期题'));
  await page.evaluate(() => {
    const [a,b] = PROBLEMS;
    Learning.update(s => {
      s.review = { [a.id]: { due:'2000-01-01' }, [b.id]: { due:'2099-01-01' } };
      s.session = { ids:[a.id,b.id], index:1, results:{}, answers:{}, flags:{}, started:Date.now() };
    });
  });
  const records = () => page.evaluate(() => localStorage.getItem('pta.learning.v1'));
  const before = await records();
  await go('dash', '.dashHome .hcard');
  ok('工作台显示未结束练习和到期数量', await page.evaluate(() =>
    document.querySelector('.learnToday').innerText.includes('今日待复习 1 题')
    && document.querySelector('.learnToday button').textContent === '继续上次练习'));
  await go('learn', '#lStart');
  ok('进行中的练习仍在原题号', (await panel()).includes('第 2 / 2 题'));
  await go('kp', '.kpCard');
  ok('全部考点按原顺序显示科目分界', await page.evaluate(async () => {
    const items = (await kpLoad()).items;
    const groups = [...document.querySelectorAll('.kpGroup')].map(el => el.dataset.subject);
    const cards = [...document.querySelectorAll('.kpCard')];
    return groups.join() === items.filter((k,i) => items[i-1]?.subject !== k.subject).map(k => k.subject).join()
      && cards.length === items.length && cards.every((a,i) => a.hash === '#/kp/' + items[i].id);
  }));
  await go('notes', '.noteLec');
  ok('笔记目录保留搜索且无横向溢出', await page.evaluate(() =>
    !!document.querySelector('.notesHero input') && document.documentElement.scrollWidth <= innerWidth));
  await page.evaluate(() => {
    setAppearance('surface','glass');
    setAppearance('glassMotion','full');
  });
  for (const [view, selector] of [
    ['notes','.noteLineCard[data-frost]'], ['dash','.dashCard'], ['exam','.exPanel'],
    ['wrongbook','.emptyStudy,.wbStat'], ['learn','.studyHome>section'], ['subs','.learnFields'], ['kp','.kpCard[data-frost]']
  ]) {
    await go(view, selector);
    ok(view + ' 玻璃面板有背景模糊和流动弧光', await page.$eval(selector, el =>
      getComputedStyle(el).backdropFilter.includes('blur(')
      && getComputedStyle(document.body,'::before').animationName === 'glassTide'
      && getComputedStyle(document.body,'::after').animationName === 'glassCurrent'));
  }
  await page.evaluate(() => openSettings());
  ok('打开设置时弧光暂停', await page.evaluate(() =>
    ['::before','::after'].every(layer=>getComputedStyle(document.body,layer).animationPlayState === 'paused')));
  await page.evaluate(() => closeModal());
  ok('标题移到卡片内部时仍绘制第一帧追光',await page.$eval('.kpCard',async el=>{
    const title=el.querySelector('.kpName'), rect=title.getBoundingClientRect();
    const options={bubbles:true,isPrimary:true,pointerType:'mouse',clientX:rect.left+6,clientY:rect.top+5};
    title.dispatchEvent(new PointerEvent('pointermove',options));
    title.dispatchEvent(new PointerEvent('pointerout',{...options,relatedTarget:title.parentElement}));
    await new Promise(requestAnimationFrame);
    return el.dataset.gleam==='light';
  }));
  await page.hover('.kpCard');
  await page.waitForSelector('.kpCard[data-gleam]', {timeout:3000});
  ok('玻璃卡片的折射跟随指针，文字保持清晰', await page.$eval('.kpCard[data-gleam]', el => {
    const lens = document.querySelector('#glassBevel [result="lens"]');
    return lens && getComputedStyle(el).backdropFilter.includes('glassBevel') && getComputedStyle(el).filter === 'none'
      && Number(lens.getAttribute('x')) + 83 === parseInt(el.style.getPropertyValue('--gx'), 10);
  }));
  ok('长列表只对视口附近的考点开启模糊', await page.evaluate(() =>
    document.querySelectorAll('.kpCard[data-frost]').length < document.querySelectorAll('.kpCard').length));
  const first = await page.$('.kpCard');
  const rect = await first.boundingBox();
  const slide = async ratio => {
    await page.mouse.move(rect.x + rect.width*ratio, rect.y + rect.height*.67);
    return first.evaluate(async el => {
      await new Promise(requestAnimationFrame);
      return parseFloat(el.style.getPropertyValue('--sweep-x'));
    });
  };
  const left = await slide(.22), right = await slide(.90);
  ok('卡片边缘联动，斜面扫光跟手且没有椭圆光圈', right > left && await first.evaluate(el => {
    const surface = getComputedStyle(el,'::before'), rim = getComputedStyle(el,'::after');
    return surface.backgroundImage.includes('linear-gradient') && !surface.backgroundImage.includes('radial-gradient')
      && rim.maskComposite.split(',').every(mode => mode.trim() === 'exclude') && rim.opacity === '1'
      && el.nextElementSibling?.hasAttribute('data-edge');
  }));
  await page.mouse.down();
  ok('按下只收缩并保留扫光', await first.evaluate(el =>
    el.dataset.gleam === 'press' && getComputedStyle(el,'::before').animationName === 'none'
    && el.getAnimations().some(a => a.effect.getKeyframes().some(f => parseFloat(f.scale) < 1))));
  await page.mouse.move(10,100);
  await page.mouse.up();
  await page.evaluate(() => {
    window.filterFeedback = new Promise(resolve => document.addEventListener('click', e => {
      const button = e.target.closest('.kpTab');
      resolve(!!button && !document.querySelector('.glassDrop') && button.getAnimations()
        .some(a => a.effect.getKeyframes().some(f => parseFloat(f.scale) > 1)));
    }, {once:true,capture:true}));
  });
  await page.click('.kpTab:nth-child(2)');
  await page.waitForSelector('.kpTab:nth-child(2).on');
  ok('切换科目保留回弹，未创建水圈', await page.evaluate(() => !document.querySelector('.glassDrop') && window.filterFeedback));
  await page.evaluate(() => {
    setAppearance('glassMotion','auto');
    setAppearance('surface','classic');
  });
  ok('切回经典时清除卡片效果', await page.evaluate(() =>
    !document.querySelector('[data-frost],[data-gleam],[data-lens],[data-edge],[data-glass-row],#glassBevel,.glassDrop')
    && getComputedStyle(document.querySelector('.kpCard')).backdropFilter === 'none'));
  ok('浏览复习页不改写本地练习和复习进度', before === await records());
}

async function runOffline(browser) {
  console.log('\n[2] 离线模式（只服务 docs/，没有后端）');
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  const base = `http://127.0.0.1:${STATIC_PORT}`;
  await page.goto(base + '/#/dash', { waitUntil: 'domcontentloaded' });
  await waitApp(page, '.dashKpis .kpi');

  ok('离线也能出 4 张 KPI', await page.evaluate(() => document.querySelectorAll('.dashKpis .kpi').length) === 4);
  ok('离线环形图/雷达图照样画（本地题库 + 本地进度）', await page.evaluate(() =>
    document.querySelectorAll('.donutSvg circle.seg').length === 3
    && document.querySelectorAll('.radarSvg .pt').length === 4));
  ok('离线新用户已解决为 0，不虚构数据', await page.evaluate(() =>
    parseInt((document.querySelectorAll('.kpiN')[0] || {}).textContent || '9', 10) === 0));
  ok('离线没有提交记录时柱图是空态而不是假图', await page.evaluate(() => {
    const t = document.querySelector('.dashEmpty');
    return !!t && /7 天/.test(t.textContent);
  }));
  ok('离线标注了离线', await page.evaluate(() => {
    const t = document.getElementById('offlineTag');
    return !!t && t.style.display !== 'none';
  }));
  await dismissNotice(page);
  await page.screenshot({ path: path.join(SHOT_DIR, 'dash-offline-light.png'), fullPage: true });

  await page.setViewport({ width: 390, height: 844 });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitApp(page, '.dashKpis .kpi');
  ok('390px 下 KPI 变 2×2、不出现横向滚动', await page.evaluate(() =>
    document.documentElement.scrollWidth <= window.innerWidth + 1),
    await page.evaluate(() => document.documentElement.scrollWidth + ' vs ' + window.innerWidth));
  await dismissNotice(page);
  await page.screenshot({ path: path.join(SHOT_DIR, 'dash-mobile.png'), fullPage: true });

  // 在独立的离线浏览器中切换材质，确认原来的三项偏好不受影响。
  const original = { theme:'dark', size:18, density:'compact' };
  await page.evaluate(prefs => {
    localStorage.setItem('pta.appearance', JSON.stringify(prefs));
    openSettings();
  }, original);
  ok('老版本设置默认为经典', await page.$eval('#appearanceSurface', s => s.value === 'classic'));
  await page.select('#appearanceSurface','glass');
  ok('切换玻璃质感保留深色、字号和密度', await page.evaluate(() => {
    const root=document.documentElement;
    return root.dataset.surface==='glass' && root.dataset.theme==='dark' &&
      root.dataset.density==='compact' && root.style.getPropertyValue('--reading-size')==='18px';
  }));
  await page.reload({waitUntil:'domcontentloaded'});
  await waitApp(page, '.dashKpis .kpi');
  ok('刷新后仍为玻璃，手机页面无横向溢出', await page.evaluate(() =>
    document.documentElement.dataset.surface==='glass' && document.documentElement.scrollWidth<=innerWidth));
  await page.evaluate(() => openSettings());
  await page.select('#glassMotion','full');
  await page.click('#glassHaptics');
  await page.reload({waitUntil:'domcontentloaded'});
  await waitApp(page, '.dashKpis .kpi');
  await page.evaluate(() => openSettings());
  ok('玻璃动效和触感开关分别保存，刷新不改变其他偏好', await page.evaluate(prefs => {
    const a = JSON.parse(localStorage.getItem('pta.appearance'));
    return a.glassMotion === 'full' && a.glassHaptics === false &&
      document.querySelector('#glassMotion').value === 'full' && !document.querySelector('#glassHaptics').checked &&
      Object.keys(prefs).every(k => a[k] === prefs[k]);
  }, original));
  // 四种配色不改主题偏好，学习组件和搜索只在玻璃外观启用。
  await page.select('#appearanceTheme','light');
  await page.click('[name=glassPalette][value=ocean]');
  ok('深海黑暂用深色，保留原浅色偏好', await page.evaluate(() =>
    document.documentElement.dataset.theme === 'dark' && document.querySelector('#appearanceTheme').disabled &&
    JSON.parse(localStorage.getItem('pta.appearance')).theme === 'light'));
  await page.click('[name=glassPalette][value=mint]');
  ok('离开深海黑恢复原主题', await page.evaluate(() =>
    document.documentElement.dataset.theme === 'light' && !document.querySelector('#appearanceTheme').disabled));
  await page.click('[name=glassPalette][value=aurora]');
  await page.reload({ waitUntil:'domcontentloaded' });
  await waitApp(page,'.studyPulseMap');
  ok('极光紫和学习热力图可在手机显示',await page.evaluate(() =>
    document.documentElement.dataset.glassPalette === 'aurora' &&
    document.querySelectorAll('.studyPulseMap [aria-current=date]').length === 1 &&
    document.documentElement.scrollWidth <= innerWidth));
  await page.keyboard.down('Control');
  await page.keyboard.press('k');
  await page.keyboard.up('Control');
  await page.waitForSelector('#quickQuery',{visible:true});
  await page.type('#quickQuery','PY-01');
  ok('全局搜索按科目题号定位',await page.$eval('#quickResult0 b',b=>b.textContent === 'PY-01'));
  await page.keyboard.press('Backspace');
  await page.keyboard.press('ArrowDown');
  ok('方向键移动搜索选项',await page.$eval('#quickQuery',el=>
    el.getAttribute('aria-activedescendant') === 'quickResult1'));
  await page.keyboard.press('Escape');
  await page.click('#quickOpen');
  await page.select('#quickKind','考点');
  await page.waitForSelector('#quickResult0');
  ok('点导航可检索考点',await page.$eval('#quickResult0 small',el=>el.textContent === '考点'));
  await page.select('#quickKind','笔记');
  await page.waitForSelector('#quickResult0');
  ok('笔记索引加载后可检索',await page.$eval('#quickResult0 b',el=>el.textContent === '笔记'));
  await page.keyboard.press('Escape');
  await page.evaluate(() => openSettings());
  await page.click('[name=glassPalette][value=ice]');
  await page.select('#appearanceTheme','dark');
  await page.select('#glassMotion','off');
  await page.click('#glassHaptics');
  ok('关闭动效后触感仍能独立开启', await page.evaluate(() =>
    !document.documentElement.hasAttribute('data-glass-live') &&
    !document.documentElement.hasAttribute('data-glass-quiet') &&
    document.querySelector('#glassHaptics').checked));
  await page.select('#glassMotion','auto');
  await page.select('#appearanceSurface','classic');
  ok('切回经典还原原有设置', await page.evaluate(prefs =>
    !document.documentElement.hasAttribute('data-surface') &&
    localStorage.getItem('pta.appearance')===JSON.stringify(prefs), original));
  await page.evaluate(() => closeModal());
  ok('经典不显示玻璃搜索和学习热力图',await page.evaluate(()=>!document.querySelector('#quickOpen').offsetWidth && !document.querySelector('.studyPulseGrid')));
  await checkReviewViews(page, base);
  ok('离线全程没有 JS 抛错', errs.length === 0, errs.slice(0, 2).join(' | '));
  await page.close();
}

console.log('='.repeat(72));
console.log('工作台 —— 真 Chrome 端到端');
console.log('='.repeat(72));
const testDir = fs.mkdtempSync(path.join(os.tmpdir(), 'pta-dash-'));
const userDataDir = path.join(testDir, 'profile');
const dbPath = path.join(testDir, '_bank_test.db');
const procs = [];
const be = spawn(PY, ['-m', 'uvicorn', 'app.main:app',
  '--host', '127.0.0.1', '--port', String(LIVE_PORT), '--log-level', 'warning'], {
  cwd: ROOT, env: Object.assign({}, process.env, { PTA_DB: dbPath, PTA_TMP_JUDGE: path.join(testDir, 'judge') }),
  stdio: ['ignore', 'ignore', 'pipe'],
});
procs.push(be);
be.stderr.on('data', d => { const s = String(d); if (/Traceback|Error/.test(s)) console.error('[uvicorn] ' + s.slice(0, 400)); });

let srv1 = null, srv2 = null, browser = null;
try {
  const health = await waitJson(`http://127.0.0.1:${LIVE_PORT}/api/health`);
  if (!health) throw new Error('后端没起来');
  if (!health.db || path.resolve(health.db) !== dbPath) throw new Error('端口已被其他服务占用，停止测试');
  console.log('后端就绪：' + health.db);
  srv1 = await serveStatic(path.join(ROOT, 'docs'), LIVE_WEB_PORT, LIVE_PORT);
  srv2 = await serveStatic(path.join(ROOT, 'docs'), STATIC_PORT);
  browser = await puppeteer.launch({ executablePath: CHROME, headless: 'new', userDataDir,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--no-first-run', '--disable-features=Translate', '--lang=zh-CN'],
    defaultViewport: { width: 1280, height: 900 } });
  await runOnline(browser);
  await runOffline(browser);
} catch (e) {
  failed++; fails.push('异常：' + String(e && e.message || e));
  console.error('\n[异常] ' + (e && e.stack || e));
} finally {
  if (browser) { try { await browser.close(); } catch (e) {} }
  if (srv1) { try { srv1.close(); } catch (e) {} }
  if (srv2) { try { srv2.close(); } catch (e) {} }
  for (const p of procs) { try { p.kill(); } catch (e) {} }
  try { fs.rmSync(testDir, { recursive: true, force: true }); } catch (e) {}
}
console.log('\n' + '='.repeat(72));
console.log(`通过 ${passed} 项 / 失败 ${failed} 项`);
if (fails.length) console.log('失败项：\n  - ' + fails.join('\n  - '));
console.log('截图目录：' + SHOT_DIR);
console.log('='.repeat(72));
process.exit(failed ? 1 : 0);
