/* node tools/test_learning_p0.mjs
   临时本机地址与独立浏览器配置。加载 web/ 源码和 docs/ 的静态题库。 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { createRequire } from 'node:module';

const require = createRequire(process.env.NODE_MODULES_DIR
  ? path.resolve(process.env.NODE_MODULES_DIR, 'noop.js') : import.meta.url);
const puppeteer = require('puppeteer-core');
const executablePath = [process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium'].find(p => p && fs.existsSync(p));
assert.ok(executablePath, '请用 CHROME_PATH 指定本机 Chrome 或 Edge 的路径');

const mime = { '.html':'text/html', '.js':'text/javascript', '.mjs':'text/javascript',
  '.json':'application/json', '.wasm':'application/wasm', '.css':'text/css' };
const server = http.createServer((req, res) => {
  const pathname = new URL(req.url, 'http://localhost').pathname;
  const file = path.join(pathname.startsWith('/bank/') ? 'docs' : 'web',
    pathname === '/' ? 'index.html' : pathname);
  fs.readFile(file, (err, content) => {
    if (err) return res.writeHead(404).end();
    res.writeHead(200, { 'Content-Type': mime[path.extname(file)] || 'application/octet-stream' });
    res.end(content);
  });
});

async function testRound(page) {
  const [pid, next] = await page.evaluate(() => {
    const ids = ['差分：区间加与单点查', '负数整除是向下取整']
      .map(title => PROBLEMS.find(q => q.title === title).id);
    localStorage.setItem('pta.draft.' + ids[0], 'prior');
    Learning.update(s => {
      s.history = [{ id:'old', started:1, done:2, ids, results:{} }];
      s.session = { ids, index:0, started:Date.now(), deadline:Date.now()+120000,
        owner:sessionStorage.getItem('pta.tabId'), exam:true, mode:'batch',
        answers:{}, flags:{}, results:{} };
    });
    Learning.resume();
    return ids;
  });
  await page.waitForSelector('.cm-content');
  assert.equal(await page.evaluate(() => codeValue()), '');
  const code = 'int main(void){int class=0;return class;}';
  await page.select('#langSel', 'c');
  await page.click('.cm-content');
  await page.keyboard.type(code);
  await page.evaluate(() => Learning.jump(1));
  await page.waitForSelector('#choiceList .choice');
  await page.click('#choiceList .choice');
  await page.evaluate(() => Learning.jump(0));
  await page.waitForSelector('.cm-content');
  await page.reload();
  await page.waitForSelector('.cm-content');
  assert.deepEqual(await page.evaluate(() => [
    codeValue(), document.getElementById('langSel').value,
    localStorage.getItem('pta.draft.' + CUR.id)
  ]), [code, 'c', 'prior']);
  await page.evaluate(() => Learning.update(s => { s.session.deadline = Date.now()-1; }));
  await page.waitForFunction(() => {
    const jobs = Object.values(Learning.data().jobs || {});
    return jobs.length === 2 && jobs.every(j => ['done','failed'].includes(j.status));
  }, { timeout:60000 });
  const round = await page.evaluate(() => {
    const text = localStorage.getItem('pta.learning.v1');
    const data = JSON.parse(text);
    return { length:text.length, history:data.history, jobs:Object.values(data.jobs) };
  });
  assert.ok(round.length < 50000, '归档重复保存了大测试点');
  assert.equal(round.history[1].id, 'old');
  assert.equal(round.history[0].auto, true);
  assert.deepEqual(round.jobs.map(j => [j.pid,j.lang,j.status,j.verdict]),
    [[pid,'c','done','WA'],[next,'text','done','AC']]);
  const cases = round.history[0].results[pid].cases;
  assert.ok(cases.some(c => c.expectedLength > 500000));
  await page.reload();
  await page.waitForSelector('#lSummary');
  assert.equal(await page.evaluate(() => !!document.querySelector('#lSummary .learnDiff')), false);
  await page.click('#lSummary > details > summary');
  for (const [i,c] of cases.entries()) {
    const selector = '#lSummary [data-pid="'+pid+'"][data-case-index="'+i+'"]';
    await page.click(selector+' > summary');
    await page.waitForSelector(selector+' .learnDiff');
    const len = await page.evaluate(sel => document.querySelector(sel+' pre').textContent.length, selector);
    assert.ok(len >= (c.expectedLength ?? c.expected.length));
  }
  console.log('PASS 草稿隔离、切题、刷新、自动交卷和大测试点复盘');
}

async function testQuota(page) {
  // 模拟交卷写入失败时，不能丢掉答卷或启动未入库的任务。
  const state = await page.evaluate(() => {
    const pid = PROBLEMS.find(p => p.title === 'A+B 问题').id;
    Learning.update(s => {
      s.session = { ids:[pid], index:0, started:Date.now(), deadline:Date.now()+60000,
        exam:true, mode:'batch', flags:{}, results:{},
        answers:{ [pid]:{lang:'python',interpreter:'py314',text:'print(1)'} } };
    });
    const initial = Object.keys(Learning.data().jobs).length;
    const original = Storage.prototype.setItem;
    try {
      Storage.prototype.setItem = function(key, value) {
        if (key === 'pta.learning.v1') throw Error('quota');
        original.call(this,key,value);
      };
      Learning.finish(true);
    } finally { Storage.prototype.setItem = original; }
    const s = Learning.data().session;
    return [!!s.done, Object.keys(Learning.data().jobs).length-initial,
      LearnTools.planExam(s)[0].interpreter];
  });
  assert.deepEqual(state, [false,0,'py314']);
  console.log('PASS 保存失败时保留答卷、解释器和任务状态');
}

const browser = await puppeteer.launch({ executablePath, headless:true });
try {
  await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.setViewport({ width:1440, height:950 });
  await page.goto('http://127.0.0.1:'+server.address().port+'/#/learn');
  await page.waitForSelector('#lSubject');
  await page.evaluate(() => document.getElementById('judgeNoticeDismiss')?.click());
  await testRound(page);
  await testQuota(page);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
  server.close();
}
