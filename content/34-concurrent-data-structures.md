---
title: "Concurrent Data Structures"
part: Part VII · Going Further
focus: ★ Advanced
time: 7 h
summary: From one big lock to many small ones to none — a queue that can be closed, a striped hash map, a ring buffer for two threads, a lock-free stack and the traps of memory reclamation and the ABA problem — and how to test such code. Project — a bounded queue with orderly shutdown.
---

Module 23 protected single variables. Real programs share *structures*: queues between stages, caches used by all threads. This module goes from the simple and safe to the fast and difficult. Most programs should stop after the second section.

## 34.1 A queue that can end

The most useful concurrent structure is a queue with a lock and a condition variable: producers push, consumers wait. The part people forget is the end. How do waiting consumers learn that nothing more will come? Give the queue a `close` function, and let `pop` return `nullopt` when it is closed **and** empty.

```cpp
#include <condition_variable>
#include <deque>
#include <mutex>
#include <optional>
#include <print>
#include <thread>
#include <vector>
#include <atomic>

template <class T> class Queue {
    std::mutex m_;
    std::condition_variable cv_;
    std::deque<T> q_;
    bool closed_ = false;
public:
    void push(T x) {
        { std::scoped_lock g(m_); q_.push_back(std::move(x)); }
        cv_.notify_one();                                       // after unlocking: the woken thread can go on at once
    }
    void close() { { std::scoped_lock g(m_); closed_ = true; } cv_.notify_all(); }
    std::optional<T> pop() {                                    // blocks; nullopt means: closed and empty
        std::unique_lock g(m_);
        cv_.wait(g, [&] { return closed_ || !q_.empty(); });
        if (q_.empty()) return std::nullopt;
        T x = std::move(q_.front());
        q_.pop_front();
        return x;
    }
};

int main() {
    Queue<int> q;
    std::atomic<long> sum = 0;
    {
        std::vector<std::jthread> workers;
        for (int i = 0; i < 3; ++i) workers.emplace_back([&] { while (auto x = q.pop()) sum += *x; });
        for (int i = 1; i <= 1000; ++i) q.push(i);
        q.close();
    }                                                           // jthread joins here
    std::println("sum {}", sum.load());
}
```

Note the interface: there is no pair `empty()` and `front()`, as in `std::queue`. Between the two calls another thread could take the element. In a concurrent structure, *one call must do the whole step*.

:::quiz single
Why does `wait` take a condition as its second argument?
- [ ] To save an `if` in the caller
- [x] A thread can wake without a notification, or find that another consumer was faster, so the condition must be checked again
- [ ] Because lambdas are faster
- [ ] To avoid the mutex
> `wait(g, cond)` is a loop: while the condition is false, sleep again.
:::

## 34.2 Many small locks

If every thread needs the same lock, adding threads doesn't help. Split the data so that threads rarely meet. A **striped** hash map has, say, 16 parts with one lock each; the hash decides which part a key belongs to. Two threads collide only when their keys fall into the same stripe.

```cpp
#include <array>
#include <functional>
#include <mutex>
#include <print>
#include <shared_mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

template <class K, class V> class StripedMap {
    struct alignas(64) Stripe { mutable std::shared_mutex m; std::unordered_map<K, V> map; };   // own cache line each
    std::array<Stripe, 16> s_;
    Stripe& of(const K& k) { return s_[std::hash<K>{}(k) % s_.size()]; }
public:
    template <class F> void update(const K& k, F f) { auto& s = of(k); std::unique_lock g(s.m); f(s.map[k]); }
    std::size_t size() const {
        std::size_t n = 0;
        for (const auto& s : s_) { std::shared_lock g(s.m); n += s.map.size(); }
        return n;
    }
    V get(const K& k) { auto& s = of(k); std::shared_lock g(s.m); auto it = s.map.find(k); return it == s.map.end() ? V{} : it->second; }
};

int main() {
    StripedMap<std::string, int> count;
    {
        std::vector<std::jthread> t;
        for (int id = 0; id < 4; ++id)
            t.emplace_back([&] { for (int i = 0; i < 2000; ++i) count.update("k" + std::to_string(i % 50), [](int& c) { ++c; }); });
    }
    std::println("{} keys, k7 was counted {} times", count.size(), count.get("k7"));
}
```

`update` takes a function and runs it under the lock, so that read-change-write is one step. `size()` locks the stripes one after the other: while it runs, other threads may change what it has already counted. For a statistic that's fine; for a decision it isn't.

Before you split locks, try the simplest cure: share less. Let every thread fill its own map and merge them at the end.

