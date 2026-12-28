# curriculum-pathway — 在线教育课程路径的跨模块功能演进

Harbor 任务环境（Ultra Long Horizon）。一单交一件可复现工程题。

## 题目一句话

在线教育平台把课程版本、报名进度、结业证书和事件发件箱拆在四个模块里：课程改版后
老报名的进度要按映射归并迁移、丢弃行学分剔除、重新判定毕业且证书不重复发，
发件箱要恰好投递一次；同时 `audit` / `snapshot` 有读语句预算。

## 目录

| 路径 | 内容 |
|---|---|
| `instruction.md` / `TASK.md` | 题面（逐字一致） |
| `task.toml` / `task.yaml` | Harbor 任务清单 |
| `starter/` | 初始工作区：`pathway.py`（基线，能跑但不合规范）、`schema.sql`、`smoke.py`、`runbook.md` |
| `reference/` | 通过全部 20 项检查的参考实现与 runbook |
| `solution/` | Oracle：`solve.sh` 拷贝 `pathway.py` + `runbook.md` |
| `alt-solution/` | 独立第二实现（同契约、不同代码结构），同样 20/20 |
| `anti-solutions/a1,a2` | 两个错误实现（合并取最后一条、发件箱只标首行），必须判 FAIL |
| `tests/` | 判分器：`grade.py`（20 项）、`worker.py`（沙箱）、`harness.py`、`schema.sql`、`entry.py`、`test.sh` |
| `verifier/` | `matrix.py`、`audit.py`（反作弊探针）、`check.py`、`harbor-local.sh`、`run_verifier.sh` |
| `mutation/` | 18 个语义变异，全部须被命名检查捕获 |
| `milestones/` | 5 个里程碑、12 个子任务、依赖图（`dag.json`/`dag.md`）与 5 个检查点脚本 |
| `audit/` | 模型试做记录、反作弊审计、实跑日志、时间线 |
| `MANIFEST.sha256` / `provenance.tsv` | 包内文件校验和与逐文件来源 |

## 一键自检

```bash
bash verify.sh            # 全部：checksums + 契约 + DAG + smoke + 矩阵 + 变异 + 审计 + harbor-local
bash verify.sh --matrix   # 6 个候选的期望结果
bash verify.sh --candidate reference
```

预期结尾：`RESULT PASS curriculum-pathway`。

## 验收对照（6 条）

1. 任务说明 / 环境 / 参考解 / 判分测试齐全且环境可稳定复现 → `instruction.md`、`environment/Dockerfile`、
   `reference/`、`tests/`，`harbor-local.sh` 实跑 empty=0 / starter=0 / oracle=1。
2. 参考解通过、空提交不通过 → `verifier/matrix.py`：reference 20/20、empty loader rejected、starter 2/20。
3. 变异测试 → `mutation/run.py`：18/18 caught。
4. 里程碑拆解、依赖图、检查点 → `milestones/dag.json`、`dag.md`、`check_m1..m5.sh`。
5. 模型试做与反作弊审计 → `audit/model_dryrun.md`、`audit/anti_cheat_audit.md`、`audit/*.log`。
6. 来源与授权 → `SOURCES.md`、`LICENSE`、`provenance.tsv`。
