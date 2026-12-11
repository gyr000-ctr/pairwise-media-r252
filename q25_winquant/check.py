
"""公开检查：行为一致 / 窗口与切分等价 / 非法被拒 / 峰值内存 / 吞吐。"""
import gc
import sys
import time
import tracemalloc

import cases
import core
import witness

REL = 1e-12
MEM_MAX = 4096
ACCEL = 20.0


def fail(msg):
    print("FAIL %s" % msg)
    sys.exit(1)


def best_pair(a, b, reps=3):
    """当前实现与只读参照交错计时，各取最小值，抵消机器抖动。"""
    gc.disable()
    try:
        ta = float("inf")
        tb = float("inf")
        for _ in range(reps):
            t0 = time.perf_counter()
            a()
            dt = time.perf_counter() - t0
            if dt < ta:
                ta = dt
            t0 = time.perf_counter()
            b()
            dt = time.perf_counter() - t0
            if dt < tb:
                tb = dt
        return ta, tb
    finally:
        gc.enable()


def peak_of(fn):
    tracemalloc.start()
    tracemalloc.reset_peak()
    r = fn()
    _cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return r, peak

KEYS = ("windows", "q1_sum", "q2_sum", "q3_sum", "lo", "hi")


def exact(values, w):
    """第二条参照：整窗排序后按位取（与只读参照的逐窗插入重建不同）。"""
    n = len(values)
    if w < 1:
        return None
    if n < w:
        return {"windows": 0, "q1_sum": 0, "q2_sum": 0, "q3_sum": 0,
                "lo": 0, "hi": 0}
    i1 = ((w - 1)) // 4
    i2 = ((w - 1) * 2) // 4
    i3 = ((w - 1) * 3) // 4
    windows = 0
    q1 = q2 = q3 = 0
    lo = 255
    hi = 0
    for k in range(n - w + 1):
        s = sorted(values[k:k + w])
        windows += 1
        q1 += s[i1]
        q2 += s[i2]
        q3 += s[i3]
        if s[0] < lo:
            lo = s[0]
        if s[-1] > hi:
            hi = s[-1]
    return {"windows": windows, "q1_sum": q1, "q2_sum": q2, "q3_sum": q3,
            "lo": lo, "hi": hi}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def main():
    # 一、形态与窗口长度矩阵：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        vals, n = cases.values(case, 7)
        for w in (1, 2, 3, 7, 64, cases.window(case)):
            if w > n:
                continue
            exp = exact(vals, w)
            verify(exp, witness.window_stats(vals, w), "%s/w%d/两条参照之间" % (case, w))
            verify(core.window_stats(vals, w), exp, "%s/w%d" % (case, w))
            verify(core.window_stats(vals, w), witness.window_stats(vals, w),
                   "%s/w%d/参照" % (case, w))

    # 二、窗口与采样数关系：恰好一个窗口、窗口比流长、单点流
    vals, n = cases.values("noise", 5)
    verify(core.window_stats(vals, n), exact(vals, n), "整段一窗")
    verify(core.window_stats(vals, n + 1),
           {"windows": 0, "q1_sum": 0, "q2_sum": 0, "q3_sum": 0, "lo": 0, "hi": 0},
           "窗口比流长")
    verify(core.window_stats(b"\x09", 1),
           {"windows": 1, "q1_sum": 9, "q2_sum": 9, "q3_sum": 9, "lo": 9, "hi": 9},
           "单点流")

    # 三、反复交错：不同流交替推进，之后原流结果不变
    a, _n = cases.values("bimodal", 3)
    b, _n = cases.values("dups", 9)
    ea = exact(a, 64)
    eb = exact(b, 128)
    for r in range(2):
        verify(core.window_stats(a, 64), ea, "交错%d/a" % r)
        verify(core.window_stats(b, 128), eb, "交错%d/b" % r)

    # 四、非法输入被拒绝且之后同一入口仍正确
    for bad in (0, -3, 1025, 4096):
        try:
            core.window_stats(a, bad)
            fail("窗口长度 %d 未被拒绝" % bad)
        except ValueError:
            pass
    try:
        core.window_stats([1, 2, 3], 2)
        fail("非字节串采样未被拒绝")
    except ValueError:
        pass
    verify(core.window_stats(a, 64), ea, "非法之后复算")

    # 五、资源：4 万采样单次调用新增内存峰值不超过 4 KB
    big, bn = cases.values("big", 5)
    bw = cases.window("big")
    exp_big = exact(big, bw) if bn <= 4096 else None
    core.window_stats(big, bw)
    got, peak = peak_of(lambda: core.window_stats(big, bw))
    if exp_big is not None:
        verify(got, exp_big, "大流")
    if got["windows"] != bn - bw + 1:
        fail("大流窗口数 %r 期望 %d" % (got["windows"], bn - bw + 1))
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    mid, mn = cases.values("mid", 12)
    mw = cases.window("mid")
    core.window_stats(mid, mw)
    tb, tn = best_pair(lambda: witness.window_stats(mid, mw),
                       lambda: core.window_stats(mid, mw))
    verify(core.window_stats(mid, mw), exact(mid, mw), "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK winquant")
    sys.exit(0)


if __name__ == "__main__":
    main()
