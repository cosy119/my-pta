#!/usr/bin/env node
/* 把 GitHub Pages 版的 localStorage（草稿、学习中心、复习计划）并进本机 origin。
 *
 * 为什么需要单独一步：
 *   localStorage 按 origin 隔离。Pages 是 https://cosy119.github.io，
 *   本机是 http://127.0.0.1:8765，两边的键互不相通。
 *   做题进度已经写进服务端数据库（mastery/submissions），页面直接可见；
 *   这里补的是只有浏览器才存的东西：pta.draft.*、pta.learning.v1。
 *
 * 必须先关闭 Chrome —— LevelDB 被运行中的浏览器独占，否则写不进去。
 *
 * 用法：
 *   node tools/sync_pages_localstorage.mjs --ls D:/path/pages-ls.json
 *   node tools/sync_pages_localstorage.mjs --ls ... --dry-run
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { execSync } from 'node:child_process';

const argv = process.argv.slice(2);
const arg = (n, d) => { const i = argv.indexOf('--' + n); return i >= 0 ? argv[i + 1] : d; };
const LS_JSON = arg('ls', '');
const DRY = argv.includes('--dry-run');
if (!LS_JSON || !fs.existsSync(LS_JSON)) {
  console.error('用法: node tools/sync_pages_localstorage.mjs --ls <pages-ls.json> [--dry-run]');
  process.exit(2);
}

const CHROME = ['C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  process.env.CHROME_PATH].filter(Boolean).find(p => fs.existsSync(p));
if (!CHROME) { console.error('[!] 找不到 chrome.exe，可用 CHROME_PATH 指定'); process.exit(2); }

const PROFILE = arg('profile', path.join(process.env.LOCALAPPDATA || '', 'Google/Chrome/User Data'));
const BASE = arg('base', 'http://127.0.0.1:8765/static/index.html');

// 1) Chrome 必须关掉
try {
  const out = execSync('tasklist /FI "IMAGENAME eq chrome.exe" /NH', { encoding: 'latin1' });
  if (/chrome\.exe/i.test(out)) {
    console.error('[!] Chrome 还在运行。请先完全退出 Chrome（含后台进程），再跑这个脚本。');
    process.exit(3);
  }
} catch (e) { /* tasklist 不可用时跳过检查 */ }

const NODE_MODULES = process.env.NODE_MODULES_DIR
  || path.join(path.dirname(process.execPath), 'node_modules');
const req = createRequire(path.join(NODE_MODULES, 'noop.js'));
let puppeteer;
try { puppeteer = req('puppeteer-core'); }
catch (e) {
  console.error('[!] 缺少 puppeteer-core。设置 NODE_MODULES_DIR 指向含它的 node_modules 目录。');
  process.exit(2);
}

const SRC = JSON.parse(fs.readFileSync(LS_JSON, 'utf8')).data;
// 这些键不搬：token 必须保持本机身份，mastery 以服务端为权威，纯 UI 偏好各端独立
const SKIP = new Set(['pta.userToken', 'pta.apiBase', 'pta.mastery', 'pta.sortMode',
  'pta.wbFilter', 'pta.wbSubject', 'pta.wbReason', 'pta.kpSubject',
  'pta.problemSidebarCollapsed', 'pta.nickname', 'pta.notice.judge-warmup.v1']);

const STAT = { added: 0, merged: 0, kept: 0, skipped: 0 };

