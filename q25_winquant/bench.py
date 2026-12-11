
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-2]:
        vals, n = cases.values(case, 11)
        w = cases.window(case)
        t0 = time.perf_counter()
        got = core.window_stats(vals, w)
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s n=%d w=%d windows=%d q2=%d ms=%.3f"
              % (case, n, w, got["windows"], got["q2_sum"], dt))
    vals, n = cases.values("mid", 12)
    w = cases.window("mid")
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.window_stats(vals, w)
        dt = time.perf_counter() - t0
        rate = n / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("mid n=%d w=%d values_per_s=%.0f" % (n, w, best))
    print("done")


if __name__ == "__main__":
    main()
