use std::time::Instant;

use q25_bitrev::{baseline, bitrev_permute, checksum, measure, MAX_BITS};

fn fill(n: usize) -> Vec<u32> {
    (0..n)
        .map(|i| ((i as u64).wrapping_mul(2654435761) & 0xFFFF_FFFF) as u32)
        .collect()
}

fn main() {
    for k in [10u32, 14, MAX_BITS] {
        let n = 1usize << k;
        let src = fill(n);
        let mut base = src.clone();
        let t0 = Instant::now();
        baseline(&mut base).unwrap();
        let tb = t0.elapsed().as_secs_f64();
        let mut buf = src.clone();
        let mut best = f64::INFINITY;
        let mut allocs = 0u64;
        let mut peak = 0usize;
        for _ in 0..5 {
            let t0 = Instant::now();
            let (r, mem) = measure(|| bitrev_permute(&mut buf));
            let dt = t0.elapsed().as_secs_f64();
            r.unwrap();
            if dt < best {
                best = dt;
            }
            allocs = mem.allocs;
            peak = mem.peak;
        }
        let got = checksum(&buf);
        println!(
            "bitrev n={} base_ms={:.3} fast_ms={:.3} ratio={:.2}x ns_per_point={:.3}",
            n,
            tb * 1e3,
            best * 1e3,
            tb / best.max(1e-9),
            best * 1e9 / n as f64
        );
        println!(
            "bitrev n={} allocs={} extra_bytes={} sum={} adj={}",
            n, allocs, peak, got.sum, got.adj
        );
    }
    println!("done");
}
