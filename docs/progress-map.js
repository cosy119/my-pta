/* 题号只在生成它的题库中有效。备份仅携带被引用题目的身份和选项，
   v1 无此信息的 Pages 文件使用已发布题库的冻结清单。 */
const ProgressMap = (() => {
  const choice = kind => kind === 'single_choice' || kind === 'multiple_choice';
  const draft = /^(pta\.(?:draft|practice\.(?:note|stdin|expected|expectedMode))\.)(\d+)$/;
  const identity = (subject, title) => JSON.stringify([subject, title]);

  function references(b) {
    const ids = new Set();
    const add = id => ids.add(String(id));
    const keys = map => Object.keys(map || {}).forEach(add);
    keys(b.local);
    keys(b.mastery);
    for (const x of b.submissions || []) add(x.problem_id);
    for (const key of Object.keys(b.drafts || {})) {
      const m = key.match(draft);
      if (m) add(m[2]);
    }
    const s = b.learning || {};
    for (const key of ['review', 'tags', 'testCases']) keys(s[key]);
    for (const j of Object.values(s.jobs || {})) add(j.pid);
    for (const round of [s.session, ...(s.history || [])]) {
      if (!round) continue;
      round.ids.forEach(add);
      for (const key of ['answers', 'flags', 'results']) keys(round[key]);
    }
    if (b.lastProblem) add(b.lastProblem);
    return ids;
  }

  async function catalog(ids) {
    const byId = new Map(PROBLEMS.map(p => [String(p.id), p]));
    const subjects = new Set();
    for (const id of ids) {
      const p = byId.get(id);
      if (!p) throw Error('当前题库缺少题号 ' + id);
      if (choice(p.question_type) && !p.choices?.length) subjects.add(p.subject);
    }
    await Promise.all([...subjects].map(sub => ensureSubject(sub)));
    return new Map(PROBLEMS.map(p => [String(p.id), p]));
  }

  // progressBundle 同步接口也要能产生可再导入的文件。按需加载的题库
  // 若还缺选项，保留原版号，正式下载前由 attach 加载缺失分片。
  function describe(b) {
    const ids = references(b);
    const byId = new Map(PROBLEMS.map(p => [String(p.id), p]));
    const bank = {};
    if (OFFLINE && BANK_VERSION) b.bank_version = BANK_VERSION;
    for (const id of ids) {
      const p = byId.get(id);
      if (!p) return b;
      const desc = [p.subject, p.title, p.question_type, p.total_score];
      if (choice(p.question_type)) {
        if (!p.choices?.length) return b;
        desc.push(p.choices);
      }
      bank[id] = desc;
    }
    b.bank = bank;
    return b;
  }

  async function attach(b) {
    if (b.bank) return b;
    await catalog(references(b));
    describe(b);
    if (!b.bank) throw Error('未能取得完整题目和选项，请加载题库后重试');
    return b;
  }

  async function remap(b, pages = false) {
    const ids = references(b);
    if (!ids.size) return b;
    let bank = b.bank;
    if (!Object.hasOwn(b, 'bank')) {
      if (!pages && !b.bank_version && !/^https?:\/\/[^/]+\.github\.io(?:\/|$)/i.test(b.apiBase || '')) {
        throw Error('旧备份缺少原题库信息，请在原设备上使用新版重新导出');
      }
      const legacy = await fetchJson('progress-v1.json', '原题库清单');
      if (b.bank_version && b.bank_version !== legacy.version) throw Error('来源题库版本不匹配，请在原设备重新导出');
      bank = legacy.items;
    }
    const targets = new Map();
    for (const p of PROBLEMS) {
      const key = identity(p.subject, p.title);
      targets.set(key, targets.has(key) ? null : p.id);
    }
    const mapping = new Map(), used = new Set(), orders = new Map();
    for (const id of ids) {
      const desc = bank?.[id];
      const dest = Array.isArray(desc) && targets.get(identity(desc[0], desc[1]));
      if (!dest || used.has(dest)) throw Error('无法唯一匹配第 ' + id + ' 题，已停止导入');
      mapping.set(id, dest);
      used.add(dest);
    }
    const byId = await catalog([...used].map(String));
    for (const [id, dest] of mapping) {
      const [,,kind, total, old] = bank[id];
      const p = byId.get(String(dest));
      if (p.question_type !== kind || p.total_score !== total) throw Error('第 ' + id + ' 题的题型或分值已变化');
      if (!choice(kind)) continue;
      const opts = p.choices;
      const indices = Array.isArray(old) && old.map(x => opts.indexOf(x));
      if (!opts?.length || indices?.length !== opts.length || new Set(indices).size !== opts.length ||
          indices.includes(-1)) throw Error('第 ' + id + ' 题的选项无法匹配');
      if (indices.some((n, i) => i !== n)) orders.set(id, indices);
    }

    function pid(id) { return mapping.get(String(id)); }
    function index(id, i) {
      const next = orders.get(String(id))?.[i];
      if (!Number.isInteger(next)) throw Error('第 ' + id + ' 题的选项序号无效');
      return next;
    }
    function code(id, value) {
      if (!value || !orders.has(String(id))) return value;
      return [...value.trim().toUpperCase()].map(c =>
        String.fromCharCode(65 + index(id, c.charCodeAt(0) - 65))).sort().join('');
    }
    function rekey(obj, key, convert) {
      if (!obj[key]) return;
      const out = {};
      for (const [id, x] of Object.entries(obj[key])) {
        if (x && typeof x === 'object' && Object.hasOwn(x, 'problem_id')) x.problem_id = pid(id);
        if (convert) convert(x, id);
        out[pid(id)] = x;
      }
      obj[key] = out;
    }
    rekey(b, 'local');
    rekey(b, 'mastery');
    for (const x of b.submissions || []) {
      x.code = code(x.problem_id, x.code);
      x.problem_id = pid(x.problem_id);
    }
    const drafts = {};
    for (const [key, value] of Object.entries(b.drafts || {})) {
      const m = key.match(draft);
      if (m) drafts[m[1] + pid(m[2])] = value;
    }
    b.drafts = drafts;
    if (b.lastProblem) b.lastProblem = String(pid(b.lastProblem));
    const s = b.learning || {};
    for (const key of ['review', 'tags', 'testCases']) rekey(s, key);
    for (const j of Object.values(s.jobs || {})) {
      j.code = code(j.pid, j.code);
      j.pid = pid(j.pid);
      // 另一台服务器上的回执和试卷号不可在本机复用。
      delete j.submissionId;
      delete j.exam_run_id;
    }
    for (const round of [s.session, ...(s.history || [])]) {
      if (!round) continue;
      round.ids = round.ids.map(pid);
      rekey(round, 'flags');
      rekey(round, 'answers', (x, id) => {
        x.text = code(id, x.text);
        if (orders.has(id) && x.choices) x.choices = x.choices.map(i => index(id, i)).sort((a,b) => a-b);
      });
      rekey(round, 'results', (x, id) => {
        x.answer = code(id, x.answer);
        delete x.submissionId;
      });
    }
    delete b.bank;
    return b;
  }

  async function fromPagesStorage(src) {
    const fields = {local:'pta.localProgress', mastery:'pta.mastery',
      submissions:'pta.submissions.local.v1', learning:'pta.learning.v1'};
    const b = {drafts:{}, lastProblem:src['pta.lastProblem']}, out = {...src};
    for (const [field, key] of Object.entries(fields)) if (src[key]) b[field] = JSON.parse(src[key]);
    for (const key of Object.keys(src)) if (draft.test(key)) {
      b.drafts[key] = src[key];
      delete out[key];
    }
    await remap(b, true);
    for (const [field, key] of Object.entries(fields)) if (src[key]) out[key] = JSON.stringify(b[field]);
    if (b.lastProblem) out['pta.lastProblem'] = b.lastProblem;
    return {...out, ...b.drafts};
  }
  return {describe, attach, remap, fromPagesStorage};
})();
