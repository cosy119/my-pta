/* 真浏览器验收：Linux 登录名 + 实操题。

检查 8 件事：
  1. 没填过登录名时，打开 Linux 题会出可选设置卡片
  2. 没填名也能读到答案
  3. 填 zhangsan 后：卡片消失、标题栏出现「登录名 zhangsan」、题面出现 /home/zhangsan
  4. `{user}` 占位符在渲染时会换成这个名字
  5. 实操题徽章、输入框和满分与题库一致
  6. 填对命令 → 本地判题 AC 满分
  7. 命令等价写法、错误写法及回车提交
  8. 数据结构线的题不该出现登录名卡片

PTA_SITE_DIR 可指向临时静态导出；默认检查仓库 docs/。
*/
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { siteDir as root, launchBrowser, newTestPage, openProblem } from './ui_browser.mjs';

const bank = JSON.parse(fs.readFileSync(path.join(root, 'problems.json'), 'utf8'));
const items = bank.items || [];

/* 挑一道**填空**题：选择题渲染的是选项而不是输入框，没 #codeBox */
const linuxP = items.find(p => p.subject === 'linux' && p.question_type === 'fill_blank');
const practical = items.filter(p => p.question_type === 'practical');
if (!practical.length) throw Error('静态题库里没有实操题（question_type=practical）');
const dsP = items.find(p => p.subject === 'ds');

