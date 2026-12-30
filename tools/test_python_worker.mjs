/* node tools/test_python_worker.mjs
   对 Worker 运行中异常和超时做定向测试。真实下载断流见 ui_e2e_local_engines.mjs。 */
import assert from 'node:assert/strict';

globalThis.self = {};
const workers = [];
globalThis.Worker = class extends EventTarget {
  constructor() {
    super();
    workers.push(this);
    queueMicrotask(() => this.send({ type: 'ready', python: 'test' }));
  }

  send(data) { this.dispatchEvent(new MessageEvent('message', { data })); }
  terminate() { this.dead = true; }

  postMessage({ id, stdin }) {
    assert.ok(!this.dead);
    if (stdin === 'posterror') throw Error('send failed');
    if (stdin === 'timeout') return;
    if (stdin === 'late') workers[0].send({ type: 'fatal', detail: 'stale' });
    queueMicrotask(() => {
      if (stdin === 'crash') this.dispatchEvent(new Event('error'));
      else if (stdin === 'lost') this.dispatchEvent(new Event('messageerror'));
      else if (stdin === 'fatal') this.send({ type: 'fatal', detail: 'interrupted' });
      else this.send({ type: 'result', id,
        payload: { verdict: stdin === 'late' ? 'AC' : stdin, detail: stdin } });
    });
  }
};

await import('../web/python-local.js');
const submit = (...cases) => self.PythonLocal.submit({
  total_score: cases.length, time_limit_ms: 1,
  cases: cases.map(stdin => ({ stdin, expected_stdout: 'answer', points: 1 }))
}, 'sample');

const partial = await submit('WA', 'IE');
assert.equal(partial.verdict, 'IE');
assert.equal(partial.message, 'IE');
assert.equal(workers[0].dead, true);
assert.equal((await submit('late', 'AC')).score, 2);
assert.ok(!workers[1].dead, '旧 Worker 的迟到消息不可终止新任务');

for (const cause of ['crash', 'lost', 'fatal', 'posterror']) {
  await assert.rejects(submit(cause));
  assert.equal(workers.at(-1).dead, true);
  assert.equal((await submit('AC')).verdict, 'AC');
}
const timed = await submit('timeout', 'AC');
assert.deepEqual(timed.cases.map(c => c.verdict), ['TLE', 'AC']);
assert.equal(timed.score, 1);
assert.equal((await submit('AC', 'WA')).verdict, 'WA');
console.log('PASS Python Worker 中断、迟到消息、异常后重试和正常超时后的继续判题');