:::quiz multi
Which statements about lock striping are true?
- [x] More stripes mean fewer collisions, but slower operations on the whole map
- [x] `alignas(64)` keeps two locks out of the same cache line
- [ ] With stripes, no thread ever waits
- [x] An operation on two keys may need two locks, taken in a fixed order
> Without a fixed order, two threads that each hold one lock and want the other one wait for ever.
:::

## 34.3 Without locks: a ring for two threads

With **exactly one** producer and **one** consumer, no lock is needed. The producer alone writes `tail`, the consumer alone writes `head`. The only question is the order in which other cores see the writes: the element must be visible *before* the new `tail`. `release` on the write and `acquire` on the read promise that (23.5).

```cpp
#include <array>
#include <atomic>
#include <print>
#include <thread>

template <class T, std::size_t N> class Ring {                  // holds up to N - 1 elements
    std::array<T, N> a_{};
    alignas(64) std::atomic<std::size_t> head_{0};              // written by the consumer only
    alignas(64) std::atomic<std::size_t> tail_{0};              // written by the producer only
public:
    bool try_push(const T& x) {
        auto t = tail_.load(std::memory_order_relaxed), n = (t + 1) % N;
        if (n == head_.load(std::memory_order_acquire)) return false;      // full
        a_[t] = x;
        tail_.store(n, std::memory_order_release);              // publishes a_[t]
        return true;
    }
    bool try_pop(T& x) {
        auto h = head_.load(std::memory_order_relaxed);
        if (h == tail_.load(std::memory_order_acquire)) return false;      // empty
        x = a_[h];
        head_.store((h + 1) % N, std::memory_order_release);    // gives the slot back
        return true;
    }
};

int main() {
    Ring<int, 128> r;
    long sum = 0;
    std::jthread producer([&] { for (int i = 1; i <= 20000; ++i) while (!r.try_push(i)) std::this_thread::yield(); });
    for (int got = 0, x; got < 20000;) if (r.try_pop(x)) { sum += x; ++got; } else std::this_thread::yield();
    std::println("sum {}", sum);
}
```

This is the structure inside audio drivers and network cards. It breaks as soon as there are two producers: both could write the same slot.

:::quiz single
What could happen if `tail_.store` used `memory_order_relaxed`?
- [ ] Nothing, it would only be faster
- [x] The consumer could see the new tail before the element itself and read an old value
- [ ] The program wouldn't compile
- [ ] The ring would hold N elements
> On x86 the hardware would hide the mistake, but the compiler may still reorder the writes. On ARM it fails sooner or later.
:::

## 34.4 Lock-free stacks, and why they are hard

A stack for any number of threads can be made with one `compare_exchange` loop: prepare a new node, and swing the head to it if the head hasn't changed. Pushing is easy. Popping hides two traps:

- **Reclamation.** You have taken a node off. May you delete it? Another thread may have read its address just before and be about to follow `next`.
- **ABA.** A thread reads head A and is paused. Others remove A and B, and push a new node that gets the *same address* A. The first thread's comparison succeeds, although the world has changed.

The simplest safe answer uses `std::atomic<std::shared_ptr>`: the counter keeps nodes alive as long as anybody looks at them, and that also prevents ABA.

```cpp
#include <atomic>
#include <memory>
#include <optional>
#include <print>
#include <thread>
#include <vector>

template <class T> class Stack {
    struct Node { T value; std::shared_ptr<Node> next; };
    std::atomic<std::shared_ptr<Node>> head_;
public:
    ~Stack() { while (pop()) {} }                               // no deep recursion of destructors
    void push(T x) {
        auto n = std::make_shared<Node>(std::move(x), head_.load());
        while (!head_.compare_exchange_weak(n->next, n)) {}     // on failure n->next gets the new head
    }
    std::optional<T> pop() {
        auto old = head_.load();
        while (old && !head_.compare_exchange_weak(old, old->next)) {}
        if (!old) return std::nullopt;
        return old->value;
    }
};

int main() {
    Stack<int> s;
    std::atomic<long> sum = 0;
    {
        std::vector<std::jthread> t;
        for (int id = 0; id < 4; ++id)
            t.emplace_back([&] { for (int i = 1; i <= 500; ++i) { s.push(i); if (auto x = s.pop()) sum += *x; } });
    }
    while (auto x = s.pop()) sum += *x;
    std::println("sum {}, nothing lost or doubled: {}", sum.load(), sum == 4 * 500 * 501 / 2);
}
```

