
import time

import cases
import core


def main():
    for case in cases.PUBLIC[:-2]:
        vals, n = cases.values(case, 11)
        t0 = time.perf_counter()
        got = core.normalize(cases.split(vals, "even", k=5))
        dt = (time.perf_counter() - t0) * 1e3
        print("case=%s n=%d lo=%d hi=%d sum_y=%d ms=%.3f"
              % (case, n, got["lo"], got["hi"], got["sum_y"], dt))
    vals, n = cases.values("mid", 12)
    best = 0.0
    for _ in range(3):
        t0 = time.perf_counter()
        core.normalize([cases.pack(vals)])
        dt = time.perf_counter() - t0
        rate = n / dt if dt > 0 else 0.0
        if rate > best:
            best = rate
    print("mid n=%d values_per_s=%.0f" % (n, best))
    print("done")


if __name__ == "__main__":
    main()
