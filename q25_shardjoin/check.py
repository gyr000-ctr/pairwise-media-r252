
"""公开检查：行为一致 / 分片粒度无关 / 非法被拒 / 峰值内存 / 吞吐。"""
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

KEYS = ("pairs", "sum_prod", "left_only", "right_only", "max_group")
MAXSH = 64


def exact(left_shards, right_shards):
    """第二条参照：按主键建两张计数表后一次配对（与只读参照的双重循环不同）。"""
    lc = {}
    ls = {}
    for sh in left_shards:
        for k, v in sh:
            if k in lc:
                lc[k] += 1
                ls[k] += v
            else:
                lc[k] = 1
                ls[k] = v
    rc = {}
    rs = {}
    for sh in right_shards:
        for k, v in sh:
            if k in rc:
                rc[k] += 1
                rs[k] += v
            else:
                rc[k] = 1
                rs[k] = v
    pairs = 0
    prod = 0
    max_group = 0
    for k, c in lc.items():
        d = rc.get(k)
        if d is None:
            continue
        pairs += c * d
        prod += ls[k] * rs[k]
        if c * d > max_group:
            max_group = c * d
    left_only = 0
    for k in lc:
        if k not in rc:
            left_only += 1
    right_only = 0
    for k in rc:
        if k not in lc:
            right_only += 1
    return {"pairs": pairs, "sum_prod": prod, "left_only": left_only,
            "right_only": right_only, "max_group": max_group}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))


def main():
    # 一、形态与分片矩阵：三条实现逐项一致
    for case in cases.PUBLIC[:-2]:
        left, right = cases.table(case, 7)
        exp = exact(left, right)
        verify(core.join(left, right), exp, case)
        verify(witness.join(left, right), exp, case + "/两条参照之间")

    # 二、分片粒度无关：同一份两表换六种切法，结果逐项相同
    lrows = cases.flatten(cases.table("multi", 5)[0])
    rrows = cases.flatten(cases.table("multi", 5)[1])
    base = exact([lrows], [rrows])
    for kl, kr in ((1, 1), (2, 3), (5, 2), (11, 7), (20, 13), (60, 60)):
        left = cases.cut(lrows, kl)
        right = cases.cut(rrows, kr)
        verify(core.join(left, right), base, "粒度%d/%d" % (kl, kr))

    # 三、空与单键
    verify(core.join([], []),
           {"pairs": 0, "sum_prod": 0, "left_only": 0, "right_only": 0,
            "max_group": 0}, "空表")
    verify(core.join([[(4, 7)]], [[(4, -2)], [(4, 3)]]),
           {"pairs": 2, "sum_prod": 7 * 1, "left_only": 0, "right_only": 0,
            "max_group": 2}, "单键")

    # 四、非法输入被拒绝且之后同一入口仍正确
    try:
        core.join([[(9, 1), (3, 2)]], [])
        fail("未按主键升序的分片未被拒绝")
    except ValueError:
        pass
    try:
        core.join([], [[(-1, 5)]])
        fail("主键越界的分片未被拒绝")
    except ValueError:
        pass
    try:
        core.join([[((1 << 20) + 1, 0)]], [])
        fail("主键超过上限的分片未被拒绝")
    except ValueError:
        pass
    try:
        core.join([[] for _ in range(MAXSH + 1)], [])
        fail("分片数超限未被拒绝")
    except ValueError:
        pass
    verify(core.join(*cases.table("mixed", 7)), exact(*cases.table("mixed", 7)),
           "非法之后复算")

    # 五、反序到达：分片顺序打乱后结果不变
    left, right = cases.table("mixed", 13)
    exp = exact(left, right)
    verify(core.join(list(reversed(left)), list(reversed(right))), exp, "反序到达")
    verify(core.join(right, left), exact(right, left), "左右互换")

    # 六、资源：两侧各 4000 行单次调用新增内存峰值不超过 4 KB
    left, right = cases.table("big", 5)
    exp_big = exact(left, right)
    core.join(left, right)
    got, peak = peak_of(lambda: core.join(left, right))
    verify(got, exp_big, "大表")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 七、吞吐：不低于只读参照的 20 倍
    left, right = cases.table("perf", 12)
    exp_perf = exact(left, right)
    core.join(left, right)
    tb, tn = best_pair(lambda: witness.join(left, right),
                       lambda: core.join(left, right))
    verify(core.join(left, right), exp_perf, "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK shardjoin")
    sys.exit(0)


if __name__ == "__main__":
    main()