Libraries use hazard pointers or epochs instead, which are faster. Lock-free doesn't mean fast, by the way: under heavy use all threads fight for one cache line, just as with a lock. Its real promise is different. A paused thread can't stop the others.

**Testing.** A test that passes proves little here. Use ThreadSanitizer, run with more threads than cores, check *totals* (nothing lost, nothing doubled), and insert random pauses. Above all, keep such code small and reuse what experts have tested.

:::quiz multi
Which arguments speak for a lock-free structure?
- [x] A thread that is paused in the middle can't block the others
- [x] It can be used inside a signal handler or a real-time thread, if its atomics are lock-free
- [ ] It is always faster than a mutex
- [ ] It is easier to prove correct
> Measure before you choose it. A mutex without competition costs only some tens of nanoseconds.
:::

## Module project: a bounded queue

If producers are faster than consumers, an unlimited queue eats all memory. A **bounded** queue makes fast producers wait.

:::exercise Bounded queue with orderly shutdown
Write `template <class T> class BoundedQueue` with constructor `(std::size_t capacity)`, `bool push(T x)` (waits while the queue is full; returns false if it is closed, also when closed while waiting), `std::optional<T> pop()` (waits while empty; `nullopt` when closed and empty) and `void close()`.

```cpp starter
#include <cstddef>
#include <deque>
#include <optional>
template <class T> class BoundedQueue {
    std::deque<T> q_;
public:
    explicit BoundedQueue(std::size_t) {}
    bool push(T x) { q_.push_back(x); return true; }
    std::optional<T> pop() { if (q_.empty()) return std::nullopt; T x = q_.front(); q_.pop_front(); return x; }
    void close() {}
};
```

```cpp solution
#include <condition_variable>
#include <cstddef>
#include <deque>
#include <mutex>
#include <optional>
#include <utility>
template <class T> class BoundedQueue {
    std::mutex m_;
    std::condition_variable not_full_, not_empty_;
    std::deque<T> q_;
    std::size_t cap_;
    bool closed_ = false;
public:
    explicit BoundedQueue(std::size_t capacity) : cap_(capacity) {}
    bool push(T x) {
        std::unique_lock g(m_);
        not_full_.wait(g, [&] { return closed_ || q_.size() < cap_; });
        if (closed_) return false;
        q_.push_back(std::move(x));
        g.unlock();
        not_empty_.notify_one();
        return true;
    }
    std::optional<T> pop() {
        std::unique_lock g(m_);
        not_empty_.wait(g, [&] { return closed_ || !q_.empty(); });
        if (q_.empty()) return std::nullopt;
        std::optional<T> x = std::move(q_.front());
        q_.pop_front();
        g.unlock();
        not_full_.notify_one();
        return x;
    }
    void close() {
        { std::scoped_lock g(m_); closed_ = true; }
        not_full_.notify_all();
        not_empty_.notify_all();
    }
};
```

```cpp tests
#include <atomic>
#include <chrono>
#include <thread>
#include <vector>
int main() {
    using namespace std::chrono_literals;
    BoundedQueue<int> q(4);
    std::atomic<int> pushed = 0;
    std::thread fast([&] { for (int i = 0; i < 10; ++i) if (q.push(i)) ++pushed; });
    std::this_thread::sleep_for(100ms);
    check_eq("producer waits at 4", pushed.load(), 4);
    check_eq("first in, first out", q.pop().value_or(-1), 0);
    q.close();
    fast.join();
    check("push stops after close", pushed.load() <= 5);
    check("push on closed queue fails", !q.push(1));
    int left = 0;
    while (left < 100 && q.pop()) ++left;
    check_eq("the rest is still delivered", left, pushed.load() - 1);
    BoundedQueue<int> r(8);
    std::atomic<long> sum = 0;
    std::vector<std::thread> c, p;
    for (int i = 0; i < 3; ++i) c.emplace_back([&] { while (auto x = r.pop()) sum += *x; });
    for (int i = 0; i < 3; ++i) p.emplace_back([&] { for (int k = 1; k <= 300; ++k) r.push(k); });
    for (auto& t : p) t.join();
    r.close();
    for (auto& t : c) t.join();
    check_eq("nothing lost", sum.load(), 3L * 300 * 301 / 2);
    return check_done();
}
```

**Line by line.** Two condition variables, because producers and consumers wait for different things. Each waiting condition includes `closed_`, or a thread could sleep for ever after `close`. `push` checks `closed_` after waiting, and `pop` still delivers what is left. The lock is released before notifying, so the woken thread doesn't run straight into a held mutex. `close` wakes everybody.
:::
