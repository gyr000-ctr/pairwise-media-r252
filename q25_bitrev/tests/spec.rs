use std::time::Instant;

use q25_bitrev::{baseline, bitrev_permute, bits_of, checksum, measure, RevError, MAX_BITS};

// ---- 造数据（只给测试与基准脚本用） ----

fn fill(n: usize) -> Vec<u32> {
    (0..n)
        .map(|i| ((i as u64).wrapping_mul(2654435761) & 0xFFFF_FFFF) as u32)
        .collect()
}

fn naive_rev(i: usize, k: usize) -> usize {
    let mut v = i;
    let mut r = 0usize;
    for _ in 0..k {
        r = (r << 1) | (v & 1);
        v >>= 1;
    }
    r
}

// ---- 一、各点数下与现状实现逐项一致 ----

#[test]
fn matches_baseline() {
    for k in 0..=MAX_BITS as usize {
        let n = 1usize << k;
        let src = fill(n);
        let mut a = src.clone();
        let mut b = src.clone();
        bitrev_permute(&mut a).unwrap();
        baseline(&mut b).unwrap();
        assert_eq!(a, b, "点数 {} 的重排结果与现状实现不一致", n);
        assert_eq!(
            checksum(&a),
            checksum(&b),
            "点数 {} 的取值之和或相邻差之和不一致",
            n
        );
    }
}

// ---- 二、逐点定义与对合性 ----

#[test]
fn definition_and_involution() {
    for k in [0usize, 1, 2, 3, 5, 9, 12, MAX_BITS as usize] {
        let n = 1usize << k;
        let src = fill(n);
        let mut a = src.clone();
        bitrev_permute(&mut a).unwrap();
        for i in 0..n {
            assert_eq!(
                a[naive_rev(i, k)],
                src[i],
                "k={} 第 {} 位没有取自原序列对应位置",
                k,
                i
            );
        }
        let mut b = a.clone();
        bitrev_permute(&mut b).unwrap();
        assert_eq!(b, src, "k={} 重排两次没有回到原序列", k);
        assert_eq!(b.len(), n);
        assert_eq!(bits_of(n), Ok(k));
    }
}

// ---- 三、非法输入与之后入口可用 ----

#[test]
fn errors_then_usable() {
    let mut empty: Vec<u32> = Vec::new();
    assert_eq!(bitrev_permute(&mut empty), Err(RevError::Empty));
    let mut three = vec![1u32, 2, 3];
    assert_eq!(bitrev_permute(&mut three), Err(RevError::NotPowerOfTwo));
    let mut six = vec![7u32; 6];
    assert_eq!(bitrev_permute(&mut six), Err(RevError::NotPowerOfTwo));
    let mut too_long = vec![0u32; 1 << (MAX_BITS + 1)];
    assert_eq!(bitrev_permute(&mut too_long), Err(RevError::TooLong));
    assert_eq!(bits_of(0), Err(RevError::Empty));
    assert_eq!(bits_of(12), Err(RevError::NotPowerOfTwo));
    assert_eq!(bits_of(1 << MAX_BITS), Ok(MAX_BITS as usize));
    assert_eq!(bits_of(1 << (MAX_BITS + 1)), Err(RevError::TooLong));

    // 非法之后同一入口仍给出正确结果
    let src = fill(1024);
    let mut a = src.clone();
    bitrev_permute(&mut a).unwrap();
    assert_ne!(a, src, "重排没有改变序列");
    let mut b = a.clone();
    bitrev_permute(&mut b).unwrap();
    assert_eq!(b, src, "非法之后复算结果不对");
}

// ---- 四、额外内存：单次调用零堆分配 ----

#[test]
fn zero_extra_memory() {
    for k in [10usize, MAX_BITS as usize] {
        let src = fill(1usize << k);
        let mut buf = src.clone();
        bitrev_permute(&mut buf).unwrap();
        let (r, mem) = measure(|| bitrev_permute(&mut buf));
        assert!(r.is_ok(), "点数 {} 的单次调用返回错误", 1usize << k);
        assert_eq!(mem.allocs, 0, "点数 {} 单次调用堆分配 {} 次不是 0", 1usize << k, mem.allocs);
        assert!(
            mem.peak < 4096,
            "点数 {} 单次调用额外内存 {} 字节超过 4 KB",
            1usize << k,
            mem.peak
        );
    }
    // 现状实现确实会申请内存，说明记账有效
    let mut base = fill(4096);
    let (r, mem) = measure(|| baseline(&mut base));
    assert!(r.is_ok(), "现状实现返回错误");
    assert!(mem.allocs > 0, "现状实现的分配次数应当大于 0");
    assert!(mem.peak >= 4096, "现状实现的分配峰值应当不小于 4 KB");
}

