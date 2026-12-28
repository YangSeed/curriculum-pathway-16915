# 等待与超时记录

- 判分单次墙钟：`run_verifier.sh` 约 1.5 s（参考实现 20 项检查，含 2 线程并行用例）；
  全量 `verify.sh`（check + dag + smoke + matrix 6 次 + mutation 18 次 + audit 5 次 +
  harbor-local 3 次）合计约 60 s，均远低于各层超时（单项 180 s、verify timeout 210 s）。
- 没有等待外部网络、没有等待其它 bot 的回答，本轮零外部依赖等待。
- token 用量：环境不暴露，`timeline.jsonl` 中记 `null`，不做估算。
