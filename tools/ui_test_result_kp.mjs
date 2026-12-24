/* ===================================================================
   判完题「相关知识点」—— 专项测试（真 jsdom + 真 docs/ 静态服务器）
   -------------------------------------------------------------------
   验的是：
     · 全库每道题都有能点开的相关笔记（slug 对应 notes/p/*.json 真文件）
     · 全库每道题都能匹配出至少一条相关知识点，且引用的笔记页真实存在
     · 真调 renderResult() 后，#resultKp 里异步渲染出知识点卡片与跳转链接
     · 截图反馈的那道「高级语言程序要被机器执行…」能命中「解释型」知识点

   用法（仓库根目录下）：
     NODE_MODULES_DIR=C:/Users/Lijh node tools/ui_test_result_kp.mjs
   =================================================================== */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';

function loadDep(name) {
  const tries = [createRequire(import.meta.url)];
  if (process.env.NODE_MODULES_DIR) {
    tries.push(createRequire(path.join(process.env.NODE_MODULES_DIR, 'noop.js')));
  }
  for (const req of tries) {
    try { return req(name); } catch (e) { /* 试下一个 */ }
  }
  console.error('找不到 ' + name + '，设置 NODE_MODULES_DIR 指向含 node_modules 的目录');
  process.exit(3);
}
const { JSDOM, VirtualConsole } = loadDep('jsdom');

const CWD = process.cwd();
const DOCS = path.join(CWD, 'docs');
const HTML = fs.readFileSync(path.join(DOCS, 'index.html'), 'utf8');
const BANK = JSON.parse(fs.readFileSync(path.join(DOCS, 'problems.json'), 'utf8'));
const KP = JSON.parse(fs.readFileSync(path.join(DOCS, 'notes', 'kp.json'), 'utf8'));

let PASS = 0;
const FAIL = [];
function check(name, cond, extra) {
  if (cond) { PASS++; console.log('  [PASS] ' + name + (extra ? '  ' + extra : '')); }
  else { FAIL.push(name); console.log('  [FAIL] ' + name + (extra !== undefined ? '  ' + extra : '')); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

function serveDocs() {
  const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json',
                 '.css': 'text/css', '.svg': 'image/svg+xml' };
  const srv = http.createServer((req, res) => {
    const p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    const f = path.normalize(path.join(DOCS, p === '/' ? 'index.html' : p));
    if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
      res.statusCode = 404; return res.end('404');
    }
    res.setHeader('Content-Type', (MIME[path.extname(f)] || 'application/octet-stream') + '; charset=utf-8');
    res.end(fs.readFileSync(f));
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r(srv)));
}

