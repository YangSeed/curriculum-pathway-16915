# 模型试做记录（author dry-run + 独立第二实现）

日期：2026-12-28（UTC 08:55–09:20）。环境：Python 3.11 / SQLite 3.40+，无网络，
`PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8 TZ=UTC`。

## 做了什么

1. **基线（starter）**：`bash verifier/run_verifier.sh starter` → `SCORE 2/20`
   （只过 `c02_enroll_basic` 与 `c08_revise_validation`，后者因为 starter 的 revise 恒返回 INVALID）。
   基线缺陷：只建 1 个索引（c01）、重复报名抛 IntegrityError（c03）、start_lesson 未实现（c04）、
   完成课时不校验报名/课时且不判毕业（c05–c07）、revise 未实现（c09–c14）、
   audit 缺字段（c15）、drain/snapshot 未实现（c16–c17）、非法输入抛异常（c18）、并发 enroll 不串行（c19）、
   runbook 为 TODO 占位（c20）。

2. **参考实现（reference）**：按 `instruction.md` 写 `pathway.py`，首跑 `SCORE 20/20`
   （`reference-run.log`）。首版中 c06/c07 的夹具期望一度与契约不一致（把「学分够」当毕业条件），
   修正的是**判分器夹具**而不是参考实现：契约写的是「所有 required 课时完成 **且** 累计学分达标」。

3. **独立第二实现（alt-solution）**：不复制参考实现结构，改用「集合化聚合 SQL + executemany 写入 +
   `_graduate` 单一判定助手 + `incoming` 字典合并」重写，从 `instruction.md` 出发。
   首跑 19/20：`c14_revise_event_payloads` 失败——alt 在迁移时先发 `certificate.issued` 再发
   `enrollment.migrated`，而夹具原先断言了固定主题顺序。核对契约：契约只要求每个事件带字段、
   按 id 升序投递，**没有规定同一调用内不同主题的先后**。因此改夹具为按 topic 索引、只断言
   id 升序（这是判分器过严，不是候选错）。改后 alt 20/20。

   这暴露一类真实风险：判分器把「未写进契约的次序」当成硬断言会误杀合法实现。

## 时间与开销

- 参考实现落笔到 20/20：约 12 分钟墙钟（含夹具对齐），单次 `run_verifier.sh` ≈ 1.5 s。
- 第二实现：约 8 分钟墙钟，1 轮收敛（19/20 → 20/20）。
- token 记数：本环境不暴露逐轮 token 用量，故 `timeline.jsonl` 中 `tokens` 记为 `null`，
  不做估算、不编造。

## 限制（如实说明）

- 本记录是**作者侧**试做 + 一套**独立第二实现**的收敛记录，不是第三方模型的盲做；
  没有第三种外部模型参与的实测。若要更强的难度证据，需要再做一次由未见题解的模型
  从 `instruction.md` 冷启动的盲做，并把首跑得分记在这里。
- 判分耗时：单次 `run_verifier.sh` < 3 s，远低于 180 s 上限。
