---
title: Concurrency
part: Part V · Concurrency and Systems
focus: ★★★ Core
time: 10 h
summary: Using all the cores, correctly. Threads with std::thread and std::jthread (with cooperative cancellation through stop tokens); data races and why they are undefined behaviour, found with ThreadSanitizer; mutexes, lock_guard, unique_lock and scoped_lock, deadlock and how to avoid it; condition variables and the producer-consumer pattern; atomics and the memory model (sequential consistency, acquire-release, relaxed); false sharing; futures, promises, std::async and packaged tasks; C++20 latches, barriers and semaphores; call_once and thread_local. Project: a thread pool with futures, used for a parallel Monte Carlo simulation and a parallel reduction.
---

Every modern processor has several cores, and a single-threaded program uses one of them. **Concurrency** lets a program do several things at once: compute on all cores, keep a user interface responsive while working, or serve many network clients. It is also the easiest way to write bugs that appear once in a million runs. C++11 gave the language a formal **memory model** and a threading library; this module teaches how to use them correctly, and how to let tools find the mistakes.

The in-browser runner gives each program a couple of cores, so the speedups you'll see there are modest; the correctness lessons are the same everywhere. Examples marked with ThreadSanitizer use `-fsanitize=thread`; TSan can't run on the Compiler Explorer servers (their memory layout is incompatible with it), so in the browser those examples run without it and show the command to see the race report on your own machine, where it works out of the box.

## 23.1 Threads

```cpp
#include <print>
#include <thread>
#include <vector>

void work(int id, int n) {
    long long s = 0;
    for (int i = 0; i < n; ++i) s += i % (id + 2);
    std::println("thread {} done: {}", id, s);     // std::println writes each line atomically
}

int main() {
    std::println("hardware threads: {}", std::thread::hardware_concurrency());
    std::vector<std::thread> threads;
    for (int id = 0; id < 4; ++id) threads.emplace_back(work, id, 1'000'000);   // starts running immediately
    for (auto& t : threads) t.join();              // wait for each to finish
    std::println("all done");
}
```

- `std::thread t(f, args...)` starts running `f(args...)` on a new thread. Arguments are **copied** into the thread (use `std::ref(x)` to pass a reference, and make sure `x` outlives the thread).
- Every `std::thread` must be **joined** (wait for it) or **detached** (let it run independently) before it is destroyed; destroying a joinable thread calls `std::terminate`. Detached threads are rarely a good idea: nothing waits for them, and they may still run while `main` returns and globals are destroyed.
- The output order of the threads varies from run to run: that is concurrency.

### std::jthread and cooperative cancellation

**`std::jthread`** (C++20) joins automatically in its destructor (RAII, Module 7), and supports **cancellation** through a `std::stop_token`: the thread function checks the token periodically and returns when a stop is requested. Prefer it over `std::thread`.

```cpp
#include <chrono>
#include <print>
#include <thread>

int main() {
    using namespace std::chrono_literals;
    std::jthread worker([](std::stop_token stop) {        // the token is passed automatically
        int ticks = 0;
        while (!stop.stop_requested()) {
            ++ticks;
            std::this_thread::sleep_for(10ms);
        }
        std::println("worker stopping after {} ticks", ticks);
    });
    std::this_thread::sleep_for(55ms);
    worker.request_stop();                                // ask it to finish
}                                                         // ~jthread: request_stop (if not done) and join
```

## 23.2 Data races

A **data race** happens when two threads access the same memory location without synchronisation and at least one of them writes. A data race is **undefined behaviour**: not merely "a wrong total" but anything at all, because the compiler optimises each thread as if no other thread could touch its data. The classic example:

```cpp error tsan
#include <print>
#include <thread>

int counter = 0;

int main() {
    auto add = [] { for (int i = 0; i < 100'000; ++i) ++counter; };   // read, add, write: not atomic
    std::thread a(add), b(add);
    a.join();
    b.join();
    std::println("counter = {} (expected 200000)", counter);
}
```

`++counter` is a read, an add and a write; two threads interleave them and lose updates, so the total is usually less than 200 000. **ThreadSanitizer** (`g++ -g -fsanitize=thread`, on your own machine) reports the race with both threads' stack traces, even on runs where the total happens to be right. Run multithreaded tests under TSan regularly: races are the hardest bugs to reproduce otherwise.

There are three cures: **don't share** (give each thread its own data and combine at the end; the best option), **protect** shared data with a mutex, or use **atomic** operations.

