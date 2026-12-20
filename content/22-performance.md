---
title: Performance
part: Part IV · Advanced Language
focus: ★★★ Core
time: 9 h
summary: Making C++ fast, on purpose. Measuring correctly (steady_clock, repetitions, keeping the optimiser honest, Google Benchmark, perf); optimisation flags, -march=native, LTO and PGO; algorithmic complexity first; the memory hierarchy, cache lines and access patterns; data layout (array of structs versus struct of arrays); avoiding allocations; branch prediction and branchless code; vectorisation (SIMD) and what stops it, aliasing and __restrict, -ffast-math and its dangers; inlining and the cost of indirection; Amdahl's law. Project: optimising dense matrix multiplication step by step, from a naive triple loop to a cache-blocked, register-blocked kernel several times faster.
---

C++ is chosen when performance matters, but C++ code is not automatically fast. Speed comes from **algorithms** first, then from **memory access patterns**, then from letting the compiler generate good machine code. And every claim about speed must be **measured**: intuition about performance is wrong surprisingly often. This module teaches a method: measure, find the bottleneck, understand why it is slow, fix that, and measure again.

The examples in this module are compiled with `-O2` and without sanitizers (marked "optimised" above the code), because timing an unoptimised or instrumented build measures the wrong thing. Timings in the browser run on a shared server and vary; look at the ratios.

## 22.1 Measuring correctly

```cpp fast
#include <algorithm>
#include <chrono>
#include <cmath>
#include <print>
#include <vector>

template <typename F>
double best_of(int repetitions, F&& f) {                    // minimum of several runs: least noise
    double best = 1e300;
    for (int r = 0; r < repetitions; ++r) {
        auto t0 = std::chrono::steady_clock::now();
        f();
        auto t1 = std::chrono::steady_clock::now();
        best = std::min(best, std::chrono::duration<double, std::milli>(t1 - t0).count());
    }
    return best;
}

template <typename T>
void do_not_optimize(T const& value) {                     // the compiler must assume 'value' is used
    asm volatile("" : : "r,m"(value) : "memory");
}

int main() {
    std::vector<double> x(1'000'000);
    for (std::size_t i = 0; i < x.size(); ++i) x[i] = std::sin(0.001 * i);

    double unused_ms = best_of(5, [&] {
        double s = 0;
        for (double v : x) s += v * v;                     // result never used: the loop may be deleted!
    });
    double used_ms = best_of(5, [&] {
        double s = 0;
        for (double v : x) s += v * v;
        do_not_optimize(s);
    });
    std::println("result unused: {:.3f} ms   result kept: {:.3f} ms", unused_ms, used_ms);
}
```

The rules of benchmarking:

