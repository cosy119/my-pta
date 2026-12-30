/* node tools/test_learning_p1.mjs
   在临时浏览器中检查分片冷启动、打印失败重试和筛选开销。 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {createRequire} from 'node:module';
import {once} from 'node:events';

const require = createRequire(process.env.NODE_MODULES_DIR
  ? path.resolve(process.env.NODE_MODULES_DIR, 'noop.js') : import.meta.url);
const puppeteer = require('puppeteer-core');
const executablePath = [process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium'].find(p => p && fs.existsSync(p));
assert.ok(executablePath, '请用 CHROME_PATH 指定 Chrome 路径');
const root = path.resolve('docs');
const mime = {'.html':'text/html', '.js':'text/javascript', '.css':'text/css', '.json':'application/json'};
let blocked = '', bankLoads = 0;
const server = http.createServer((req,res) => {
  const pathname = new URL(req.url, 'http://localhost').pathname;
  const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (!file.startsWith(root + path.sep) || pathname === '/sw.js') return res.writeHead(404).end();
  if (pathname === blocked) return res.writeHead(404).end();
  if (pathname === '/bank/python.json') bankLoads++;
  fs.readFile(file, (err, bytes) => {
    if (err) return res.writeHead(404).end();
    res.writeHead(200, {'Content-Type':(mime[path.extname(file)] || 'application/octet-stream')+'; charset=utf-8',
      'Cache-Control':'no-store'}).end(bytes);
  });
});

async function preview(page) {
  const popup = once(page, 'popup');
  await page.click('button[onclick*="printSheet"]');
  const [w] = await popup;
  await w.waitForFunction(() => document.querySelector('article') || document.body.innerText.includes('生成失败'));
  return w;
}

async function checkPrint(page) {
  await page.waitForSelector('#printScope');
  await page.select('#printScope','chapter');
  await page.select('#printSubject','python');
  const chapter = await page.evaluate(() => PROBLEMS.find(p =>
    p.subject === 'python' && p.source_section.includes('第 01 讲')).source_section);
  await page.select('#printChapter',chapter);
  assert.equal(bankLoads,0);
  blocked = '/bank/python.json';
  const failed = await preview(page);
  assert.equal(await failed.$$eval('article',a=>a.length),0);
  assert.match(await failed.evaluate(()=>document.body.innerText),/生成失败/);
  await failed.close();
  blocked = '';
  await page.click('#printAnswers');
  const w = await preview(page);
  const items = await w.$$eval('body>article', rows => rows.map(r=>r.innerText));
  assert.equal(items.length,5);
  const expected=await page.evaluate(ch=>PROBLEMS.filter(p=>p.subject==='python'&&p.source_section===ch)
    .map(p=>({title:p.title,choices:p.choices||[]})),chapter);
  for(const [i,row] of expected.entries()){
    assert.ok(items[i].includes(row.title));
    for(const [j,option] of row.choices.entries()){
      assert.ok(items[i].includes(String.fromCharCode(65+j)+'. '+option),items[i]);
    }
  }
  assert.match(items[0],/Python 属于哪一类编程语言/);
  assert.equal(await w.$$eval('.answers article', rows=>rows.length),5);
  assert.equal(bankLoads,1);
  await w.close();
  await page.select('#printSubject','all');
  await page.select('#printChapter','all');
  const all = await preview(page);
  assert.equal(await all.$$eval('body>article',a=>a.length),100);
  await all.close();
  assert.equal(bankLoads,1);
  console.log('PASS 冷启动打印、加载失败后重试、5 题题面、选项、答案页和 100 题上限');
}

async function checkRetry(page) {
  await page.evaluate(() => Learning.update(s => {
    s.jobs={cold:{id:'cold',pid:441,round:'',lang:'text',mode:'local',status:'interrupted',code:'A',created:Date.now()}};
  }));
  await page.evaluate(() => { location.hash='#/learn/tasks'; });
  await page.reload();
  await page.waitForSelector('button[onclick*="retryJob"]');
  assert.equal(await page.evaluate(()=>!!localProblem(441).cases?.length),false);
  await page.click('button[onclick*="retryJob"]');
  await page.waitForFunction(() => Learning.data().jobs.cold.status==='done');
  const result=await page.evaluate(()=>[Learning.data().jobs.cold.verdict,localSubmissions().length,localProgress()[441].attempts]);
  assert.deepEqual(result,['AC',1,1]);
  console.log('PASS 刷新后不打开原题直接重试，只有 1 条提交和 1 次尝试');
}

async function checkFilters(page) {
  await page.evaluate(()=>{ location.hash='#/learn'; });
  await page.waitForSelector('#lScope');
  const result = await page.evaluate(() => {
    const sample=PROBLEMS.slice(0,500);
    const history=sample.map((p,i)=>({problem_id:p.id, verdict:i%2?'AC':'WA',code:'x'.repeat(128),lang:p.line,
      created_at:'2026-12-01T10:00:00Z',score:i%2?p.total_score:0,max_score:p.total_score}));
    history.push({...history[0],verdict:'AC',created_at:'2026-11-30T10:00:00Z'});
    localStorage.setItem(LOCAL_SUBMISSIONS,JSON.stringify(history));
    localStorage.setItem(LS.local,JSON.stringify(Object.fromEntries(history.slice(0,500).map(s=>
      [s.problem_id,{attempts:1,best_score:s.score,total_score:s.max_score}]))));
    localStorage.setItem(LS.mastery,JSON.stringify({[sample[1].id]:{is_starred:1,level:1}}));
    Learning.update(s=>{s.review={[sample[0].id]:{wrong:false,due:'2099-01-01'}};});
    const field=document.getElementById('lCount'),scope=document.getElementById('lScope');
    const rows={}, original=Storage.prototype.getItem;
    let reads;
    Storage.prototype.getItem=function(k){
      if([LS.local,LS.mastery,LOCAL_SUBMISSIONS].includes(k))reads[k]=(reads[k]||0)+1;
      return original.call(this,k);
    };
    try {
      for(const name of ['all','new','wrong','review','star','marked']){
        scope.value=name;
        reads={};
        const t=performance.now();
        field.dispatchEvent(new Event('input',{bubbles:true}));
        rows[name]={reads,ms:performance.now()-t,n:Number(document.getElementById('lMatch').innerText.match(/\d+/)[0])};
      }
    } finally { Storage.prototype.getItem=original; }
    localStorage.setItem(LS.mastery,'{}');
    field.dispatchEvent(new Event('input',{bubbles:true}));
    return {rows,total:PROBLEMS.length,after:document.getElementById('lMatch').innerText};
  });
  const {rows,total,after}=result;
  assert.deepEqual(Object.values(rows).map(x=>x.n),[total,total-500,249,250,1,1]);
  assert.match(after,/匹配 0 题/);
  assert.deepEqual(rows.all.reads,{});
  for(const row of Object.values(rows)) assert.ok(Object.values(row.reads).every(n=>n<=1));
  console.log('PASS 最新成绩、到期、自评及收藏范围计数，单次筛选每类数据最多读取一次',JSON.stringify(rows));
}

const browser=await puppeteer.launch({executablePath,headless:true});
try {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const page=await browser.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.setViewport({width:1440,height:950});
  await page.goto('http://127.0.0.1:'+server.address().port+'/#/learn/print');
  await page.evaluate(()=>document.getElementById('judgeNoticeDismiss')?.click());
  await checkPrint(page);
  await checkRetry(page);
  await checkFilters(page);
  assert.deepEqual(errors,[]);
} finally {
  await browser.close();
  server.close();
}
