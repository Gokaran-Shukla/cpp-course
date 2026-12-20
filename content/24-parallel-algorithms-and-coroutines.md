---
title: Parallel Algorithms and Coroutines
part: Part V · Concurrency and Systems
focus: ★★ Important
time: 8 h
summary: Two higher-level tools for concurrency. Parallel algorithms: execution policies (seq, par, par_unseq, unseq), which algorithms accept them, what your callables must guarantee, reduce and transform_reduce versus accumulate, and the backends (TBB with GCC). Coroutines: functions that suspend and resume; co_yield, co_await and co_return; std::generator (C++23) for lazy sequences, including recursive ones; how coroutines work underneath (the coroutine frame, promise_type, awaitables, coroutine_handle); writing your own generator and task types; where coroutines are used (asynchronous I/O, simulations, parsers). Project: a discrete-event simulation engine in which each simulated process is a coroutine that waits for simulated time to pass, in the style of SimPy.
---

Threads and locks (Module 23) are the low-level machinery. Most code should use higher-level abstractions. This module covers two that C++ provides: **parallel algorithms**, which parallelise the standard algorithms with a single extra argument, and **coroutines**, functions that can pause and resume, which make generators, asynchronous code and simulations read like straight-line code.

## 24.1 Parallel algorithms

Since C++17, most standard algorithms accept an **execution policy** as their first argument:

| Policy | Meaning |
|---|---|
| `std::execution::seq` | sequential, like the ordinary call |
| `std::execution::par` | may run on several threads |
| `std::execution::par_unseq` | may run on several threads **and** vectorise (interleave iterations within a thread) |
| `std::execution::unseq` (C++20) | may vectorise on the calling thread |

```cpp fast
#include <algorithm>
#include <chrono>
#include <cmath>
#include <execution>
#include <numeric>
#include <print>
#include <vector>

int main() {
    std::vector<double> x(5'000'000);
    std::iota(x.begin(), x.end(), 0.0);

    auto time = [](auto f) {
        auto t0 = std::chrono::steady_clock::now();
        auto r = f();
        return std::pair{r, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count()};
    };

    auto [s1, t1] = time([&] {
        return std::transform_reduce(std::execution::seq, x.begin(), x.end(), 0.0, std::plus<>{},
                                     [](double v) { return std::sqrt(v) * std::sin(v); });
    });
    auto [s2, t2] = time([&] {
        return std::transform_reduce(std::execution::par_unseq, x.begin(), x.end(), 0.0, std::plus<>{},
                                     [](double v) { return std::sqrt(v) * std::sin(v); });
    });
    std::println("seq {:.6e} in {:.1f} ms; par_unseq {:.6e} in {:.1f} ms", s1, t1, s2, t2);

    std::vector<double> y(x.size());
    std::transform(std::execution::par, x.begin(), x.end(), y.begin(), [](double v) { return v * v; });
    std::sort(std::execution::par, y.begin(), y.end(), std::greater<>{});
    std::println("largest square {}", y.front());
}
```

About 70 algorithms have parallel overloads: `for_each`, `transform`, `reduce`, `transform_reduce`, `sort`, `stable_sort`, `count_if`, `find_if`, `inclusive_scan`, `exclusive_scan`, `copy_if`, and more. Points to know:

