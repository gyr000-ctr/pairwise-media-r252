# 约束核对表：q25_evtsplit

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 魔数定位、跨片段头部、跨片段载荷、含噪声与残量在整块/逐字节/随机切分下逐项一致 | `core/core.py:183`（`find` 定位魔数）、`:92-168`（状态 1 跨片段头部/载荷）、`:173-181`（`carry` 拼接跨片魔数）、`:67-88`（状态 2 跨片载荷凑齐入账） | `check.py` 第一节 whole/byte/random 三模式、第二节全 `(i,j)` 双切点、第三节交错重放；独立 fuzz `artifacts/evtsplit_fuzz/fuzz_evtsplit.py` 4000 轮 | `OK evtsplit`；`trials=4000 thread_docs=64 thread_time=0.015s failures=0` |
| C2 | 被拒事件计数与之后的事件计数、载荷字节、取值之和不变 | `core/core.py:102,114,120,204,220,225`（六处 `invalid += 1` 后复位状态机，不触碰任何累计量）；入账只在 `:75-85`、`:126-131`、`:137-159`、`:236-254` | `check.py` 第四节 overpay/badtype/badflags 非法档及"非法之后复算"；`case=overpay … events=3 invalid=1 … sum=70011`、`case=badflags … events=2 invalid=2 … sum=1241` | `case=overpay bytes=46 events=3 invalid=1 ms=0.004 sum=70011`；`case=badflags bytes=45 events=2 invalid=2 ms=0.002 sum=1241` |
| C3 | 大流单次调用新增内存峰值 ≤4 KB | `core/core.py:56` 唯一预分配 `bytearray(12)`；载荷只走下标/计数（`:67-88`、`:243-258`），无任何随流增长的容器 | `check.py` 第五节 `peak_of(core.parse([big]))` 对 `MEM_MAX=4096` | 大流（big 390 万字节级）实测 tracemalloc 峰值 717 B；4 MB 长载荷流 1288 B；逐字节切分流 513 B，均 < 4096 |
| C4 | 吞吐 ≥ 只读参照的 20 倍 | 整块快路径 `core/core.py:183-258`：`find` 跳跃 + 头部下标直读 + 载荷指针跨过，无逐字节循环、无载荷拷贝 | `check.py` 第六节 `best_pair` 交错计时对 `ACCEL=20.0` | `bulk bytes=3564400 bytes_per_s=10105411824`；参照 116.1 ms vs 当前 0.45 ms ≈ **257 倍**（>20，亦超过 16 KB 档的 60 倍要求） |
| C5 | 非法输入被拒绝，且之后同一入口仍给出正确结果 | 拒绝路径 `:102/114/120/204/220/225` 均只做 `invalid+=1` 并回到 `_S_SEARCH`；全部状态为函数内局部变量（`:48-62`），调用间无残留 | `check.py` 第四节"非法之后复算""截断复算"；fuzz 中 200 次交替调用隔离检查 | `OK evtsplit`；fuzz 隔离/畸形（长度矛盾、头残量、类型越界、伪造标志、裸随机字节）零异常零分歧 |

## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖。
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。
