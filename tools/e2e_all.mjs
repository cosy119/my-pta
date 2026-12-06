/* ===================================================================
   端到端回归的**总入口** —— 一条命令跑完所有 e2e 套件。

   为什么要这个文件
   ----------------
   这些 mjs 各自都会「自己起 uvicorn + 自己服务 docs/ + 自己开 Chrome」，
   一个个手敲命令既容易漏，也容易忘了先设 NODE_MODULES_DIR。
   这里只做三件事：按顺序跑、把输出原样透传、最后汇总通过/失败。

   用法（仓库根目录）：
     npm run e2e                  # 跑默认套件（保守集，应当全绿）
     npm run e2e -- --all         # 连历史套件一起跑（含已知红的，见下方注释）
     npm run e2e -- --only kp     # 只跑名字里带 kp 的

   依赖：puppeteer-core（不下载浏览器，用系统 Chrome/Edge）。
     装：npm i -D puppeteer-core
     或：NODE_MODULES_DIR=<已装它的目录>
   =================================================================== */
import path from 'node:path';
import { spawn } from 'node:child_process';

const ROOT = process.cwd();

/* 默认只跑「确定全绿」的套件。新写的套件进这里之前先自己跑一遍。
   ★ ui_e2e_wrongbook 目前有 3 项红（找的是更早版本的空态文案），
     属于既有测试债，不放进默认集，免得真回归被噪音盖住。 */
const DEFAULT = [
  { name: 'kp',   file: 'ui_e2e_kp.mjs',   desc: '考点层：卡片/筛选/题序/进度' },
  { name: 'exam', file: 'ui_e2e_exam.mjs', desc: '组卷：抽题/交卷快照/历史/首页卡' },
  { name: 'dash', file: 'ui_e2e_dash.mjs', desc: '工作台：KPI/环形/雷达/柱图/离线兜底' },
];

const LEGACY = [
  { name: 'smoke',       file: 'ui_smoke.mjs',              desc: '全局冒烟' },
  { name: 'editor',      file: 'ui_e2e_editor.mjs',         desc: '代码编辑器' },
  { name: 'notes',       file: 'ui_e2e_notes.mjs',          desc: '笔记' },
  { name: 'local-judge', file: 'ui_e2e_local_judge.mjs',    desc: '浏览器内判题' },
  { name: 'engines',     file: 'ui_e2e_local_engines.mjs',  desc: 'Pyodide / Clang 引擎' },
  { name: 'wrongbook',   file: 'ui_e2e_wrongbook.mjs',      desc: '错题本（已知 3 项红）' },
];

const argv = process.argv.slice(2);
const useAll = argv.includes('--all');
const onlyIdx = argv.indexOf('--only');
const only = onlyIdx >= 0 ? (argv[onlyIdx + 1] || '') : '';

let suites = useAll ? [...DEFAULT, ...LEGACY] : DEFAULT;
if (only) suites = suites.filter(s => s.name.includes(only) || s.file.includes(only));
if (!suites.length) { console.error('没有匹配的套件：' + only); process.exit(3); }

function run(file) {
  return new Promise(resolve => {
    const child = spawn(process.execPath, [path.join(ROOT, 'tools', file)], {
      cwd: ROOT, stdio: 'inherit', env: process.env,
    });
    child.on('exit', code => resolve(code === 0));
    child.on('error', () => resolve(false));
  });
}

console.log('='.repeat(72));
console.log('端到端回归：' + suites.map(s => s.name).join(', '));
if (!process.env.NODE_MODULES_DIR) {
  console.log('提示：没设 NODE_MODULES_DIR，会去 experiments/pyodide-judge/node_modules 找 puppeteer-core');
}
console.log('='.repeat(72));

const results = [];
for (const s of suites) {
  console.log('\n▶ ' + s.name + '  —— ' + s.desc);
  const t0 = Date.now();
  const pass = await run(s.file);
  results.push({ name: s.name, pass, sec: ((Date.now() - t0) / 1000).toFixed(1) });
}

console.log('\n' + '='.repeat(72));
console.log('汇总');
for (const r of results) {
  console.log(`  ${r.pass ? 'PASS' : 'FAIL'}  ${r.name.padEnd(14)} ${r.sec}s`);
}
const bad = results.filter(r => !r.pass).length;
console.log('='.repeat(72));
console.log(bad ? `${bad} 个套件失败` : '全部套件通过');
process.exit(bad ? 1 : 0);
