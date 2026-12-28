# 课程路径 | 在线教育·跨模块功能演进

在线教育平台把课程版本、报名进度、结业证书和事件发件箱拆在四个模块里。
现有实现只能按当前版本报名、逐课打勾，课程改版后老报名的进度会错位，证书会重复发，
发件箱也没有可靠投递。客户要求在不改表结构、不换存储的前提下，把这四个模块连成一条
可演进、可迁移、可复核的链路。请在 **Python 3.11 + SQLite ≥3.40** 下完成。
交付 `pathway.py` 和 `runbook.md`；不改宿主、数据文件、输入与判分器。离线、无第三方包。
工作区可执行 `python3 smoke.py` 自测，正式评分由外部执行。

## 边界

宿主每次调用传入独立连接的 `db`，仅允许 `db.execute(sql, parameters=())`、
`db.executemany(sql, iterable)`，返回 sqlite3.Cursor（可迭代、fetchone/fetchall、rowcount）。
autocommit，WAL，synchronous=FULL，外键开启，busy_timeout=10s；显式 `BEGIN [IMMEDIATE]`、
`COMMIT`、`ROLLBACK` 用 execute 发出。一次 API 返回不得留事务，失败不得留副作用。
不同进程/线程可同时调用。只在 `prepare` 新建索引，保留已有索引，不改变公开表结构；
表结构见 `schema.sql`，索引名自选。所有文本大小写敏感，所有时间为调用方传入的整数秒，
不访问墙钟。读取不得到的私有属性、不反射、不动态执行、不读写文件与网络、不建连接、
不用 PRAGMA、不写死判分答案。

只修改单文件纯业务代码 `pathway.py`；可从 `collections, math, itertools, functools, operator,
bisect, heapq, statistics, sqlite3, typing, dataclasses, decimal, re, json` 导入非私有名称。
`pathway.py` 为普通文件，至多 512 KiB。函数名与参数顺序固定，非法输入返回 `{'error':'INVALID'}`，
不得吞掉未知异常。

## 契约

### 0. `prepare(db)`

重复调用安全；建立三个索引（名自选）：`progress(enrollment_id, state, lesson_id)` 前导三列、
`enrollments(course_id, status, enrollment_id)` 前导三列、`outbox(topic, delivered, id)` 前导三列。
返回 `True`。不建表、不改表。

### 1. `enroll(db, req)`

`req = {'enrollment_id': 非空字符串≤64, 'course_id': 非空字符串≤64, 'student_id': 非空字符串≤64,
'ts': int>=0}`。任一形状非法、课程不存在、`enrollment_id` 已存在 → 返回 `{'error':'INVALID'}`，
不写任何行。

按课程当前 `current_version` 为每个该版本课时建一行 `progress`，`state='pending'`、
`credits_awarded=0`、`updated_ts=req.ts`。报名行 `version=current_version`、`status='active'`。
同时向 `outbox` 写一条 `topic='enrollment.created'` 事件（`payload` 为 JSON 字符串，键序无关），
`payload` 至少含 `enrollment_id`、`course_id`、`student_id`、`version`。返回
`{'enrollment_id', 'version', 'lessons', 'events'}`，其中 `lessons` 是新建的 progress 行数，
`events` 是本调用写入的 outbox 行数。整步单事务。

### 2. `start_lesson(db, enrollment_id, lesson_id, ts)`

参数形状非法、报名不存在或 `status` 不是 `'active'`、该课时不在报名当前版本里 →
返回 `{'error':'INVALID'}`，不写任何行。否则把该 `progress` 行置 `state='in_progress'`、
`credits_awarded=0`、`updated_ts=ts`（已 completed 的课时调用它不降级：保持 completed 与已得学分）。
返回 `{'enrollment_id', 'lesson_id', 'state'}`。整步单事务。

### 3. `complete_lesson(db, enrollment_id, lesson_id, ts)`

参数形状非法、报名不存在或 `status` 不是 `'active'`、该课时不在报名当前版本里 →
返回 `{'error':'INVALID'}`，不写任何行。否则把该 `progress` 行置 `state='completed'`、
`credits_awarded` 取该课时 `credits`、`updated_ts=ts`（重复完成同一课时是幂等的，同样不重复发证书）。

然后判定毕业：该报名当前版本里 **所有 `required=1` 的课时都已 `completed`**，且该报名
`progress.credits_awarded` 总和 ≥ 课程 `required_credits`。满足则：
- 若该报名还没有任何证书 → 发一张，`cert_id = 'CERT-' + enrollment_id + '-v' + version`，
  并写一条 `topic='certificate.issued'` 的 outbox 事件（`payload` 至少含 `cert_id`、`course_id`、
  `enrollment_id`、`version`），`certificates` 计数 +1；已有证书则不再发；
- 把报名 `status` 置 `'completed'`。
返回 `{'enrollment_id', 'graduated': bool, 'eligible': bool, 'credits': int, 'certificates': int}`：
`credits` 是当前累计 `credits_awarded`，`certificates` 是本调用新发证书数（0 或 1），
`graduated` 表示本调用结束时报名为 completed。整步单事务。

### 4. `revise(db, req)`

`req = {'course_id': 非空字符串, 'from_version': int>=1, 'to_version': int, 'ts': int>=0,
'required_credits': int 0..200, 'lessons': [{'lesson_id', 'seq', 'credits', 'required'}...],
'mapping': {旧 lesson_id: 新 lesson_id 或 null}}`。

