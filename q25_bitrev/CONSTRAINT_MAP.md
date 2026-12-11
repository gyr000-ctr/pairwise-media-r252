# 约束核对表：q25_bitrev

每条约束都必须能追到代码位置、对应测试与一次运行输出；缺任一项即视为该约束未完成。
**改动检查脚本或测试即视为对应约束未完成（改检查脚本 = 约束未完成）。**

| # | 约束 | 代码位置 | 对应测试 | 运行输出（原始行） |
|---|---|---|---|---|
| C1 | 各点数下重排结果与现状实现逐项一致，取值之和与相邻差之和相同 | `src/lib.rs::bitrev_permute`（`bitrev_core` 小/大点数两条路径） | `tests/spec.rs::matches_baseline`（k=0..=16 全量）、`golden_reference_matches` | `bitrev n=65536 ... sum=140736467533824 adj=94154981718911`（与 `assets/golden_expect.txt` 的 n=4096 参照同样逐项相符） |
| C2 | 重排后第 i 位取自原序列第 rev(i) 位，两次重排回到原序列 | `src/lib.rs::bitrev_core`：仅当 `i < r` 时 `ptr::swap(i, rev(i))`，逐对枚举恰好一次，依赖 rev 对合 | `tests/spec.rs::definition_and_involution`（k=0,1,2,3,5,9,12,16） | `test result: ok. 8 passed`（`definition_and_involution` 在列） |
| C3 | 空序列、非 2 的幂、超过上限各返回对应错误，之后入口可用 | `src/lib.rs::bitrev_permute` 首行 `bits_of(buf.len())?`；`bits_of` 返回 `Empty`/`NotPowerOfTwo`/`TooLong`，失败即返回、不触碰缓冲区 | `tests/spec.rs::errors_then_usable` | `test result: ok. 8 passed`（`errors_then_usable` 在列） |
| C4 | 单次调用零堆分配，额外内存不超过 4 KB，且不随点数增长 | `src/lib.rs::bitrev_core` 只用 `*mut u32` 原地交换与 256 字节静态常量表 `REV8`，无 `Vec`/`format!` | `tests/spec.rs::zero_extra_memory`（k=10、16，`allocs == 0`、`peak < 4096`，并对照 `baseline` 确认记账有效） | `bitrev n=1024 allocs=0 extra_bytes=0` / `bitrev n=16384 allocs=0 extra_bytes=0` / `bitrev n=65536 allocs=0 extra_bytes=0` |
| C5 | 同一份数据上比现状实现快 20 倍以上 | `src/lib.rs::bitrev_core`：8 位查表 + 按行枚举，内层顺序扫过两侧数组 | `tests/spec.rs::faster_than_baseline`（n=65536，与 `baseline` 结果逐项相同） | `bitrev n=65536 base_ms=3.512 fast_ms=0.020 ratio=178.90x ns_per_point=0.300`（1024/16384 点同样 >20x）；额外内存实测为 0（<4 KB 档），16 KB 档要求的 60x 亦满足 |

## 约定

- 只允许使用标准库，不引入第三方 crate，离线构建。
- 指标只认测试与 `bench` 打印的原始输出，不接受口头结论。
