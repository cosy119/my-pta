/* node tools/test_cpp_timeout.mjs
   用独立假 Worker 触发真实的超时清理逻辑，实际判分仍走 cpp-local 与 judge_text。 */
import assert from 'node:assert/strict';
import TextJudge from '../web/judge_text.js';

globalThis.self = { TextJudge };
let compiles = 0, failRebuild = false;
globalThis.Worker = class extends EventTarget {
  terminate() { this.ready = false; }

  postMessage({ id, type, lang, code, stdin }) {
    let payload;
    if (type === 'compile') {
      assert.equal(lang, 'c');
      assert.equal(code, 'sample');
      compiles++;
      this.ready = !failRebuild;
      payload = this.ready ? { verdict: 'OK' } : { verdict: 'CE', detail: 'rebuild failed' };
    } else {
      assert.ok(this.ready, '重建的 Worker 必须先恢复程序');
      if (stdin === 'timeout') { failRebuild = false; return; }
      if (stdin === 'lost') { failRebuild = true; return; }
      payload = stdin === 'error' ? { verdict: 'IE', detail: 'engine failure' }
                                  : { verdict: 'OK', stdout: stdin };
    }
    const data = { type: 'result', id, payload };
    queueMicrotask(() => this.dispatchEvent(new MessageEvent('message', { data })));
  }
};
await import('../web/cpp-local.js');
const submit = (...inputs) => self.CppLocal.submit({
  cases: inputs.map(stdin => ({ stdin, expected_stdout: 'yes', points: 2 })),
  time_limit_ms: 1, total_score: 2 * inputs.length
}, 'sample', 'c');

const partial = await submit('timeout', 'yes', 'no', 'yes');
assert.equal(compiles, 2);
assert.deepEqual(partial.cases.map(x => x.verdict), ['TLE', 'AC', 'WA', 'AC']);
assert.deepEqual([partial.score, partial.max_score, partial.passed], [4, 8, 2]);
assert.equal((await submit('no', 'error')).verdict, 'IE');
assert.equal((await submit('lost', 'yes')).verdict, 'IE');
failRebuild = false;
assert.equal((await submit('yes')).verdict, 'AC');
console.log('C/C++ 超时后继续判题、独立计分、恢复失败与内部错误重试通过。');
