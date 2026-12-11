# 约束核对表：q25_shardjoin

每条约束都必须能追到代码位置、对应检查与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

| # | 约束 | 代码位置 | 对应检查 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 五类表形态在整片/多片/六种粒度下连接行数、乘积合计与单边键数逐项一致 | `core/core.py` `_groups`（k 路归并 + 同键聚合）与 `join`（双指针归并） | `check.py` 第一、二节（形态矩阵 + 六种粒度 `(1,1)…(60,60)`） | `OK shardjoin` |
| C2 | 分片反序到达与左右互换不改变任何一项输出 | `core/core.py` `_groups`：归并只按主键大小取头，与分片到达次序无关 | `check.py` 第五节（`反序到达`、`左右互换`） | `OK shardjoin` |
| C3 | 两侧各 4000 行单次调用新增内存峰值 ≤4 KB | `core/core.py` `_groups`：每片仅一个头指针 + 当前行，O(分片数) 常驻，不铺平不建字典 | `check.py` 第六节（`tracemalloc` 峰值 ≤4096） | 实测 `peak_bytes=3456 (limit 4096)`；`OK shardjoin` |
| C4 | 吞吐 ≥ 只读参照的 20 倍 | `core/core.py`：O((n+m)·片数) 归并代替参照的 O(n·m) 双重循环 | `check.py` 第七节（交错计时取最小） | 实测 `speedup=47.9x (need >=20x)`；`perf rows=4000 rows_per_s=4856285` |
| C5 | 非法输入被拒绝，且之后同一入口仍给出正确结果 | `core/core.py` `_check`：片数 >64、片内主键非升序、主键越界均抛 `ValueError`；校验先于任何聚合，状态全为局部变量 | `check.py` 第四节（四类非法 + `非法之后复算`） | `OK shardjoin` |

## 约定

- 只允许使用 Python 标准库；不允许引入第三方依赖。（实现零 import，仅用内建类型）
- 只认 `check.py` 与 `bench.py` 打印的原始输出，不接受口头结论。

## 复现

```text
$ python check.py
case=single shards=1/1 rows=60/70 pairs=100 ms=0.025
case=multi shards=6/5 rows=400/460 pairs=838 ms=0.135
case=dupkeys shards=3/2 rows=48/17 pairs=204 ms=0.009
case=sparse shards=4/3 rows=90/80 pairs=0 ms=0.045
case=empty shards=0/0 rows=0/0 pairs=0 ms=0.002
case=mixed shards=7/9 rows=300/240 pairs=232 ms=0.095
perf rows=4000 rows_per_s=4856285
done
OK shardjoin
```

补充自测（非公开检查脚本，另行运行）：八线程各重复 50 次结果与单线程逐项一致；
分片边界落在主键中间、同一主键跨三片重叠、零分片、片内倒序（拒绝后可继续）均符合预期；
300 组随机切分与 `check.exact` 逐项一致。