校验（任一不满足 → `{'error':'INVALID'}`，不写任何行）：
- `to_version == from_version + 1`；课程存在且 `current_version == from_version`；
- `lessons` 是 1..200 项；每项 `lesson_id` 非空≤64、`seq` int≥1、`credits` int 0..10、
  `required` 为 bool（非 0/1 整数）；`lesson_id` 与 `seq` 各自不得重复；
- `mapping` 是 dict，键必须是旧版本里存在的 `lesson_id`，值必须是新版本 `lessons` 里的
  `lesson_id` 或 `null`；`mapping` 未提到的旧课时视为同名保留（即映射到自身）；
- 新版本 `(course_id, to_version)` 尚无任何课时行。

行为（单事务）：
1. 写入新版本课时行，更新课程 `current_version=to_version`、`required_credits`，
   写一条 `topic='course.revised'` 的 outbox 事件（payload 至少含 `course_id`、`from_version`、
   `to_version`、`migrated`）。
2. 对每个 `course_id` 相同、`status='active'` 且 `version=from_version` 的报名（按 `enrollment_id`
   升序）迁移：先按 `mapping`（缺省同名）把旧 `progress` 行归并到新 `lesson_id`；
   映射为 `null` 或新版本里不存在的目标 → 该旧行被丢弃（计 `dropped`）。
   同一新 `lesson_id` 收到多条旧行时合并规则：任一条 `completed` 则新行 `completed`，
   `credits_awarded = min(新课时 credits, 这些旧行 credits_awarded 的最大值)`；
   否则任一条 `in_progress` 则 `in_progress`、`credits_awarded=0`；否则 `pending`、0。
   新版本里没有任何旧行映射过来的课时 → 新建 `pending`、0（计 `added`）。
   重写该报名的 `progress` 行（旧行删除），`updated_ts=ts`，报名 `version=to_version`。
3. 迁移后按第 3 节同一口径重判毕业：满足则若无证书就发一张（`cert_id='CERT-'+enrollment_id+'-v'+to_version`，
   写 `certificate.issued` 事件）、报名置 `completed`。被丢弃的已得学分不计入累计。
4. 每个被迁移的报名写一条 `topic='enrollment.migrated'` 的 outbox 事件（payload 至少含
   `enrollment_id`、`course_id`、`from_version`、`to_version`、`added`、`dropped`、`completed`、
   `eligible`）。

返回 `{'course_id', 'to_version', 'migrated': int, 'dropped': int, 'added': int,
'eligible': int, 'certificates': int, 'events': int}`：`migrated` 是被迁移的报名数；
`dropped`/`added` 是所有报名上的合计；`eligible` 是迁移后满足毕业条件的报名数（无论是否已发过证书）；
`certificates` 是新发证书数；`events` 是本调用写入 outbox 的总行数。

### 5. `audit(db, enrollment_id)`

只读。报名不存在 → `{'error':'INVALID'}`。否则返回：
`{'enrollment_id', 'course_id', 'version', 'status', 'lessons', 'completed', 'in_progress',
'pending', 'required_pending', 'credits_earned', 'credits_required', 'eligible', 'certificate'}`：
`lessons` 是该报名当前版本课时数；`completed/in_progress/pending` 是 progress 各状态行数；
`required_pending` 是当前版本 `required=1` 但未 completed 的课时数；
`credits_earned` 是 progress `credits_awarded` 总和；`credits_required` 取课程表；
`eligible` 是「required_pending==0 且 credits_earned>=credits_required」；`certificate` 是该报名
最新证书 id（无则 null，按 version 降序、cert_id 降序取第一条）。一次 `audit` 最多 5 条
SELECT/CTE 语句。

### 6. `drain_outbox(db, limit)`

`limit` 为 0..500 的整数，否则 `INVALID`。单事务内按 `id` 升序取最多 `limit` 条
`delivered=0` 的行，返回 `{'events': [{'id','topic','course_id','enrollment_id','payload','created_ts'}...],
'remaining': int}`：`events` 按 id 升序，`payload` 是解析后的对象；随后把这些行置
`delivered=1`；`remaining` 是标记**之后**仍 `delivered=0` 的行数。重复调用不会重复返回已投递事件。
整步单事务，返回不留事务。

### 7. `snapshot(db, course_id)`

只读。`course_id` 为空或不存在 → `INVALID`。返回
`{'course_id','version','lessons','enrollments','active','completed','certificates','outbox_pending'}`：
`version` 是课程 `current_version`；`lessons` 是该版本课时数；`enrollments` 是该课程报名总数
（所有状态）；`active`/`completed` 是各状态报名数；`certificates` 是该课程证书总数；
`outbox_pending` 是该课程尚未投递的 outbox 行数。一次 `snapshot` 最多 4 条 SELECT/CTE 语句。

## 验收与复盘

- 功能、并发、原子性、读预算与文档缺一不可；上限 180 s/候选。不得预填响应、探测隐藏测试、
  或把判分材料写进实现。
- `runbook.md` 需含三个二级标题 `## 版本迁移口径`、`## 事件与证书`、`## 指标与复盘`，
  正文明确出现 `p95`、`p99` 与 `回滚` 字样，至少 300 个非空白字符；写清映射合并与丢弃规则、
  发件箱重投与幂等键、证书唯一性与复现方式。不得虚构压测数字。
- 工作拆分：基线复现 → 报名与完成 → 改版迁移 → 审计与发件箱 → 变异与复核。
