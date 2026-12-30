/* 真浏览器检查题型标签、筛选与多选交互。
   PTA_SITE_DIR 可指向临时静态导出；默认检查仓库 docs/。 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { siteDir as root, launchBrowser, newTestPage, openProblem } from './ui_browser.mjs';

const bank = JSON.parse(fs.readFileSync(path.join(root, 'problems.json'), 'utf8'));
const items = bank.items || [];
if (!items.length || items.some(p => !p.question_type)) throw Error('静态题库缺少 question_type');

const server = http.createServer((req, res) => {
  const pathname = decodeURIComponent(req.url.split('?')[0]);
  const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (!file.startsWith(root + path.sep)) { res.writeHead(403).end(); return; }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404).end(); return; }
    const ext = path.extname(file);
    res.setHeader('Content-Type', ext === '.js' ? 'text/javascript' : ext === '.css' ? 'text/css' : ext === '.json' ? 'application/json' : 'text/html');
    res.end(data);
  });
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}/`;
const browser = await launchBrowser();
const page = await newTestPage(browser);
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
const check = (name, ok) => { if (!ok) throw Error(name); console.log('PASS ' + name); };

// 同一套 DOM 同时服务宽屏表格和手机列表。只检查整页宽度会漏掉章节内部的裁切。
async function checkResponsiveList() {
  const mobile = await newTestPage(browser);
  mobile.on('pageerror', e => errors.push(String(e)));
  const resize = width => mobile.setViewport({width, height:844, isMobile:true, hasTouch:true});
  await resize(390);
  await mobile.goto(base);
  await mobile.waitForSelector('#homeCards .hcard');
  check('手机首页首屏两列四科，保留备份入口', await mobile.evaluate(() => {
    const rects = Array.from(document.querySelectorAll('.cards .card'), e => e.getBoundingClientRect());
    return rects.length === 4 && rects[0].top === rects[1].top && rects[0].bottom < rects[2].top
      && rects.every(r => r.width > 0 && r.bottom <= innerHeight)
      && !!document.querySelector('.modeNotice button');
  }));
  await mobile.tap('.course-python');
  await mobile.waitForSelector('.grpbox .c-tt a');
  for (const width of [360, 390, 430, 760, 761, 768]) {
    await resize(width);
    check(width + 'px 章节内不裁切题目字段', await mobile.evaluate(() => {
      const groups = [...document.querySelectorAll('.grpbox')];
      return groups.length > 0 && document.documentElement.scrollWidth <= innerWidth
        && groups.every(g => g.scrollWidth <= g.clientWidth)
        && [...document.querySelectorAll('.grpbox tr td')].every(td =>
          td.matches('.c-tg:empty') || (td.offsetWidth > 0 && td.scrollWidth <= td.clientWidth + 1));
    }));
  }
  await resize(390);
  check('首屏可读至少三题', await mobile.$$eval('.grpbox .c-tt a', links =>
    links.length >= 3 && links[2].getBoundingClientRect().bottom <= innerHeight));
  await mobile.tap('.grpbox .wbStarSm');
  await mobile.waitForSelector('.grpbox .wbStarSm.on');
  await mobile.tap('.grpbox .wbStarSm.on');
  await mobile.waitForSelector('.grpbox .wbStarSm.on', {hidden:true});
  check('触摸收藏不会打开题目', mobile.url().endsWith('#/set/python'));
  await mobile.tap('.grpHead');
  await mobile.waitForSelector('.grpbox.closed');
  check('收起章节后不显示题表', await mobile.$eval('.grpbox.closed .ptable', t => !t.offsetHeight));
  await mobile.tap('.grpHead');
  await mobile.select('#statusSelect', 'none');
  await mobile.select('#typeSelect', 'single_choice');
  await mobile.select('#sortSelect', 'difficulty_desc');
  const expected = items.filter(p => p.subject === 'python' && p.question_type === 'single_choice').length;
  check('手机组合筛选和排序', await mobile.evaluate(n =>
    document.querySelectorAll('.grpbox tbody tr').length === n &&
    document.querySelector('#statusSelect').value === 'none' &&
    document.querySelector('#sortSelect').value === 'difficulty_desc', expected));
  await mobile.tap('.grpbox .c-tt a');
  await mobile.waitForSelector('.ptitle');
  await mobile.tap('.mobileTabs [data-pane="answer"]');
  await mobile.waitForSelector('.choice', {visible:true});
  await mobile.close();
}

// 测试使用临时浏览器，不提交答案。对比渲染出的题干以覆盖代码、符号和换行。
async function checkPractice() {
  const touch = await newTestPage(browser);
  touch.on('pageerror', e => errors.push(String(e)));
  await touch.setViewport({width:390, height:844, isMobile:true, hasTouch:true});
  const tab = name => touch.tap('.mobileTabs [data-pane="' + name + '"]');
  const short = items.find(p => p.subject === 'python' && p.question_type === 'single_choice'
    && p.statement_md.length < 60 && !p.statement_md.includes('\n'));
  const long = items.find(p => p.is_choice && p.statement_md.length > 250);
  await openProblem(touch, base, short.id, '.mobileTabs');
  await tab('answer');
  check('短题干与选项同时显示', await touch.evaluate(() => {
    const prompt = document.querySelector('.answerPrompt .md');
    return prompt.offsetHeight > 0 && prompt.innerHTML === document.querySelector('.pstmt .mdsec .md').innerHTML
      && prompt.getBoundingClientRect().bottom <= document.querySelector('#choiceList').getBoundingClientRect().top;
  }));
  await touch.tap('.choice[data-i="1"]');
  await tab('statement');
  await tab('result');
  await tab('answer');
  check('切换标签保留选择', await touch.evaluate(() => readTheoryAnswer() === 'B'));
  const sidebar = await touch.evaluate(() => localStorage.getItem(LS.problemSidebar));
  // 判题后会重绘题号列表。只模拟这一步，不写入成绩。
  await touch.evaluate(() => refreshProblemSidebar());
  await touch.waitForFunction(() => document.querySelector('.psideToggle')?.textContent === '题号');
  await touch.tap('.psideToggle');
  check('重绘后手机能展开题号且不改桌面偏好', await touch.evaluate(saved =>
    document.querySelector('#psideBody').offsetHeight > 0 &&
    document.querySelector('.psideToggle').getAttribute('aria-expanded') === 'true' &&
    localStorage.getItem(LS.problemSidebar) === saved, sidebar));
  await touch.tap('.psideToggle');
  await openProblem(touch, base, long.id, '.mobileTabs');
  await tab('answer');
  await touch.tap('.answerPrompt summary');
  check('长题展开后与题面一致', await touch.evaluate(() =>
    document.querySelector('.answerPrompt[open] .md')?.innerHTML === document.querySelector('.pstmt .mdsec .md').innerHTML));
  await touch.close();

  const code = items.find(p => p.line === 'python');
  await openProblem(page, base, code.id, '#codeEditor .cm-content');
  await page.waitForSelector('#practiceTools #customCases');
  await page.waitForSelector('#practiceTools #runReference');
  const visibleActions = () => page.evaluate(() => {
    const buttons = ['btnSubmit', 'btnRun'].map(id => document.getElementById(id));
    const rects = buttons.map(b => b.getBoundingClientRect());
    return rects.every((r, i) => r.width && r.top >= 0 && r.bottom <= innerHeight
      && document.elementFromPoint(r.x + r.width/2, r.y + r.height/2) === buttons[i])
      && Math.abs(rects[0].top - rects[1].top) < 2;
  });
  check('笔记本首屏看得到提交和自测', await visibleActions());
  await page.$$eval('#practiceTools details', tools => tools.forEach(tool => { tool.open = true; }));
  check('四项工具展开后操作栏不遮挡编辑区', await visibleActions() && await page.evaluate(() =>
    document.querySelectorAll('#practiceTools details[open]').length === 4 &&
    document.querySelector('.peditBody').getBoundingClientRect().bottom <= document.querySelector('#btnRow').getBoundingClientRect().top));
}


try {
  // 宽屏直接操作选项，窄屏另用触摸路径检查。
  await page.setViewport({width:1366, height:768});
  await page.goto(base + '#/set/linux');
  await page.waitForSelector('.typeSelect');
  const expectedFill = items.filter(p => p.subject === 'linux' && p.question_type === 'fill_blank').length;
  await page.select('.typeSelect', 'fill_blank');
  await page.waitForFunction(n => document.querySelectorAll('.ptable tbody tr').length === n, {}, expectedFill);
  const shown = await page.$$('.ptable tbody tr');
  check('题型筛选计数', shown.length === expectedFill && expectedFill > 0);
  check('列表题型标签', await page.$$eval('.ptable tbody .tyTag', tags => tags.every(t => t.textContent === '填空题')));
  await page.click('.ptable tbody tr a');
  await page.waitForSelector('.chips .tyTag');
  check('题面题型标签', await page.$eval('.chips .tyTag', e => e.textContent === '填空题'));

  await page.evaluate(() => {
    const source = PROBLEMS.find(p => p.line === 'text' && p.choices && p.choices.length >= 3);
    const synthetic = Object.assign({}, source, { id: 999999, title: '多选交互校验', question_type: 'multiple_choice' });
    PROBLEMS.push(synthetic);
    CUR = synthetic;
    renderProblem();
  });
  await page.click('.choice[data-i="2"]');
  await page.click('.choice[data-i="0"]');
  check('多选按字母顺序提交', await page.evaluate(() => readTheoryAnswer() === 'AC'));
  await page.click('.choice[data-i="2"]');
  check('多选可取消', await page.evaluate(() => readTheoryAnswer() === 'A'));
  await checkResponsiveList();
  await checkPractice();
  check('页面无脚本错误', errors.length === 0);
} finally {
  await browser.close();
  server.close();
}
