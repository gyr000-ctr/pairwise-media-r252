"""滑窗分位数（滑动窗口 + 频率/有序缓冲增量维护，不再整窗从头重排）。

采样流是单字节无符号整数，按任意分片到达；窗口长度为 w，对每一个完整窗口
（起点 0 到 n-w，共 n-w+1 个）把窗口内取值升序排列后，取第 ((w-1)*1)//4、
((w-1)*2)//4、((w-1)*3)//4 个（从 0 起）作为三档分位点。

返回 {"windows", "q1_sum", "q2_sum", "q3_sum", "lo", "hi"}：完整窗口数、
三档分位点各自逐窗之和、所有窗口最小值里的最小值、所有窗口最大值里的最大值
（不足一个完整窗口时各计数为 0）。
非法输入：窗口长度不在 1..1024，或采样不是字节串，抛 ValueError。

实现说明（与切分/重放/并发无关）：
- 入口是纯函数，所有工作缓冲都是调用内局部变量，不持有任何跨调用可变状态，
  因此任意分片拼接、交错重放与八线程并发调用结果都与单线程逐条一致，无数据竞争。
- w 较小时维护一个有序 bytearray：首窗一次排序，之后每滑动一步只做一次
  C 级有序删除（bytearray.remove）与一次二分定位 + C 级插入（bisect_left +
  bytearray.insert），分位点直接按固定下标读取；每窗的 Python 级操作是常数次，
  不再对整窗 w 个采样逐个 insort 重建。
- w 较大时改用固定 256 桶频率直方图（桶数与 w 无关），滑窗只增减两个桶，
  分位点在一次 256 桶前缀扫描中取得；工作内存不随 w 增长，保证全 w 范围下
  tracemalloc 测得的单次调用新增峰值都远低于 4 KiB。
"""

from bisect import bisect_left

__all__ = ("window_stats",)

_WMAX = 1024
# 有序 bytearray 路径在该 w 以内时，初始化期的临时排序指针表 + 有序缓冲
# 仍使 tracemalloc 峰值低于 4096 字节（实测 w=256 时约 2.4 KB）；
# 更大的 w 走固定 256 桶直方图路径。
_SORT_PATH_WMAX = 256

_ZERO = {"windows": 0, "q1_sum": 0, "q2_sum": 0, "q3_sum": 0, "lo": 0, "hi": 0}


def window_stats(values, w=256):
    """values: 单字节采样串（bytes 或 bytearray）；w: 窗口长度（1..1024）。"""
    if not isinstance(values, (bytes, bytearray)):
        raise ValueError("采样不是字节串")
    if isinstance(w, bool) or not isinstance(w, int) or w < 1 or w > _WMAX:
        raise ValueError("窗口长度越界")

    n = len(values)
    if n < w:
        # 采样数不足一窗（含空流、窗口比流长）：计数全部为 0。
        return dict(_ZERO)

    i1 = (w - 1) // 4
    i2 = ((w - 1) * 2) // 4
    i3 = ((w - 1) * 3) // 4
    windows = n - w + 1

    if w <= _SORT_PATH_WMAX:
        return _sorted_slide(values, w, windows, i1, i2, i3)
    return _histogram_scan(values, w, windows, i1, i2, i3)


def _sorted_slide(values, w, windows, i1, i2, i3):
    """有序 bytearray 增量滑窗：结果与逐窗整排完全相同，每步只更新一个元素。"""
    order = bytearray(sorted(values[:w]))

    q1 = q2 = q3 = 0
    glo = 255  # 与只读参照一致的哨兵：所有窗口最小值的最小值
    ghi = 0    # 所有窗口最大值的最大值

    bl = bisect_left
    remove = order.remove
    insert = order.insert

    # 前 windows-1 个窗口：先结算当前窗口，再把有序缓冲滑动到下一窗口。
    for k in range(windows - 1):
        q1 += order[i1]
        q2 += order[i2]
        q3 += order[i3]
        cur_lo = order[0]
        cur_hi = order[-1]
        if cur_lo < glo:
            glo = cur_lo
        if cur_hi > ghi:
            ghi = cur_hi

        out = values[k]          # 离开窗口的最左采样
        new = values[k + w]      # 进入窗口的最右采样
        remove(out)              # 删除一个等值副本（重复值也只删一个）
        insert(bl(order, new), new)  # 保持升序

    # 最后一个完整窗口（滑动循环结束后 order 恰好对应起点 n-w 的窗口）。
    q1 += order[i1]
    q2 += order[i2]
    q3 += order[i3]
    cur_lo = order[0]
    cur_hi = order[-1]
    if cur_lo < glo:
        glo = cur_lo
    if cur_hi > ghi:
        ghi = cur_hi

    return {"windows": windows, "q1_sum": q1, "q2_sum": q2, "q3_sum": q3,
            "lo": glo, "hi": ghi}


def _histogram_scan(values, w, windows, i1, i2, i3):
    """固定 256 桶频率直方图滑窗；分位点与窗口两端都在同一次 256 桶扫描取得。

    桶数固定为 256，工作内存与 w 无关；滑窗只增减离开/进入两个桶。
    """
    counts = [0] * 256

    # 初始化首窗频率。
    for i in range(w):
        counts[values[i]] += 1

    q1 = q2 = q3 = 0
    glo = 255  # 与只读参照一致的哨兵
    ghi = 0

    for k in range(windows):
        cumulative = 0
        a = b = c = -1  # -1 表示该档尚未在本次扫描中落位（字节值本身可以是 0）
        window_lo = 255
        window_hi = 0
        for x in range(256):
            cx = counts[x]
            if cx:
                if x < window_lo:
                    window_lo = x
                window_hi = x
                next_cum = cumulative + cx
                # 秩 r（0 起）落在第一个使前缀计数 > r 的桶。
                if a < 0 and i1 < next_cum:
                    a = x
                if b < 0 and i2 < next_cum:
                    b = x
                if c < 0 and i3 < next_cum:
                    c = x
                cumulative = next_cum

        q1 += a
        q2 += b
        q3 += c
        if window_lo < glo:
            glo = window_lo
        if window_hi > ghi:
            ghi = window_hi

        if k + 1 < windows:
            counts[values[k]] -= 1       # 离开窗口的最左采样
            counts[values[k + w]] += 1   # 进入窗口的最右采样

    return {"windows": windows, "q1_sum": q1, "q2_sum": q2, "q3_sum": q3,
            "lo": glo, "hi": ghi}