## 23.3 Mutexes and locks

A **mutex** (mutual exclusion) lets only one thread at a time execute a *critical section*. Always lock with an RAII guard, so the mutex is released on every path out, including exceptions:

```cpp
#include <mutex>
#include <print>
#include <thread>
#include <vector>

class Account {
public:
    void deposit(long long amount) {
        std::lock_guard lock(m_);             // locks now, unlocks at the end of the scope
        balance_ += amount;
    }
    long long balance() const {
        std::lock_guard lock(m_);
        return balance_;
    }
private:
    mutable std::mutex m_;                    // mutable: lockable in const member functions
    long long balance_ = 0;
};

int main() {
    Account acc;
    std::vector<std::jthread> ts;
    for (int t = 0; t < 4; ++t) ts.emplace_back([&] { for (int i = 0; i < 25'000; ++i) acc.deposit(1); });
    ts.clear();                               // join all (jthread destructors)
    std::println("balance = {} (expected 100000)", acc.balance());
}
```

Guidelines: keep critical sections **short** (no I/O or long computations while holding a lock); make the mutex a member next to the data it protects, and never hand out references to protected data; and lock in a **consistent order**.

### Deadlock

Two threads each holding one mutex and waiting for the other's wait forever: a **deadlock**. The classic case is a transfer between two accounts, where one thread transfers A→B and another B→A. **`std::scoped_lock`** locks several mutexes at once using a deadlock-avoidance algorithm:

```cpp
#include <mutex>
#include <print>
#include <thread>

struct Account {
    std::mutex m;
    long long balance = 1000;
};

void transfer(Account& from, Account& to, long long amount) {
    std::scoped_lock lock(from.m, to.m);           // locks both without deadlock, whatever the order
    from.balance -= amount;
    to.balance += amount;
}

int main() {
    Account a, b;
    std::jthread t1([&] { for (int i = 0; i < 10'000; ++i) transfer(a, b, 1); });
    std::jthread t2([&] { for (int i = 0; i < 10'000; ++i) transfer(b, a, 1); });
    t1.join(); t2.join();
    std::println("a = {}, b = {}, total = {}", a.balance, b.balance, a.balance + b.balance);
}
```

`std::unique_lock` is a more flexible guard (it can be unlocked and relocked, moved, or created without locking); it's required by condition variables. `std::shared_mutex` with `std::shared_lock` allows many simultaneous readers or one writer.

## 23.4 Condition variables

A **condition variable** lets a thread sleep until another thread signals that something has changed, without busy-waiting. The canonical use is a **producer–consumer queue**:

```cpp
#include <condition_variable>
#include <mutex>
#include <optional>
#include <print>
#include <queue>
#include <thread>

template <typename T>
class BlockingQueue {
public:
    void push(T x) {
        {
            std::lock_guard lock(m_);
            q_.push(std::move(x));
        }
        cv_.notify_one();                                 // wake one waiting consumer
    }
    std::optional<T> pop() {                              // blocks until an item arrives or the queue closes
        std::unique_lock lock(m_);
        cv_.wait(lock, [&] { return !q_.empty() || closed_; });   // re-checks the condition after every wake-up
        if (q_.empty()) return std::nullopt;
        T x = std::move(q_.front());
        q_.pop();
        return x;
    }
    void close() {
        { std::lock_guard lock(m_); closed_ = true; }
        cv_.notify_all();
    }
private:
    std::mutex m_;
    std::condition_variable cv_;
    std::queue<T> q_;
    bool closed_ = false;
};

int main() {
    BlockingQueue<int> jobs;
    long long total = 0;
    std::jthread consumer([&] {
        while (auto job = jobs.pop()) total += *job;      // ends when the queue is closed and drained
    });
    for (int i = 1; i <= 1000; ++i) jobs.push(i);
    jobs.close();
    consumer.join();
    std::println("consumed sum = {} (expected 500500)", total);
}
```

`wait(lock, predicate)` atomically releases the lock and sleeps, then relocks and re-checks the predicate whenever it wakes. Always wait with a predicate: wake-ups can be **spurious**, and a notification sent before the consumer started waiting would otherwise be lost.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] A data race on an `int` is undefined behaviour, not just an unpredictable value
- [ ] Two threads that only *read* the same variable need a mutex
- [x] `std::scoped_lock` can lock several mutexes without risking a lock-order deadlock
- [x] `condition_variable::wait` should be given a predicate, because of spurious wake-ups
- [ ] Destroying a `std::thread` that hasn't been joined or detached is harmless
> A race requires at least one write; concurrent reads are fine. Data races are UB because the compiler assumes them away. `scoped_lock` uses a deadlock-avoidance algorithm for multiple mutexes. Waiting must re-check the condition. A joinable `std::thread` calls `std::terminate` in its destructor; `std::jthread` joins instead.
:::

