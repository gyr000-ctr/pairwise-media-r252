# 约束核对表：q25_batchnorm

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 同一批采样的两端、归一化合计与两端计数在整块/逐字节/随机/等分切分下逐项一致 | `core/core.py` `normalize` 整批直方图求 `lo/hi`（L49-L55）、按值加权求 `sum_y`（L64-L70）、两端计数（L73-L74） | `check.py` 一、`both()` 对 whole/byte/even/random 与两条参照比对；`artifacts/work/harden.py` 跨零点切两半 | `OK batchnorm`（强化：`全部强化测试通过`） |
| C2 | 分片粒度与重叠重放不改变任何一项输出 | `core/core.py` 单遍流式按字节累加直方图（L33-L43），不物化、不依赖分片边界 | `check.py` 二（六种切法对同一 base）；`harden.py` 重叠重放/重复覆盖不一致/任意切点 | `OK batchnorm`（粒度/… 各 tag 无 FAIL） |
| C3 | 1 Mi 采样单次调用新增内存峰值 ≤4 KB | `core/core.py` 唯一有状态对象 `hist=array('I',[0])*256`（L31，定长 1024 B），无随规模分配 | `check.py` 五 `peak_of(...)` 与 `MEM_MAX=4096`；`artifacts/work/mempeak.py` | 实测 `peak=1548 B`（whole/byte/random/even 各形态 1492–1548 B） |
| C4 | 吞吐 ≥ 只读参照的 20 倍 | `core/core.py` 热循环 `hist[b]=hist[b]+1`（L40-L43），直方图把 O(n) 归约降到 O(256) | `check.py` 六 `best_pair(...)` 与 `ACCEL=20.0`；`bench.py` | 10 次交错计时加速比中位 `23.19x`、最低 `22.25x`；`mid n=20000 values_per_s≈5.2e7` |
| C5 | 非法输入被拒绝，且之后同一入口仍给出正确结果 | `core/core.py` 类型校验（L35-L36）、累计上限校验（L37-L39），均抛 `ValueError` 且不留全局状态 | `check.py` 四（超限/非字节串拒绝后“非法之后复算”）；`harden.py` 四类畸形 + 可恢复性 | `OK batchnorm`（强化：四类畸形后 `畸形之后复算正确`） |

## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖。
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。
