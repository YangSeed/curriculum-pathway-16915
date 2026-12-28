# 工程依赖与退出条件

```mermaid
flowchart LR
 M1[1 基线复现] --> M2[2 报名与完成]
 M2 --> M3[3 改版迁移]
 M2 --> M4[4 审计与发件箱]
 M3 --> M5[5 变异与复核]
 M4 --> M5
```

```mermaid
flowchart TD
 T1[跑通基线 smoke] --> T2[固定夹具复现缺口]
 T2 --> T3[enroll 校验与事件]
 T3 --> T4[start/complete 幂等]
 T4 --> T5[毕业判定与证书]
 T5 --> T6[revise 校验与事务]
 T6 --> T7[映射归并与迁移]
 T7 --> T8[迁移后重判与事件]
 T4 --> T9[audit 与读预算]
 T9 --> T10[drain_outbox 与 snapshot]
 T8 --> T11[变异与反作弊]
 T10 --> T11
 T11 --> T12[试做与审计]
```

| 阶段 | 检查命令（根目录） | 通过依据 | 失败回查 |
|---|---|---|---|
| M1 | `bash milestones/check_m1.sh` | starter 实跑 2/20，c01/c04 为 FAIL | 是否真的没建索引与 start_lesson |
| M2 | `bash milestones/check_m2.sh` | c02–c07 全 PASS | 重复报名是否被拒；completed 是否被 start 降级 |
| M3 | `bash milestones/check_m3.sh` | c08–c14 全 PASS | 合并是否 completed 优先且学分封顶；丢弃学分是否剔除 |
| M4 | `bash milestones/check_m4.sh` | c15–c19 全 PASS | audit 读预算是否 ≤5；drain 是否只标已返回行 |
| M5 | `bash milestones/check_m5.sh` | 矩阵 6/6、变异 18/18、探针 5/5 | 分清变异被哪条检查抓到；查审计原始日志 |

默认对照 `reference`，M2–M4 可用 `CANDIDATE_DIR=alt-solution` 重定向候选。

并行关系：M3 与 M4 都只依赖 M2，可并行；但 M3 的迁移结果会改变 `progress` 与 `certificates`，
M4 的 audit/snapshot 口径若与迁移后的状态不一致，M5 的变异会被两条检查同时抓到，
所以 M5 必须在两支都收敛后再跑。

工作量按调试、实现、复现与证据复核估算为数小时（人时参考），不是对人类工时的实测。
