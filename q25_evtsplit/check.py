
"""公开检查：行为一致 / 任意切分等价 / 非法被拒 / 峰值内存 / 吞吐。"""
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

MAGIC = b"\xa5\x5a"
_W = {1: 1, 2: 2, 3: 4}
MAXPAY = 4096
KEYS = ("events", "invalid", "payload_bytes", "max_payload", "value_sum")
_SLOT = {1: 0, 2: 1, 4: 2}


def exact(blob):
    """第二条参照：整段定位魔数后一次结算（与只读参照的逐字节推进不同）。"""
    n = len(blob)
    pos = 0
    events = invalid = 0
    by = [0, 0, 0]
    pay_bytes = max_pay = vsum = 0
    while True:
        i = blob.find(MAGIC, pos)
        if i < 0:
            break
        if i + 3 > n:
            break
        w = _W.get(blob[i + 2], 0)
        if w == 0:
            invalid += 1
            pos = i + 2
            continue
        end = i + 8 + w
        if end > n:
            break
        if blob[i + 3] != 0:
            invalid += 1
            pos = i + 2
            continue
        npay = blob[i + 6 + w] | (blob[i + 7 + w] << 8)
        if npay > MAXPAY:
            invalid += 1
            pos = i + 2
            continue
        if end + npay > n:
            break
        events += 1
        by[_SLOT[w]] += 1
        pay_bytes += npay
        if npay > max_pay:
            max_pay = npay
        vsum += int.from_bytes(blob[i + 6:i + 6 + w], "little")
        pos = end + npay
    return {"events": events, "invalid": invalid, "by_type": by,
            "payload_bytes": pay_bytes, "max_payload": max_pay, "value_sum": vsum}


def verify(got, exp, tag):
    if not isinstance(got, dict):
        fail("%s 返回值不是字典" % tag)
    for k in KEYS:
        if got.get(k) != exp[k]:
            fail("%s %s=%r 期望 %r" % (tag, k, got.get(k), exp[k]))
    if list(got.get("by_type") or []) != list(exp["by_type"]):
        fail("%s by_type=%r 期望 %r" % (tag, got.get("by_type"), exp["by_type"]))


def feed(parts):
    n = {"k": 0}

    def it():
        for p in parts:
            n["k"] += 1
            yield p

    got = core.parse(it())
    if n["k"] > len(parts):
        fail("片段被重复消费")
    return got


def both(blob, tag):
    exp = exact(blob)
    ref = witness.parse([blob])
    verify(exp, ref, tag + "/两条参照之间")
    return exp


def main():
    # 一、各类语料与任意切分：三条实现逐项一致
    for case in cases.PUBLIC[:-3]:
        blob, nev, ninv = cases.stream(case, 7)
        exp = both(blob, case)
        if exp["events"] != nev or exp["invalid"] != ninv:
            fail("%s 语料自述计数 %r 与参照 %r 不符" % (case, (nev, ninv), exp))
        for mode, k in (("whole", 0), ("byte", 0), ("random", 2), ("random", 7),
                        ("random", 400)):
            parts = cases.split(blob, mode, seed=k + 3, k=k)
            verify(feed(parts), exp, "%s/%s%d" % (case, mode, k))
            verify(witness.parse(parts), exp, "%s/%s%d/参照" % (case, mode, k))

    # 二、切点等价：把短流的所有两个切点都试一遍
    blob, _nev, _ninv = cases.stream("tiny", 19)
    exp = both(blob, "短流")
    n = len(blob)
    for i in range(0, n + 1, 3):
        for j in range(i, n + 1, 7):
            verify(feed([blob[:i], blob[i:j], blob[j:]]), exp, "切点(%d,%d)" % (i, j))

    # 三、状态复位：交错重放不同形态的流，之后整块复算仍一致
    docs = []
    for case in ("mixed", "overpay", "badflags", "noise", "trunc"):
        blob, _a, _b = cases.stream(case, 13)
        docs.append((blob, exact(blob)))
    for r in range(2):
        for blob, exp in docs:
            verify(feed(cases.split(blob, "random", seed=r + 5, k=11)), exp,
                   "交错%d" % r)
    for blob, exp in docs:
        verify(feed([blob]), exp, "交错后整块")

    # 四、非法输入被拒绝且之后同一入口仍正确
    for case in ("overpay", "badtype", "badflags"):
        blob, _a, _b = cases.stream(case, 3)
        got = feed([blob])
        if got["invalid"] < 1:
            fail("%s 的被拒计数为 0" % case)
        for mode in ("whole", "byte", "random"):
            verify(feed(cases.split(blob, mode, seed=6, k=9)), exact(blob),
                   "%s/%s 非法档" % (case, mode))
    clean, _a, _b = cases.stream("mixed", 21)
    exp = exact(clean)
    verify(feed([clean]), exp, "非法之后复算")
    verify(feed([clean[:len(clean) // 2]]), exact(clean[:len(clean) // 2]), "截断复算")

    # 五、资源：大流单次调用新增内存峰值不超过 4 KB
    big, _a, _b = cases.stream("big", 5)
    exp_big = exact(big)
    got, peak = peak_of(lambda: core.parse([big]))
    verify(got, exp_big, "大流")
    if peak > MEM_MAX:
        fail("单次调用新增内存峰值 %d 字节超过 %d" % (peak, MEM_MAX))

    # 六、吞吐：不低于只读参照的 20 倍
    bulk, _a, _b = cases.stream("bulk", 12)
    core.parse([bulk])
    tb, tn = best_pair(lambda: witness.parse([bulk]), lambda: core.parse([bulk]))
    verify(core.parse([bulk]), exact(bulk), "吞吐档")
    ratio = tb / max(tn, 1e-9)
    if ratio < ACCEL:
        fail("吞吐只有只读参照的 %.2f 倍（参照 %.2f ms，当前 %.3f ms）"
             % (ratio, tb * 1e3, tn * 1e3))

    import bench
    bench.main()
    print("OK evtsplit")
    sys.exit(0)


if __name__ == "__main__":
    main()