## 23.5 Atomics and the memory model

**`std::atomic<T>`** makes individual operations on a variable indivisible and visible to other threads, without a mutex:

```cpp
#include <atomic>
#include <print>
#include <thread>
#include <vector>

int main() {
    std::atomic<long long> counter{0};
    std::vector<std::jthread> ts;
    for (int t = 0; t < 4; ++t)
        ts.emplace_back([&] { for (int i = 0; i < 100'000; ++i) counter.fetch_add(1, std::memory_order_relaxed); });
    ts.clear();
    std::println("counter = {} (expected 400000)", counter.load());

    std::atomic<int> max_seen{0};
    auto update_max = [&](int v) {                        // compare-and-swap loop: lock-free maximum
        int cur = max_seen.load();
        while (v > cur && !max_seen.compare_exchange_weak(cur, v)) {}   // on failure cur is reloaded
    };
    std::jthread a([&] { for (int i = 0; i < 1000; ++i) update_max(i * 3 % 997); });
    std::jthread b([&] { for (int i = 0; i < 1000; ++i) update_max(i * 7 % 991); });
    a.join(); b.join();
    std::println("max = {}", max_seen.load());
}
```

Atomic operations take a **memory order**, which controls how *other* memory operations may be reordered around them:

| Order | Guarantee | Use |
|---|---|---|
| `memory_order_seq_cst` (default) | a single global order of all seq_cst operations; easiest to reason about | the default; use unless measured to matter |
| `memory_order_release` (store) + `memory_order_acquire` (load) | everything written before the release store is visible after the acquire load that reads it | publishing data to another thread (flags, lock-free queues) |
| `memory_order_relaxed` | atomicity only, no ordering of other data | counters and statistics |

```cpp
#include <atomic>
#include <print>
#include <string>
#include <thread>

std::string message;                       // ordinary data
std::atomic<bool> ready{false};

int main() {
    std::jthread producer([] {
        message = "results computed";      // 1. write the data
        ready.store(true, std::memory_order_release);   // 2. publish: earlier writes can't move after this
    });
    std::jthread consumer([] {
        while (!ready.load(std::memory_order_acquire)) {}   // 3. wait for the flag
        std::println("got: {}", message);  // 4. guaranteed to see the write from step 1
    });
}
```

The acquire load that sees `true` *synchronises with* the release store, so the write to `message` **happens before** the read. With `relaxed` on both, the consumer could see the flag and still read an empty string. Lock-free programming beyond counters and flags is hard to get right; prefer mutexes and higher-level tools unless profiling proves a lock is the bottleneck.

### False sharing

Two threads writing **different** variables that happen to share a **cache line** slow each other down dramatically, because the cores keep stealing the line from each other. Give per-thread data its own line:

```cpp fast
#include <chrono>
#include <cstddef>
#include <new>
#include <print>
#include <thread>
#include <vector>

struct Packed { long long value = 0; };                        // 8 bytes: neighbours share a line
struct alignas(64) Padded { long long value = 0; };             // one cache line each

template <typename Slot>
double run(int threads) {
    std::vector<Slot> slots(threads);
    auto t0 = std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> ts;
        for (int t = 0; t < threads; ++t)
            ts.emplace_back([&, t] {
                for (int i = 0; i < 20'000'000; ++i) {
                    slots[t].value += i;
                    asm volatile("" : : "r"(slots[t].value) : "memory");   // keep each store
                }
            });
    }
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

int main() {
    int n = std::max(2u, std::thread::hardware_concurrency());
    std::println("{} threads: shared cache lines {:.0f} ms, padded {:.0f} ms", n, run<Packed>(n), run<Padded>(n));
}
```

When the threads run on different physical cores, the packed version is typically several times slower. (On a shared machine whose two hardware threads are hyperthreads of one core, which share the same L1 cache, the effect may not show at all; try it on your own machine.) C++17 names the line size `std::hardware_destructive_interference_size` (64 on x86).

## 23.6 Futures, async and tasks

