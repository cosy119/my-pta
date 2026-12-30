-- 本地 AI 出题 + 批改平台 · 数据库结构
-- 全部 CREATE TABLE IF NOT EXISTS，可重复执行

PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;

-- 用户（无账号密码：浏览器生成的 token 就是身份；首见即注册）
CREATE TABLE IF NOT EXISTS users (
  id         INTEGER PRIMARY KEY,
  token      TEXT NOT NULL UNIQUE,     -- 前端 localStorage 里的那串随机值
  nickname   TEXT DEFAULT '',
  created_at TEXT DEFAULT '',
  last_seen  TEXT DEFAULT ''
);

-- 讲义索引（供题目回链锚点）
CREATE TABLE IF NOT EXISTS lectures (
  id         INTEGER PRIMARY KEY,
  path       TEXT NOT NULL UNIQUE,
  line       TEXT DEFAULT 'python',
  title      TEXT DEFAULT '',
  sha1       TEXT DEFAULT '',
  mtime      TEXT DEFAULT '',
  scanned_at TEXT DEFAULT ''
);

-- 题目
CREATE TABLE IF NOT EXISTS problems (
  id                 INTEGER PRIMARY KEY,
  subject            TEXT NOT NULL DEFAULT 'python',   -- 学科：python | ds | linux
  line               TEXT NOT NULL DEFAULT 'python',   -- 提交形态：python | cpp | text
  title              TEXT NOT NULL,
  difficulty         INTEGER DEFAULT 2,                -- 1..5
  total_score        INTEGER DEFAULT 100,              -- 本题满分（= 各测试点分值之和）
  tags               TEXT DEFAULT '[]',                -- JSON 数组字符串
  choices            TEXT DEFAULT '[]',                -- 选择题选项（JSON 数组；空 = 非选择题）
  question_type      TEXT NOT NULL DEFAULT '',         -- 单选/多选/判断/填空/简答/编程/实操
  statement_md       TEXT DEFAULT '',
  input_format       TEXT DEFAULT '',
  output_format      TEXT DEFAULT '',
  constraints_md     TEXT DEFAULT '',
  time_limit_ms      INTEGER DEFAULT 1000,
  memory_limit_mb    INTEGER DEFAULT 256,
  reference_solution TEXT DEFAULT '',
  ref_interpreter    TEXT DEFAULT 'py313',
  checker            TEXT DEFAULT 'standard',          -- standard|ignore_trailing|token|float|oneof
  float_eps          REAL DEFAULT 1e-6,
  origin             TEXT DEFAULT 'manual',            -- seed | ai | manual
  source_lecture_id  INTEGER REFERENCES lectures(id),
  source_section     TEXT DEFAULT '',
  source_anchor      TEXT DEFAULT '',
  ai_model           TEXT DEFAULT '',
  ai_meta            TEXT DEFAULT '',
  status             TEXT DEFAULT 'draft',             -- draft | verified | quarantined | published
  created_at         TEXT DEFAULT ''
);

-- 测试用例（= PTA 的「测试点」，每个测试点独立带分值）
CREATE TABLE IF NOT EXISTS testcases (
  id              INTEGER PRIMARY KEY,
  problem_id      INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
  ord             INTEGER DEFAULT 0,
  kind            TEXT DEFAULT 'manual',               -- sample | manual | ai | oracle
  stdin           TEXT DEFAULT '',
  expected_stdout TEXT DEFAULT '',
  is_sample       INTEGER DEFAULT 0,
  points          INTEGER DEFAULT 0,                   -- 本测试点分值（0 = 由题目满分均分）
  explanation     TEXT DEFAULT ''
);

-- 提交（每次提交都留档；分数按通过的测试点分值累加）
CREATE TABLE IF NOT EXISTS submissions (
  id            INTEGER PRIMARY KEY,
  user_id       INTEGER REFERENCES users(id),   -- 谁的提交（进度按它隔离）
  problem_id    INTEGER REFERENCES problems(id),
  lang          TEXT DEFAULT 'python',
  interpreter   TEXT DEFAULT 'py313',
  code          TEXT DEFAULT '',
  verdict       TEXT DEFAULT 'pending',
  score         INTEGER DEFAULT 0,      -- 本次实得分
  max_score     INTEGER DEFAULT 0,      -- 本次判题时的满分快照
  passed        INTEGER DEFAULT 0,
  total         INTEGER DEFAULT 0,
  time_ms       INTEGER DEFAULT 0,
  mem_kb        INTEGER DEFAULT 0,
  dual_mismatch INTEGER DEFAULT 0,
  message       TEXT DEFAULT '',
  created_at    TEXT DEFAULT '',
  judged_at     TEXT DEFAULT '',
  judge_ms      INTEGER DEFAULT 0
);

