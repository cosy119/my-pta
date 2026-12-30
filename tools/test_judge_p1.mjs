/* node tools/test_judge_p1.mjs
   仅在回环地址上加载发布版判题脚本、题库与 Pyodide，不连接用户资料。 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { launchBrowser, newTestPage, openProblem } from './ui_browser.mjs';

const root = path.resolve('docs');
const mime = { '.html':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript', '.mjs':'text/javascript', '.wasm':'application/wasm',
  '.json':'application/json', '.py':'text/plain' };
const server = http.createServer((req, res) => {
  const name = new URL(req.url, 'http://localhost').pathname;
  if (name === '/') {
    res.writeHead(200, { 'Content-Type':'text/html; charset=utf-8' });
    return res.end('<script src="/judge_text.js"></script><script src="/python-local.js"></script>');
  }
  // 单独阻断任务队列脚本，确保调用 index.html 内置的降级判题函数。
  if (name === '/learning-tools.js') return res.writeHead(503).end();
  const file = path.resolve(root, '.' + name);
  if (!file.startsWith(root + path.sep)) return res.writeHead(404).end();
  fs.readFile(file, (err, buf) => {
    if (err) return res.writeHead(404).end();
    res.writeHead(200, { 'Content-Type':mime[path.extname(file)] || 'application/octet-stream' });
    res.end(buf);
  });
});
async function checkFallback(page, base) {
  await page.setViewport({ width: 1400, height: 900 });
  const { items } = JSON.parse(fs.readFileSync(path.join(root, 'problems.json'), 'utf8'));
  const py = items.find(p => p.line === 'python');
  const ds = items.find(p => p.line === 'cpp' && p.subject === 'ds');
  for (const [problem, lang] of [[py, 'python'], [ds, 'c'], [ds, 'cpp']]) {
    await openProblem(page, base + 'index.html', problem.id, '#codeEditor:not([hidden]) .cm-content');
    if (lang !== 'python') await page.select('#langSel', lang);
    await page.click('.cm-content');
    await page.keyboard.type('sample');
    await page.waitForFunction(() => codeValue().includes('sample'), { timeout: 3000 });
    const result = await page.evaluate(async lang => {
      const submit = lang === 'python' ? doSubmitPythonLocal : doSubmitCppLocal;
      const engine = lang === 'python' ? PythonLocal : CppLocal;
      const id = CUR.id, max_score = CUR.total_score;
      const snapshot = () => JSON.stringify([localProgress(), localSubmissions()]);
      const before = snapshot();
      const attempts = localProgress()[id]?.attempts || 0;
      const count = localSubmissions().length;
      // IE 可能携带已通过用例的部分分数，不能写入成绩或提交次数。
      engine.submit = async () => ({ verdict:'IE', score:1, max_score, message:'fixture interrupted' });
      await submit();
      const untouched = snapshot() === before;
      const retryable = !document.getElementById('btnSubmit').disabled
        && document.getElementById('resultBox').textContent.includes('fixture interrupted');
      engine.submit = async () => ({ verdict:'AC', score:max_score, max_score });
      await submit();
      const latest = localSubmissions()[0];
      return { untouched, retryable, added:localSubmissions().length - count,
        attempts:localProgress()[id]?.attempts - attempts, score:localProgress()[id]?.best_score,
        lang:latest?.lang, verdict:latest?.verdict };
    }, lang);
    assert.deepEqual(result, { untouched:true, retryable:true, added:1, attempts:1,
      score:problem.total_score, lang, verdict:'AC' });
  }
  console.log('PASS 任务队列脚本未加载时，Python、C、C++ 引擎错误不写成绩和历史，重试成功只计一次');
}

const browser = await launchBrowser();
try {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  await page.goto(base);
  const results = await page.evaluate(async () => {
    const items = (await (await fetch('/problems.json')).json()).items;
    const ab = items.find(p => p.title === 'A+B 问题');
    const tar = items.find(p => p.title === '打包并 gzip 压缩');
    const huffman = items.find(p => p.title === '哈夫曼树的构造过程');
    const text = (p, answer) => TextJudge.judgeTextProblem(p,answer).verdict;
    const grades = [];
    for (const source of [
      'import sys\nprint(sum(map(int,sys.stdin.buffer.read().split())))',
      'print(sum(map(int,input().split())))\nraise SystemExit(1)',
      'print(sum(map(int,input().split())))\nraise SystemExit(0)',
    ]) {
      const r = await PythonLocal.submit(ab,source);
      grades.push([r.verdict,r.score,r.passed,r.total,r.cases.length]);
    }
    const exit = await PythonLocal.run('raise SystemExit("failed")', '');
    const unicode = await PythonLocal.run('import sys\nprint(sys.stdin.buffer.readline().decode().strip())', '中文\n');
    const answer = '每次选两个最小的权值合并，新结点权值为二者之和放回森林，直到只剩一棵树';
    return {
      grades, exit:[exit.verdict,exit.stderr.trim()], unicode:[unicode.verdict,unicode.stdout.trim()],
      tar:['-czf','-zcf','-c -z -f','czf','-cfz','-fzc','-c -fz','-cf -z','-Zcf']
        .map(flags => text(tar,'tar '+flags+' project.tar.gz ~/project')),
      huffman:[text(huffman,answer),text(huffman,answer.replace('最小','最大'))],
    };
  });
  console.log(JSON.stringify(results));
  assert.deepEqual(results.grades, [['AC',10,5,5,5], ['RE',0,0,5,5], ['AC',10,5,5,5]]);
  assert.deepEqual(results.exit, ['RE','failed']);
  assert.deepEqual(results.unicode, ['OK','中文']);
  assert.deepEqual(results.tar, ['AC','AC','AC','AC','WA','WA','WA','WA','WA']);
  assert.deepEqual(results.huffman, ['AC','WA']);
  assert.deepEqual(errors, []);
  console.log('PASS Chrome 实际运行 Python 输入、退出码、异常后复用及两道理论题正反例');
  const fallback = await newTestPage(browser);
  fallback.on('pageerror', e => errors.push(String(e)));
  await checkFallback(fallback, base);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
  server.close();
}