For "run this and give me the result later", use **futures**: a `std::future<T>` will hold a value (or an exception) produced by another thread.

```cpp
#include <cmath>
#include <future>
#include <numeric>
#include <print>
#include <stdexcept>
#include <thread>
#include <vector>

double partial_sum(const std::vector<double>& v, std::size_t begin, std::size_t end) {
    return std::accumulate(v.begin() + begin, v.begin() + end, 0.0);
}

int main() {
    std::vector<double> v(4'000'000);
    for (std::size_t i = 0; i < v.size(); ++i) v[i] = 1.0 / static_cast<double>((i + 1) * (i + 1));

    auto half = v.size() / 2;
    std::future<double> first = std::async(std::launch::async, partial_sum, std::cref(v), 0, half);   // another thread
    double second = partial_sum(v, half, v.size());                                                    // this thread
    double total = first.get() + second;                     // get() waits for the result
    std::println("sum 1/n^2 = {:.12f}, pi^2/6 = {:.12f}", total, M_PI * M_PI / 6);

    auto failing = std::async(std::launch::async, [] { throw std::runtime_error("worker failed"); return 0; });
    try {
        failing.get();                                       // the exception is re-thrown here
    } catch (const std::exception& e) {
        std::println("caught from the other thread: {}", e.what());
    }

    std::promise<int> promise;                               // the writing end of a future
    std::future<int> answer = promise.get_future();
    std::jthread t([&] { promise.set_value(42); });
    std::println("answer = {}", answer.get());
}
```

- `std::async(std::launch::async, f, args...)` runs `f` on a new thread and returns its future. (Without `launch::async`, the implementation may defer the call until `get()`.) A future returned by `std::async` **blocks in its destructor** until the task finishes.
- `std::promise<T>` is the explicit "write end"; `std::packaged_task<R(Args...)>` wraps a callable so that calling it fulfils a future, which is how thread pools return results (see the project).
- Exceptions thrown by the task are stored and re-thrown by `get()`.

## 23.7 Latches, barriers, semaphores and once

C++20 added classic synchronisation primitives:

```cpp
#include <barrier>
#include <latch>
#include <mutex>
#include <print>
#include <semaphore>
#include <thread>
#include <vector>

int main() {
    const int n = 3;
    std::latch all_ready(n);                         // one-shot countdown
    std::barrier step_done(n, []() noexcept { std::println("-- all threads finished a step --"); });
    std::counting_semaphore<2> slots(2);             // at most 2 threads inside at once
    std::once_flag init_flag;
    thread_local int calls = 0;                      // one variable per thread

    std::vector<std::jthread> ts;
    for (int id = 0; id < n; ++id) {
        ts.emplace_back([&, id] {
            std::call_once(init_flag, [] { std::println("initialised exactly once"); });
            all_ready.arrive_and_wait();             // wait until every thread has arrived
            for (int step = 0; step < 2; ++step) {
                slots.acquire();                     // limited resource
                ++calls;
                slots.release();
                step_done.arrive_and_wait();         // everyone finishes step k before step k+1
            }
            std::println("thread {} made {} calls", id, calls);
        });
    }
}
```

A **latch** counts down once (start everything together, or wait for N tasks); a **barrier** is reusable and can run a completion function at each phase, the structure of iterative parallel simulations; a **semaphore** limits concurrent access to a resource. `std::call_once` runs an initialisation exactly once even if many threads race to it (function-local statics already have this guarantee). `thread_local` gives each thread its own copy of a variable.

:::quiz single
A thread sets `data = 42;` and then `ready.store(true, std::memory_order_relaxed);`; another thread loops until `ready.load(std::memory_order_relaxed)` is true and then reads `data`. Is the reader guaranteed to see 42?
- [ ] Yes, because `ready` is atomic
- [x] No: relaxed operations don't order the surrounding memory accesses; use release on the store and acquire on the load
- [ ] Yes, on every platform C++ supports
- [ ] No, because `bool` can't be atomic
> Relaxed atomics guarantee only atomicity of `ready` itself. To make the write to `data` visible after the flag is seen, the store must be a release and the load an acquire (or both `seq_cst`, the default). On x86 it often "works" anyway, but the compiler may still reorder, and on ARM the hardware reorders too.
:::