-- 单用例明细（记下该测试点是否拿到分，便于回看「差在哪个测试点」）
CREATE TABLE IF NOT EXISTS submission_cases (
  id            INTEGER PRIMARY KEY,
  submission_id INTEGER NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
  case_id       INTEGER DEFAULT 0,
  ord           INTEGER DEFAULT 0,
  verdict       TEXT DEFAULT '',
  points        INTEGER DEFAULT 0,      -- 本测试点分值
  earned        INTEGER DEFAULT 0,      -- 实际拿到（AC 才等于 points）
  time_ms       INTEGER DEFAULT 0,
  mem_kb        INTEGER DEFAULT 0,
  stdout        TEXT DEFAULT '',
  stderr        TEXT DEFAULT '',
  expected      TEXT DEFAULT '',
  stdin         TEXT DEFAULT '',
  exit_code     INTEGER DEFAULT 0,
  detail        TEXT DEFAULT ''
);

-- 掌握度 / 错题本 / 每题进度（**每人每题一行**）
CREATE TABLE IF NOT EXISTS mastery (
  user_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  problem_id         INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
  attempts           INTEGER DEFAULT 0,
  ac_count           INTEGER DEFAULT 0,     -- 满分（AC）次数
  best_score         INTEGER DEFAULT 0,     -- 历史最高得分
  best_submission_id INTEGER,               -- 取得最高分的那次提交
  last_submission_id INTEGER,               -- 最后一次提交（打开题目时回填它的代码）
  last_verdict       TEXT DEFAULT '',
  last_at            TEXT DEFAULT '',
  solved_at          TEXT DEFAULT '',       -- 首次满分的时间
  is_starred         INTEGER DEFAULT 0,
  level              INTEGER DEFAULT 0,     -- 0 未掌握 1 薄弱 2 熟练
  note               TEXT DEFAULT '',
  -- 错因：JSON 数组字符串（["边界遗漏","审题错误"]），空串表示没标。
  -- ★ 存 JSON 而不是逗号分隔：错因文案里将来若出现逗号，分隔符就撞了。
  reason             TEXT DEFAULT '',
  PRIMARY KEY (user_id, problem_id)
);

-- 间隔复习：**只是「下次哪天到期」的备份位**，调度算法仍在前端一处。
-- 为什么要落库：进度在本机 localStorage，换浏览器/清缓存排期就归零，
-- 而排期恰恰是最难凭记忆重建的东西（哪天该复习哪几题）。
-- due 用本地自然日 'YYYY-MM-DD'，不用时间戳 —— 否则 23:50 做对的题
-- 第二天 00:10 就「到期」，按日比较才是学习者心里的那个「明天」。
CREATE TABLE IF NOT EXISTS review_states (
  user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
  due        TEXT DEFAULT '',     -- 下次到期日 YYYY-MM-DD
  days       INTEGER DEFAULT 1,   -- 当前间隔天数（前端翻倍/归 1 的产物）
  wrong      INTEGER DEFAULT 0,   -- 最近一次是否答错
  streak     INTEGER DEFAULT 0,   -- 连续答对次数
  last       TEXT DEFAULT '',     -- 最近一次判定的时间（毫秒时间戳字符串）
  res        TEXT DEFAULT '',     -- 最近一次判定结果 AC / WA / IE
  PRIMARY KEY (user_id, problem_id)
);

-- 考点层：把题库的自由标签收敛成「报得出名字」的知识点。
-- 为什么单独三张表而不是直接查 problems.tags：
--   标签是写题时随手打的，「变量」「第 12 讲」「技巧特训」同级混在一起，
--   直接拿来做筛选项等于没有筛选。这一层是标签的**聚合视图**，
--   规则在 app/kp.py，全量可重算（rebuild），不存任何人工标注。
CREATE TABLE IF NOT EXISTS kp (
  id      TEXT PRIMARY KEY,        -- 'py-types'，跨科目唯一
  subject TEXT NOT NULL,           -- python / cpp / ds / linux
  name    TEXT NOT NULL,           -- 考点显示名
  sort    INTEGER DEFAULT 0        -- 本科目内的展示顺序（按课程推进顺序）
);

