//! 位序反转重排：待提速的高频调用段入口与只读的现状实现。
//!
//! 约定：点数必须是 2 的幂，至多 65536；重排后下标 i 的位置取原序列下标 rev(i) 的值，
//! 其中 rev 把下标的最低 k 位反转（k 为点数的二进制位数）。rev 是对合，重排两次回到原序列。

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

// ---- 本线程堆分配观测 ----

thread_local! {
    static LIVE: Cell<isize> = const { Cell::new(0) };
    static PEAK: Cell<isize> = const { Cell::new(0) };
    static ALLOCS: Cell<u64> = const { Cell::new(0) };
}

pub struct Tracker;

unsafe impl GlobalAlloc for Tracker {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let p = System.alloc(layout);
        if !p.is_null() {
            count();
            bump(layout.size() as isize);
        }
        p
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout);
        shrink(layout.size() as isize);
    }

    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        let p = System.realloc(ptr, layout, new_size);
        if !p.is_null() {
            count();
            bump(new_size as isize - layout.size() as isize);
        }
        p
    }
}

fn count() {
    let _ = ALLOCS.try_with(|c| c.set(c.get() + 1));
}

fn bump(d: isize) {
    let _ = LIVE.try_with(|live| {
        let n = live.get() + d;
        live.set(n);
        let _ = PEAK.try_with(|peak| {
            if n > peak.get() {
                peak.set(n);
            }
        });
    });
}

fn shrink(d: isize) {
    let _ = LIVE.try_with(|live| live.set(live.get() - d));
}

#[global_allocator]
static GLOBAL: Tracker = Tracker;

/// 一次调用的分配记账（本线程）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Mem {
    pub peak: usize,
    pub allocs: u64,
}

/// 在闭包执行期间记录本线程的新增分配峰值与分配次数。
pub fn measure<R>(f: impl FnOnce() -> R) -> (R, Mem) {
    let base = LIVE.with(|c| c.get());
    PEAK.with(|p| p.set(base));
    ALLOCS.with(|c| c.set(0));
    let r = f();
    let peak = PEAK.with(|p| p.get());
    let allocs = ALLOCS.with(|c| c.get());
    (
        r,
        Mem {
            peak: (peak - base).max(0) as usize,
            allocs,
        },
    )
}

/// 非法输入。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RevError {
    /// 点数为 0。
    Empty,
    /// 点数不是 2 的幂。
    NotPowerOfTwo,
    /// 点数超过 65536。
    TooLong,
}

/// 点数的位数；非法输入返回错误。
pub fn bits_of(n: usize) -> Result<usize, RevError> {
    if n == 0 {
        return Err(RevError::Empty);
    }
    if n & (n - 1) != 0 {
        return Err(RevError::NotPowerOfTwo);
    }
    let k = n.trailing_zeros() as usize;
    if k > MAX_BITS as usize {
        return Err(RevError::TooLong);
    }
    Ok(k)
}

/// 取值之和与相邻差绝对值之和（64 位无符号回绕）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Checksum {
    pub sum: u64,
    pub adj: u64,
}

/// 点数上限的以 2 为底的对数。
pub const MAX_BITS: u32 = 16;

/// 取值之和与相邻差绝对值之和。
pub fn checksum(buf: &[u32]) -> Checksum {
    let mut sum: u64 = 0;
    for &v in buf {
        sum = sum.wrapping_add(v as u64);
    }
    let mut adj: u64 = 0;
    let mut prev = 0u32;
    let mut first = true;
    for &v in buf {
        if !first {
            let d = if v >= prev { v - prev } else { prev - v };
            adj = adj.wrapping_add(d as u64);
        }
        prev = v;
        first = false;
    }
    Checksum { sum, adj }
}