- A policy **permits** parallelism, it doesn't guarantee it, and doesn't choose a thread count for you. With GCC, the parallel versions are implemented with **Intel TBB** (oneTBB): install it and link with `-ltbb`. Without TBB (as in this course's in-browser runner, which disables the backend) the calls run sequentially, which is valid. MSVC has a built-in implementation; NVIDIA's `nvc++ -stdpar` runs them on GPUs.
- Your functions must be **free of data races** with `par` (no unsynchronised shared writes), and for `par_unseq` must also not take locks or do anything else that is unsafe when iterations are interleaved on one thread (no mutexes, no memory allocation in some implementations).
- **`std::reduce`** and **`std::transform_reduce`** may combine elements in any order and grouping, so the operation must be associative and commutative; floating-point sums can therefore differ in the last bits from `std::accumulate`, which is strictly left to right and can't be parallelised.
- If a function throws inside a parallel algorithm, `std::terminate` is called.
- Parallelism pays only for enough work: tens of thousands of elements of cheap work, or fewer of expensive work.

```cpp
#include <algorithm>
#include <atomic>
#include <execution>
#include <mutex>
#include <numeric>
#include <print>
#include <vector>

int main() {
    std::vector<long long> v(100'000);
    std::iota(v.begin(), v.end(), 0LL);

    // WRONG with par: a data race on 'count' (here it happens to run sequentially, but don't rely on it)
    // int count = 0; std::for_each(std::execution::par, v.begin(), v.end(), [&](long long x) { if (x % 3 == 0) ++count; });

    std::atomic<int> count{0};                                   // correct, but contended
    std::for_each(std::execution::par, v.begin(), v.end(), [&](long long x) { if (x % 3 == 0) count.fetch_add(1, std::memory_order_relaxed); });
    auto better = std::count_if(std::execution::par, v.begin(), v.end(), [](long long x) { return x % 3 == 0; });   // best: no sharing at all
    std::println("{} {}", count.load(), better);

    std::vector<long long> prefix(v.size());          // long long: the total exceeds the range of int
    std::inclusive_scan(std::execution::par, v.begin(), v.end(), prefix.begin());   // parallel prefix sums
    std::println("sum of 0..99999 = {}", prefix.back());
}
```

Prefer algorithms that do the combining for you (`count_if`, `reduce`, `transform_reduce`) over `for_each` with shared state.

## 24.2 Coroutines: functions that suspend

A **coroutine** is a function that can **suspend** its execution and be **resumed** later, keeping its local variables. A function becomes a coroutine by using `co_yield`, `co_await` or `co_return`. The simplest use is a **generator**, which produces a sequence lazily, one value per resumption. C++23 provides `std::generator`:

```cpp
#include <generator>
#include <print>
#include <ranges>
#include <utility>

std::generator<long long> fibonacci() {
    long long a = 0, b = 1;
    while (true) {                       // an infinite sequence: values are produced on demand
        co_yield a;                      // hand 'a' to the consumer and suspend here
        a = std::exchange(b, a + b);
    }
}

std::generator<int> primes() {
    for (int n = 2;; ++n) {
        bool prime = true;
        for (int d = 2; d * d <= n; ++d) if (n % d == 0) { prime = false; break; }
        if (prime) co_yield n;
    }
}

int main() {
    for (long long f : fibonacci() | std::views::take(15)) std::print("{} ", f);
    std::println("");
    for (int p : primes() | std::views::drop(100) | std::views::take(5)) std::print("{} ", p);   // the 101st to 105th
    std::println("");
}
```

Each time the loop asks for the next element, the generator **resumes** right after its last `co_yield`, runs until the next `co_yield`, and suspends again. The function's state (`a`, `b`, the loop position) lives in a heap-allocated **coroutine frame** between resumptions. A `std::generator` is an input range, so it composes with views.

Generators shine for traversals that are naturally recursive, because the recursion stays in the generator instead of being turned inside out into an iterator class. `co_yield std::ranges::elements_of(sub)` yields every element of a nested generator:

```cpp
#include <generator>
#include <memory>
#include <print>
#include <ranges>

struct Node {
    int value;
    std::unique_ptr<Node> left, right;
};

std::generator<int> in_order(const Node* n) {
    if (!n) co_return;                                       // co_return ends the coroutine
    co_yield std::ranges::elements_of(in_order(n->left.get()));
    co_yield n->value;
    co_yield std::ranges::elements_of(in_order(n->right.get()));
}

std::unique_ptr<Node> insert(std::unique_ptr<Node> n, int v) {
    if (!n) return std::make_unique<Node>(Node{v, nullptr, nullptr});
    if (v < n->value) n->left = insert(std::move(n->left), v);
    else n->right = insert(std::move(n->right), v);
    return n;
}

int main() {
    std::unique_ptr<Node> root;
    for (int v : {50, 30, 70, 20, 40, 60, 80, 35}) root = insert(std::move(root), v);
    for (int v : in_order(root.get())) std::print("{} ", v);
    std::println("");
    auto big = in_order(root.get()) | std::views::filter([](int v) { return v > 45; });
    for (int v : big) std::print("{} ", v);
    std::println("");
}
```

## 24.3 How coroutines work

The compiler transforms a coroutine into a state machine. The behaviour is controlled by the coroutine's **return type**, which must provide a nested **`promise_type`**:

- When the coroutine is called, the frame is allocated, the promise object constructed, and `promise.get_return_object()` produces the value returned to the caller (the generator, task, …).
- `promise.initial_suspend()` decides whether the body starts immediately or suspends first; `final_suspend()` what happens at the end.
- `co_yield x` calls `promise.yield_value(x)`; `co_return x` calls `promise.return_value(x)` (or `return_void()`); an escaping exception calls `promise.unhandled_exception()`.
- **`co_await expr`** suspends until the *awaitable* `expr` says the coroutine may continue. An awaitable has three functions: `await_ready()` (no need to suspend?), `await_suspend(handle)` (called after suspending, receives a handle to resume later), `await_resume()` (the value of the `co_await` expression).
- `std::coroutine_handle<Promise>` is the non-owning handle used to `resume()` and `destroy()` a coroutine and reach its promise.

Here is a complete minimal generator type, the essence of what `std::generator` provides:

```cpp
#include <coroutine>
#include <exception>
#include <optional>
#include <print>
#include <utility>

template <typename T>
class Generator {
public:
    struct promise_type {
        std::optional<T> current;
        std::exception_ptr error;
        Generator get_return_object() { return Generator{std::coroutine_handle<promise_type>::from_promise(*this)}; }
        std::suspend_always initial_suspend() noexcept { return {}; }     // lazy: start only when asked
        std::suspend_always final_suspend() noexcept { return {}; }       // keep the frame until destroyed
        std::suspend_always yield_value(T v) { current = std::move(v); return {}; }
        void return_void() {}
        void unhandled_exception() { error = std::current_exception(); }
    };

    explicit Generator(std::coroutine_handle<promise_type> h) : h_(h) {}
    Generator(Generator&& o) noexcept : h_(std::exchange(o.h_, {})) {}
    Generator(const Generator&) = delete;
    ~Generator() { if (h_) h_.destroy(); }                 // RAII: frees the coroutine frame

    std::optional<T> next() {                              // resume until the next co_yield (or the end)
        if (!h_ || h_.done()) return std::nullopt;
        h_.promise().current.reset();
        h_.resume();
        if (h_.promise().error) std::rethrow_exception(h_.promise().error);
        if (h_.done()) return std::nullopt;
        return std::move(h_.promise().current);
    }

private:
    std::coroutine_handle<promise_type> h_;
};

Generator<int> countdown(int from) {
    std::println("  (countdown starts)");
    for (int i = from; i > 0; --i) co_yield i;
    std::println("  (countdown ends)");
}

int main() {
    auto g = countdown(3);
    std::println("created; nothing has run yet");
    while (auto v = g.next()) std::println("got {}", *v);
}
```

Run it and watch the interleaving: the body runs only when `next()` resumes it, and each `co_yield` returns control to `main`.

### Awaiting: the basis of asynchronous code

`co_await` lets a coroutine wait for something (a timer, a network reply, another coroutine) **without blocking a thread**: it suspends and gives its handle to whoever will resume it when the result is ready. A single thread can then interleave thousands of waiting coroutines. Libraries build on this: Asio (`co_spawn`, `awaitable<T>`), cppcoro, libunifex, Folly, and C++26's `std::execution`. The project below builds a tiny scheduler to show the mechanism.

:::quiz multi
Which statements about coroutines are true? (Select all that apply.)
- [x] A function becomes a coroutine by using `co_yield`, `co_await` or `co_return`
- [ ] A coroutine runs on a separate thread
- [x] A coroutine's local variables survive while it is suspended, in its coroutine frame
- [x] The behaviour of `co_await x` is defined by the awaitable `x` (await_ready, await_suspend, await_resume)
- [ ] `std::generator` computes all its elements when it is created
> Coroutines are a control-flow mechanism; they run on whatever thread resumes them (often the same one). Their state is stored in a frame (usually heap-allocated, sometimes optimised away). Awaitables define suspension. Generators are lazy: each element is computed when requested.
:::

:::quiz single
Why does `std::reduce(std::execution::par, v.begin(), v.end(), 0.0)` sometimes give a slightly different floating-point result than `std::accumulate(v.begin(), v.end(), 0.0)`?
- [ ] Because parallel execution introduces data races
- [x] Because `reduce` may group and reorder the additions, and floating-point addition isn't associative
- [ ] Because `reduce` uses `float` internally
- [ ] It never does; any difference is a bug in the library
> `accumulate` adds strictly left to right; `reduce` is allowed to combine partial sums in any grouping, which is what makes it parallelisable and vectorisable. Rounding then differs in the last bits. Use it when that's acceptable, or a deterministic scheme when bit-for-bit reproducibility matters.
:::

:::exercise Generators
Using `std::generator` (C++23), write:

- `std::generator<int> collatz(int n)`: yields n, then the Collatz sequence until 1 (inclusive).
- `std::generator<std::pair<int, int>> grid(int rows, int cols)`: yields every `(row, col)` pair in row-major order.
- `std::generator<int> merge_sorted(std::vector<int> a, std::vector<int> b)`: yields the merge of two sorted vectors in sorted order (take the vectors by value, since a coroutine must own the data it uses after suspension).
- `std::generator<std::string> permutations(std::string s)`: yields all permutations of the **distinct** characters of `s` in lexicographic order, recursively, using `std::ranges::elements_of`.

```cpp starter
#include <generator>
#include <string>
#include <utility>
#include <vector>

std::generator<int> collatz(int n) { co_return; }
std::generator<std::pair<int, int>> grid(int rows, int cols) { co_return; }
std::generator<int> merge_sorted(std::vector<int> a, std::vector<int> b) { co_return; }
std::generator<std::string> permutations(std::string s) { co_return; }
```

```cpp solution
#include <algorithm>
#include <generator>
#include <ranges>
#include <string>
#include <utility>
#include <vector>

std::generator<int> collatz(int n) {
    co_yield n;
    while (n != 1) {
        n = (n % 2 == 0) ? n / 2 : 3 * n + 1;
        co_yield n;
    }
}

std::generator<std::pair<int, int>> grid(int rows, int cols) {
    for (int r = 0; r < rows; ++r)
        for (int c = 0; c < cols; ++c) co_yield {r, c};
}

std::generator<int> merge_sorted(std::vector<int> a, std::vector<int> b) {
    std::size_t i = 0, j = 0;
    while (i < a.size() && j < b.size()) {
        if (b[j] < a[i]) { co_yield b[j]; ++j; }
        else { co_yield a[i]; ++i; }
    }
    for (; i < a.size(); ++i) co_yield a[i];
    for (; j < b.size(); ++j) co_yield b[j];
}

std::generator<std::string> permutations(std::string s) {
    std::ranges::sort(s);
    if (s.size() <= 1) { co_yield s; co_return; }
    for (std::size_t i = 0; i < s.size(); ++i) {
        std::string rest = s.substr(0, i) + s.substr(i + 1);
        for (std::string tail : permutations(rest)) co_yield std::string(1, s[i]) + tail;
    }
}
```

```cpp tests
#include <ranges>
#include <string>
#include <utility>
#include <vector>
int main() {
    auto c = collatz(6) | std::ranges::to<std::vector>();
    check_eq("collatz(6)", c, std::vector<int>{6, 3, 10, 5, 16, 8, 4, 2, 1});
    check_eq("collatz(1)", collatz(1) | std::ranges::to<std::vector>(), std::vector<int>{1});
    auto g = grid(2, 3) | std::ranges::to<std::vector>();
    check("grid size and order", g.size() == 6 && g[0] == std::pair{0, 0} && g[3] == std::pair{1, 0} && g[5] == std::pair{1, 2});
    auto m = merge_sorted({1, 4, 9}, {2, 3, 10, 11}) | std::ranges::to<std::vector>();
    check_eq("merge", m, std::vector<int>{1, 2, 3, 4, 9, 10, 11});
    check_eq("merge with empty", merge_sorted({}, {5}) | std::ranges::to<std::vector>(), std::vector<int>{5});
    auto p = permutations("cab") | std::ranges::to<std::vector>();
    check_eq("permutations", p, std::vector<std::string>{"abc", "acb", "bac", "bca", "cab", "cba"});
    check_eq("24 permutations of 4", std::ranges::distance(permutations("abcd")), std::ptrdiff_t{24});
    int taken = 0;
    for (int x : collatz(27)) { (void)x; if (++taken == 5) break; }     // stop early: the frame is destroyed cleanly
    check_eq("early exit", taken, 5);
    return check_done();
}
```

**Line by line.** Each function is an ordinary loop with `co_yield` where a value is produced; the generator machinery turns it into a lazy range. `grid` yields a braced pair, which converts to the generator's value type. `merge_sorted` takes its vectors **by value**: a coroutine's parameters are copied or moved into the coroutine frame, so by-value parameters are safe; reference parameters would dangle if the caller's objects died before the generator was consumed, a classic coroutine pitfall. `permutations` recurses by iterating a nested generator (it could equally use `co_yield std::ranges::elements_of(...)` with a transformed range); sorting first gives lexicographic order. Breaking out of a loop over a generator destroys the generator, which destroys the suspended frame, so nothing leaks (AddressSanitizer would report it).
:::

:::exercise A parallel word count with execution policies
Write two functions using **parallel algorithms** (with `std::execution::par`; they must be correct whether or not they actually run in parallel):

- `std::size_t count_words(const std::vector<std::string>& lines)`: the total number of words (maximal runs of non-space characters) in all lines, with `std::transform_reduce`.
- `std::vector<double> normalise(std::vector<double> v)`: subtract the mean and divide by the maximum absolute deviation (return `v` unchanged if all values are equal), using `std::reduce`, `std::transform_reduce` (with `std::ranges::max` semantics via a lambda) and `std::transform`.

No shared mutable state in any of the lambdas.

```cpp starter
#include <string>
#include <vector>

std::size_t count_words(const std::vector<std::string>& lines) {
    std::size_t total = 0;
    for (const auto& l : lines) total += l.empty() ? 0 : 1;
    return total;
}

std::vector<double> normalise(std::vector<double> v) { return v; }
```

```cpp solution
#include <algorithm>
#include <cmath>
#include <execution>
#include <functional>
#include <numeric>
#include <string>
#include <vector>

std::size_t words_in(const std::string& line) {
    std::size_t n = 0;
    bool in_word = false;
    for (char c : line) {
        bool space = (c == ' ' || c == '\t');
        if (!space && !in_word) ++n;
        in_word = !space;
    }
    return n;
}

std::size_t count_words(const std::vector<std::string>& lines) {
    return std::transform_reduce(std::execution::par, lines.begin(), lines.end(), std::size_t{0},
                                 std::plus<>{}, words_in);
}

std::vector<double> normalise(std::vector<double> v) {
    if (v.empty()) return v;
    double mean = std::reduce(std::execution::par, v.begin(), v.end(), 0.0) / static_cast<double>(v.size());
    double max_dev = std::transform_reduce(std::execution::par, v.begin(), v.end(), 0.0,
                                           [](double a, double b) { return std::max(a, b); },   // associative, commutative
                                           [mean](double x) { return std::abs(x - mean); });
    if (max_dev == 0.0) return v;
    std::transform(std::execution::par, v.begin(), v.end(), v.begin(),
                   [mean, max_dev](double x) { return (x - mean) / max_dev; });
    return v;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    std::vector<std::string> lines{"the quick  brown fox", "", "  jumps over", "the\tlazy dog "};
    check_eq("word count", count_words(lines), std::size_t{9});
    std::vector<std::string> many(10'000, "a b c");
    check_eq("many lines", count_words(many), std::size_t{30'000});
    check_close("normalise", normalise({1, 2, 3, 4, 5}), std::vector<double>{-1, -0.5, 0, 0.5, 1}, 1e-12);
    check_close("constant unchanged", normalise({7, 7}), std::vector<double>{7, 7}, 0.0);
    check_eq("empty", normalise({}).size(), std::size_t{0});
    return check_done();
}
```

**Line by line.** `transform_reduce` maps each line to its word count (independently, so in parallel) and adds the counts with `std::plus`, which is associative and commutative as `reduce` requires; no counter is shared. `words_in` counts transitions from space to non-space. In `normalise`, the mean is a parallel `reduce`, and the maximum absolute deviation a `transform_reduce` whose combining operation is `max` (associative and commutative, with 0 as a valid identity for absolute values). The final `transform` writes each element only from its own input, so it is race-free. Captures are by value (`mean`, `max_dev`), so the lambdas share nothing mutable. The results don't depend on how the work is split, which is exactly the property parallel algorithms need.
:::

## Challenge questions

**1.** Why must a coroutine be careful with reference parameters, and with `std::string_view` and lambda captures, even more than ordinary functions?

:::answer Answer
An ordinary function finishes before its caller continues, so references to the caller's objects stay valid for the whole call. A coroutine can be suspended and resumed long after the call expression has finished: references, views and captured references refer to objects that may be destroyed by then (temporaries die at the end of the full expression that created the coroutine). Parameters are copied into the frame, so pass by value anything the coroutine uses after its first suspension. A lambda that is itself a coroutine is particularly treacherous: its captures live in the lambda object, not in the frame, so if the lambda object dies first, the captures dangle.
:::

**2.** A team replaces `std::accumulate` with `std::reduce(std::execution::par, …)` for a sum of floating-point numbers and finds that the results differ slightly between runs on different machines. Is that a bug?

:::answer Answer
Not a bug in the library: `reduce` is allowed to group and order the additions arbitrarily (that is what makes parallel and vectorised execution possible), and floating-point addition isn't associative, so different groupings give results that differ by rounding errors. Different thread counts or chunk sizes produce different groupings. If bit-for-bit reproducibility matters (regression tests, some scientific workflows), use a fixed, deterministic partition (sum fixed-size blocks in parallel, then sum the block results in order), compensated summation, or higher precision for the accumulation.
:::

**3.** When are coroutines preferable to threads for concurrency, and when not?

:::answer Answer
Coroutines are cheap (a small heap frame, no kernel stack, switching costs about as much as a function call) and switch only at explicit `co_await`/`co_yield` points, so thousands or millions of them can model concurrent activities (network connections, simulated processes, game entities) on a few threads with little locking. They are ideal for I/O-bound and event-driven work. They don't provide parallelism by themselves: CPU-bound work on several cores still needs threads (possibly running coroutines). They also can't preempt a long computation, which blocks every other coroutine on that thread. Combining them, as in a thread pool that runs coroutines, gives both.
:::

## Module project: a discrete-event simulation engine

**Goal.** In a **discrete-event simulation**, the state changes only at event times, and the simulation jumps from one event to the next. Simulation libraries such as SimPy let you write each simulated *process* as a sequential story ("arrive, wait for a free pump, refuel for 3 minutes, leave"), with waits expressed as suspensions. Build this with C++20 coroutines:

- a `Process` coroutine type (eagerly started, suspending at `co_await`);
- a `Simulation` with a simulated clock and a priority queue of `(time, sequence, coroutine_handle)` events; `run(until)` pops events in time order and resumes them;
- awaitables `sim.delay(dt)` (resume after `dt` simulated time units) and a `Resource` with `capacity` slots: `co_await pump.acquire()` waits until a slot is free (FIFO), `pump.release()` frees it;
- a petrol-station model: cars arrive at random intervals, queue for one of 2 pumps, refuel for a random time and leave; record waiting times and pump utilisation.

:::answer Full solution with line-by-line explanation
```cpp
#include <coroutine>
#include <cstdint>
#include <deque>
#include <format>
#include <print>
#include <queue>
#include <random>
#include <string>
#include <vector>

struct Process {                                      // fire-and-forget coroutine owned by the simulation
    struct promise_type {
        Process get_return_object() { return {}; }
        std::suspend_never initial_suspend() noexcept { return {}; }   // start running immediately
        std::suspend_never final_suspend() noexcept { return {}; }     // frame destroyed when finished
        void return_void() {}
        void unhandled_exception() { std::terminate(); }
    };
};

class Simulation {
public:
    Simulation() = default;
    Simulation(const Simulation&) = delete;
    Simulation& operator=(const Simulation&) = delete;
    ~Simulation() {                                   // destroy processes still waiting for an event
        while (!events_.empty()) { events_.top().handle.destroy(); events_.pop(); }
    }
    double now() const { return now_; }

    void schedule(double t, std::coroutine_handle<> h) { events_.push({t, seq_++, h}); }

    struct Delay {                                    // awaitable: resume after dt simulated time
        Simulation& sim;
        double dt;
        bool await_ready() const noexcept { return dt <= 0; }
        void await_suspend(std::coroutine_handle<> h) { sim.schedule(sim.now_ + dt, h); }
        void await_resume() const noexcept {}
    };
    Delay delay(double dt) { return {*this, dt}; }

    void run(double until) {
        while (!events_.empty() && events_.top().time <= until) {
            Event e = events_.top();
            events_.pop();
            now_ = e.time;
            e.handle.resume();                        // runs the process until its next co_await
        }
        now_ = until;
    }

private:
    struct Event {
        double time;
        std::uint64_t seq;                            // tie-breaker: FIFO among simultaneous events
        std::coroutine_handle<> handle;
        bool operator>(const Event& o) const { return time != o.time ? time > o.time : seq > o.seq; }
    };
    std::priority_queue<Event, std::vector<Event>, std::greater<>> events_;
    double now_ = 0.0;
    std::uint64_t seq_ = 0;
};

class Resource {
public:
    Resource(Simulation& sim, int capacity) : sim_(sim), free_(capacity), capacity_(capacity) {}
    Resource(const Resource&) = delete;
    Resource& operator=(const Resource&) = delete;
    ~Resource() { for (auto h : waiting_) h.destroy(); }   // destroy processes still queued here

    struct Acquire {
        Resource& r;
        bool await_ready() {                          // a free slot and nobody queued: take it at once
            if (r.free_ > 0 && r.waiting_.empty()) { r.take(); return true; }
            return false;
        }
        void await_suspend(std::coroutine_handle<> h) { r.waiting_.push_back(h); }
        void await_resume() const noexcept {}
    };
    Acquire acquire() { return {*this}; }

    void release() {
        if (!waiting_.empty()) {                      // hand the slot directly to the first waiter
            auto h = waiting_.front();
            waiting_.pop_front();
            sim_.schedule(sim_.now(), h);             // resume it at the current time, via the event queue
        } else {
            account();
            ++free_;
        }
    }
    double utilisation(double horizon) { account(); return busy_time_ / (capacity_ * horizon); }

private:
    void take() { account(); --free_; }
    void account() {                                  // integrate the number of busy slots over time
        busy_time_ += (capacity_ - free_) * (sim_.now() - last_);
        last_ = sim_.now();
    }
    Simulation& sim_;
    int free_, capacity_;
    std::deque<std::coroutine_handle<>> waiting_;
    double busy_time_ = 0.0, last_ = 0.0;
};

struct Stats {
    std::vector<double> waits;
    int served = 0;
};

Process car(Simulation& sim, Resource& pumps, Stats& stats, int id, double refuel_time, bool verbose) {
    double arrived = sim.now();
    if (verbose) std::println("{:7.2f}  car {:2} arrives", sim.now(), id);
    co_await pumps.acquire();                         // wait for a free pump (FIFO)
    double waited = sim.now() - arrived;
    stats.waits.push_back(waited);
    if (verbose) std::println("{:7.2f}  car {:2} starts refuelling (waited {:.2f})", sim.now(), id, waited);
    co_await sim.delay(refuel_time);                  // simulated time passes
    pumps.release();
    ++stats.served;
    if (verbose) std::println("{:7.2f}  car {:2} leaves", sim.now(), id);
}

Process arrivals(Simulation& sim, Resource& pumps, Stats& stats, std::mt19937_64& rng, double mean_gap,
                 double mean_service, int verbose_count) {
    std::exponential_distribution<double> gap(1.0 / mean_gap);
    std::exponential_distribution<double> service(1.0 / mean_service);
    for (int id = 1;; ++id) {
        co_await sim.delay(gap(rng));                 // Poisson arrivals
        car(sim, pumps, stats, id, service(rng), id <= verbose_count);
    }
}

int main() {
    // a short, verbose run
    {
        Simulation sim;
        Resource pumps(sim, 2);
        Stats stats;
        std::mt19937_64 rng(2026);
        arrivals(sim, pumps, stats, rng, 2.0, 3.5, 8);
        sim.run(16.0);
    }

    // long runs: average waiting time against the arrival rate
    std::println("\n mean gap   served   mean wait   max wait   pump utilisation");
    for (double gap : {4.0, 2.5, 2.0, 1.85}) {
        Simulation sim;
        Resource pumps(sim, 2);
        Stats stats;
        std::mt19937_64 rng(42);
        arrivals(sim, pumps, stats, rng, gap, 3.5, 0);
        const double horizon = 50'000.0;
        sim.run(horizon);
        double mean = 0, mx = 0;
        for (double w : stats.waits) { mean += w; mx = std::max(mx, w); }
        mean /= static_cast<double>(stats.waits.size());
        std::println("{:9.2f} {:8} {:11.2f} {:10.1f} {:16.1f}%", gap, stats.served, mean, mx, 100 * pumps.utilisation(horizon));
    }
}
```

**Processes as coroutines.** `car` reads like the story it models: arrive, wait for a pump, refuel, leave. Each `co_await` suspends the car and hands its coroutine handle to something that will resume it later: the event queue (for `delay`) or the pump's FIFO queue (for `acquire`). `Process` starts immediately (`suspend_never` initially) and frees its frame when it finishes; the simulation owns the suspended processes only through their handles in the queues. When the simulation ends, some processes are still suspended (the arrival process never finishes, and some cars are mid-refuel or queued). Every suspended process is in exactly one place, the event queue or a resource's waiting list, so the destructors of `Simulation` and `Resource` destroy those handles, freeing their frames; LeakSanitizer confirms nothing leaks.

**The engine.** The event queue is a min-heap ordered by time, with a sequence number to keep simultaneous events in FIFO order, which makes runs deterministic. `run` repeatedly takes the earliest event, advances the clock to it and resumes the coroutine, which runs until its next `co_await` schedules a new event. No threads are involved: everything runs on one thread, and thousands of simulated cars cost only their small frames.

**The resource.** `acquire` completes immediately if a pump is free and no one is waiting (`await_ready` returns true, so there's no suspension at all); otherwise the car joins the FIFO. `release` hands the slot directly to the first waiter (scheduling it at the current time), which keeps the queue fair. Busy time is integrated each time the number of busy pumps changes, giving the utilisation.

**Results.** The verbose run shows cars arriving, waiting and leaving with their simulated timestamps. The long runs show classic queueing behaviour (an M/M/2 queue): as the arrival rate approaches the service capacity (2 pumps / 3.5 min = 0.57 cars per minute, i.e. a mean gap of 1.75), utilisation approaches 100 % and the mean waiting time explodes: 0.8 minutes at a 4-minute gap, 3.4 at 2.5, 11.4 at 2.0 and 33 at 1.85. Queueing theory gives the exact mean wait for this M/M/2 queue, W_q = 2ρ³ / (λ(1 − ρ²)) with ρ = λ/(2μ): 0.83 minutes for a 4-minute gap and 11.4 minutes for a 2-minute gap, matching the simulation within statistical error.

**Extensions.** Add reneging (a car leaves if it waits more than 10 minutes, using a timeout that races the acquire); model a shop where some cars also buy snacks (a second resource); track queue length over time; let processes return values with a `Task<T>` coroutine type that other processes can `co_await`; compare the measured mean wait with Erlang's C formula.
:::