1. **Benchmark optimised builds** (`-O2`/`-O3`, `NDEBUG`), on realistic data sizes.
2. **Stop the optimiser from deleting the work**: results that are never used can be computed away entirely (the first measurement above is close to zero). Use the result, or a barrier like `do_not_optimize` (Google Benchmark's `benchmark::DoNotOptimize`).
3. **Repeat**, warm up, and report the minimum or median: the first run pays for page faults and cold caches, and the system adds noise.
4. **Measure what matters**: for a whole program, use a **profiler** to find where time goes before optimising anything. On Linux, `perf record ./app` then `perf report` shows hot functions; `perf stat` shows instructions per cycle, cache misses and branch misses. Other tools: VTune, gprof, Tracy, valgrind's cachegrind.

For micro-benchmarks, **Google Benchmark** handles repetitions, statistics and optimisation barriers:

```cpp norun
#include <benchmark/benchmark.h>
static void BM_SumSquares(benchmark::State& state) {
    std::vector<double> x(state.range(0), 1.0);
    for (auto _ : state) {
        double s = 0;
        for (double v : x) s += v * v;
        benchmark::DoNotOptimize(s);
    }
    state.SetBytesProcessed(state.iterations() * state.range(0) * sizeof(double));
}
BENCHMARK(BM_SumSquares)->Range(1 << 10, 1 << 24);
BENCHMARK_MAIN();
```

## 22.2 Compiler flags

| Flag | Effect |
|---|---|
| `-O0` | no optimisation (debugging) |
| `-O2` | the standard optimised build: inlining, vectorisation (GCC 12+), loop optimisations |
| `-O3` | more aggressive inlining, unrolling and vectorisation; sometimes faster, sometimes larger and slower: measure |
| `-march=native` | use every instruction of *this* CPU (AVX2, AVX-512, FMA); the binary may not run on older CPUs; `-march=x86-64-v3` is a portable middle ground |
| `-flto` | link-time optimisation: inlining and optimisation across translation units |
| `-fprofile-generate` / `-fprofile-use` | profile-guided optimisation: compile, run on typical input, recompile using the measured branch and call frequencies (often 10–30 % faster) |
| `-ffast-math` | allows floating-point reassociation and assumes no NaN/infinity: faster, but changes results and breaks NaN checks (section 22.6) |
| `-DNDEBUG` | removes `assert`s |

## 22.3 Algorithms first

No micro-optimisation rescues the wrong algorithm. Replacing an O(n²) algorithm with an O(n log n) one makes a million-element problem tens of thousands of times faster; tuning the inner loop gives a factor of two or ten.

```cpp fast
#include <algorithm>
#include <chrono>
#include <print>
#include <unordered_set>
#include <vector>

int main() {
    std::vector<int> v(30'000);
    for (int i = 0; i < 30'000; ++i) v[i] = static_cast<int>((i * 7919LL) % 1'000'003);   // all distinct

    auto t0 = std::chrono::steady_clock::now();
    bool dup_quadratic = false;
    for (std::size_t i = 0; i < v.size() && !dup_quadratic; ++i)
        for (std::size_t j = i + 1; j < v.size(); ++j)
            if (v[i] == v[j]) { dup_quadratic = true; break; }
    auto t1 = std::chrono::steady_clock::now();

    auto w = v;
    std::ranges::sort(w);
    bool dup_sort = std::ranges::adjacent_find(w) != w.end();
    auto t2 = std::chrono::steady_clock::now();

    std::unordered_set<int> seen;
    bool dup_hash = false;
    for (int x : v) if (!seen.insert(x).second) { dup_hash = true; break; }
    auto t3 = std::chrono::steady_clock::now();

    auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
    std::println("duplicate? {} {} {}", dup_quadratic, dup_sort, dup_hash);
    std::println("O(n^2) pairs: {:.1f} ms   sort O(n log n): {:.2f} ms   hash set O(n): {:.2f} ms",
                 ms(t0, t1), ms(t1, t2), ms(t2, t3));
}
```

With no duplicates in the data, the pairwise search must do all 4.5 × 10⁸ comparisons; sorting does about 4.5 × 10⁵, and the hash set 3 × 10⁴ insertions. Double the data and the first time quadruples while the others roughly double.

## 22.4 Memory: the usual bottleneck

A modern core can do several floating-point operations per cycle, but a load from main memory takes ~100 ns (hundreds of cycles). Caches hide this when data is reused or accessed sequentially:

| Level | Typical size | Latency |
|---|---|---|
| registers | ~1 KB | 0 cycles |
| L1 cache | 32–48 KB per core | ~4 cycles |
| L2 cache | 0.5–2 MB per core | ~12 cycles |
| L3 cache | 8–64 MB shared | ~40 cycles |
| main memory | GBs | ~200+ cycles |

Data moves in **64-byte cache lines**, and the **hardware prefetcher** detects sequential and strided access and loads ahead. So: access memory **sequentially**, use **every byte** of each line you load, and keep the **working set small**.

```cpp fast
#include <chrono>
#include <print>
#include <vector>

int main() {
    const int n = 4096;
    std::vector<double> a(static_cast<std::size_t>(n) * n, 1.0);
    auto ms = [](auto t0) { return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count(); };

    auto t0 = std::chrono::steady_clock::now();
    double s1 = 0;
    for (int i = 0; i < n; ++i)
        for (int j = 0; j < n; ++j) s1 += a[static_cast<std::size_t>(i) * n + j];   // row by row: sequential
    double row = ms(t0);

    t0 = std::chrono::steady_clock::now();
    double s2 = 0;
    for (int j = 0; j < n; ++j)
        for (int i = 0; i < n; ++i) s2 += a[static_cast<std::size_t>(i) * n + j];   // column by column: stride n
    double col = ms(t0);

    std::println("sum {} {}: row order {:.1f} ms, column order {:.1f} ms ({:.0f}x slower)", s1, s2, row, col, col / row);
}
```

Column order jumps 32 KB between consecutive accesses, so every access touches a new cache line, and only 8 bytes of each 64-byte line are used before it is evicted.

### Array of structs versus struct of arrays

Object-oriented code naturally stores an **array of structs** (AoS): `std::vector<Particle>`. If a hot loop uses only some fields, the unused ones are dragged through the cache anyway. A **struct of arrays** (SoA) stores each field in its own contiguous array, so a loop over positions streams only positions, and is also easy for the compiler to vectorise:

```cpp fast
#include <chrono>
#include <print>
#include <vector>

struct ParticleAoS {                       // 80 bytes per particle
    double x, y, z, vx, vy, vz, mass, charge, radius, energy;
};

struct ParticlesSoA {
    std::vector<double> x, y, z, vx, vy, vz, mass, charge, radius, energy;
    explicit ParticlesSoA(std::size_t n) : x(n), y(n), z(n), vx(n, 1), vy(n, 1), vz(n, 1), mass(n), charge(n), radius(n), energy(n) {}
};

int main() {
    const std::size_t n = 2'000'000;
    const double dt = 0.01;
    std::vector<ParticleAoS> aos(n, ParticleAoS{0, 0, 0, 1, 1, 1, 1, 0, 0, 0});
    ParticlesSoA soa(n);
    auto ms = [](auto t0) { return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count(); };

    auto t0 = std::chrono::steady_clock::now();
    for (int step = 0; step < 10; ++step)
        for (auto& p : aos) { p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt; }   // uses 48 of 80 bytes
    double t_aos = ms(t0);

    t0 = std::chrono::steady_clock::now();
    for (int step = 0; step < 10; ++step)
        for (std::size_t i = 0; i < n; ++i) { soa.x[i] += soa.vx[i] * dt; soa.y[i] += soa.vy[i] * dt; soa.z[i] += soa.vz[i] * dt; }
    double t_soa = ms(t0);

    std::println("x[0] {} {}; AoS {:.1f} ms, SoA {:.1f} ms", aos[0].x, soa.x[0], t_aos, t_soa);
}
```

The gain depends on how much of each struct the loop ignores; for "update positions" on large particle structs it is typically 1.5–3×. Game engines (entity-component systems), databases (column stores) and scientific codes use SoA layouts for exactly this reason.

### Avoiding allocations

Heap allocation costs tens to hundreds of nanoseconds and fragments memory. In hot code: `reserve` vectors; reuse buffers across iterations (`clear()` keeps the capacity) instead of creating new containers; prefer `std::array`, small-buffer types and `std::string_view`/`std::span` parameters; and pass large objects by reference or move them.

```cpp fast
#include <chrono>
#include <print>
#include <string>
#include <vector>

int main() {
    const int lines = 200'000;
    auto ms = [](auto t0) { return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count(); };

    auto t0 = std::chrono::steady_clock::now();
    std::size_t total = 0;
    for (int i = 0; i < lines; ++i) {
        std::vector<std::string> fields;                  // a new vector and new strings every line
        for (int f = 0; f < 8; ++f) fields.push_back("field value number " + std::to_string(f));
        total += fields.size();
    }
    double fresh = ms(t0);

    t0 = std::chrono::steady_clock::now();
    std::vector<std::string> fields;                      // reused: capacity kept, strings reassigned in place
    for (int i = 0; i < lines; ++i) {
        fields.resize(8);
        for (int f = 0; f < 8; ++f) { fields[f] = "field value number "; fields[f] += std::to_string(f); }
        total += fields.size();
    }
    double reused = ms(t0);
    std::println("{} fields; fresh containers {:.1f} ms, reused buffers {:.1f} ms", total, fresh, reused);
}
```

## 22.5 Branches

A CPU executes instructions speculatively, **predicting** the outcome of each branch. A correct prediction costs nothing; a misprediction costs ~15–20 cycles. Predictable branches (always taken, or regular patterns) are cheap; data-dependent branches on random data are expensive. The classic demonstration:

```cpp fast
#include <algorithm>
#include <chrono>
#include <print>
#include <random>
#include <vector>

long long sum_big(const std::vector<int>& v) {
    long long s = 0;
    for (int x : v) if (x >= 128) s += x;                // a branch on the data
    return s;
}

long long sum_big_branchless(const std::vector<int>& v) {
    long long s = 0;
    for (int x : v) s += (x >= 128) ? x : 0;           // a conditional move or vector select, no branch
    return s;
}

int main() {
    std::mt19937 rng(7);
    std::vector<int> v(10'000'000);
    for (int& x : v) x = static_cast<int>(rng() % 256);
    auto sorted = v;
    std::ranges::sort(sorted);
    auto time = [](auto f, const auto& data) {
        auto t0 = std::chrono::steady_clock::now();
        long long r = f(data);
        return std::pair{r, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count()};
    };
    auto [r1, t1] = time(sum_big, v);
    auto [r2, t2] = time(sum_big, sorted);
    auto [r3, t3] = time(sum_big_branchless, v);
    std::println("random {:.1f} ms, sorted {:.1f} ms, branchless on random {:.1f} ms (sums equal: {})",
                 t1, t2, t3, r1 == r2 && r2 == r3);
}
```

At `-O2`, modern GCC often converts such a simple `if` into branch-free code or vectorises it, so the difference may be small; at `-O1`, or in more complex loops, sorted data can be several times faster than random. Write the simple version first, check the profiler's branch-miss counts (`perf stat -e branch-misses`), and only then reach for branchless tricks. `[[likely]]` and `[[unlikely]]` attributes hint which way a branch usually goes.

## 22.6 Vectorisation

**SIMD** instructions (SSE, AVX2, AVX-512 on x86; NEON and SVE on ARM) operate on 4, 8 or 16 numbers at once. Compilers **auto-vectorise** simple loops at `-O2`/`-O3`. What helps: contiguous arrays, simple counted loops, no function calls the compiler can't inline, no loop-carried dependencies, and no possible **aliasing** between input and output pointers. What prevents it: pointers that may overlap, early exits, complex control flow, and floating-point **reductions**, which can't be reordered without permission because floating-point addition isn't associative.

```cpp fast
#include <chrono>
#include <cstddef>
#include <print>
#include <vector>

void axpy(double a, const double* x, double* y, std::size_t n) {
    for (std::size_t i = 0; i < n; ++i) y[i] += a * x[i];          // the compiler must allow for x and y overlapping
}

void axpy_restrict(double a, const double* __restrict x, double* __restrict y, std::size_t n) {
    for (std::size_t i = 0; i < n; ++i) y[i] += a * x[i];          // promise: no overlap, so vectorise freely
}

double sum_ordered(const std::vector<double>& v) {
    double s = 0;
    for (double x : v) s += x;                                     // strict left-to-right: one long dependency chain
    return s;
}

double sum_4way(const std::vector<double>& v) {                   // four independent accumulators
    double s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    std::size_t i = 0;
    for (; i + 4 <= v.size(); i += 4) { s0 += v[i]; s1 += v[i + 1]; s2 += v[i + 2]; s3 += v[i + 3]; }
    for (; i < v.size(); ++i) s0 += v[i];
    return (s0 + s1) + (s2 + s3);
}

int main() {
    const std::size_t n = 4'000'000;
    std::vector<double> x(n, 1.0), y(n, 2.0);
    auto ms = [](auto t0) { return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count(); };

    auto t0 = std::chrono::steady_clock::now();
    for (int r = 0; r < 20; ++r) axpy(0.5, x.data(), y.data(), n);
    double plain = ms(t0);
    t0 = std::chrono::steady_clock::now();
    for (int r = 0; r < 20; ++r) axpy_restrict(0.5, x.data(), y.data(), n);
    double restricted = ms(t0);

    double a = 0, b = 0;
    t0 = std::chrono::steady_clock::now();
    for (int r = 0; r < 20; ++r) a += sum_ordered(x);
    double ordered = ms(t0);
    t0 = std::chrono::steady_clock::now();
    for (int r = 0; r < 20; ++r) b += sum_4way(x);
    double four = ms(t0);

    std::println("axpy {:.1f} ms, with __restrict {:.1f} ms", plain, restricted);
    std::println("sum {:.1f} ms, 4 accumulators {:.1f} ms (results {} {})", ordered, four, a, b);
}
```

- `__restrict` (a GCC/Clang/MSVC extension; `restrict` is standard only in C) promises no overlap. GCC often vectorises the plain version anyway by inserting a run-time overlap check, so the difference may be small.
- A sum is a **dependency chain**: each addition waits for the previous one (~4 cycles). Several independent accumulators (which is what the vectoriser does with `-ffast-math`, or what `std::reduce` is allowed to do) break the chain and can be several times faster. The result may differ in the last bits, because the additions are reordered.
- **`-ffast-math`** lets the compiler reorder floating-point arithmetic freely, use approximate reciprocals, and assume that NaN and infinity never occur, so `std::isnan` checks can be optimised away. Use it only per file and only after checking that results remain acceptable; prefer targeted flags such as `-fno-math-errno` or `-ffp-contract=fast` (FMA).
- To see what the compiler did, read the assembly (Compiler Explorer is ideal for this) or ask for reports: `-fopt-info-vec-missed` (GCC), `-Rpass-missed=loop-vectorize` (Clang).

### Amdahl's law

Speeding up part of a program helps only as much as that part matters. If a fraction p of the run time is accelerated by a factor s, the overall speedup is 1 / ((1 − p) + p/s): optimising a function that takes 30 % of the time by 10× gives only 1.37×. Explore it:

:::widget amdahl
:::

:::quiz multi
Which of these usually make a numerical loop faster? (Select all that apply.)
- [x] Iterating over a 2-D row-major array row by row instead of column by column
- [x] Replacing a `std::list` traversal with a `std::vector` traversal
- [ ] Measuring the code compiled with `-O0` and optimising the slowest lines found there
- [x] Splitting one floating-point accumulator into several independent ones
- [ ] Making every function `virtual` so that the compiler can choose the best version at run time
> Sequential access and contiguous storage are cache-friendly; multiple accumulators break the floating-point dependency chain. Profiling unoptimised builds misleads: hot spots move once the optimiser inlines and vectorises. Virtual calls prevent inlining and vectorisation; use them where you need run-time polymorphism, not as a speed-up.
:::

:::quiz single
A profile shows that 60 % of a program's run time is in one function. You make that function 3× faster. What is the best possible overall speedup?
- [ ] 3×
- [ ] 2×
- [x] About 1.67×
- [ ] 1.2×
> Amdahl's law: the new run time is 0.4 + 0.6/3 = 0.6 of the original, a speedup of 1/0.6 ≈ 1.67×. The untouched 40 % limits the gain; even an infinitely fast function would give at most 2.5×.
:::

:::exercise A cache-friendly matrix transpose
Transposing a large row-major matrix reads one matrix by rows and writes the other by columns (or vice versa), so one side always has a large stride. **Blocking** (tiling) fixes this: transpose small `B × B` tiles that fit in the cache, so that both the reads and the writes of each tile stay in cache.

Write `void transpose_blocked(const double* a, double* t, int rows, int cols, int block)`: `a` is `rows × cols`, `t` is `cols × rows`, `t[j * rows + i] = a[i * cols + j]`. It must be correct for any sizes (including sizes that aren't multiples of `block`) and any `block >= 1`.

```cpp starter
void transpose_blocked(const double* a, double* t, int rows, int cols, int block) {
    for (int i = 0; i < rows; ++i)
        for (int j = 0; j < cols; ++j)
            t[i * cols + j] = a[j * rows + i];
}
```

```cpp solution
#include <algorithm>

void transpose_blocked(const double* a, double* t, int rows, int cols, int block) {
    for (int ib = 0; ib < rows; ib += block) {
        int i_end = std::min(ib + block, rows);
        for (int jb = 0; jb < cols; jb += block) {
            int j_end = std::min(jb + block, cols);
            for (int i = ib; i < i_end; ++i)                     // one tile: both sides stay in cache
                for (int j = jb; j < j_end; ++j)
                    t[static_cast<long>(j) * rows + i] = a[static_cast<long>(i) * cols + j];
        }
    }
}
```

```cpp tests
#include <vector>
int main() {
    for (auto [rows, cols, block] : {std::tuple{3, 5, 2}, {5, 3, 4}, {64, 64, 16}, {37, 101, 8}, {1, 7, 3}, {10, 10, 1}, {6, 6, 100}}) {
        std::vector<double> a(rows * cols), t(rows * cols, -1.0);
        for (int k = 0; k < rows * cols; ++k) a[k] = k * 0.5;
        transpose_blocked(a.data(), t.data(), rows, cols, block);
        bool ok = true;
        for (int i = 0; i < rows; ++i)
            for (int j = 0; j < cols; ++j)
                if (t[j * rows + i] != a[i * cols + j]) ok = false;
        check(std::format("{}x{} with block {}", rows, cols, block), ok);
    }
    return check_done();
}
```

**Line by line.** The starter has the indices swapped (it reads `a` as if it were `cols × rows`), which goes out of bounds for non-square matrices; AddressSanitizer reports it. The blocked version visits the matrix tile by tile: the two outer loops step over tiles, the two inner loops transpose one tile, and `std::min` clips the last tiles at the matrix edges, so any size and block work. Within a tile, the read rows and the written columns each touch only `B` cache lines, which stay in L1 for a block of 16–64 doubles. For large matrices that is several times faster than the plain double loop; the best `B` depends on the machine, so it is a parameter (and a good candidate for measuring).
:::

:::exercise From array of structs to struct of arrays
A molecular-dynamics code stores atoms as `struct Atom { double x, y, z, vx, vy, vz, m; std::string element; };`. Write the SoA version and its kernels:

- `struct Atoms { std::vector<double> x, y, z, vx, vy, vz, m; };`
- `Atoms to_soa(const std::vector<Atom>& atoms)`;
- `void drift(Atoms& a, double dt)`: `x += vx·dt` (and y, z) for every atom, in simple loops over each array;
- `double kinetic_energy(const Atoms& a)`: Σ ½ m (vx² + vy² + vz²);
- `Atom` doesn't keep the element name in the SoA version (it's not used by the hot kernels).

```cpp starter
#include <string>
#include <vector>

struct Atom { double x, y, z, vx, vy, vz, m; std::string element; };
struct Atoms { std::vector<double> x, y, z, vx, vy, vz, m; };

Atoms to_soa(const std::vector<Atom>& atoms) { return {}; }
void drift(Atoms& a, double dt) {}
double kinetic_energy(const Atoms& a) { return 0.0; }
```

```cpp solution
#include <cstddef>
#include <string>
#include <vector>

struct Atom { double x, y, z, vx, vy, vz, m; std::string element; };
struct Atoms { std::vector<double> x, y, z, vx, vy, vz, m; };

Atoms to_soa(const std::vector<Atom>& atoms) {
    Atoms s;
    for (auto* v : {&s.x, &s.y, &s.z, &s.vx, &s.vy, &s.vz, &s.m}) v->reserve(atoms.size());
    for (const Atom& a : atoms) {
        s.x.push_back(a.x); s.y.push_back(a.y); s.z.push_back(a.z);
        s.vx.push_back(a.vx); s.vy.push_back(a.vy); s.vz.push_back(a.vz);
        s.m.push_back(a.m);
    }
    return s;
}

void drift(Atoms& a, double dt) {
    const std::size_t n = a.x.size();
    for (std::size_t i = 0; i < n; ++i) a.x[i] += a.vx[i] * dt;   // three simple, vectorisable streams
    for (std::size_t i = 0; i < n; ++i) a.y[i] += a.vy[i] * dt;
    for (std::size_t i = 0; i < n; ++i) a.z[i] += a.vz[i] * dt;
}

double kinetic_energy(const Atoms& a) {
    double e = 0.0;
    for (std::size_t i = 0; i < a.m.size(); ++i)
        e += 0.5 * a.m[i] * (a.vx[i] * a.vx[i] + a.vy[i] * a.vy[i] + a.vz[i] * a.vz[i]);
    return e;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    std::vector<Atom> atoms{{0, 0, 0, 1, 0, 0, 2.0, "He"}, {1, 1, 1, 0, 2, 0, 1.0, "H"}, {5, 5, 5, 1, 1, 1, 4.0, "Be"}};
    Atoms s = to_soa(atoms);
    check_eq("three atoms", s.x.size(), std::size_t{3});
    check_close("masses", s.m, std::vector<double>{2.0, 1.0, 4.0}, 0.0);
    check_close("kinetic energy", kinetic_energy(s), 0.5 * 2 * 1 + 0.5 * 1 * 4 + 0.5 * 4 * 3, 1e-12);
    drift(s, 0.5);
    check_close("x after drift", s.x, std::vector<double>{0.5, 1.0, 5.5}, 1e-12);
    check_close("y after drift", s.y, std::vector<double>{0.0, 2.0, 5.5}, 1e-12);
    check_close("z after drift", s.z, std::vector<double>{0.0, 1.0, 5.5}, 1e-12);
    check_close("energy unchanged by drift", kinetic_energy(s), 9.0, 1e-12);
    return check_done();
}
```

**Line by line.** `to_soa` reserves every array once (iterating over pointers to the seven vectors), then appends field by field. `drift` is three separate loops, each reading one velocity array and updating one position array: perfectly sequential, with no unused bytes loaded and no aliasing between distinct vectors, which compilers vectorise easily. In the AoS layout each `Atom` is 88 bytes (7 doubles and a 32-byte string), of which `drift` uses 48; the string alone means a third of every cache line loaded is wasted. `kinetic_energy` streams four arrays and accumulates in one variable; with many atoms, splitting it into several accumulators (or compiling with permission to reassociate) would speed it up further.
:::

## Challenge questions

**1.** A colleague's benchmark shows that a new function runs in 0.3 ns per call, faster than a single cycle. What has almost certainly happened?

:::answer Answer
The optimiser has removed the work: the result is unused, so the call was deleted; or the inputs are compile-time constants, so the result was computed at compile time; or the loop was hoisted, so only one call is made for the whole loop. Fixes: feed inputs the compiler can't predict (read them at run time), consume the results (accumulate and print, or `benchmark::DoNotOptimize`), and look at the generated assembly to confirm the work is really there. Any per-call time below a few cycles should trigger suspicion.
:::

**2.** Why can making a struct smaller (reordering members, using `float` instead of `double`, using indices instead of pointers) speed up a program that does exactly the same arithmetic?

:::answer Answer
Most such programs are limited by memory bandwidth and cache capacity, not by arithmetic. Smaller objects mean more of them per cache line and per cache, fewer cache misses, less memory traffic, and more elements per SIMD register (8 floats versus 4 doubles in an AVX register). Removing padding by reordering members costs nothing; 32-bit indices instead of 64-bit pointers halve link sizes in graphs and trees. The arithmetic count is unchanged, but the time spent waiting for data drops.
:::

**3.** Why does `-ffast-math` sometimes make a program's NaN checks stop working, and what's a safer way to get most of its speed?

:::answer Answer
`-ffast-math` includes `-ffinite-math-only`, which tells the compiler it may assume no NaNs or infinities exist. It is then entitled to fold `std::isnan(x)` to `false` and `x != x` to `false`, silently removing the checks. It also allows reassociation, so results change with optimisation level and vector width. Safer: enable only the parts you need, such as `-fno-math-errno` (lets `sqrt` become an instruction), `-ffp-contract=fast` (allows FMA), or `-fassociative-math` on specific files; use explicit multiple accumulators or `std::reduce` where reordering a sum is acceptable.
:::

## Module project: optimising matrix multiplication

**Goal.** Multiply two n × n matrices of `double` (C = A·B, row-major) and make it fast, measuring each step:

1. the textbook **i-j-k** triple loop (the inner loop strides down a column of B);
2. **i-k-j** order: the inner loop runs along rows of B and C, contiguously;
3. **transposing B** first, so the i-j-k inner loop becomes a dot product of two contiguous rows;
4. **cache blocking**: multiply tiles that fit in cache, with the i-k-j kernel inside;
5. the blocked kernel with a **4×4 register-blocked** micro-kernel (each loaded value is reused 4 times from registers).

Verify each result against the naive one, and report time and GFLOP/s (2n³ floating-point operations).

:::answer Full solution with line-by-line explanation
```cpp fast
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <print>
#include <vector>

using Matrix = std::vector<double>;                 // n*n, row-major

void mul_ijk(const Matrix& A, const Matrix& B, Matrix& C, int n) {
    for (int i = 0; i < n; ++i)
        for (int j = 0; j < n; ++j) {
            double s = 0;
            for (int k = 0; k < n; ++k) s += A[i * n + k] * B[k * n + j];   // B accessed with stride n
            C[i * n + j] = s;
        }
}

void mul_ikj(const Matrix& A, const Matrix& B, Matrix& C, int n) {
    std::ranges::fill(C, 0.0);
    for (int i = 0; i < n; ++i)
        for (int k = 0; k < n; ++k) {
            double a = A[i * n + k];
            for (int j = 0; j < n; ++j) C[i * n + j] += a * B[k * n + j];  // both rows contiguous: vectorises
        }
}

void mul_transposed(const Matrix& A, const Matrix& B, Matrix& C, int n) {
    Matrix Bt(B.size());
    for (int i = 0; i < n; ++i)
        for (int j = 0; j < n; ++j) Bt[j * n + i] = B[i * n + j];
    for (int i = 0; i < n; ++i)
        for (int j = 0; j < n; ++j) {
            const double* a = &A[i * n];
            const double* b = &Bt[j * n];
            double s0 = 0, s1 = 0, s2 = 0, s3 = 0;               // several accumulators: no long dependency chain
            int k = 0;
            for (; k + 4 <= n; k += 4) { s0 += a[k] * b[k]; s1 += a[k + 1] * b[k + 1]; s2 += a[k + 2] * b[k + 2]; s3 += a[k + 3] * b[k + 3]; }
            for (; k < n; ++k) s0 += a[k] * b[k];
            C[i * n + j] = (s0 + s1) + (s2 + s3);
        }
}

void mul_blocked(const Matrix& A, const Matrix& B, Matrix& C, int n, int bs = 64) {
    std::ranges::fill(C, 0.0);
    for (int ii = 0; ii < n; ii += bs)
        for (int kk = 0; kk < n; kk += bs)
            for (int jj = 0; jj < n; jj += bs) {
                int i_end = std::min(ii + bs, n), k_end = std::min(kk + bs, n), j_end = std::min(jj + bs, n);
                for (int i = ii; i < i_end; ++i)
                    for (int k = kk; k < k_end; ++k) {
                        double a = A[i * n + k];
                        double* c = &C[i * n];
                        const double* b = &B[k * n];
                        for (int j = jj; j < j_end; ++j) c[j] += a * b[j];
                    }
            }
}

void mul_blocked_4x4(const Matrix& A, const Matrix& B, Matrix& C, int n, int bs = 64) {
    // assumes n is a multiple of 4 (pad otherwise); each micro-kernel step computes a 4x4 block of C in registers
    std::ranges::fill(C, 0.0);
    for (int ii = 0; ii < n; ii += bs)
        for (int kk = 0; kk < n; kk += bs)
            for (int jj = 0; jj < n; jj += bs) {
                int i_end = std::min(ii + bs, n), k_end = std::min(kk + bs, n), j_end = std::min(jj + bs, n);
                for (int i = ii; i < i_end; i += 4)
                    for (int j = jj; j < j_end; j += 4) {
                        double c[4][4] = {};
                        for (int k = kk; k < k_end; ++k) {
                            double b0 = B[k * n + j], b1 = B[k * n + j + 1], b2 = B[k * n + j + 2], b3 = B[k * n + j + 3];
                            for (int r = 0; r < 4; ++r) {
                                double a = A[(i + r) * n + k];        // each a is used 4 times, each b 4 times
                                c[r][0] += a * b0; c[r][1] += a * b1; c[r][2] += a * b2; c[r][3] += a * b3;
                            }
                        }
                        for (int r = 0; r < 4; ++r)
                            for (int s = 0; s < 4; ++s) C[(i + r) * n + j + s] += c[r][s];
                    }
            }
}

int main() {
    const int n = 512;
    Matrix A(n * n), B(n * n), ref(n * n), C(n * n);
    for (int i = 0; i < n * n; ++i) { A[i] = std::sin(0.001 * i); B[i] = std::cos(0.002 * i); }

    auto bench = [&](const char* name, auto mul) {
        double best = 1e300;
        for (int r = 0; r < 2; ++r) {
            auto t0 = std::chrono::steady_clock::now();
            mul(A, B, C, n);
            best = std::min(best, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
        }
        double err = 0;
        for (int i = 0; i < n * n; ++i) err = std::max(err, std::abs(C[i] - ref[i]));
        std::println("{:<24} {:8.1f} ms  {:6.2f} GFLOP/s  max error {:.1e}", name, best * 1e3, 2.0 * n * n * n / best / 1e9, err);
        return best;
    };
    mul_ijk(A, B, ref, n);                                         // reference result
    double base = bench("i-j-k (textbook)", mul_ijk);
    bench("i-k-j", mul_ikj);
    bench("transposed B", mul_transposed);
    bench("blocked 64", [](auto& a, auto& b, auto& c, int m) { mul_blocked(a, b, c, m); });
    double best = bench("blocked + 4x4 registers", [](auto& a, auto& b, auto& c, int m) { mul_blocked_4x4(a, b, c, m); });
    std::println("speedup over the textbook loop: {:.1f}x", base / best);
}
```

**i-j-k** computes each C(i, j) as a dot product, walking down a column of B: stride n, a new cache line for every multiply-add, and with n = 512 the column accesses also map to the same cache sets (a power-of-two stride), so lines evict each other. It typically runs at about 1 GFLOP/s, a small fraction of what the CPU can do.

**i-k-j** swaps two loops: for each A(i, k), it adds a multiple of row k of B to row i of C. The inner loop is now two contiguous streams and vectorises; typically several times faster, with identical arithmetic.

**Transposing B** costs O(n²) once and turns the inner loop into a dot product of two contiguous rows; the four accumulators break the dependency chain of the sum. Note the max-error column: reordering the additions changes the result slightly (around 10⁻¹³), which is normal.

**Blocking** keeps a 64 × 64 tile of each matrix (3 × 32 KB) in the L2 cache while it is reused 64 times, so main-memory traffic drops by a large factor. That matters more as n grows past the cache size.

**Register blocking** computes a 4 × 4 block of C in 16 local variables (which the compiler keeps in registers): each value of A and B loaded from cache is used four times. This is the idea behind high-performance BLAS kernels, which add explicit SIMD intrinsics, packing of tiles into contiguous buffers, prefetching and multithreading to reach close to the CPU's peak (tens of GFLOP/s per core). In practice, call a tuned library (OpenBLAS, MKL, BLIS, or Eigen) for matrix products, and use these techniques for your own kernels that no library provides.

**Extensions.** Add `-march=native` and `#pragma omp simd` (or `std::experimental::simd`) to the micro-kernel; parallelise the outer tile loop with OpenMP or `std::execution::par` (Module 24); tune the block size for your CPU; compare with OpenBLAS's `cblas_dgemm`.
:::