/// 现状实现：每个点先格式化成定宽位串再反转解析，铺一张与点数等大的置换表，
/// 再经临时缓冲整块搬回。
pub fn baseline(buf: &mut [u32]) -> Result<(), RevError> {
    let k = bits_of(buf.len())?;
    let n = buf.len();
    let mut table: Vec<usize> = Vec::new();
    for i in 0..n {
        let bits = format!("{:0width$b}", i, width = k);
        let flipped: String = bits.chars().rev().collect();
        let r = usize::from_str_radix(&flipped, 2).unwrap_or(0);
        table.push(r);
    }
    let mut out: Vec<u32> = Vec::with_capacity(n);
    for i in 0..n {
        out.push(buf[i]);
    }
    let mut tmp: Vec<u32> = vec![0u32; n];
    for i in 0..n {
        tmp[table[i]] = out[i];
    }
    buf.copy_from_slice(&tmp);
    Ok(())
}

// ---- 待实现 ----

/// 8 位下标反转查表（编译期常量，占用 256 字节静态只读内存）。
const REV8: [u8; 256] = {
    let mut t = [0u8; 256];
    let mut i = 0usize;
    while i < 256 {
        let mut v = i as u8;
        let mut r = 0u8;
        let mut b = 0;
        while b < 8 {
            r = (r << 1) | (v & 1);
            v >>= 1;
            b += 1;
        }
        t[i] = r;
        i += 1;
    }
    t
};

/// 原地按低位反转重排 `buf`；空序列、非 2 的幂、点数超过 65536 返回对应错误。
///
/// 实现只用对合交换：对每个下标 `i`，若 `rev(i) > i` 则交换 `i` 与 `rev(i)`。
/// `rev` 是对合，因此一次交换同时安放两个点，循环结束后每个位置 `i`
/// 恰好持有原序列第 `rev(i)` 位的值。全程零堆分配、无共享可变状态。
///
/// 低位与高位分别用 256 项的 8 位反转表求得，单点只需一次查表、移位与或运算；
/// 交换成对进行，所以一半的点根本不产生内存访问。
/// 大点数按行枚举：内层让目标行顺序推进，两侧数组都只顺序各扫一遍，缓存行各只碰一次。
pub fn bitrev_permute(buf: &mut [u32]) -> Result<(), RevError> {
    let ke = bits_of(buf.len())?;
    // 点数为 1（k = 0）或 2（k = 1）时，低位反转是恒等置换。
    if ke <= 1 {
        return Ok(());
    }
    // SAFETY: 下面所有下标都严格小于 n = buf.len()；
    // 仅在 i < r 时交换，故两个下标互异；指针由同一有效切片派生，对齐与生命周期均满足。
    unsafe {
        bitrev_core(buf.as_mut_ptr(), ke);
    }
    Ok(())
}

#[inline(always)]
unsafe fn bitrev_core(p: *mut u32, k: usize) {
    if k <= 8 {
        // 小点数：下标已在一个 256 项表内，直接查表。
        let shift = 8 - k;
        let n = 1usize << k;
        let mut i = 1usize;
        while i < n {
            let r = (REV8[i] >> shift) as usize;
            if i < r {
                std::ptr::swap(p.add(i), p.add(r));
            }
            i += 1;
        }
        return;
    }
    // 大点数：把 k 位下标切成 (高 hi_bits 位 | 低 8 位)：h = i >> 8, l = i & 0xff。
    //   rev_k(i) = (rev8(l) << hi_bits) | rev_hi(h)
    // 外层固定 i 的高段 a，配对点 r 的高段 x = rev8(l)，于是 l = rev8(x)：
    // 内层让目标行 x 顺序推进，两侧数组都只按顺序各扫一遍（i 侧在同一行内游走，
    // r 侧整行整行地读），每个缓存行各只碰一次。由 i < r 可知 x >= a << hi_shift。
    let hi_bits = k - 8;
    let hi_rows = 1usize << hi_bits;
    let hi_shift = 8 - hi_bits;
    let mut a = 0usize;
    while a < hi_rows {
        let ra = (REV8[a] >> hi_shift) as usize;
        let row = a << 8;
        let mut x = a << hi_shift;
        while x < 256 {
            let i = row | REV8[x] as usize;
            let r = (x << hi_bits) | ra;
            if i < r {
                std::ptr::swap(p.add(i), p.add(r));
            }
            x += 1;
        }
        a += 1;
    }
}