:::exercise A parallel sum without races
Write `double parallel_sum(const std::vector<double>& v, int threads)` that splits `v` into `threads` contiguous chunks (as equal as possible; the last ones may be one element shorter), sums each chunk on its own `std::jthread` into its **own slot** of a results vector, and adds the partial sums at the end. It must be correct for any `threads >= 1`, including more threads than elements. Then write `std::vector<int> parallel_histogram(const std::vector<int>& data, int bins, int threads)` counting values in `[0, bins)` (ignore others), where each thread fills a private histogram and the results are merged.

```cpp starter
#include <thread>
#include <vector>

double parallel_sum(const std::vector<double>& v, int threads) {
    double total = 0.0;
    std::vector<std::jthread> ts;
    for (int t = 0; t < threads; ++t)
        ts.emplace_back([&, t] { for (std::size_t i = t; i < v.size(); i += threads) total += v[i]; });
    return total;
}

std::vector<int> parallel_histogram(const std::vector<int>& data, int bins, int threads) {
    return std::vector<int>(bins, 0);
}
```

```cpp solution
#include <algorithm>
#include <thread>
#include <vector>

double parallel_sum(const std::vector<double>& v, int threads) {
    std::vector<double> partial(threads, 0.0);
    std::size_t n = v.size(), chunk = n / threads, extra = n % threads;
    {
        std::vector<std::jthread> ts;
        std::size_t begin = 0;
        for (int t = 0; t < threads; ++t) {
            std::size_t len = chunk + (static_cast<std::size_t>(t) < extra ? 1 : 0);
            std::size_t end = begin + len;
            ts.emplace_back([&v, &partial, t, begin, end] {
                double s = 0.0;                                    // accumulate locally ...
                for (std::size_t i = begin; i < end; ++i) s += v[i];
                partial[t] = s;                                     // ... and write once
            });
            begin = end;
        }
    }                                                               // all threads joined here
    double total = 0.0;
    for (double p : partial) total += p;
    return total;
}

std::vector<int> parallel_histogram(const std::vector<int>& data, int bins, int threads) {
    std::vector<std::vector<int>> local(threads, std::vector<int>(bins, 0));
    {
        std::vector<std::jthread> ts;
        for (int t = 0; t < threads; ++t)
            ts.emplace_back([&, t] {
                for (std::size_t i = t; i < data.size(); i += threads) {
                    int x = data[i];
                    if (x >= 0 && x < bins) ++local[t][x];         // private histogram: no sharing
                }
            });
    }
    std::vector<int> result(bins, 0);
    for (const auto& h : local)
        for (int b = 0; b < bins; ++b) result[b] += h[b];
    return result;
}
```

```cpp tests
#include <numeric>
#include <vector>
int main() {
    std::vector<double> v(100'001);
    std::iota(v.begin(), v.end(), 0.0);
    for (int threads : {1, 2, 3, 7}) check_close(std::format("sum with {} threads", threads), parallel_sum(v, threads), 5000050000.0, 1e-3);
    check_close("more threads than elements", parallel_sum({1.0, 2.0}, 5), 3.0, 0.0);
    check_close("empty", parallel_sum({}, 3), 0.0, 0.0);
    std::vector<int> data;
    for (int i = 0; i < 10'000; ++i) data.push_back(i % 13 - 1);         // values -1 .. 11
    auto h = parallel_histogram(data, 10, 4);
    check_eq("bin 0", h[0], 770);
    check_eq("bin 9", h[9], 769);
    check_eq("total counted (values 0..9 only)", std::accumulate(h.begin(), h.end(), 0), 7692);
    return check_done();
}
```

**Line by line.** The starter shares one `total` among all threads (a data race, which the sanitizers flag), and also returns before the threads have joined, reading `total` while they still write it. In the solution each thread accumulates into a **local** variable and writes its own slot of `partial` once, so no memory location is written by two threads; the inner block ends before `partial` is read, and destroying the `jthread`s joins them. The chunk lengths distribute the remainder `n % threads` over the first chunks, so sizes differ by at most one and empty chunks are handled naturally. The histogram gives each thread a private `std::vector<int>` and merges after joining: no locks or atomics needed at all, the fastest and simplest kind of parallelism.
:::

:::exercise A thread-safe bounded buffer
Write `class BoundedBuffer` holding at most `capacity` `int`s, safe for any number of producers and consumers:

- `void push(int x)`: blocks while the buffer is full;
- `int pop()`: blocks while the buffer is empty;
- `std::size_t size() const`.

Use one `std::mutex` and **two** condition variables (`not_full`, `not_empty`) with predicate waits. The test runs 3 producers and 3 consumers through a buffer of capacity 4 and checks that every value is consumed exactly once.

