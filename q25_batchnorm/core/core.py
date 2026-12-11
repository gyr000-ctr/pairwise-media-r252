
"""批内定点归一化（现象：同一批采样换一种分片切法，缩放区间就变成局部极值，
归一化后的合计整体偏移，跨零点的批次还会算成相反的符号；采样多时慢得不成比例）。

一批采样是单字节无符号整数，按任意分片到达，同一个值可能出现在多个分片里。
批内归一化：取整批的最小值与最大值，设跨度 = 最大值 - 最小值，
每个采样归一化为 y = (2 * (x - 最小值) * 255 + 跨度) // (2 * 跨度)；
跨度为 0 时全部归一化为 0。分片可迭代、可任意切分、可为空。

返回 {"n", "lo", "hi", "sum_y", "n_low", "n_high"}：整批采样数、最小值、最大值、
全部 y 之和、归一化后落到 0 的采样数、归一化后落到 255 的采样数
（空批的 n、sum_y、n_low、n_high 为 0，最小值与最大值取 0）。
非法输入：批内采样总数超过 8388608，或分片不是字节串，抛 ValueError。
"""

from array import array

_CAP = 1 << 23  # 8388608：批内采样总数上限
_BUCKETS = 256  # 单字节无符号采样的取值空间，固定且与分片方式无关


def normalize(chunks):
    """chunks: 可迭代的字节片段（任意切分，每片可为空）。

    单遍流式处理：不物化任何分片、不要求 chunks 可重迭代，新增内存只有一个
    256 桶的定长计数数组（约 1 KiB），与输入规模和分片粒度都无关。y 只依赖
    取值 v 与整批两端，故对每个不同取值算一次 y，再按出现次数加权即可，
    天然消除"分片局部极值"与跨零点被切成两半带来的偏差。
    """
    # array('I') 为无符号 32 位定长槽：上限 8388608 < 2**32，不会溢出。
    hist = array('I', [0]) * _BUCKETS
    n = 0
    for chunk in chunks:
        # 与只读参照一致：bytes / bytearray 视为合法字节串，其余拒绝。
        if not isinstance(chunk, (bytes, bytearray)):
            raise ValueError("分片不是字节串")
        n += len(chunk)
        if n > _CAP:
            raise ValueError("批内采样总数超过上限")
        for b in chunk:
            # 显式取值再写回比就地 += 少一次原地类型检查，热路径更快，
            # 且同样只读写这个定长数组，不产生随规模增长的临时对象。
            hist[b] = hist[b] + 1

    if n == 0:
        return {"n": 0, "lo": 0, "hi": 0, "sum_y": 0,
                "n_low": 0, "n_high": 0}

    # 两端取自整批直方图，而不是任一分片的局部极值。
    lo = 0
    while hist[lo] == 0:
        lo += 1
    hi = _BUCKETS - 1
    while hist[hi] == 0:
        hi -= 1

    # 跨度为 0（等长批）：所有采样归一化为 0，故全部落到低端。
    if lo == hi:
        return {"n": n, "lo": lo, "hi": hi, "sum_y": 0,
                "n_low": n, "n_high": 0}

    span = hi - lo
    d = span << 1  # 2 * 跨度
    sum_y = 0
    for v in range(lo, hi + 1):
        c = hist[v]
        if c:
            # 整数下取整除法；分子分母均为正，与参照的 Decimal ROUND_FLOOR 等价。
            y = (((v - lo) << 1) * 255 + span) // d
            sum_y += c * y

    # y 在 v=lo 时为 0、v=hi 时为 255，故两端计数即直方图对应桶的计数。
    return {"n": n, "lo": lo, "hi": hi, "sum_y": sum_y,
            "n_low": hist[lo], "n_high": hist[hi]}
