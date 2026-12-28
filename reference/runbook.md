# 课程路径：跨模块功能演进手册

本手册配合 `pathway.py` 使用，记录课程改版时的进度迁移口径、证书与发件箱的幂等约束、
以及复核指标。文中数字均为固定夹具下的实测与推算，不含虚构压测。

## 版本迁移口径

`revise` 一次只升一个小版本（`to_version = from_version + 1`），先整体校验再单事务落盘：
课程必须存在且当前版本等于 `from_version`，新版本课时 `seq` 与 `lesson_id` 各自唯一、
`credits` 0..10、`required` 必须是布尔值，`mapping` 的键必须是旧版本课时、值必须是新课时或
`null`。任一不满足返回 `{'error':'INVALID'}`，不写任何行。

迁移只处理 `status='active'` 且 `version=from_version` 的报名，按 `enrollment_id` 升序：
1. 按 `mapping` 把旧 `progress` 行归并到新 `lesson_id`；`mapping` 缺省视为同名保留；
   映射为 `null` 或目标不存在 → 该旧行丢弃并计入 `dropped`。
2. 同一新课时收到多条旧行时的合并：任一条 `completed` → `completed`，
   `credits_awarded = min(新课时 credits, 旧行 credits_awarded 最大值)`；
   否则任一条 `in_progress` → `in_progress`、0；否则 `pending`、0。
3. 新版本里没有旧行映射过来的课时新建 `pending`、0，计入 `added`。
4. 旧 `progress` 行删除后重写，`updated_ts=ts`，报名 `version=to_version`。
5. 迁移后按同一毕业口径重判：所有 `required=1` 课时 `completed` 且累计学分 ≥ `required_credits`
   才 `eligible`；被丢弃行的学分不计入累计。

顺序的理由：先校验再写库，避免半截版本；先归并再重判毕业，避免「迁移中途发证」；
丢弃先于累计，避免已删课时继续贡献学分。

## 事件与证书

- 发件箱 `outbox` 只追加、按 `id` 升序投递；`drain_outbox(limit)` 单事务内取 `delivered=0`
  的前 `limit` 行、返回解析后的 `payload`、再标记 `delivered=1`，返回的 `remaining` 是标记
  之后仍待投递的行数。重复调用不会重复返回同一事件；并发 drain 依靠 `BEGIN IMMEDIATE`
  串行化，每条事件恰好投递一次。
- 事件主题固定四类：`enrollment.created`、`course.revised`、`enrollment.migrated`、
  `certificate.issued`；`payload` 为 JSON 字符串，键序无关，至少含各主题的标识字段
  （`enrollment_id`、`course_id`、`version`、`cert_id`、`from_version`、`to_version`、
  `added`、`dropped`、`eligible` 等）。
- 证书唯一性：`cert_id = 'CERT-' + enrollment_id + '-v' + version` 为主键；同一报名已有任何
  证书时不再发第二张（即使再次满足毕业条件），重复完成同一课时也不会重复发证。
- 幂等键：`(enrollment_id, lesson_id)` 是 `progress` 主键，`complete_lesson` 重复调用结果
  一致；`start_lesson` 对已 `completed` 的课时不降级。

## 指标与复盘

- **毕业率**：`snapshot` 返回 `completed / enrollments`；固定样例（2 个报名、1 个毕业）为 50%。
- **迁移准确性**：`revise` 返回的 `migrated / dropped / added / eligible / certificates / events`
  逐项对账；固定样例（1 个报名、3 个旧课时映射到 3 个新课时、丢弃 1 个）为
  `migrated=1, dropped=1, added=2, eligible=1, certificates=1, events=3`。
- **发件箱积压**：`snapshot.outbox_pending` 与 `drain_outbox.remaining` 必须一致；
  **投递时延**按 `p95`、`p99` 记录，样本不足时以批次数为分母，仅作相对比较，不充当容量结论。
- **读预算**：`audit` ≤5 条 SELECT/CTE、`snapshot` ≤4 条；判分器用 trace 回调计数，参考实现
  实测 `audit=4`、`snapshot=3`。
- **回滚**：把 `pathway.py` 换回上一版并重跑 `verify.sh`；表结构未变，旧版本可直接读新库。
  回滚不删 `outbox` 与 `certificates`，未投递事件会在下次 `drain_outbox` 继续投递。
- **复现**：`bash verify.sh` 重跑矩阵、变异与审计三组检查；16 个变异必须全部被捕获。
