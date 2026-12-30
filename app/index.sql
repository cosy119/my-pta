-- 索引：**必须在迁移之后执行**
--
-- 为什么单独一个文件：老库的 mastery 没有 user_id、submissions 没有 user_id，
-- 直接建索引会报 `no such column`。init_db 的顺序是
--   executescript(schema.sql) → _migrate() → executescript(index.sql)
-- 全部 IF NOT EXISTS，可重复执行。

CREATE INDEX IF NOT EXISTS idx_users_token ON users(token);

-- 题集分类：按学科 + 提交形态筛选，是主界面最常走的查询
CREATE INDEX IF NOT EXISTS idx_prob_subject ON problems(subject, line);

CREATE INDEX IF NOT EXISTS idx_tc_problem ON testcases(problem_id, ord);

CREATE INDEX IF NOT EXISTS idx_sub_problem ON submissions(problem_id, created_at);
CREATE INDEX IF NOT EXISTS idx_sub_user ON submissions(user_id, problem_id, created_at);

CREATE INDEX IF NOT EXISTS idx_sc_sub ON submission_cases(submission_id, ord);

CREATE INDEX IF NOT EXISTS idx_mastery_user ON mastery(user_id);

-- 复习排期：换设备后一次拉全量，「按人取」是唯一查询形态
CREATE INDEX IF NOT EXISTS idx_rev_user ON review_states(user_id);

-- 考点：按科目列考点、按考点取题目，是「考点页」仅有的两种查法
CREATE INDEX IF NOT EXISTS idx_kp_subject ON kp(subject, sort);
CREATE INDEX IF NOT EXISTS idx_probkp_kp ON problem_kp(kp_id, problem_id);

-- 组卷：历史列表按人倒序取最近若干份；取卷时按 run_id 拿题目
CREATE INDEX IF NOT EXISTS idx_exam_user ON exam_runs(user_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_exam_items ON exam_items(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_exam_submissions_run ON exam_submissions(run_id);
