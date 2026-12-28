# 证据清单（本包实跑结果）

全部为本机实跑的原始输出，日志在 `audit/` 下；重跑命令写在每条后面。

| 证据 | 结果 | 日志 | 重跑 |
|---|---|---|---|
| 参考实现判分 | `SCORE 20/20` | `audit/reference-run.log` | `bash verify.sh --candidate reference` |
| 独立第二实现 | `SCORE 20/20` | `audit/alt-run.log` | `bash verify.sh --candidate alt-solution` |
| 基线（starter） | `SCORE 2/20` | `audit/starter-run.log` | `bash verify.sh --candidate starter` |
| 六态矩阵 | 6/6 expected | `audit/matrix.log` | `bash verify.sh --matrix` |
| 变异测试 | 18/18 caught | `audit/mutation.log` | `bash verify.sh --mutation` |
| 反作弊探针 | 5/5 blocked | `audit/anti-cheat.log` | `bash verify.sh --audit` |
| 本地 harness | empty=0 starter=0 oracle=1 | `audit/harbor-local.log` | `bash verify.sh --harbor-local` |
| 契约/副本一致性 | OK | `verify.sh all` 开头 | `python3 -IB verifier/check.py` |
| DAG | 5 里程碑 / 12 子任务，无环 | `verify.sh all` | `python3 -IB milestones/check_dag.py` |

判分规模：20 项检查，单次约 1.5 s；`audit` 读预算实测 4 条 SELECT/CTE（上限 5），
`snapshot` 实测 3 条（上限 4）。
