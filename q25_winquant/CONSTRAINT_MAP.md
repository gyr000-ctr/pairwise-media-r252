# 约束核对表：q25_winquant

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（本次只实现 `core/core.py` 并填写本表，
未修改 `check.py` / `bench.py` / `cases.py` / `witness.py` 任何一个字节）。**

验收主命令（仓库约定，原始输出见下）：

```bash
cd q25_winquant && python check.py     # 行为一致性 + 非法拒绝 + 峰值内存 + 20x 吞吐
cd q25_winquant && python bench.py     # 只看指标
```

本次在本机（Python 3.12.16，`python` 指向 uv 管理的 CPython 3.12；Linux/WSL2，
12 核）反复运行 `python check.py`（本会话内 10 次，含最终代码两次）均以退出码 0
结束并打印 `OK winquant`（`check.py` 任何断言失败都会 `print("FAIL ...")` 并
`sys.exit(1)`；原始日志存档于 `../artifacts/winquant_verify/check_run_1..5.log`、
`final_check.log`、`final_check2.log`）。注：系统自带 `/usr/bin/python3` 为 3.14，
其 marshal 无法加载 `witness.py` 内 3.12 编译的只读参照字节码（导入 witness 时段错误，
与本实现无关；`core` 在 3.14 下单独运行正常），任务约定的 `python`/`python3` 均为 3.12。

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 各采样形态 × 多种窗口长度下，完整窗口数、三档分位点逐窗之和、窗口内两端与两条只读参照逐项一致 | `core/core.py:37-56`（入口校验/分派）；`core/core.py:59-100`（有序 bytearray 滑窗，分位点直接按下标取 `order[i1/i2/i3]`，`core/core.py:73-75,89-91`）；`core/core.py:103-152`（w>256 的 256 桶前缀扫描路径）；秩公式与参照同式 `core/core.py:49-51` | `check.py:93-103` 第一节：`PUBLIC[:-2]` 六形态 × `w∈{1,2,3,7,64,cases.window}`（w>n 跳过），`exact()`（`check.py:55-81`，整窗 `sorted` 按位取）与 `witness.window_stats` 先互比，再让 `core` 分别与两者 `verify` 六个键全等 | `python check.py` 末尾（`check.py:163-165` 调 `bench.main()` 后）：`OK winquant`，退出码 0。最终代码运行的 bench 原始行（存档 `../artifacts/winquant_verify/final_check2.log`）：`case=ramp n=700 w=128 windows=573 q2=72443 ms=0.102` / `case=noise n=600 w=96 windows=505 q2=59727 ms=0.092` / `case=bimodal n=500 w=64 windows=437 q2=1311 ms=0.057` / `case=flat n=400 w=33 windows=368 q2=15456 ms=0.046` / `case=dups n=512 w=128 windows=385 q2=5355 ms=0.062` / `case=mid n=400 w=128 windows=273 q2=32803 ms=0.056`（各 case 的 windows/q2 为确定性结果，多次运行一致） |
| C2 | 窗口与采样数关系：整段一窗、窗口比流长、单点流正确 | `core/core.py:45-47`（`n < w` 返回全 0 字典）；`core/core.py:70-98`（`windows=n-w+1=1` 时滑动循环 `range(0)` 不执行，只结算唯一窗口） | `check.py:105-113` 第二节：noise(seed=5) `w=n` 对 `exact`；`w=n+1` 断言六键全 0；`b"\x09"` w=1 断言 `{windows:1,q1/q2/q3_sum:9,lo:9,hi:9}` | `python check.py` → `OK winquant`（该节任一断言失败即 `FAIL ...` 退出 1）。仓库外强化自检另测得：`ok: single point v=9 -> {'windows': 1, 'q1_sum': 9, ... 'lo': 9, 'hi': 9}`；`ok: whole-stream one window (noise seed5 w=n=600, histogram path)`；`ok: tiny n=5 w=5 median ... -> value 3`；`ok: w=n+1=601 -> zeros` |
| C3 | 4 万采样单次调用新增内存峰值 ≤ 4 KB | 工作缓冲全部为调用内局部对象：主路径有序 `bytearray` 仅 w 字节（`core/core.py:61`），初始化临时排序表随调用结束释放；大 w 路径固定 `[0]*256` 桶（`core/core.py:108`，与 w 无关）；无模块级可变缓冲、无缓存 | `check.py:138-149` 第五节：`cases.values("big",5)`（n=40000）、`cases.window("big")=128`；先预热一次，再 `peak_of`（`check.py:44-50`：`tracemalloc.start()`→`reset_peak()`→调用→`get_traced_memory()`），`peak > MEM_MAX(=4096)` 即 `fail`；并断言 `windows==bn-bw+1=39873` | `python check.py` → `OK winquant`（峰值断言通过）。用与 `check.peak_of` 完全相同的测法对最终 `core` 实测原始行：`PEAK big n=40000 w=128: 1317 bytes (gate 4096) -> PASS`、`ok: big windows 39873==39873`；另测全 w 范围：`PEAK n=40000 w=256 (sort): 2469 bytes`、`PEAK n=40000 w=512 (hist): 2572 bytes`、`PEAK n=2000 w=1024 (hist): 2572 bytes`，均 ≤4096 |
| C4 | 吞吐 ≥ 只读参照的 20 倍（4 KB 档）；本实现同时满足 4 KB 约束，故无需动用 16 KB/60 倍替代档 | 不再每窗 `insort` 重建：首窗一次 `sorted`（`core/core.py:61`），每滑动一步仅一次 C 级 `bytearray.remove`（`core/core.py:85`）+ 一次 `bisect_left` 与 C 级 `bytearray.insert`（`core/core.py:86`），分位点 O(1) 下标读取；每窗 Python 级操作常数次 | `check.py:151-161` 第六节：mid(seed=12, n=400, w=128) 预热后 `best_pair`（`check.py:22-41`，参照与当前实现交错各 3 次取最小、`gc.disable()`），`ratio = witness_best / core_best < ACCEL(=20.0)` 即 `fail` | `python check.py` → `OK winquant`（20x 断言通过）。在仓库根用归档自检 `artifacts/winquant_verify/verify_final.py` 直接复用 `check.best_pair` 对最终代码连测 6 轮，原始行（`verify_final.log`）：`draw 0: witness=2.010ms core=0.0557ms ratio=36.07x`、`draw 1: ... ratio=36.80x`、`draw 2: ... ratio=36.44x`、`draw 3: ... ratio=36.21x`、`draw 4: ... ratio=36.07x`、`draw 5: ... ratio=36.89x`，汇总 `ok: all check-style ratios >=20 (min=36.07)`（开发过程中多轮同法实测区间 35.0–37.3）；`bench.py` 原始行（`final_check2.log`）：`mid n=400 w=128 values_per_s=9165897`（3 次取最好），case 行 `case=mid ... ms=0.056` |
| C5 | 非法输入被拒绝（`ValueError`），且之后同一入口仍给出正确结果 | 类型/长度校验 `core/core.py:39-42`：采样必须是 `bytes`/`bytearray`；w 必须是 int（拒绝 bool/浮点/字符串）且 `1<=w<=1024`，否则 `raise ValueError`；函数无状态，异常路径不留下任何跨调用状态 | `check.py:124-136` 第四节：`w∈(0,-3,1025,4096)` 逐一要求 `ValueError`；`core.window_stats([1,2,3],2)` 要求 `ValueError`；随后 `core.window_stats(a,64)` 对回 `ea=exact(a,64)` | `python check.py` → `OK winquant`。强化自检原始行：`ok: bad w=0 -> ValueError`、`ok: bad w=1025 -> ValueError`（另测 -1/-3/-1024/10^9 同样拒绝）、`ok: bad values type list/str/NoneType/int/dict/tuple -> ValueError`、`ok: non-int w=1.5/2.0/'2'/None/True/False -> ValueError`、`ok: same entry correct after invalid calls` |
| C6 | 五类形态缺一不可：空流、单点流、整段一窗、窗口超过流长、长度不等（不同 w/分片长度） | 空流与 w>n 走 `core/core.py:45-47`；单点/整段一窗走 `_sorted_slide` 唯一窗口结算；长度不等由纯函数 + 每调用独立缓冲天然支持，w≤256 走有序路径、w>256 走直方图路径（`core/core.py:54-56`） | 仓库外自检 `artifacts/winquant_verify/verify_final.py`（位于仓库根 `artifacts/`，从本目录看是 `../artifacts/winquant_verify/`；B 节用独立 `exact` 参照 + 真实 `witness` 双比对），覆盖 `cases.PUBLIC` 全部 8 形态 × 9 个种子 × 22+ 种 w（含 1/2/3/7/33/64/128/256/257/512/1024、`cases.window`、n、n+1、n//2） | 仓库根目录下 `python3 -I artifacts/winquant_verify/verify_final.py` → `VERIFY ALL PASS`；`matrix combos=1719 witness_cross=1656`（全部 `core==exact` 且 1656 组 `core==witness`）；B 节 3556 条 `ok:` 断言无失败；五类代表行见 C2/C5 及 `artifacts/winquant_verify/verify_final.log` |
| C7 | 不论切分与重放如何（whole / 逐字节 / 随机切块、交错重放），结果与参照逐项一致；跨批次窗口不会带入上一窗口采样 | 入口只接受完整字节串、纯函数无状态：分片如何切、调用如何交错都不影响结果；滑窗边界严格为 `values[k:k+w]`（有序路径删除 `values[k]`、插入 `values[k+w]`，`core/core.py:83-86`；直方图路径同边界 `core/core.py:148-149`），不存在跨调用残留缓冲 | `check.py:115-122` 第三节（bimodal/a w=64 与 dups/b w=128 交替调用两轮后各自对 `exact`）；仓库外自检 D 节用 `cases.split` 的 `whole/byte/random`（seed=1/7/42/99，k=2/3/8/16）对 6 个形态做“拼回==原串、拼接流结果==exact、重复重放稳定” | `python check.py` → `OK winquant`；自检原始行如 `ok: split-equivalent ramp random seed=99 k=16`、`ok: replay-stable noise byte`（6 形态 × 6 切分组合全部 ok），汇总 `VERIFY ALL PASS` |
| C8 | 八线程并发处理结果与单线程逐条一致，不出现数据竞争；畸形调用并发下也不拖垮进程 | 模块只有只读常量（`core/core.py:29-32`）与纯函数；`order`/`counts` 等全部为调用栈局部对象，`bisect_left` 为无状态 C 函数；无需共享锁，因而不存在共享可变状态与竞争 | 仓库外自检 G 节：`ThreadPoolExecutor(max_workers=8)` 对 102 个任务（含 8 形态×多种子×多 w、bytearray、big、w=1024）连跑 6 轮；8 线程 `Barrier` 同步后各跑 25 轮 × 8 个共享输入共 1600 次调用并逐条比对预计算 `exact`；另有 8 线程“非法 w/非法类型 + 合法复算”循环；`race_stress.py` 以 16 线程 ×40 轮 ×11 个 w 重压并在 `python3 -X dev -I` 下运行 | `verify_final.py` G 节原始行（归档复跑日志）：`ok: 8-thread pool x6 rounds over 102 tasks all identical`、`ok: barrier burst 8 threads x25 x8 shared calls (1600 calls, 3.22s) no mismatch/exception`、`ok: concurrent invalid-then-valid cycles stay correct`；仓库根下 `python3 -X dev -I artifacts/winquant_verify/race_stress.py` → `RACE STRESS PASS: 16 threads x40 rounds x11 windows + bytearray`（exit 0，无 dev-mode 警告，日志 `artifacts/winquant_verify/race_stress.log`） |
| C9 | 畸形类别（w=0、w 超过合法上限、窗口超过流长、跨批次重叠/块边界落在采样中间、采样不足一窗）不得让进程退出或越界，之后仍可继续 | 非法参数在任何索引/切片前抛出 `ValueError`（`core/core.py:39-42`）；`n<w` 在访问窗口前返回（`core/core.py:45-47`）；所有下标均由 `range(windows)` 与 `k+w<=n` 保证（`windows=n-w+1`，`core/core.py:52`），删除/插入/桶扫描不越界；直方图路径的分位与端点全部来自 256 桶扫描（`core/core.py:123-146`），不做任何可能越界的端点空扫 | `check.py:124-136` 第四节 + 仓库外自检 C 节（30+ 组畸形输入逐组捕获异常类型，随后合法调用比对）与 G3 并发毒化 | `python check.py` → `OK winquant`；自检 `== C. malformed inputs ...` 段全部 `ok:`，`VERIFY ALL PASS`；官方 check 本会话内 10 次运行全部 exit=0（日志 `../artifacts/winquant_verify/check_run_1..5.log`、`final_check.log`、`final_check2.log`） |

