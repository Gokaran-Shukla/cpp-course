---
title: "The Algebra of Algorithms"
part: Part VII · Going Further
focus: ★★ Useful
time: 6 h
summary: One algorithm for powers of numbers, matrices and strings; finding cycles with two pointers; and the family of rearrangements — rotate, partition, merge — from which sorting and editing are built. Project — linear recurrences a billion steps ahead.
---

Some algorithms look different and are the same. This module follows an idea of Alexander Stepanov, the designer of the STL: ask what an algorithm really *needs* from its types, and it suddenly works for much more than you thought.

## 33.1 Powers of anything

Computing x¹⁰⁰ by 99 multiplications is wasteful. Square repeatedly: x, x², x⁴, x⁸, … and multiply those that the binary digits of 100 ask for. That takes about 2 log₂ n steps. What do we need from x? Only an operation that is **associative**: (a·b)·c = a·(b·c). It needn't be a number at all.

```cpp
#include <array>
#include <print>
#include <string>

template <class T, class Op>
T power(T x, unsigned long long n, Op op, T one) {
    T result = one;
    while (n > 0) {
        if (n & 1) result = op(result, x);
        x = op(x, x);
        n >>= 1;
    }
    return result;
}

using M2 = std::array<unsigned long long, 4>;                 // a 2x2 matrix, row by row
M2 mul(const M2& a, const M2& b) {
    return {a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3]};
}

int main() {
    auto times = [](unsigned long long a, unsigned long long b) { return a * b; };
    std::println("3^20 = {}", power(3ULL, 20, times, 1ULL));
    std::println("Fibonacci(90) = {}", power(M2{1, 1, 1, 0}, 90, mul, M2{1, 0, 0, 1})[1]);
    auto join = [](const std::string& a, const std::string& b) { return a + b; };
    std::println("{}", power(std::string("ab"), 5, join, std::string()));
    auto mod = [](unsigned long long a, unsigned long long b) { return a * b % 1000007; };
    std::println("2^(10^15) mod 1000007 = {}", power(2ULL, 1000000000000000ULL, mod, 1ULL));
}
```

A set with an associative operation is called a **semigroup**; with a neutral element (`one`) it is a **monoid**. The same property makes *parallel* summation possible: threads may group the terms as they like. Floating-point addition is only nearly associative. That's why a parallel sum can differ in the last digits.

:::quiz single
For which operation does `power` give a wrong answer?
- [ ] matrix multiplication
- [ ] joining strings
- [x] subtraction
- [ ] maximum
> (a − b) − c isn't a − (b − c). Matrix products and joining are associative although they don't commute, and that is enough.
:::

:::exercise The generic power
Write `template <std::semiregular T, class Op> T power(T x, unsigned long long n, Op op)` for n ≥ 1 **without** a neutral element, so that it works for semigroups such as `max` or joining. Don't call `op` more than 2·log₂(n) + 1 times.

```cpp starter
#include <concepts>
template <std::semiregular T, class Op>
T power(T x, unsigned long long n, Op op) {
    T r = x;
    for (unsigned long long i = 1; i < n; ++i) r = op(r, x);
    return r;
}
```

```cpp solution
#include <concepts>
#include <utility>
template <std::semiregular T, class Op>
T power(T x, unsigned long long n, Op op) {
    while ((n & 1) == 0) { x = op(x, x); n >>= 1; }
    T r = x;
    n >>= 1;
    while (n > 0) {
        x = op(x, x);
        if (n & 1) r = op(r, x);
        n >>= 1;
    }
    return r;
}
```

```cpp tests
#include <string>
int main() {
    int calls = 0;
    auto times = [&](long long a, long long b) { ++calls; return a * b; };
    check_eq("2^10", power(2LL, 10, times), 1024LL);
    check_eq("x^1", power(7LL, 1, times), 7LL);
    calls = 0;
    check_eq("1^(2^40+1)", power(1LL, (1ULL << 40) + 1, times), 1LL);
    check("few operations", calls <= 81);
    auto join = [](std::string a, const std::string& b) { return a + b; };
    check_eq("text", power(std::string("xy"), 3, join), std::string("xyxyxy"));
    return check_done();
}
```

**Line by line.** As long as n is even, squaring x halves the problem, and no result exists yet. At the first 1-bit, `r` starts with the current square, which replaces the missing neutral element. The rest is the usual loop: square for each further bit, and multiply where the bit is 1.
:::

## 33.2 Orbits: finding cycles with two pointers

Apply a function again and again: x, f(x), f(f(x)), … If there are only finitely many states, the sequence must come back to an earlier value. It looks like the letter ρ: a tail (the *handle*) that leads into a circle. Random-number generators, linked lists with an error, and iterated maps all behave like this.

You can find the circle without storing anything. Send a slow walker with one step at a time and a fast one with two. In the circle the fast one gains one position per round, so they must meet.