-- 标签归属：subject 一起进主键 —— 同名标签在不同科目可能归到不同考点
-- （C++ 的「排序」与数据结构的「排序」不是一回事），不带科目就分不清。
CREATE TABLE IF NOT EXISTS tag_kp (
  subject TEXT NOT NULL,
  tag     TEXT NOT NULL,
  kp_id   TEXT NOT NULL,
  PRIMARY KEY (subject, tag)
);

-- 题目归属：由 problems.tags + tag_kp 派生，重建时整表重写。
-- ★ 冗余存一份是为了查询 —— 每次按考点筛题都去解析 tags JSON，1524 条太慢。
CREATE TABLE IF NOT EXISTS problem_kp (
  problem_id INTEGER NOT NULL,
  kp_id      TEXT NOT NULL,
  PRIMARY KEY (problem_id, kp_id)
);

-- 组卷：一次「抽题 → 作答 → 交卷」的记录。
-- ★ 按 user_id 存：换设备、换浏览器都能翻回自己的考试历史。
-- ★ 只存**选题结果**，不存用户答案 —— 答案本来就在 submissions 里，
--   再存一份等于两处真相，迟早对不上。交卷时把当时的判定快照进 exam_items。
CREATE TABLE IF NOT EXISTS exam_runs (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER NOT NULL DEFAULT 0,
  title      TEXT NOT NULL DEFAULT '',
  subject    TEXT NOT NULL DEFAULT '',    -- '' = 四科混抽
  kp_id      TEXT NOT NULL DEFAULT '',    -- '' = 不限考点
  difficulty INTEGER NOT NULL DEFAULT 0,  -- 0 = 不限难度
  only_unsolved INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT '',
  closed_at  TEXT NOT NULL DEFAULT ''     -- 交卷时间；空 = 还开着
);

-- 试卷上的题目。seq 是卷面顺序（抽题时定下，之后不再变）。
CREATE TABLE IF NOT EXISTS exam_items (
  run_id     INTEGER NOT NULL,
  seq        INTEGER NOT NULL,
  problem_id INTEGER NOT NULL,
  verdict    TEXT NOT NULL DEFAULT '',    -- 交卷时的快照：AC / WA / '--'
  score      INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (run_id, seq)
);

-- 只有从这份卷子提交的答案才参与本场计分。独立关联表保留旧提交与已交卷快照。
CREATE TABLE IF NOT EXISTS exam_submissions (
  submission_id INTEGER PRIMARY KEY REFERENCES submissions(id) ON DELETE CASCADE,
  run_id        INTEGER NOT NULL REFERENCES exam_runs(id) ON DELETE CASCADE
);

-- AI 配置（可多套，一条 active）
CREATE TABLE IF NOT EXISTS ai_config (
  id          INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,
  base_url    TEXT NOT NULL,
  api_key     TEXT DEFAULT '',
  api_key_env TEXT DEFAULT '',
  model       TEXT NOT NULL,
  temperature REAL DEFAULT 0.3,
  is_active   INTEGER DEFAULT 0,
  extra_json  TEXT DEFAULT '',
  created_at  TEXT DEFAULT ''
);

-- AI 调用留证
CREATE TABLE IF NOT EXISTS ai_calls (
  id            INTEGER PRIMARY KEY,
  kind          TEXT DEFAULT '',        -- generate | explain | oracle | ping
  problem_id    INTEGER,
  submission_id INTEGER,
  model         TEXT DEFAULT '',
  base_url      TEXT DEFAULT '',
  tokens_in     INTEGER DEFAULT 0,
  tokens_out    INTEGER DEFAULT 0,
  req_path      TEXT DEFAULT '',
  resp_path     TEXT DEFAULT '',
  ok            INTEGER DEFAULT 0,
  err           TEXT DEFAULT '',
  created_at    TEXT DEFAULT ''
);

-- 键值设置
CREATE TABLE IF NOT EXISTS settings (
  k TEXT PRIMARY KEY,
  v TEXT
);