// ---- 五、吞吐：同一份数据上比现状实现快 20 倍以上 ----

#[test]
fn faster_than_baseline() {
    let n = 1usize << MAX_BITS;
    let src = fill(n);
    let mut base = src.clone();
    let t0 = Instant::now();
    baseline(&mut base).unwrap();
    let tb = t0.elapsed().as_secs_f64();
    let mut buf = src.clone();
    let mut tn = f64::INFINITY;
    for _ in 0..3 {
        let t0 = Instant::now();
        bitrev_permute(&mut buf).unwrap();
        let dt = t0.elapsed().as_secs_f64();
        if dt < tn {
            tn = dt;
        }
    }
    assert_eq!(buf, base, "性能档的结果与现状实现不一致");
    let ratio = tb / tn.max(1e-9);
    assert!(
        ratio >= 20.0,
        "加速比 {:.2}x 未到 20x（现状 {:.3} ms，当前 {:.3} ms）",
        ratio,
        tb * 1e3,
        tn * 1e3
    );
}

// ---- 六、交错重放：不同点数交替重排，结果互不影响 ----

#[test]
fn interleaved_replays() {
    let a = fill(4096);
    let b = fill(1024);
    let mut ea = a.clone();
    bitrev_permute(&mut ea).unwrap();
    let mut eb = b.clone();
    bitrev_permute(&mut eb).unwrap();
    let mut ta = a.clone();
    let mut tb = b.clone();
    for r in 0..3 {
        bitrev_permute(&mut ta).unwrap();
        bitrev_permute(&mut tb).unwrap();
        assert_eq!(ta, ea, "第 {} 轮大点数结果串了", r);
        assert_eq!(tb, eb, "第 {} 轮小点数结果串了", r);
        bitrev_permute(&mut ta).unwrap();
        bitrev_permute(&mut tb).unwrap();
    }
}

// ---- 七、并发：八线程与单线程一致 ----

#[test]
fn concurrent_matches_single() {
    let bufs: Vec<Vec<u32>> = (0..4usize).map(|k| fill(1usize << (8 + k))).collect();
    let single: Vec<Vec<u32>> = bufs
        .iter()
        .map(|d| {
            let mut b = d.clone();
            bitrev_permute(&mut b).unwrap();
            b
        })
        .collect();
    let results: Vec<Vec<Vec<u32>>> = std::thread::scope(|s| {
        let mut handles = Vec::new();
        for k in 0..8usize {
            let bufs = &bufs;
            handles.push(s.spawn(move || {
                let mut got = Vec::new();
                for r in 0..2 {
                    let mut b = bufs[(k + r) % bufs.len()].clone();
                    bitrev_permute(&mut b).unwrap();
                    got.push(b);
                }
                got
            }));
        }
        handles
            .into_iter()
            .map(|h| h.join().expect("线程 panic"))
            .collect()
    });
    for (k, got) in results.into_iter().enumerate() {
        for (r, buf) in got.into_iter().enumerate() {
            assert_eq!(buf, single[(k + r) % single.len()], "线程 {} 结果不一致", k);
        }
    }
}

// ---- 八、只读参照的结论表（仓库内不含其算法与源码） ----

#[test]
fn golden_reference_matches() {
    let text = include_str!("../assets/golden_expect.txt");
    let mut n = 0usize;
    let mut sum = 0u64;
    let mut adj = 0u64;
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let (key, value) = line.split_once('=').expect("结论表每行形如 键=值");
        match key {
            "n" => n = value.parse().expect("n"),
            "sum" => sum = value.parse().expect("sum"),
            "adj" => adj = value.parse().expect("adj"),
            other => panic!("结论表出现未知字段 {}", other),
        }
    }
    let mut buf = fill(n);
    bitrev_permute(&mut buf).unwrap();
    let got = checksum(&buf);
    assert_eq!(got.sum, sum, "参照点数的取值之和不一致");
    assert_eq!(got.adj, adj, "参照点数的相邻差之和不一致");
}