const server = http.createServer((req, res) => {
  const pathname = decodeURIComponent(req.url.split('?')[0]);
  const file = path.resolve(root, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (!file.startsWith(root + path.sep)) { res.writeHead(403).end(); return; }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404).end(); return; }
    const ext = path.extname(file);
    res.setHeader('Content-Type',
      ext === '.js' ? 'text/javascript' : ext === '.json' ? 'application/json' : 'text/html');
    res.end(data);
  });
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}/`;

const browser = await launchBrowser();
const page = await newTestPage(browser);
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
const check = (name, ok, extra) => {
  if (!ok) throw Error(name + (extra ? ' — ' + extra : ''));
  console.log('PASS ' + name);
};

try {
  /* ── 1. 首次打开 Linux 题：要出填写卡片 ── */
  await openProblem(page, base, linuxP.id, '#linuxUserCard');
  check('首次打开 Linux 题有登录名设置卡片', await page.$eval('#linuxUserCard', el => !el.open));

  /* ── 2. 未设置登录名时也能答题 ── */
  await page.type('#codeBox', 'ls');
  check('不填可选登录名也能读到答案', await page.evaluate(() => readTheoryAnswer() === 'ls'));
  await page.evaluate(() => { const b = document.getElementById('codeBox'); if (b) b.value = ''; });

  /* ── 3. 填名字 + 密码 → 记住 ── */
  await page.click('#linuxUserCard summary');
  await page.waitForSelector('#linuxUserInp', { visible: true });
  await page.type('#linuxUserInp', 'zhangsan');
  await page.type('#linuxPassInp', 'P@ssw0rd');
  await page.click('#linuxUserBtn');
  await page.waitForFunction(() => !document.getElementById('linuxUserCard'));
  const stored = await page.evaluate(() => localStorage.getItem('pta.linuxUser'));
  check('登录名已落 localStorage', stored === 'zhangsan', String(stored));
  const storedPw = await page.evaluate(() => localStorage.getItem('pta.linuxPass'));
  check('密码已落 localStorage（只存本地）', storedPw === 'P@ssw0rd', String(storedPw));
  const chip = await page.$eval('.chips #linuxUserChip', e => e.textContent);
  check('标题栏出现登录名', /zhangsan/.test(chip), chip);
  const envLine = await page.$eval('.pstmt .hintline', e => e.textContent);
  check('题面显示 /home/zhangsan', /\/home\/zhangsan/.test(envLine), envLine);

  /* ── 3b. 密码默认打码，点「显示」才露明文 ── */
  const maskTxt = await page.$eval('#linuxPassVal', e => e.textContent);
  check('密码默认打码', /^●+$/.test(maskTxt), maskTxt);
  await page.click('.pstmt .hintline .miniBtn');
  const shownTxt = await page.$eval('#linuxPassVal', e => e.textContent);
  check('点「显示」才露明文', shownTxt === 'P@ssw0rd', shownTxt);
  await page.click('.pstmt .hintline .miniBtn');
  check('再点一次收回掩码',
        /^●+$/.test(await page.$eval('#linuxPassVal', e => e.textContent)));

  /* ── 4. {user} 占位符替换 ── */
  const sub = await page.evaluate(() => subUser('家目录 /home/{user}/docs 和 {user}'));
  check('占位符 {user} 会被替换', sub === '家目录 /home/zhangsan/docs 和 zhangsan', sub);

  /* ── 5. 命令题（实操题）的题面与输入框 ── */
  const p5 = practical.find(p => p.title === '把 11.txt 改成 rwxr-x--x（数字模式）');
  if (!p5) throw Error('找不到命令题：把 11.txt 改成 rwxr-x--x（数字模式）');
  await openProblem(page, base, p5.id, '.chips .tyTag');
  check('实操题徽章', await page.$eval('.chips .tyTag', e => e.textContent === '实操题'));
  check('命令题用专门的短输入框', (await page.$('.editor.cmdBox')) !== null);
  const body = await page.$eval('.pstmt', e => e.textContent);
  const hint = await page.$eval('.peditBody', e => e.textContent);
  check('作答区提示要写命令本身',
        /一整条命令/.test(hint) && /算同一种|都算|认/.test(hint), hint.slice(0, 120));
  check('满分与题库一致',
        new RegExp('满分 ' + p5.total_score + ' 分').test(body), String(p5.total_score));

  /* ── 6. 写对命令 → AC 满分 ── */
  await page.evaluate(() => { const b = document.getElementById('codeBox'); if (b) b.value = ''; });
  await page.click('#codeBox');
  await page.type('#codeBox', 'chmod 751 11.txt');
  await page.click('#btnSubmit');
  await page.waitForFunction(() => {
    const h = document.querySelector('#resultBox .verdict');
    return h && /答案正确|AC/.test(h.textContent);
  }, { timeout: 8000 });
  const score6 = await page.evaluate(() => {
    const s = JSON.parse(localStorage.getItem('pta.localProgress') || '{}');
    return s[String(CUR.id)];
  });
  check('命令题判题满分',
        !!score6 && score6.best_score === p5.total_score, JSON.stringify(score6));

  /* ── 7. 等价写法也要认（前导 0 + 选项顺序） ── */
  await page.evaluate(() => { const b = document.getElementById('codeBox'); if (b) b.value = ''; });
  await page.click('#codeBox');
  const attempts = await page.evaluate(() => localProgress()[CUR.id].attempts);
  await page.type('#codeBox', 'chmod 0751 11.txt');
  await page.click('#btnSubmit');
  await page.waitForFunction(prev => {
    const h = document.querySelector('#resultBox .verdict');
    return localProgress()[CUR.id].attempts > prev && h && /答案正确|AC|答案错误|WA/.test(h.textContent);
  }, { timeout: 8000 }, attempts);
  const verdict7 = await page.$eval('#resultBox .verdict', e => e.textContent);
  check('前导 0 的等价写法也判对', /答案正确|AC/.test(verdict7), verdict7);

  /* ── 7b. 参数顺序打乱也要认（-l -a 与 -la、-la 与 -al） ── */
  const p7b = practical.find(p => p.title === '列出所有条目（含隐藏），按修改时间倒序，大小人性化');
  if (!p7b) throw Error('找不到命令题：ls -lath 那道');
  await openProblem(page, base, p7b.id, '#codeBox');
  await page.type('#codeBox', 'ls -t -h -a -l');
  await page.click('#btnSubmit');
  await page.waitForFunction(() => {
    const h = document.querySelector('#resultBox .verdict');
    return h && /答案正确|AC|答案错误|WA/.test(h.textContent);
  }, { timeout: 8000 });
  const verdict7b = await page.$eval('#resultBox .verdict', e => e.textContent);
  check('拆开的短选项也判对（-t -h -a -l）', /答案正确|AC/.test(verdict7b), verdict7b);

  /* ── 7c. 写错就是 WA（不能糊弄过去） ── */
  await openProblem(page, base, p5.id, '#codeBox');
  await page.$eval('#codeBox', el => { el.value = ''; });
  await page.type('#codeBox', 'chmod 755 11.txt');
  await page.click('#btnSubmit');
  await page.waitForFunction(() => {
    const h = document.querySelector('#resultBox .verdict');
    return h && /答案错误|WA/.test(h.textContent);
  }, { timeout: 8000 });
  check('写错数字判 WA', true);

  /* ── 7d. 回车直接提交（不用点按钮） ── */
  await openProblem(page, base, p5.id, '#codeBox');
  // 上一题（7c）的草稿会被恢复，先清掉再输入，否则拼成一串必然 WA
  await page.evaluate(() => { const b = document.getElementById('codeBox'); if (b) b.value = ''; });
  await page.type('#codeBox', 'chmod 751 11.txt');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => {
    const h = document.querySelector('#resultBox .verdict');
    return h && /答案正确|AC/.test(h.textContent);
  }, { timeout: 8000 });
  check('回车即提交', true);

  /* ── 8. 别的线不该被打扰 ── */
  await openProblem(page, base, dsP.id, '.pstmt');
  check('数据结构题不出现登录名卡片', (await page.$('#linuxUserCard')) === null);

  check('无脚本错误', errors.length === 0, errors.join(' | '));
} finally {
  await browser.close();
  server.close();
}
