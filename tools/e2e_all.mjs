/* npm run e2e                   默认跑考点、组卷、工作台
   npm run e2e -- --all          完整本地回归，串行执行，失败后继续并汇总
   npm run e2e -- --only notes   按文件名或套件名筛选
   依赖 npm ci、本机 Chrome、Python 及 requirements.txt。 */
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const ROOT = process.cwd();
const env = { ...process.env, PTA_NODE: process.execPath, PTA_LOCAL: '', PTA_HTML: '', PTA_API_PORT: '', PTA_SITE_DIR: '' };
env.PTA_PY ||= process.platform === 'win32' ? 'python' : 'python3';
if (!env.NODE_MODULES_DIR && fs.existsSync(path.join(ROOT, 'node_modules', 'puppeteer-core'))) {
  env.NODE_MODULES_DIR = path.join(ROOT, 'node_modules');
}

const DEFAULT = [
  { name: 'kp',   file: 'ui_e2e_kp.mjs',   desc: '考点层：卡片/筛选/题序/进度' },
  { name: 'exam', file: 'ui_e2e_exam.mjs', desc: '组卷：抽题/交卷快照/历史/首页卡' },
  { name: 'dash', file: 'ui_e2e_dash.mjs', desc: '工作台：KPI/环形/雷达/柱图/离线兜底' },
];

const EXTRA = [
  { name: 'http', file: 'test_http_isolated.py', desc: '临时数据库、在线排序和理论题跨端判分' },
  { name: 'smoke',       file: 'ui_smoke.mjs',              desc: '全局冒烟' },
  { name: 'editor',      file: 'ui_e2e_editor.mjs',         desc: '代码编辑器' },
  { name: 'notes',       file: 'ui_e2e_notes.mjs',          desc: '笔记' },
  { name: 'local-judge', file: 'ui_e2e_local_judge.mjs',    desc: '浏览器内判题' },
  { name: 'engines',     file: 'ui_e2e_local_engines.mjs',  desc: 'Pyodide / Clang 引擎' },
  { name: 'wrongbook',   file: 'ui_e2e_wrongbook.mjs',      desc: '错题本' },
  { name: 'bank', file: 'ui_test_bank_split.mjs', desc: '题库分片与判题' },
  { name: 'sort-modes', file: 'ui_test_sort_modes.mjs', desc: '排序方式' },
  { name: 'sort-order', file: 'ui_test_sort_order.mjs', desc: '题序与难度' },
  { name: 'result-kp', file: 'ui_test_result_kp.mjs', desc: '全库知识点与笔记链接' },
  { name: 'sw', file: 'ui_test_sw_cache.mjs', desc: '离线缓存与版本更新' },
  { name: 'linux-shell', file: 'ui_test_linux_shell.mjs', desc: 'Linux 终端' },
  { name: 'linux-user', file: 'ui_test_linux_user.mjs', desc: 'Linux 用户环境' },
  { name: 'local-judge-cases', file: 'ui_test_local_judge.mjs', desc: '本地判题对照' },
  { name: 'question-types', file: 'ui_test_question_types.mjs', desc: '题型分类' },
  { name: 'smart-editor', file: 'ui_test_smart_editor.mjs', desc: '编辑器行为' },
  { name: 'cpp-timeout', file: 'test_cpp_timeout.mjs', desc: '超时后恢复' },
  { name: 'python-worker', file: 'test_python_worker.mjs', desc: 'Python Worker 异常' },
  { name: 'judge-p1', file: 'test_judge_p1.mjs', desc: '判题一致性' },
  { name: 'learning-p0', file: 'test_learning_p0.mjs', desc: '草稿与归档' },
  { name: 'learning-p1', file: 'test_learning_p1.mjs', desc: '打印与任务重试' },
  { name: 'linux-shell-core', file: 'test_linux_shell.mjs', desc: 'Shell 命令' },
];

const argv = process.argv.slice(2);
const useAll = argv.includes('--all');
const onlyIdx = argv.indexOf('--only');
const only = onlyIdx >= 0 ? (argv[onlyIdx + 1] || '') : '';

let suites = useAll || only ? [...DEFAULT, ...EXTRA] : DEFAULT;
if (only) suites = suites.filter(s => s.name.includes(only) || s.file.includes(only));
if (!suites.length) { console.error('没有匹配的套件：' + only); process.exit(3); }

function run(file) {
  return new Promise(resolve => {
    const child = spawn(file.endsWith('.py') ? env.PTA_PY : process.execPath, [path.join(ROOT, 'tools', file)], {
      cwd: ROOT, stdio: 'inherit', env,
    });
    child.on('exit', code => resolve(code === 0));
    child.on('error', () => resolve(false));
  });
}

console.log('='.repeat(72));
console.log('端到端回归：' + suites.map(s => s.name).join(', '));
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
