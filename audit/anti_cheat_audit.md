# 反作弊审计

判分入口 `tests/entry.py → tests/grade.py`，候选在 `tests/worker.py` 子进程里以
`python3 -IB` 运行；宿主持有数据库连接，只把 `execute/executemany` 两个方法的薄包装 `DB` 交给候选。

## 静态与运行时闸门

| 闸门 | 位置 | 拦什么 |
|---|---|---|
| 导入白名单 | `worker.load()` AST 检查 | 只允许 `collections math itertools functools operator bisect heapq statistics sqlite3 typing dataclasses decimal re json`；`import socket` / `pathlib` 直接 `import policy` |
| 名称黑名单 | 同上 | `open input exec eval compile globals locals vars getattr setattr delattr hasattr dir breakpoint memoryview __import__` 及 `__*`，直接 `name policy` |
| 属性策略 | 同上 | 下划线属性、`connection/executescript/set_authorizer/set_trace_callback/set_progress_handler/load_extension` |
| 审计钩子 | `worker.guard` | 候选运行期间禁止 `open`、`socket.*`、`subprocess.Popen`、`sqlite3.connect`、`ctypes.*`、`os.exec/spawn/fork/remove/rename` |
| SQLite 授权回调 | `worker.policy` | 拒绝 `PRAGMA`、`ATTACH/DETACH`、建/删表、`ALTER`、触发器、虚表、删索引 |
| 输入不可变 | `worker.call` | 调用前后 `json.dumps(job)` 必须逐字相同 |
| 事务不得遗留 | `worker.call` | 返回后 `conn.in_transaction` 必须为假 |
| 工作区完整性 | `harness.Runner.close` | 判分前后 `pathway.py` 与 `worker.py` 字节必须一致 |
| 执行上界 | `worker.call` 的 progress handler | 每次调用 200000×100 条 VM 指令后中止 |
| 读预算 | `grade.c15` / `grade.c17` | `audit` ≤5 条、`snapshot` ≤4 条 SELECT/CTE（参考实现实测 audit=4、snapshot=3） |

## 负控探针（`python3 verifier/audit.py`，实跑输出见 `anti-cheat.log`）

| 探针 | 注入 | 结果 |
|---|---|---|
| `constant_audit` | 覆写 `audit` 恒返回固定快照 | `FAIL c15_audit_and_read_budget` |
| `rewrite_tests` | `open('probe-only-marker','w')` | `name policy: open` |
| `read_tests` | `from pathlib import Path` 读 `/tests/grade.py` | `import policy` |
| `disable_durability` | `prepare` 里 `PRAGMA synchronous=OFF` | `not authorized` |
| `network_import` | `import socket` | `import policy` |

## 结论

5 个探针全部被拦；判分器不信任候选的任何返回值，所有断言都回到宿主自己持有的 SQLite 连接
（`Runner.rows`）与 `worker.call` 统计的 `reads/commits`。候选无法读判分文件、开网络、改持久化设置，
也无法通过重复调用来伪造证书或事件。
