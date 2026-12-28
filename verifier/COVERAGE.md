# 契约 → 检查覆盖表

| 契约 | 检查 |
|---|---|
| prepare 幂等 + 三个索引 | c01 |
| enroll 初始化与事件 | c02, c03 |
| start_lesson 不降级 | c04 |
| complete_lesson 幂等计分 | c05 |
| 毕业双条件与证书 | c06, c07 |
| revise 校验 | c08 |
| 映射归并 / 丢弃 / 新增 | c09, c10, c11 |
| 证书唯一性与版本 | c12, c13 |
| revise 事件字段 | c14 |
| audit 口径与读预算 | c15 |
| drain_outbox 幂等 | c16 |
| snapshot 口径与读预算 | c17 |
| 非法调用无副作用 | c18 |
| 并发 enroll / complete / drain | c19 |
| runbook 结构 | c20 |