```cpp
#include <print>
#include <utility>

template <class T, class F>
std::pair<int, int> orbit(T x0, F f) {                    // length of the handle and of the circle
    T slow = f(x0), fast = f(f(x0));
    while (slow != fast) { slow = f(slow); fast = f(f(fast)); }
    int handle = 0;
    for (slow = x0; slow != fast; slow = f(slow), fast = f(fast)) ++handle;
    int circle = 1;
    for (fast = f(slow); slow != fast; fast = f(fast)) ++circle;
    return {handle, circle};
}

int main() {
    auto f = [](unsigned long long x) { return (x * x + 1) % 8051; };
    auto [h, c] = orbit(2ULL, f);
    std::println("handle {}, circle {}", h, c);
    auto lcg = [](unsigned x) { return (5 * x + 3) % 16; };  // a good generator visits all 16 states
    std::println("generator: circle {}", orbit(0u, lcg).second);
}
```

Why does the second loop find the start of the circle? When the two meet, the fast walker has done twice as many steps, so the number of steps is a multiple of the circle's length. Walk the handle from the start, and the same number of steps from the meeting point ends at the entrance too.

:::quiz single
A linked list may contain a cycle by mistake. How do you test it with constant extra memory?
- [ ] Store all visited nodes in a set
- [x] Let one pointer advance by one node and another by two, and see whether they meet
- [ ] Count to a million
- [ ] It's impossible
> If the fast pointer reaches the end, there is no cycle.
:::

## 33.3 Rearranging: rotate, partition, merge

Three operations rearrange a range in place, and most others are built from them.

- **`rotate(first, middle, last)`** swaps two neighbouring blocks. Moving a selected line up in an editor is one rotation.
- **`stable_partition`** gathers all elements with some property and keeps their order. It is divide and conquer with a rotation as the joining step.
- **`inplace_merge`** joins two sorted neighbours. With rotations it needs no extra memory at all.

```cpp
#include <algorithm>
#include <print>
#include <vector>

template <class It, class Pred>
It my_stable_partition(It first, It last, Pred p) {
    auto n = last - first;
    if (n == 0) return first;
    if (n == 1) return p(*first) ? last : first;
    It mid = first + n / 2;
    It a = my_stable_partition(first, mid, p);              // yes yes | no no
    It b = my_stable_partition(mid, last, p);               //                   yes | no
    return std::rotate(a, mid, b);                          // swap "no no" with "yes"
}

int main() {
    std::vector<int> v{5, 2, 8, 1, 4, 7, 6, 3};
    auto it = my_stable_partition(v.begin(), v.end(), [](int x) { return x % 2 == 0; });
    std::print("even first, order kept:");
    for (int x : v) std::print(" {}", x);
    std::println("  ({} even)", it - v.begin());
    // gather: bring the marked items together around a position, as a mail program does
    std::vector<int> w{1, 20, 3, 40, 5, 60, 7, 8};
    auto big = [](int x) { return x >= 20; };
    auto at = w.begin() + 4;
    auto lo = std::stable_partition(w.begin(), at, [&](int x) { return !big(x); });
    auto hi = std::stable_partition(at, w.end(), big);
    std::print("gathered:");
    for (int x : w) std::print(" {}", x);
    std::println("  (positions {} to {})", lo - w.begin(), hi - w.begin() - 1);
}
```

`rotate` returns the new position of the old first element, which is exactly the border the recursion needs. Good algorithms return everything useful that they have found out.

:::quiz multi
You want to move the elements at positions 7 and 8 of a vector to position 2. What works?
- [x] `std::rotate(v.begin() + 2, v.begin() + 7, v.begin() + 9)`
- [ ] `std::swap(v[2], v[7])` alone
- [x] Copy the two elements out, erase them, insert them at position 2
- [ ] `std::sort`
> The rotation makes element 7 the new first element of the range from 2 to 9. The second way works too, but moves the tail twice.
:::

:::exercise Merge without extra memory
Write `template <class It> void merge_inplace(It first, It mid, It last)` for random-access iterators. Both halves are sorted; afterwards the whole range is. Use `rotate` and binary search and no additional container. Equal elements of the left half must stay in front.

```cpp starter
#include <algorithm>
template <class It> void merge_inplace(It, It, It) {}
```

```cpp solution
#include <algorithm>
template <class It> void merge_inplace(It first, It mid, It last) {
    auto n1 = mid - first, n2 = last - mid;
    if (n1 == 0 || n2 == 0) return;
    if (n1 + n2 == 2) { if (*mid < *first) std::iter_swap(first, mid); return; }
    It a, b;
    if (n1 > n2) { a = first + n1 / 2; b = std::lower_bound(mid, last, *a); }
    else         { b = mid + n2 / 2;   a = std::upper_bound(first, mid, *b); }
    It c = std::rotate(a, mid, b);
    merge_inplace(first, a, c);
    merge_inplace(c, b, last);
}
```