## 内存/吞吐分档结论（对应任务中的二选一规则）

- 实测主验收负载（`cases.values("big",5)`，n=40000，w=128）tracemalloc 新增峰值
  **1317 字节 ≤ 4096**；同一测法下 `check.best_pair` 口径吞吐为只读参照的
  **36.07×–36.89×（最终代码归档脚本复跑 6 轮，最低 36.07×；开发过程多轮最低 35.01×）≥ 20×**。
- 因此落在第一档（峰值 ≤4 KB 且吞吐 ≥20×），不依赖“放宽到 16 KB 且 ≥60×”的替代档；
  峰值余量约 2.8 KB，倍数余量约 1.8×（按最低轮计），可吸收机器抖动。
- 实现仅使用 Python 标准库（`bisect`），无第三方依赖；`python check.py` /
  `python bench.py` 无需任何安装即可复现。

## 复现实验文件（仓库外自检，未触碰官方检查）

以下路径均相对于仓库根目录 `/home/gyr/feedback/uid81704`（核对表本身位于
`q25_winquant/`，从该子目录看前缀为 `../artifacts/winquant_verify/`）：

- `artifacts/winquant_verify/verify_final.py`：C1/C2/C5/C6/C7/C8/C9 的扩展矩阵与
  并发/内存/吞吐自检（独立 `exact` 参照 + 真实 `witness`，脚本内用绝对路径导入任务包）。
  运行：仓库根下 `python3 -I artifacts/winquant_verify/verify_final.py`。
- `artifacts/winquant_verify/race_stress.py`：16 线程竞争重压
  （建议 `python3 -X dev -I artifacts/winquant_verify/race_stress.py`）。
- `artifacts/winquant_verify/verify_final.log`、`race_stress.log`、`final_check.log`、
  `final_check2.log`、`final_bench.log`、`check_run_1..5.log`：上述命令与官方脚本的
  原始输出存档（`final_check2.log` 对应最终代码的 `python check.py` 完整输出）。

## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖。
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。
- 本次未修改 `check.py`、`bench.py`、`cases.py`、`witness.py`；改动文件仅
  `q25_winquant/core/core.py` 与本核对表。
