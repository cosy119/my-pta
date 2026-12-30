import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { siteDir as root, launchBrowser, newTestPage, openProblem, blockEditorBundle, waitForEditorFallback } from './ui_browser.mjs';

const bank = JSON.parse(fs.readFileSync(path.join(root, 'problems.json'), 'utf8'));
const [first, second] = bank.items.filter(p => p.line === 'python');
const cpp = bank.items.find(p => p.subject === 'ds' && p.line === 'cpp');
if (!second || !cpp) throw new Error('缺少编辑器测试所需的两道 Python 题或数据结构编程题');

const server = http.createServer((req,res) => {
  const file = path.join(root, decodeURIComponent(req.url.split('?')[0] === '/' ? '/index.html' : req.url.split('?')[0]));
  if (!file.startsWith(root + path.sep)) { res.writeHead(403).end(); return; }
  fs.readFile(file, (e,data) => {
    if (e) {res.writeHead(404).end();return;}
    const ext = path.extname(file);
    res.setHeader('Content-Type', ext === '.js' ? 'text/javascript' : ext === '.json' ? 'application/json' : 'text/html');
    res.end(data);
  });
});
await new Promise(r=>server.listen(0, '127.0.0.1', r));
const url = `http://127.0.0.1:${server.address().port}`;
const browser = await launchBrowser();
const page = await newTestPage(browser);
const errors=[];
page.on('pageerror',e=>errors.push(String(e)));
const check=(name,ok)=>{if(!ok) throw Error(name); console.log('PASS '+name)};
const openEditor = id => openProblem(page, url + '/', id, '#codeEditor:not([hidden]) .cm-content');
try {
  await openEditor(first.id);
  check('Python editor mounted',await page.$eval('#codeBox',e=>e.style.display==='none'));
  await page.click('.cm-content');
  await page.keyboard.type('if True:');
  await page.keyboard.press('Enter');
  check('Python auto indent',await page.evaluate(()=>codeValue().endsWith('\n    ')));
  await page.keyboard.type('pri');
  await page.keyboard.down('Control'); await page.keyboard.press('Space'); await page.keyboard.up('Control');
  await page.waitForSelector('.cm-tooltip-autocomplete',{timeout:3000});
  await new Promise(r=>setTimeout(r,300));
  await page.keyboard.press('Tab');
  check('Tab accepts completion',await page.evaluate(()=>codeValue().includes('print')));
  await page.keyboard.press('Enter');
  check('Enter inserts newline',await page.evaluate(()=>/\n\s*$/.test(codeValue())));
  await page.keyboard.type('(');
  check('bracket pair',await page.evaluate(()=>codeValue().endsWith('()')));
  await page.keyboard.press('Escape'); await page.keyboard.press('Tab');
  check('Esc then Tab leaves editor',await page.evaluate(()=>!document.activeElement?.classList.contains('cm-content')));
  const draft=await page.evaluate(()=>codeValue());
  await openEditor(second.id);
  await openEditor(first.id);
  check('draft survives problem switch',await page.evaluate(d=>codeValue()===d,draft));
  await openEditor(cpp.id);
  await page.click('.cm-content'); await page.keyboard.type('int main() {}');
  const before=await page.evaluate(()=>codeValue());
  await page.select('#langSel','c');
  check('C switch retains source',await page.evaluate(d=>codeValue()===d,before));
  await page.click('.cm-content');
  await page.keyboard.down('Control'); await page.keyboard.press('End'); await page.keyboard.up('Control');
  await page.keyboard.press('Enter'); await page.keyboard.type('scan');
  await page.keyboard.down('Control'); await page.keyboard.press('Space'); await page.keyboard.up('Control');
  await page.waitForSelector('.cm-tooltip-autocomplete');
  await new Promise(r=>setTimeout(r,300));
  await page.keyboard.press('Tab');
  check('C local completion',await page.evaluate(()=>codeValue().includes('scanf')));
  const cCode=await page.evaluate(()=>codeValue());
  await page.select('#langSel','cpp');
  check('C++ switch retains source',await page.evaluate(d=>codeValue()===d,cCode));
  await page.click('.cm-content');
  await page.keyboard.down('Control'); await page.keyboard.press('End'); await page.keyboard.up('Control');
  await page.keyboard.press('Enter'); await page.keyboard.type('cou');
  await page.keyboard.down('Control'); await page.keyboard.press('Space'); await page.keyboard.up('Control');
  await page.waitForSelector('.cm-tooltip-autocomplete');
  await new Promise(r=>setTimeout(r,300));
  await page.keyboard.press('Tab');
  check('C++ local completion',await page.evaluate(()=>codeValue().includes('cout')));
  await page.click('.cm-content');
  await page.keyboard.down('Control'); await page.keyboard.press('End'); await page.keyboard.up('Control');
  await page.keyboard.press('Enter');
  await page.keyboard.type('if (true) {');
  await page.keyboard.press('Enter');
  check('C++ auto indent',await page.evaluate(()=>codeValue().includes('if (true) {\n    \n}')));
  await page.keyboard.down('Shift'); await page.keyboard.press('Tab'); await page.keyboard.up('Shift');
  check('Shift+Tab outdents',await page.evaluate(()=>codeValue().includes('if (true) {\n\n}')));
  await page.keyboard.type('ab');
  await page.keyboard.down('Shift'); await page.keyboard.press('ArrowLeft'); await page.keyboard.press('ArrowLeft'); await page.keyboard.up('Shift');
  await page.keyboard.type('"');
  check('selection wrapped in quotes',await page.evaluate(()=>codeValue().includes('"ab"')));
  await page.evaluate(() => {
    window.__capturedCode = null;
    CppLocal.run = async (code) => {
      window.__capturedCode = code;
      return { verdict: 'OK', detail: '', stdout: '', stderr: '' };
    };
  });
  await page.click('#btnRun');
  await page.waitForFunction(() => window.__capturedCode !== null);
  check('run reads CodeMirror contents',await page.evaluate(()=>window.__capturedCode===codeValue()));
  check('no page error',errors.length===0);
  const fallbackPage = await newTestPage(browser);
  await blockEditorBundle(fallbackPage);
  await fallbackPage.goto(url + '/#/p/' + first.id);
  await waitForEditorFallback(fallbackPage);
  check('bundle failure falls back to textarea',await fallbackPage.$eval('#codeBox',e=>getComputedStyle(e).display!=='none'));
  await fallbackPage.close();
} finally {await browser.close();server.close();}