```cpp starter
#include <cstddef>
#include <deque>

class BoundedBuffer {
public:
    explicit BoundedBuffer(std::size_t capacity) : capacity_(capacity) {}
    void push(int x) { q_.push_back(x); }
    int pop() { int x = q_.front(); q_.pop_front(); return x; }
    std::size_t size() const { return q_.size(); }
private:
    std::size_t capacity_;
    std::deque<int> q_;
};
```

```cpp solution
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <mutex>

class BoundedBuffer {
public:
    explicit BoundedBuffer(std::size_t capacity) : capacity_(capacity) {}

    void push(int x) {
        std::unique_lock lock(m_);
        not_full_.wait(lock, [&] { return q_.size() < capacity_; });
        q_.push_back(x);
        lock.unlock();                        // notify without holding the lock: the woken thread can run at once
        not_empty_.notify_one();
    }

    int pop() {
        std::unique_lock lock(m_);
        not_empty_.wait(lock, [&] { return !q_.empty(); });
        int x = q_.front();
        q_.pop_front();
        lock.unlock();
        not_full_.notify_one();
        return x;
    }

    std::size_t size() const {
        std::lock_guard lock(m_);
        return q_.size();
    }

private:
    std::size_t capacity_;
    mutable std::mutex m_;
    std::condition_variable not_full_, not_empty_;
    std::deque<int> q_;
};
```

```cpp tests
#include <atomic>
#include <thread>
#include <vector>
int main() {
    BoundedBuffer buf(4);
    const int producers = 3, per_producer = 2000, consumers = 3;
    std::vector<std::atomic<int>> seen(producers * per_producer);
    std::atomic<std::size_t> max_size{0};
    {
        std::vector<std::jthread> ts;
        for (int p = 0; p < producers; ++p)
            ts.emplace_back([&, p] { for (int i = 0; i < per_producer; ++i) buf.push(p * per_producer + i); });
        for (int c = 0; c < consumers; ++c)
            ts.emplace_back([&] {
                for (int i = 0; i < producers * per_producer / consumers; ++i) {
                    int x = buf.pop();
                    seen[x].fetch_add(1);
                    std::size_t s = buf.size(), m = max_size.load();
                    while (s > m && !max_size.compare_exchange_weak(m, s)) {}
                }
            });
    }
    bool once = true;
    for (auto& s : seen) if (s.load() != 1) once = false;
    check("every value consumed exactly once", once);
    check("capacity never exceeded", max_size.load() <= 4);
    check_eq("empty at the end", buf.size(), std::size_t{0});
    return check_done();
}
```

