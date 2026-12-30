/* 真浏览器测试共用的启动设置。默认用临时浏览器配置，禁用外部域名解析。 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

export const siteDir = path.resolve(process.env.PTA_SITE_DIR || 'docs');

function loadPuppeteer() {
  const sources = [
    process.env.NODE_MODULES_DIR,
    process.cwd(),
    path.resolve('experiments/pyodide-judge'),
  ];
  for (const dir of sources.filter(Boolean)) {
    const require = createRequire(path.resolve(dir, 'noop.js'));
    try { return require('puppeteer-core'); }
    catch (e) { if (e.code !== 'MODULE_NOT_FOUND') throw e; }
  }
  throw new Error('找不到 puppeteer-core，请安装项目依赖或指定 NODE_MODULES_DIR');
}

const puppeteer = loadPuppeteer();
export const executablePath = process.env.CHROME_PATH || [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].find(p => fs.existsSync(p));
if (!executablePath) throw new Error('找不到 Chrome/Edge，请指定 CHROME_PATH');

export function launchBrowser({ live = false } = {}) {
  const args = ['--disable-background-networking', '--disable-dev-shm-usage', '--lang=zh-CN'];
  if (!live) args.push('--no-proxy-server',
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost');
  return puppeteer.launch({ executablePath, headless: true, args });
}

export async function newTestPage(browser) {
  const page = await browser.newPage();
  // 在测试用的独立来源中记录公告已读，避免遮挡首屏点击及抢走输入焦点。
  await page.evaluateOnNewDocument(() => {
    if (window === window.top && /^https?:$/.test(location.protocol)) {
      localStorage.setItem('pta.notice.judge-warmup.v1', '1');
    }
  });
  return page;
}

// 哈希变更后，旧题控件可能还在。等题号和目标控件同时就绪再操作。
export async function openProblem(page, base, id, selector) {
  await page.goto(base + '#/p/' + id);
  await page.waitForFunction((expected, target) =>
    document.querySelector('.pill.p-pri')?.dataset.pid === String(expected) &&
    !!document.querySelector(target), { timeout: 25000 }, id, selector);
}

// 第二页可能命中第一页留下的 HTTP 缓存或 Service Worker。只在回退用例中绕过它们。
export async function blockEditorBundle(page) {
  await page.setBypassServiceWorker(true);
  await page.setCacheEnabled(false);
  await page.setRequestInterception(true);
  let blocked = true;
  page.on('request', req => {
    if (blocked && new URL(req.url()).pathname.endsWith('/editor/editor.js')) return req.abort();
    return req.continue();
  });
  return () => { blocked = false; };
}

export async function waitForEditorFallback(page) {
  await page.waitForFunction(() =>
    document.querySelector('#codeEditor')?.hidden &&
    document.querySelector('#toast')?.textContent.includes('回退'), { timeout: 15000 });
}