async function run() {
  console.log('== 判完题「相关知识点」测试（真 jsdom + 真 docs/）==');
  console.log('题库 ' + BANK.count + ' 题 / 知识点索引 ' + KP.items.length + ' 篇\n');
  const srv = await serveDocs();
  const PORT = srv.address().port;
  const errors = [];
  const vc = new VirtualConsole();
  vc.on('jsdomError', e => errors.push(String((e && e.message) || e)));

  const dom = new JSDOM(HTML, {
    url: 'http://127.0.0.1:' + PORT + '/',
    runScripts: 'dangerously',
    resources: 'usable',
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(win) {
      win.fetch = async (url, opt) => {
        const u = String(url);
        if (u.endsWith('problems.json')) return { ok: true, status: 200, json: async () => BANK };
        const full = new URL(u, 'http://127.0.0.1:' + PORT + '/');
        if (full.pathname.startsWith('/api/')) {
          return { ok: false, status: 404, json: async () => ({ detail: 'not found' }) };
        }
        return fetch(full.href, opt);     // notes/kp.json 真的从服务器取
      };
      if (!win.crypto || !win.crypto.getRandomValues) {
        win.crypto = { getRandomValues(a) { for (let i = 0; i < a.length; i++) a[i] = (i * 37 + 11) & 255; return a; } };
      }
      win.URL.createObjectURL = () => 'blob:stub';
      win.URL.revokeObjectURL = () => {};
      if (!win.matchMedia) win.matchMedia = q => ({ matches: false, media: String(q),
        addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} });
      win.addEventListener('error', e => errors.push('uncaught: ' + (e.message || e.error)));
    },
  });
  const win = dom.window;
  for (let i = 0; i < 100 && !win.PROBLEMS; i++) await sleep(50);
  for (let i = 0; i < 100; i++) {
    await sleep(50);
    const app = win.document.getElementById('app');
    if (app && !app.innerHTML.includes('正在加载')) break;
  }

  console.log('[1] 静态映射与索引覆盖');
  const pFile = s => path.join(DOCS, 'notes', 'p', s + '.json');
  let noChip = 0, badChip = 0, noKp = 0, badKp = 0;
  for (const p of BANK.items) {
    const slug = win.noteSlugForProblem(p);
    if (!slug) noChip++;
    else if (!fs.existsSync(pFile(slug))) badChip++;
    const hits = win.findKnowledgePoints(p, KP);
    if (!hits.length) noKp++;
    for (const it of hits) if (!fs.existsSync(pFile(it.s))) badKp++;
  }
  check('全库每道题都有笔记链接', noChip === 0, '缺 ' + noChip);
  check('笔记链接全部指向真实笔记页', badChip === 0, '坏 ' + badChip);
  check('全库每道题都能匹配出知识点', noKp === 0, '缺 ' + noKp);
  check('知识点引用的笔记页都存在', badKp === 0, '坏 ' + badKp);

  let badTarget = 0, crossLecture = 0;
  for (const p of BANK.items) {
    const primary = win.noteSlugForProblem(p);
    const t = win.noteTargetForProblem(p, KP);
    if (!t || !fs.existsSync(pFile(t))) badTarget++;
    if (win.isLectureNoteSlug(primary) && t !== primary && !t.startsWith(primary.slice(0, -3))) crossLecture++;
  }
  check('全库直达目标都指向真实笔记分节', badTarget === 0, '坏 ' + badTarget);
  check('讲次题直达目标不跨讲', crossLecture === 0, '跨讲 ' + crossLecture);

  console.log('\n[2] 真渲染结果卡（用户截图那道题）');
  win.location.hash = '#/p/1540';
  win.dispatchEvent(new win.Event('hashchange'));
  for (let i = 0; i < 80; i++) {
    await sleep(50);
    if (win.document.querySelector('#resultBox') && win.document.querySelector('.ptitle')) break;
  }
  win.renderResult({ verdict: 'AC', score: 8, max_score: 8, passed: 1, total: 1 });
  for (let i = 0; i < 60; i++) {
    await sleep(50);
    if (win.document.querySelectorAll('#resultKp .kpItem').length) break;
  }
  const kpBox = win.document.getElementById('resultKp');
  const kpText = kpBox ? kpBox.textContent : '';
  const links = kpBox ? [...kpBox.querySelectorAll('a')].map(a => a.getAttribute('href')) : [];
  check('结果区出现知识点卡片', kpBox && kpBox.querySelectorAll('.kpItem').length > 0,
    kpBox ? kpBox.querySelectorAll('.kpItem').length + ' 条' : '无');
  check('命中「解释型」这一关键知识点', kpText.includes('解释型'), kpText.slice(0, 120).replace(/\s+/g, ' '));
  check('知识点卡片带可点开的笔记链接', links.length > 0 && links.every(h => h && h.startsWith('#/notes/')),
    links.join(', '));
  const resChip = win.document.querySelector('#resultBox [data-note-chip]');
  const resHref = resChip ? resChip.getAttribute('href') : '';
  check('结果区「看相关笔记」直达具体分节（不是工具箱首页）',
    /^#\/notes\/py-\d{2}-\d{2}$/.test(resHref) && fs.existsSync(pFile(resHref.slice(8))), resHref);
  const realErrors = errors.filter(e => !/Not implemented: Window's scrollTo|Not implemented: window\.scrollTo/.test(String(e)));
  check('全程无 JS 异常', realErrors.length === 0, realErrors.slice(0, 3).join(' | '));

  console.log('\n[3] 题面「看本讲笔记」直达具体分节（截图那道「圆的面积」）');
  win.location.hash = '#/p/4';
  win.dispatchEvent(new win.Event('hashchange'));
  for (let i = 0; i < 80; i++) {
    await sleep(50);
    if (win.document.querySelector('.ptitle') && win.document.querySelector('.pstmt [data-note-chip]')) break;
  }
  const chip = win.document.querySelector('.pstmt [data-note-chip]');
  for (let i = 0; i < 60; i++) {
    await sleep(50);
    if (chip && chip.dataset.noteTarget) break;
  }
  const chipHref = chip ? chip.getAttribute('href') : '';
  check('题面有「看本讲笔记」按钮', !!chip, chip ? chip.textContent : '无');
  check('按钮直达本讲具体分节（py-02-xx）', /^#\/notes\/py-02-\d{2}$/.test(chipHref), chipHref);
  check('直达的分节文件存在', !!chipHref && fs.existsSync(pFile(chipHref.slice(8))), chipHref);
  if (chip) chip.click();
  await sleep(200);
  check('点击后落在该分节', win.location.hash === chipHref, win.location.hash);
  const realErrors2 = errors.filter(e => !/Not implemented: Window's scrollTo|Not implemented: window\.scrollTo/.test(String(e)));
  check('跳转过程无 JS 异常', realErrors2.length === 0, realErrors2.slice(0, 3).join(' | '));

  srv.close();
  console.log('\n' + '='.repeat(66));
  console.log('通过 ' + PASS + ' 项，失败 ' + FAIL.length + ' 项');
  if (FAIL.length) console.log('失败项：' + FAIL.join(' / '));
  process.exit(FAIL.length ? 1 : 0);
}
run().catch(e => { console.error(e); process.exit(2); });