async function run() {
  const b = await puppeteer.launch({
    executablePath: CHROME, headless: 'new', userDataDir: PROFILE,
    args: ['--no-first-run', '--no-default-browser-check'],
  });
  const p = await b.newPage();
  await p.goto(BASE, { waitUntil: 'domcontentloaded', timeout: 120000 });
  await p.waitForFunction(() => document.querySelector('#app')?.innerHTML.length > 500,
    { timeout: 120000 }).catch(() => {});
  await new Promise(r => setTimeout(r, 2500));

  const res = await p.evaluate(async (src, skipArr, dry) => {
    if (OFFLINE || !PROBLEMS.length) throw Error('本机题库未加载，已停止同步');
    src = await ProgressMap.fromPagesStorage(src);
    const skip = new Set(skipArr);
    const before = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i); before[k] = localStorage.getItem(k);
    }
    const stat = { added: 0, merged: 0, kept: 0, skipped: 0 };
    const write = (k, v) => { if (!dry) localStorage.setItem(k, v); };

    for (const [k, v] of Object.entries(src)) {
      if (skip.has(k)) { stat.skipped++; continue; }
      const cur = before[k];
      if (cur == null) { write(k, v); stat.added++; continue; }

      if (k === 'pta.localProgress') {
        const a = JSON.parse(cur || '{}'), c = JSON.parse(v || '{}');
        for (const [pid, x] of Object.entries(c)) {
          const y = a[pid];
          if (!y) { a[pid] = x; continue; }
          a[pid] = {
            best_score: Math.max(y.best_score || 0, x.best_score || 0),
            total_score: Math.max(y.total_score || 0, x.total_score || 0),
            attempts: Math.max(y.attempts || 0, x.attempts || 0),
            solved_at: [y.solved_at, x.solved_at].filter(Boolean).sort()[0] || '',
          };
        }
        write(k, JSON.stringify(a)); stat.merged++; continue;
      }
      if (k === 'pta.submissions.local.v1') {
        const merged = new Map([...JSON.parse(v), ...JSON.parse(cur)].map(x =>
          [JSON.stringify([x.problem_id, x.created_at, x.verdict, x.code]), x]));
        write(k, JSON.stringify([...merged.values()].sort((x,y) => new Date(y.created_at)-new Date(x.created_at))));
        stat.merged++; continue;
      }
      if (k === 'pta.learning.v1') {
        const a = JSON.parse(cur || '{}'), c = JSON.parse(v || '{}');
        const out = { ...a };
        for (const [sub, val] of Object.entries(c)) {
          if (sub === 'snippets') out.snippets = { ...(val || {}), ...(a.snippets || {}) };
          else if (sub === 'review') {
            const r = { ...(a.review || {}) };
            for (const [pid, x] of Object.entries(val || {})) {
              const y = r[pid];
              r[pid] = (!y || (x.at || 0) > (y.at || 0)) ? x : y;
            }
            out.review = r;
          }
          else if (['notes','tags','testCases'].includes(sub)) out[sub] = { ...(val || {}), ...(a[sub] || {}) };
          else if (sub === 'history') {
            const rounds = new Map([...(val || []), ...(a.history || [])].map(x => [String(x.id || x.started), x]));
            out.history = [...rounds.values()].sort((x,y) => y.started - x.started).slice(0,50);
          }
          else if (sub === 'jobs') {
            const j = { ...(a.jobs || {}) };
            for (const [id, x] of Object.entries(val || {})) if (!j[id]) j[id] = x;
            out.jobs = j;
          }
          else if (!(sub in a)) out[sub] = val;
        }
        write(k, JSON.stringify(out)); stat.merged++; continue;
      }
      stat.kept++;
    }
    stat.total = localStorage.length;
    return stat;
  }, SRC, [...SKIP], DRY);

  await b.close();
  Object.assign(STAT, res);
}

if (DRY) {
  console.log('[dry-run] 只统计，不写 localStorage');
} else {
  const ldb = path.join(PROFILE, 'Default', 'Local Storage', 'leveldb');
  if (fs.existsSync(ldb)) {
    const bak = ldb + '.bak-' + new Date().toISOString().replace(/[-:T]/g, '').slice(0, 14);
    fs.cpSync(ldb, bak, { recursive: true });
    console.log('已备份 Local Storage ->', bak);
  }
}

run().then(() => {
  console.log(`新增 ${STAT.added} 个键，合并 ${STAT.merged} 个，本机已有保留 ${STAT.kept} 个，跳过 ${STAT.skipped} 个`);
  console.log('本机通行证保持不变');
  console.log(DRY ? '（dry-run，未写入）' : '完成。重新打开 Chrome 访问 http://127.0.0.1:8765 即可看到草稿与学习中心。');
}).catch(e => { console.error('[x] 失败:', e.message); process.exit(1); });
