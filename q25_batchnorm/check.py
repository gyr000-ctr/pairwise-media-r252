
"""公开检查：行为一致 / 分片等价 / 非法被拒 / 峰值内存 / 吞吐。"""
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

KEYS = ("n", "lo", "hi", "sum_y", "n_low", "n_high")


def exact(vals):
    """第二条参照：整批一遍求出两端，再逐个按整数式换算（与外推查表不同）。"""
    n = len(vals)
    if n == 0:
        return {"n": 0, "lo": 0, "hi": 0, "sum_y": 0, "n_low": 0, "n_high": 0}
    lo = min(vals)
    hi = max(vals)
    span = hi - lo
    if span == 0:
        return {"n": n, "lo": lo, "hi": hi, "sum_y": 0, "n_low": n, "n_high": 0}
    d = 2 * span
    s1 = 0
    n_low = 0
    n_high = 0
    for x in vals:
        y = (2 * (x - lo) * 255 + span) // d
        s1 += y
        if y == 0:
            n_low += 1
        elif y == 255:
            n_high += 1
    return {"n": n, "lo": lo, "hi": hi, "sum_y": s1, "n_low": n_low,
            "n_high": n_high}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def both(chunks, tag):
    vals = []
    for c in chunks:
        vals.extend(c)
    exp = exact(vals)
    verify(exp, witness.normalize(chunks), tag + "/两条参照之间")
    verify(core.normalize(chunks), exp, tag)
    verify(core.normalize(chunks), witness.normalize(chunks), tag + "/参照")
    return exp


def main():
    # 一、形态与切分：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        vals, n = cases.values(case, 7)
        exp = exact(vals)
        if exp["n"] != n:
            fail("%s 语料自述总数与参照不符" % case)
        for mode, k in (("whole", 0), ("byte", 0), ("even", 3), ("random", 2),
                        ("random", 9), ("random", 500)):
            both(cases.split(vals, mode, seed=k + 4, k=k), "%s/%s%d" % (case, mode, k))

    # 二、分片粒度无关：同一批采样换六种切法，结果逐项相同
    rnd = 9001
    vals, _n = cases.values("uniform", rnd)
    base = exact(vals)
    for mode, k in (("whole", 0), ("even", 2), ("even", 7), ("even", 61),
                    ("random", 3), ("random", 40)):
        verify(core.normalize(cases.split(vals, mode, seed=5, k=k)), base,
               "粒度/%s%d" % (mode, k))

    # 三、空批与单点批
    verify(core.normalize([]),
           {"n": 0, "lo": 0, "hi": 0, "sum_y": 0, "n_low": 0, "n_high": 0},
           "空批")
    verify(core.normalize([b"", b"\x07", b""]),
           {"n": 1, "lo": 7, "hi": 7, "sum_y": 0, "n_low": 1, "n_high": 0},
           "单点批")

    # 四、非法输入被拒绝且之后同一入口仍正确
    good = cases.split(vals, "even", k=4)
    over = [b"\x10" * (1 << 23), b"\x20"]
    try:
        core.normalize(over)
        fail("超过上限的批未被拒绝")
    except ValueError:
        pass
    try:
        core.normalize([b"\x01", 17])
        fail("非字节串分片未被拒绝")
    except ValueError:
        pass
    verify(core.normalize(good), base, "非法之后复算")

    # 五、资源：整批 1 Mi 采样单次调用新增内存峰值不超过 4 KB
    big, _n = cases.values("big", 5)
    exp_big = exact(big)
    blob = cases.pack(big)
    got, peak = peak_of(lambda: core.normalize([blob]))
    verify(got, exp_big, "大批")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    mid, _n = cases.values("mid", 12)
    parts = cases.split(mid, "even", k=5)
    core.normalize(parts)
    tb, tn = best_pair(lambda: witness.normalize(parts), lambda: core.normalize(parts))
    verify(core.normalize(parts), exact(mid), "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK batchnorm")
    sys.exit(0)


if __name__ == "__main__":
    main()