```cpp tests
#include <utility>
#include <vector>
int main() {
    std::vector<int> v{1, 4, 7, 9, 2, 3, 8, 10, 11};
    merge_inplace(v.begin(), v.begin() + 4, v.end());
    check("sorted", std::is_sorted(v.begin(), v.end()));
    std::vector<int> e;
    merge_inplace(e.begin(), e.begin(), e.end());
    check("empty", e.empty());
    struct K { int k, from; bool operator<(const K& o) const { return k < o.k; } };
    std::vector<K> s;
    for (int i = 0; i < 50; ++i) s.push_back({i / 5, 0});
    for (int i = 0; i < 50; ++i) s.push_back({i / 5, 1});
    merge_inplace(s.begin(), s.begin() + 50, s.end());
    bool ok = true;
    for (std::size_t i = 1; i < s.size(); ++i) ok &= s[i - 1].k < s[i].k || (s[i - 1].k == s[i].k && s[i - 1].from <= s[i].from);
    check("stable", ok);
    return check_done();
}
```

**Line by line.** Cut the longer half in the middle, and find by binary search where that element belongs in the other half. The two blocks between the cuts are in the wrong order: one rotation repairs that. `c` is the border between two smaller problems of the same kind. `lower_bound` in the right half and `upper_bound` in the left half keep equal elements of the left half in front.
:::

## Module project: a billion steps ahead

A **linear recurrence** such as Fibonacci's gives each term from the last k. Written as a matrix, one step is one multiplication, and `power` jumps n steps in log n multiplications.

:::exercise Linear recurrences
Write `unsigned long long recur(const std::vector<unsigned long long>& c, const std::vector<unsigned long long>& a0, unsigned long long n, unsigned long long m)`: the n-th term modulo m of a[i] = c[0]·a[i−1] + c[1]·a[i−2] + … + c[k−1]·a[i−k], with first terms a0[0..k−1]. Here m < 2³², and n can be 10¹⁸.

```cpp starter
#include <vector>
using ull = unsigned long long;
ull recur(const std::vector<ull>&, const std::vector<ull>& a0, ull n, ull m) { return a0[n % a0.size()] % m; }
```

```cpp solution
#include <cstddef>
#include <vector>
using ull = unsigned long long;
using Mat = std::vector<std::vector<ull>>;
static Mat mul(const Mat& a, const Mat& b, ull m) {
    std::size_t k = a.size();
    Mat r(k, std::vector<ull>(k, 0));
    for (std::size_t i = 0; i < k; ++i)
        for (std::size_t l = 0; l < k; ++l)
            for (std::size_t j = 0; j < k; ++j) r[i][j] = (r[i][j] + a[i][l] * b[l][j]) % m;
    return r;
}
ull recur(const std::vector<ull>& c, const std::vector<ull>& a0, ull n, ull m) {
    std::size_t k = c.size();
    if (n < k) return a0[n] % m;
    Mat step(k, std::vector<ull>(k, 0)), p(k, std::vector<ull>(k, 0));
    for (std::size_t j = 0; j < k; ++j) { step[0][j] = c[j] % m; p[j][j] = 1 % m; }
    for (std::size_t i = 1; i < k; ++i) step[i][i - 1] = 1;
    for (ull e = n - k + 1; e > 0; e >>= 1) {
        if (e & 1) p = mul(p, step, m);
        step = mul(step, step, m);
    }
    ull r = 0;
    for (std::size_t j = 0; j < k; ++j) r = (r + p[0][j] * (a0[k - 1 - j] % m)) % m;
    return r;
}
```

```cpp tests
int main() {
    using V = std::vector<ull>;
    check_eq("Fibonacci(10)", recur(V{1, 1}, V{0, 1}, 10, 1000), 55ULL);
    check_eq("first term", recur(V{1, 1}, V{0, 1}, 0, 1000), 0ULL);
    check_eq("Fibonacci(90)", recur(V{1, 1}, V{0, 1}, 90, 4294967291ULL), 2880067194370816120ULL % 4294967291ULL);
    ull a = 1, b = 2, c = 3;
    for (int i = 3; i <= 60; ++i) { ull d = (2 * c + 5 * a) % 1000003; a = b; b = c; c = d; }
    check_eq("three terms", recur(V{2, 0, 5}, V{1, 2, 3}, 60, 1000003), c);
    check("a huge step", recur(V{1, 1}, V{0, 1}, 1000000000000000000ULL, 1000000007) < 1000000007);
    return check_done();
}
```

**Line by line.** The state is the vector (a[i−1], …, a[i−k]). The first row of `step` computes the new term, the rows below shift the old ones down. `p` starts as the identity, and the loop is `power` from 33.1 with matrices. To get term n from the state that ends with a[k−1], we need n − k + 1 steps. The last loop multiplies the first row with the starting state, whose newest term comes first. Products of two numbers below 2³² fit in 64 bits, even with another remainder added.
:::