**Line by line.** Every access to the deque happens with the mutex held. A producer waits on `not_full_` until there is room, a consumer on `not_empty_` until there is an item; each wakes the other kind after changing the state. Two condition variables avoid waking producers when only consumers can proceed (and vice versa). The predicate waits handle spurious wake-ups and the case where another thread grabbed the slot first. Unlocking before `notify_one` is a small optimisation (the woken thread doesn't immediately block on the still-held mutex); notifying while holding the lock is also correct. The starter has no synchronisation at all: the deque is corrupted by concurrent modifications, which AddressSanitizer typically reports, and `pop` on an empty deque is undefined behaviour.
:::

## Challenge questions

**1.** Why does making a variable `volatile` not make it safe to share between threads in C++?

:::answer Answer
`volatile` only tells the compiler that each access must actually happen (for memory-mapped hardware registers); it provides no atomicity (`++v` is still read-modify-write) and no ordering with respect to other memory operations, neither by the compiler nor by the CPU's memory system. Concurrent unsynchronised access to a `volatile` variable is still a data race and therefore UB. Use `std::atomic` (atomicity and ordering) or a mutex. (Java's and C#'s `volatile` have different, stronger semantics, which causes this common confusion.)
:::

**2.** A program uses `std::shared_ptr` from many threads and someone claims it is "thread-safe". In what sense is it, and in what sense is it not?

:::answer Answer
The reference count is updated atomically, so different threads may copy and destroy *different* `shared_ptr` objects that share ownership of the same object, concurrently, safely. But (1) the **pointed-to object** isn't protected at all: concurrent modification of the shared object needs its own synchronisation; and (2) a single `shared_ptr` **instance** accessed by several threads, where at least one assigns or resets it, is a data race. For that, C++20 offers `std::atomic<std::shared_ptr<T>>`.
:::

**3.** Four threads each sum a quarter of a large array, but the parallel version is barely faster than the sequential one. Give three possible reasons.

:::answer Answer
(1) The loop is **memory-bandwidth bound**: summing doubles needs one load per addition, and one core can already consume most of the memory bandwidth, so more cores wait on the same memory bus. (2) **False sharing**: if the threads accumulate directly into adjacent elements of a shared array (`partial[t] += x` in the loop), each write invalidates the other cores' copy of the cache line. (3) **Overheads** dominate: creating threads costs tens of microseconds, so for small arrays the work is too short; also fewer real cores than threads (hyperthreads, a busy machine), or unequal chunk sizes. Measure: compare with a compute-heavy loop (e.g. summing `std::sin(x)`), which scales much better.
:::

## Module project: a thread pool with futures

**Goal.** Creating a thread per task is expensive. A **thread pool** starts a fixed number of worker threads once, and runs submitted tasks from a shared queue. Write `class ThreadPool`:

- the constructor starts `n` workers (`std::jthread`), each looping: wait for a task (or for shutdown), run it;
- `template <typename F, typename... Args> auto submit(F f, Args... args) -> std::future<...>`: wraps the call in a `std::packaged_task`, queues it, and returns the future of its result (exceptions propagate through the future);
- the destructor finishes the remaining tasks, then stops the workers;
- a `parallel_for(pool, begin, end, body)` helper that splits an index range into chunks.

Use it for: a parallel Monte Carlo estimate of π with an independent random-number generator per task (reproducible results), a parallel reduction, and a task that throws.

:::answer Full solution with line-by-line explanation
```cpp
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <future>
#include <memory>
#include <mutex>
#include <print>
#include <queue>
#include <random>
#include <stdexcept>
#include <thread>
#include <type_traits>
#include <vector>

class ThreadPool {
public:
    explicit ThreadPool(unsigned n = std::max(1u, std::thread::hardware_concurrency())) {
        for (unsigned i = 0; i < n; ++i) workers_.emplace_back([this] { worker_loop(); });
    }

    ~ThreadPool() {
        {
            std::lock_guard lock(m_);
            stopping_ = true;
        }
        cv_.notify_all();
        // the jthread destructors join the workers after they have drained the queue
    }

    ThreadPool(const ThreadPool&) = delete;
    ThreadPool& operator=(const ThreadPool&) = delete;

    template <typename F, typename... Args>
    auto submit(F f, Args... args) -> std::future<std::invoke_result_t<F, Args...>> {
        using R = std::invoke_result_t<F, Args...>;
        auto task = std::make_shared<std::packaged_task<R()>>(
            [f = std::move(f), ... args = std::move(args)]() mutable { return f(std::move(args)...); });
        std::future<R> result = task->get_future();
        {
            std::lock_guard lock(m_);
            if (stopping_) throw std::runtime_error("submit on a stopping pool");
            queue_.push([task] { (*task)(); });          // a copyable wrapper around the move-only task
        }
        cv_.notify_one();
        return result;
    }

    std::size_t size() const { return workers_.size(); }

private:
    void worker_loop() {
        while (true) {
            std::function<void()> job;
            {
                std::unique_lock lock(m_);
                cv_.wait(lock, [this] { return stopping_ || !queue_.empty(); });
                if (stopping_ && queue_.empty()) return;  // finish remaining work before exiting
                job = std::move(queue_.front());
                queue_.pop();
            }
            job();                                        // run outside the lock
        }
    }

    std::mutex m_;
    std::condition_variable cv_;
    std::queue<std::function<void()>> queue_;
    bool stopping_ = false;
    std::vector<std::jthread> workers_;                   // declared last: destroyed (joined) first
};

template <typename Body>
void parallel_for(ThreadPool& pool, std::size_t begin, std::size_t end, Body body, std::size_t chunks = 0) {
    if (chunks == 0) chunks = pool.size() * 4;
    std::vector<std::future<void>> parts;
    std::size_t n = end - begin, step = (n + chunks - 1) / chunks;
    for (std::size_t lo = begin; lo < end; lo += step) {
        std::size_t hi = std::min(end, lo + step);
        parts.push_back(pool.submit([=] { for (std::size_t i = lo; i < hi; ++i) body(i); }));
    }
    for (auto& p : parts) p.get();                        // wait, and re-throw the first exception
}

double monte_carlo_pi_chunk(std::uint64_t seed, long long samples) {
    std::mt19937_64 rng(seed);                            // an independent generator per task
    std::uniform_real_distribution<double> u(0.0, 1.0);
    long long inside = 0;
    for (long long i = 0; i < samples; ++i) {
        double x = u(rng), y = u(rng);
        if (x * x + y * y <= 1.0) ++inside;
    }
    return static_cast<double>(inside);
}

int main() {
    ThreadPool pool(4);
    std::println("pool with {} workers", pool.size());

    // 1. Monte Carlo pi: 16 tasks with fixed seeds, so the result is reproducible
    const int tasks = 16;
    const long long per_task = 500'000;
    auto t0 = std::chrono::steady_clock::now();
    std::vector<std::future<double>> hits;
    for (int t = 0; t < tasks; ++t) hits.push_back(pool.submit(monte_carlo_pi_chunk, 1000u + t, per_task));
    double inside = 0;
    for (auto& h : hits) inside += h.get();
    double pi = 4.0 * inside / (tasks * per_task);
    double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    std::println("pi ~ {:.6f} (error {:.1e}, expected ~{:.0e}) in {:.0f} ms",
                 pi, std::abs(pi - M_PI), 1.64 / std::sqrt(tasks * per_task), ms);

    // 2. parallel_for filling an array, then a parallel reduction
    std::vector<double> v(2'000'000);
    parallel_for(pool, 0, v.size(), [&](std::size_t i) { v[i] = std::sin(1e-6 * static_cast<double>(i)); });
    std::vector<std::future<double>> partial;
    const std::size_t parts = 8, step = v.size() / parts;
    for (std::size_t p = 0; p < parts; ++p)
        partial.push_back(pool.submit([&v, p, step] {
            double s = 0;
            for (std::size_t i = p * step; i < (p + 1) * step; ++i) s += v[i];
            return s;
        }));
    double total = 0;
    for (auto& f : partial) total += f.get();
    std::println("sum of sin(i/1e6) for i < 2e6 = {:.6f} (exact {:.6f})", total,
                 (std::cos(0.0 - 0.5e-6) - std::cos(2.0 - 0.5e-6)) / (2 * std::sin(0.5e-6)));

    // 3. exceptions travel through futures
    auto bad = pool.submit([](int x) -> int { if (x < 0) throw std::invalid_argument("negative input"); return x; }, -5);
    try {
        bad.get();
    } catch (const std::exception& e) {
        std::println("task failed: {}", e.what());
    }
    auto words = pool.submit([](std::string s) { return s + s; }, std::string("ab"));
    std::println("string task: {}", words.get());
}
```

**Workers.** Each worker waits on the condition variable until there is work or the pool is stopping, takes one job from the queue **under the lock**, and runs it **outside** the lock, so other workers can take jobs meanwhile. When stopping, workers keep running until the queue is empty, so no submitted task is lost. The `std::jthread` vector is the last member, so it is destroyed (joining the workers) before the mutex, condition variable and queue that the workers use.

**Submitting.** `std::invoke_result_t<F, Args...>` computes the task's result type at compile time. The arguments are moved into a lambda with a C++20 pack init-capture (`... args = std::move(args)`), and a `std::packaged_task<R()>` wraps it so that running it stores the result, or the exception, in the shared state that the returned `std::future<R>` reads. `packaged_task` is move-only but `std::function` requires copyable callables, so it is held by a `shared_ptr` and the queue stores a small copyable lambda that calls it (C++23's `std::move_only_function` would avoid this indirection).

**Reproducible randomness.** Each Monte Carlo task has its own generator with a fixed seed; a shared generator would be a data race (or a lock bottleneck), and seeding from the time would make results irreproducible. With 8 million samples the statistical standard error is about 1.64/√N ≈ 6 × 10⁻⁴; this particular set of seeds happens to land much closer, and because the seeds are fixed, every run (with any number of workers) gives exactly the same estimate.

**The reduction** follows the race-free pattern of the exercise: each task sums its own range and returns the partial sum through a future. The closed form for Σ sin(i·h) is the discrete-sum identity, so the parallel result can be checked to about 10 digits.

**Extensions.** Add work stealing (a deque per worker; idle workers steal from others); a `wait_idle()` function; priorities; replace `std::function` with `std::move_only_function`; compare with OpenMP's `#pragma omp parallel for` and with `std::for_each(std::execution::par, …)` (Module 24).
:::
