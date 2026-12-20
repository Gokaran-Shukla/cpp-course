---
title: Iterators and Algorithms
part: Part III · The Standard Library
focus: ★★★ Core
time: 9 h
summary: The design idea of the STL: algorithms work on iterator ranges, so any algorithm works with any container. Iterators and half-open ranges; the iterator categories (input, forward, bidirectional, random access, contiguous) and their concepts; iterator utilities and adaptors (advance, distance, next, back_inserter, reverse and move iterators, stream iterators); a tour of the algorithm library: searching, counting, copying and transforming, the erase-remove idiom, sorting and partial sorting, nth_element, binary search on sorted data, partitioning, heaps, set operations on sorted ranges, numeric algorithms; the ranges versions with projections; writing your own iterator. Project: a generic sorting library (insertion sort, merge sort, introsort, heapsort) on random-access iterators, benchmarked against std::sort by counting comparisons.
---

The standard library separates **containers** (how data is stored) from **algorithms** (what is done to it), connected by **iterators** (how to walk through it). There are about 100 algorithms and a dozen containers, and thanks to iterators every algorithm works with every suitable container, and with your own containers too, without writing 100 × 12 functions. Learning the algorithms is one of the best investments in C++: they are correct, fast, and say *what* the code does. Sean Parent's famous advice: **no raw loops**; when you write a loop, ask which algorithm it is.

## 15.1 Iterators and ranges

An **iterator** is an object that points into a sequence and supports some of: `*it` (the element), `++it` (next), `--it` (previous), `it + n`, `it1 - it2`, `it1 == it2`. Pointers are iterators; container iterators generalise them. A **range** is a pair `[first, last)`: `first` points to the first element, `last` **one past** the last one. Half-open ranges make empty ranges natural (`first == last`), lengths simple (`last - first`), and loops uniform:

```cpp
#include <iterator>
#include <list>
#include <print>
#include <vector>

int main() {
    std::vector<int> v{10, 20, 30, 40, 50};
    for (auto it = v.begin(); it != v.end(); ++it) std::print("{} ", *it);
    std::println("");

    auto mid = v.begin() + 2;                     // random access: jump directly
    std::println("*mid = {}, distance from begin = {}", *mid, mid - v.begin());

    std::list<int> l{1, 2, 3, 4, 5};
    auto lit = std::next(l.begin(), 3);           // list: walks 3 steps (O(n))
    std::println("4th list element {}, distance {}", *lit, std::distance(l.begin(), lit));

    for (auto r = v.rbegin(); r != v.rend(); ++r) std::print("{} ", *r);   // reverse iterators
    std::println("");
    for (auto c = v.cbegin(); c != v.cend(); ++c) { /* *c = 0;  error: const_iterator */ }
}
```

### Iterator categories

Algorithms need different capabilities, organised as a hierarchy (each category includes the ones above it), with a C++20 concept for each:

| Category | Concept | Operations | Example |
|---|---|---|---|
| input | `std::input_iterator` | read `*it`, `++it`, single pass | `std::istream_iterator` |
| forward | `std::forward_iterator` | multi-pass | `std::forward_list`, `unordered_map` |
| bidirectional | `std::bidirectional_iterator` | `--it` | `std::list`, `std::map`, `std::set` |
| random access | `std::random_access_iterator` | `it + n`, `it[n]`, `it2 - it1`, `<` | `std::deque` |
| contiguous | `std::contiguous_iterator` | elements adjacent in memory | `std::vector`, `std::array`, `std::string`, pointers |

`std::sort` needs random access (so it can't sort a `std::list`, which has its own `list::sort`), `std::reverse` needs bidirectional, `std::find` only input. `std::advance` and `std::distance` adapt automatically: O(1) for random access, O(n) otherwise.

## 15.2 Iterator adaptors

```cpp
#include <algorithm>
#include <iterator>
#include <print>
#include <sstream>
#include <string>
#include <vector>

int main() {
    std::vector<int> src{1, 2, 3, 4, 5, 6};
    std::vector<int> evens;
    std::copy_if(src.begin(), src.end(), std::back_inserter(evens),   // push_back on each assignment
                 [](int x) { return x % 2 == 0; });
    std::print("evens:");
    for (int x : evens) std::print(" {}", x);
    std::println("");

    std::istringstream in("3 1 4 1 5 9 2 6");
    std::vector<int> digits(std::istream_iterator<int>{in}, std::istream_iterator<int>{});   // read until the end
    std::println("read {} numbers, max {}", digits.size(), *std::max_element(digits.begin(), digits.end()));

    std::ostringstream out;
    std::copy(digits.begin(), digits.end(), std::ostream_iterator<int>(out, ","));
    std::println("{}", out.str());

    std::vector<std::string> names{"Ada", "Alan", "Grace"};
    std::vector<std::string> moved(std::make_move_iterator(names.begin()), std::make_move_iterator(names.end()));
    std::println("moved {} names; the sources are now empty: '{}'", moved.size(), names[0]);
}
```

`std::back_inserter(c)` turns assignments into `c.push_back`, so algorithms that *write* can append to a container instead of requiring space in advance. Forgetting it, as in `std::copy(src.begin(), src.end(), dst.begin())` with an empty `dst`, writes past the end: undefined behaviour.

## 15.3 A tour of the algorithms

### Searching and counting

```cpp
#include <algorithm>
#include <print>
#include <string>
#include <vector>

int main() {
    std::vector<int> v{4, 8, 15, 16, 23, 42};
    auto it = std::find(v.begin(), v.end(), 16);
    auto odd = std::find_if(v.begin(), v.end(), [](int x) { return x % 2; });
    std::println("16 at index {}, first odd {} at index {}", it - v.begin(), *odd, odd - v.begin());
    std::println("count > 10: {}", std::count_if(v.begin(), v.end(), [](int x) { return x > 10; }));
    std::println("all positive: {}, any 42: {}, none negative: {}",
                 std::all_of(v.begin(), v.end(), [](int x) { return x > 0; }),
                 std::any_of(v.begin(), v.end(), [](int x) { return x == 42; }),
                 std::none_of(v.begin(), v.end(), [](int x) { return x < 0; }));

    std::string text = "the quick brown fox jumps over the lazy dog";
    std::string word = "the";
    auto first = std::search(text.begin(), text.end(), word.begin(), word.end());
    auto last = std::find_end(text.begin(), text.end(), word.begin(), word.end());
    std::println("'the' first at {}, last at {}", first - text.begin(), last - text.begin());

    std::vector<int> a{1, 2, 3, 4}, b{1, 2, 7, 4};
    auto [pa, pb] = std::mismatch(a.begin(), a.end(), b.begin());
    std::println("first difference at index {}: {} vs {}", pa - a.begin(), *pa, *pb);
    auto adj = std::adjacent_find(v.begin(), v.end(), [](int x, int y) { return y - x > 10; });
    std::println("first gap > 10 after {}", *adj);
}
```

### Copying, transforming, removing

```cpp
#include <algorithm>
#include <cctype>
#include <numeric>
#include <print>
#include <string>
#include <vector>

void show(const char* label, const std::vector<int>& v) {
    std::print("{:<14}", label);
    for (int x : v) std::print(" {}", x);
    std::println("");
}

int main() {
    std::vector<int> v(10);
    std::iota(v.begin(), v.end(), 1);                                   // 1, 2, ..., 10
    std::vector<int> sq(v.size());
    std::transform(v.begin(), v.end(), sq.begin(), [](int x) { return x * x; });
    show("squares", sq);

    std::vector<int> sums(v.size());
    std::transform(v.begin(), v.end(), sq.begin(), sums.begin(), std::plus<>{});   // binary transform
    show("x + x^2", sums);

    std::replace_if(v.begin(), v.end(), [](int x) { return x % 3 == 0; }, 0);
    show("3s replaced", v);

    // remove doesn't remove! it moves the kept elements forward and returns the new logical end
    auto new_end = std::remove(v.begin(), v.end(), 0);
    std::println("after remove: size still {}, kept {}", v.size(), new_end - v.begin());
    v.erase(new_end, v.end());                                          // the erase-remove idiom
    show("erased", v);
    std::erase_if(sq, [](int x) { return x > 50; });                    // C++20 shorthand
    show("squares <= 50", sq);

    std::string s = "Hello, World";
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return std::toupper(c); });
    std::println("{}", s);

    std::vector<int> r{1, 1, 2, 2, 2, 3, 1};
    r.erase(std::unique(r.begin(), r.end()), r.end());                  // collapses *adjacent* duplicates
    show("unique", r);
    std::reverse(r.begin(), r.end());
    std::rotate(r.begin(), r.begin() + 1, r.end());
    show("rev + rotate", r);
}
```

Algorithms can't change a container's **size** (they only see iterators), which is why `remove`, `unique` and friends return a new logical end and leave the tail in a valid but unspecified state. Always follow them with `erase`, or use `std::erase`/`std::erase_if`.

### Sorting and selection

```cpp
#include <algorithm>
#include <print>
#include <string>
#include <vector>

struct Runner { std::string name; int minutes; };

int main() {
    std::vector<int> v{9, 4, 7, 1, 8, 2, 6, 3, 5};

    auto w = v;
    std::partial_sort(w.begin(), w.begin() + 3, w.end());           // only the 3 smallest, in order
    std::println("3 smallest: {} {} {}", w[0], w[1], w[2]);

    w = v;
    std::nth_element(w.begin(), w.begin() + 4, w.end());            // O(n): the element that would be 5th
    std::println("median: {}", w[4]);                               // left of it are smaller, right larger

    std::vector<Runner> race{{"Kip", 125}, {"Eliud", 121}, {"Paula", 135}, {"Mo", 125}, {"Joan", 135}};
    std::stable_sort(race.begin(), race.end(),
                     [](const Runner& a, const Runner& b) { return a.minutes < b.minutes; });
    for (const auto& r : race) std::print("{}({}) ", r.name, r.minutes);   // ties keep their original order
    std::println("");

    std::sort(v.begin(), v.end());
    std::println("is sorted: {}", std::is_sorted(v.begin(), v.end()));
}
```

`std::sort` is introsort: O(n log n) in the worst case and very fast, but not **stable** (equal elements may be reordered). `std::stable_sort` keeps equal elements in their original order (merge sort). When you only need the top k, `partial_sort` is cheaper; for a single order statistic (median, percentile), `nth_element` is O(n) on average. Explore the algorithms step by step:

:::widget sortviz
:::

### Binary search on sorted data

On a sorted range, searching is O(log n). The binary-search family returns iterators (positions) rather than just yes/no:

```cpp
#include <algorithm>
#include <print>
#include <vector>

int main() {
    std::vector<int> v{1, 3, 3, 3, 5, 8, 13, 21};
    std::println("contains 8? {}", std::binary_search(v.begin(), v.end(), 8));
    auto lo = std::lower_bound(v.begin(), v.end(), 3);     // first element >= 3
    auto hi = std::upper_bound(v.begin(), v.end(), 3);     // first element > 3
    std::println("3 occupies indices [{}, {}), count {}", lo - v.begin(), hi - v.begin(), hi - lo);
    auto [a, b] = std::equal_range(v.begin(), v.end(), 4); // empty range where 4 would go
    std::println("4 would be inserted at index {}", a - v.begin());
    v.insert(std::upper_bound(v.begin(), v.end(), 4), 4);   // keep the vector sorted
    std::println("size now {}, still sorted: {}", v.size(), std::is_sorted(v.begin(), v.end()));
}
```

:::widget bsearch
:::

### Numeric algorithms

```cpp
#include <numeric>
#include <print>
#include <vector>

int main() {
    std::vector<double> x{1, 2, 3, 4}, y{2, 0.5, 1, 3};
    std::println("sum {}", std::accumulate(x.begin(), x.end(), 0.0));         // note 0.0, not 0!
    std::println("product {}", std::accumulate(x.begin(), x.end(), 1.0, std::multiplies<>{}));
    std::println("dot {}", std::inner_product(x.begin(), x.end(), y.begin(), 0.0));
    std::println("reduce {}", std::reduce(x.begin(), x.end()));                 // may reorder: parallelisable

    std::vector<double> cum(x.size()), diff(x.size());
    std::partial_sum(x.begin(), x.end(), cum.begin());                           // running totals
    std::adjacent_difference(cum.begin(), cum.end(), diff.begin());              // inverts partial_sum
    std::println("cumulative {} {} {} {}; differences {} {} {} {}", cum[0], cum[1], cum[2], cum[3],
                 diff[0], diff[1], diff[2], diff[3]);

    double sum_sq = std::transform_reduce(x.begin(), x.end(), 0.0, std::plus<>{},
                                          [](double v) { return v * v; });
    std::println("sum of squares {}", sum_sq);
}
```

A classic bug: `std::accumulate(v.begin(), v.end(), 0)` on a `vector<double>` uses the type of the initial value, `int`, truncating at every step. `std::reduce` and `std::transform_reduce` may combine elements in any order (so they can be parallelised and vectorised, Module 24); `accumulate` is strictly left to right.

:::quiz multi
Which of these are bugs? (Select all that apply.)
- [x] `std::accumulate(v.begin(), v.end(), 0)` to sum a `std::vector<double>`
- [x] `std::remove(v.begin(), v.end(), x);` alone, expecting `v.size()` to shrink
- [ ] `std::sort(v.begin(), v.end(), std::greater<>{})` to sort descending
- [x] `std::binary_search` on an unsorted vector
- [x] `std::copy(a.begin(), a.end(), b.begin())` when `b` is empty
> Summing with an `int` initial value truncates every partial sum. `remove` returns a new logical end and needs a following `erase`. Sorting with `std::greater` is correct. Binary search requires sorted (partitioned) input; on unsorted data its result is meaningless. Copying into an empty vector writes past its end; use `std::back_inserter(b)` or size `b` first.
:::

## 15.4 Ranges and projections

The C++20 `std::ranges::` versions of the algorithms take a whole range and are constrained by concepts (better errors). They also accept a **projection**: a function applied to each element before comparison or testing, which removes most custom comparators:

```cpp
#include <algorithm>
#include <print>
#include <string>
#include <vector>

struct Element { std::string symbol; int z; double mass; };

int main() {
    std::vector<Element> table{{"O", 8, 15.999}, {"H", 1, 1.008}, {"Fe", 26, 55.845}, {"C", 6, 12.011}};

    std::ranges::sort(table, {}, &Element::z);                         // sort by atomic number
    for (const auto& e : table) std::print("{} ", e.symbol);
    std::println("");

    std::ranges::sort(table, std::ranges::greater{}, &Element::mass);  // heaviest first
    std::println("heaviest: {}", table.front().symbol);

    auto it = std::ranges::find(table, "C", &Element::symbol);         // find by member
    std::println("carbon mass {}", it->mass);

    auto [lightest, heaviest] = std::ranges::minmax(table, {}, &Element::mass);
    std::println("{} .. {}", lightest.symbol, heaviest.symbol);
    std::println("count with z < 10: {}", std::ranges::count_if(table, [](int z) { return z < 10; }, &Element::z));
}
```

`{}` stands for the default comparator `std::ranges::less`. Module 16 continues with range **views**, which compose algorithms lazily.

## 15.5 Writing your own iterator

To make your own container work with range-`for` and all algorithms, give it `begin()` and `end()` returning iterators that satisfy the right concept. Here is a forward iterator over a singly linked list:

```cpp
#include <algorithm>
#include <cstddef>
#include <iterator>
#include <memory>
#include <print>

template <typename T>
class Stack {                                    // a singly linked stack: push/pop at the front
    struct Node { T value; std::unique_ptr<Node> next; };
public:
    void push(T v) { head_ = std::make_unique<Node>(Node{std::move(v), std::move(head_)}); }

    class iterator {
    public:
        using value_type = T;                        // the five member types the iterator concepts look for
        using difference_type = std::ptrdiff_t;
        using reference = T&;
        using pointer = T*;
        using iterator_category = std::forward_iterator_tag;

        iterator() = default;
        explicit iterator(Node* n) : n_(n) {}
        T& operator*() const { return n_->value; }
        T* operator->() const { return &n_->value; }
        iterator& operator++() { n_ = n_->next.get(); return *this; }
        iterator operator++(int) { iterator old = *this; ++*this; return old; }
        bool operator==(const iterator&) const = default;
    private:
        Node* n_ = nullptr;
    };

    iterator begin() { return iterator(head_.get()); }
    iterator end() { return iterator(); }           // one past the last node: a null pointer

private:
    std::unique_ptr<Node> head_;
};

static_assert(std::forward_iterator<Stack<int>::iterator>);   // the concept checks our iterator

int main() {
    Stack<int> s;
    for (int x : {5, 3, 8, 1}) s.push(x);
    for (int x : s) std::print("{} ", x);                       // range-for works
    std::println("");
    std::println("max {}, contains 3: {}", *std::ranges::max_element(s), std::ranges::find(s, 3) != s.end());
    std::ranges::replace(s, 8, 80);                              // a modifying algorithm
    std::println("count >= 5: {}", std::ranges::count_if(s, [](int x) { return x >= 5; }));
}
```

The `static_assert` is the best test: if the iterator lacks something (a default constructor, postfix `++`, `==`), the concept check fails at compile time with the missing requirement named. For bidirectional or random-access iterators, add `--`, `+=`, `-`, `[]` and `<=>`.

:::quiz single
What does `std::unique(v.begin(), v.end())` do to `std::vector<int> v{1, 1, 2, 1, 1, 3}`?
- [ ] Removes all duplicates, leaving `{1, 2, 3}` and shrinking the vector
- [x] Collapses *adjacent* duplicates, moving `1 2 1 3` to the front and returning an iterator to the new logical end; the size stays 6
- [ ] Sorts the vector and removes duplicates
- [ ] Returns `true` if all elements are distinct
> `unique` only removes consecutive equal elements and, like every algorithm, can't change the container's size: it returns the new logical end, and the tail must be erased (`v.erase(it, v.end())`). To remove all duplicates, sort first.
:::

:::exercise Algorithms instead of loops
Implement these functions **without writing any loop** (`for`, `while`), using only standard algorithms:

- `double median(std::vector<double> v)`: with `std::nth_element` (for an even size, the mean of the two middle elements; `0.0` if empty).
- `std::vector<int> top_k(const std::vector<int>& v, std::size_t k)`: the k largest values in decreasing order (fewer if `v` is smaller), with `std::partial_sort_copy`.
- `std::vector<double> standardise(const std::vector<double>& v)`: `(x − mean) / sd` for each element (population sd; return a copy of `v` unchanged if sd is 0), with `std::accumulate`/`std::transform_reduce` and `std::transform`.
- `bool is_permutation_of_range(const std::vector<int>& v)`: true if `v` contains exactly the numbers `1 … v.size()` in some order (`std::is_permutation` with an `std::iota` range).

```cpp starter
#include <vector>

double median(std::vector<double> v) { return 0.0; }
std::vector<int> top_k(const std::vector<int>& v, std::size_t k) { return {}; }
std::vector<double> standardise(const std::vector<double>& v) { return v; }
bool is_permutation_of_range(const std::vector<int>& v) { return false; }
```

```cpp solution
#include <algorithm>
#include <cmath>
#include <functional>
#include <numeric>
#include <vector>

double median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    auto n = v.size();
    auto mid = v.begin() + static_cast<std::ptrdiff_t>(n / 2);
    std::nth_element(v.begin(), mid, v.end());
    if (n % 2 == 1) return *mid;
    double upper = *mid;
    double lower = *std::max_element(v.begin(), mid);        // the largest of the lower half
    return 0.5 * (lower + upper);
}

std::vector<int> top_k(const std::vector<int>& v, std::size_t k) {
    std::vector<int> out(std::min(k, v.size()));
    std::partial_sort_copy(v.begin(), v.end(), out.begin(), out.end(), std::greater<>{});
    return out;
}

std::vector<double> standardise(const std::vector<double>& v) {
    if (v.empty()) return v;
    double n = static_cast<double>(v.size());
    double mean = std::accumulate(v.begin(), v.end(), 0.0) / n;
    double ss = std::transform_reduce(v.begin(), v.end(), 0.0, std::plus<>{},
                                      [mean](double x) { return (x - mean) * (x - mean); });
    double sd = std::sqrt(ss / n);
    if (sd == 0.0) return v;
    std::vector<double> out(v.size());
    std::transform(v.begin(), v.end(), out.begin(), [=](double x) { return (x - mean) / sd; });
    return out;
}

bool is_permutation_of_range(const std::vector<int>& v) {
    std::vector<int> expected(v.size());
    std::iota(expected.begin(), expected.end(), 1);
    return std::is_permutation(v.begin(), v.end(), expected.begin(), expected.end());
}
```

```cpp tests
#include <vector>
int main() {
    check_close("median odd", median({5, 1, 4, 2, 3}), 3.0, 0.0);
    check_close("median even", median({8, 1, 4, 2}), 3.0, 0.0);
    check_close("median of one", median({7}), 7.0, 0.0);
    check_close("median empty", median({}), 0.0, 0.0);
    check_eq("top 3", top_k({5, 1, 9, 3, 7, 9}, 3), std::vector<int>{9, 9, 7});
    check_eq("top k > size", top_k({2, 1}, 5), std::vector<int>{2, 1});
    check_eq("top 0", top_k({2, 1}, 0), std::vector<int>{});
    check_close("standardise", standardise({2, 4, 4, 4, 5, 5, 7, 9}),
                std::vector<double>{-1.5, -0.5, -0.5, -0.5, 0, 0, 1, 2}, 1e-12);
    check_close("constant data unchanged", standardise({3, 3, 3}), std::vector<double>{3, 3, 3}, 0.0);
    check("permutation", is_permutation_of_range({3, 1, 4, 2}));
    check("duplicate is not", !is_permutation_of_range({1, 2, 2}));
    check("out of range is not", !is_permutation_of_range({1, 2, 4}));
    check("empty is (trivially)", is_permutation_of_range({}));
    return check_done();
}
```

**Line by line.** `nth_element` places the element that belongs at `mid` there, with everything before it no larger, in O(n) on average. For an even size, the other middle element is the largest of the first half, found with `max_element` over `[begin, mid)`. `partial_sort_copy` sorts just enough to fill the output range with the smallest elements under the comparator; with `std::greater<>` that means the largest, in descending order. `standardise` computes the mean with `accumulate` (initial value `0.0`, so the sum is in `double`) and the sum of squared deviations with `transform_reduce`; the lambdas capture `mean` and `sd` by value. `std::is_permutation` compares multisets of elements, so it rejects duplicates and missing values.
:::

:::exercise A counting range with its own iterator
Write a class `Range` representing the arithmetic sequence `start, start + step, …` up to but not including `stop` (like Python's `range`), for `long long` values and `step > 0`. It must **not** store the elements: its iterator computes them. Give it `begin()`/`end()` with an iterator that satisfies `std::forward_iterator`, plus `size()`. Then `std::ranges::count_if`, `std::ranges::find`, `std::ranges::max` and range-`for` must work on it.

```cpp starter
class Range {
public:
    Range(long long start, long long stop, long long step = 1) {}
    long long size() const { return 0; }
};
```

```cpp solution
#include <cstddef>
#include <iterator>

class Range {
public:
    Range(long long start, long long stop, long long step = 1)
        : start_(start), step_(step), count_(stop > start ? (stop - start + step - 1) / step : 0) {}

    class iterator {
    public:
        using value_type = long long;
        using difference_type = std::ptrdiff_t;
        using reference = long long;               // elements are computed: dereferencing returns a value
        using iterator_category = std::forward_iterator_tag;

        iterator() = default;
        iterator(long long value, long long step) : value_(value), step_(step) {}
        long long operator*() const { return value_; }
        iterator& operator++() { value_ += step_; return *this; }
        iterator operator++(int) { iterator old = *this; ++*this; return old; }
        bool operator==(const iterator& o) const { return value_ == o.value_; }
    private:
        long long value_ = 0, step_ = 1;
    };

    iterator begin() const { return iterator(start_, step_); }
    iterator end() const { return iterator(start_ + count_ * step_, step_); }
    long long size() const { return count_; }

private:
    long long start_, step_, count_;
};
```

```cpp tests
#include <algorithm>
#include <iterator>
#include <vector>
int main() {
    static_assert(std::forward_iterator<Range::iterator>);
    Range r(0, 10, 3);                          // 0 3 6 9
    std::vector<long long> got;
    for (long long x : r) got.push_back(x);
    check_eq("elements", got, std::vector<long long>{0, 3, 6, 9});
    check_eq("size", r.size(), 4LL);
    check_eq("count of odd", std::ranges::count_if(r, [](long long x) { return x % 2 != 0; }), std::ptrdiff_t{2});
    check("find 6", std::ranges::find(r, 6) != r.end());
    check("find 7 fails", std::ranges::find(r, 7) == r.end());
    check_eq("max", std::ranges::max(r), 9LL);
    check_eq("empty range", Range(5, 5).size(), 0LL);
    check_eq("stop before start", Range(5, 1).size(), 0LL);
    Range big(0, 3'000'000'000LL);
    check_eq("huge range without storage", big.size(), 3'000'000'000LL);
    check_eq("distance(begin, end)", std::distance(Range(1, 8, 2).begin(), Range(1, 8, 2).end()), std::ptrdiff_t{4});
    return check_done();
}
```

**Line by line.** The range stores only three numbers, so `Range(0, 3'000'000'000)` costs nothing. The number of elements is ⌈(stop − start)/step⌉, computed with integer arithmetic as `(stop - start + step - 1) / step`. The end iterator holds the first value *not* in the sequence, `start + count·step`, rather than `stop`: with step 3 and stop 10, the iterator goes 0, 3, 6, 9, 12 and would never equal 10. Dereferencing returns a value, not a reference (the `reference` type is `long long`), which is allowed for forward iterators since C++20 (it is how `std::views::iota` works). Equality compares only positions. The standard library already provides this as `std::views::iota` (Module 16).
:::

## Challenge questions

**1.** `std::find` on a `std::set` works, but is the wrong tool. Why, and what should you use?

:::answer Answer
`std::find` is a generic linear search: it walks every element through the iterators, O(n), ignoring the fact that a set is a sorted tree. `set.find(key)` (or `contains`) uses the tree structure for O(log n) lookups. The rule: when a container has a member function with the same name as an algorithm (`find`, `count`, `lower_bound`, `remove` for lists, `sort` for lists), the member is specialised for the container's structure and is better. Algorithms are for containers that don't know anything special about the operation.
:::

**2.** Why is `std::sort` not stable, and how does `std::stable_sort` achieve stability within O(n log n)?

:::answer Answer
`std::sort` is introsort: quicksort partitioning (moves elements long distances, so equal elements can swap order), switching to heapsort if recursion gets too deep, and insertion sort for small ranges. That keeps it in place and fast, at the cost of stability. `std::stable_sort` uses merge sort, whose merge step takes from the left run when elements are equal, preserving their order; it needs an O(n) temporary buffer (it tries to allocate one and falls back to an in-place O(n log² n) merge if allocation fails). Stability matters when sorting by one key after another, for instance first by name, then stably by department.
:::

**3.** Write the one-line algorithm-based expression that checks whether a string is a palindrome, and explain why it is efficient.

:::answer Answer
`std::equal(s.begin(), s.begin() + s.size() / 2, s.rbegin())` compares the first half with the reversed sequence, element by element, stopping at the first mismatch. It reads each character at most once, makes no copies (no reversed string is built) and works for any bidirectional range. With ranges: `std::ranges::equal(s | std::views::take(s.size() / 2), s | std::views::reverse | std::views::take(s.size() / 2))`.
:::

## Module project: a generic sorting library

**Goal.** Implement four sorting algorithms as templates over random-access iterators and a comparator, with the same interface as `std::sort(first, last, comp)`:

- **insertion sort** (stable, O(n²), fast for small or nearly sorted inputs);
- **merge sort** (stable, O(n log n), with a buffer), switching to insertion sort below 16 elements;
- **introsort** (quicksort with median-of-three pivots, switching to heapsort when the recursion depth exceeds 2 log₂ n, and to insertion sort for small ranges), which is what `std::sort` does;
- **heapsort** using `std::make_heap`/`std::pop_heap`.

Verify each on random data, sorted data, reversed data and many duplicates; check stability where promised; and compare the number of **comparisons** with `std::sort` and `std::stable_sort` using a counting comparator.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <bit>
#include <cstdint>
#include <functional>
#include <iterator>
#include <print>
#include <string>
#include <utility>
#include <vector>

template <std::random_access_iterator It, typename Comp>
void insertion_sort(It first, It last, Comp comp) {
    if (first == last) return;
    for (It i = std::next(first); i != last; ++i) {
        auto value = std::move(*i);
        It j = i;
        while (j != first && comp(value, *std::prev(j))) {   // strict: equal elements are not moved past each other
            *j = std::move(*std::prev(j));
            --j;
        }
        *j = std::move(value);
    }
}

template <std::random_access_iterator It, typename Comp>
void merge_sort_impl(It first, It last, Comp comp, std::vector<std::iter_value_t<It>>& buf) {
    auto n = last - first;
    if (n <= 16) { insertion_sort(first, last, comp); return; }
    It mid = first + n / 2;
    merge_sort_impl(first, mid, comp, buf);
    merge_sort_impl(mid, last, comp, buf);
    if (!comp(*mid, *std::prev(mid))) return;                 // already in order: nothing to merge
    buf.assign(std::make_move_iterator(first), std::make_move_iterator(mid));
    auto a = buf.begin();
    It b = mid, out = first;
    while (a != buf.end() && b != last) {
        if (comp(*b, *a)) *out++ = std::move(*b++);           // take from the right only if strictly smaller: stable
        else *out++ = std::move(*a++);
    }
    std::move(a, buf.end(), out);                              // the rest of the left half (right is in place)
}

template <std::random_access_iterator It, typename Comp>
void merge_sort(It first, It last, Comp comp) {
    std::vector<std::iter_value_t<It>> buf;
    buf.reserve(static_cast<std::size_t>((last - first) / 2 + 1));
    merge_sort_impl(first, last, comp, buf);
}

template <std::random_access_iterator It, typename Comp>
void heap_sort(It first, It last, Comp comp) {
    std::make_heap(first, last, comp);                         // O(n)
    for (It end = last; end - first > 1; --end) std::pop_heap(first, end, comp);   // largest to the back
}

template <std::random_access_iterator It, typename Comp>
void introsort_impl(It first, It last, Comp comp, int depth) {
    while (last - first > 16) {
        if (depth-- == 0) { heap_sort(first, last, comp); return; }     // quicksort going badly: bail out
        It mid = first + (last - first) / 2, back = std::prev(last);
        // median of three: order *first, *mid, *back, then use *mid as the pivot
        if (comp(*mid, *first)) std::iter_swap(mid, first);
        if (comp(*back, *mid)) std::iter_swap(back, mid);
        if (comp(*mid, *first)) std::iter_swap(mid, first);
        auto pivot = *mid;
        It i = first, j = back;
        while (true) {                                          // Hoare partition
            while (comp(*i, pivot)) ++i;
            while (comp(pivot, *j)) --j;
            if (i >= j) break;
            std::iter_swap(i, j);
            ++i; --j;
        }
        // recurse into the smaller part, loop on the larger: O(log n) stack depth
        if (j + 1 - first < last - (j + 1)) { introsort_impl(first, j + 1, comp, depth); first = j + 1; }
        else { introsort_impl(j + 1, last, comp, depth); last = j + 1; }
    }
    insertion_sort(first, last, comp);
}

template <std::random_access_iterator It, typename Comp = std::less<>>
void intro_sort(It first, It last, Comp comp = {}) {
    auto n = static_cast<std::uint64_t>(last - first);
    int depth = 2 * static_cast<int>(std::bit_width(n));        // about 2 log2(n)
    introsort_impl(first, last, comp, depth);
}

// ---- testing ---------------------------------------------------------------------------------------
struct Item { int key; int original_index; };

std::vector<Item> make_data(const std::string& kind, int n) {
    std::vector<Item> v(n);
    std::uint32_t s = 12345;
    for (int i = 0; i < n; ++i) {
        s = s * 1664525u + 1013904223u;
        int key = kind == "random" ? static_cast<int>(s >> 8) % 1'000'000
                : kind == "sorted" ? i
                : kind == "reversed" ? n - i
                : static_cast<int>(s >> 8) % 10;                  // "few distinct": many duplicates
        v[i] = {key, i};
    }
    return v;
}

template <typename Sorter>
void run(const char* name, Sorter sorter, bool must_be_stable, int n = 20'000) {
    std::print("{:<15}", name);
    for (std::string kind : {"random", "sorted", "reversed", "few distinct"}) {
        auto v = make_data(kind, n);
        long long comparisons = 0;
        auto comp = [&](const Item& a, const Item& b) { ++comparisons; return a.key < b.key; };
        sorter(v.begin(), v.end(), comp);
        bool sorted = std::ranges::is_sorted(v, {}, &Item::key);
        bool stable = std::ranges::is_sorted(v, [](const Item& a, const Item& b) {
            return a.key != b.key ? a.key < b.key : a.original_index < b.original_index; });
        std::print(" {:>10}{}{}", comparisons, sorted ? "" : " UNSORTED!", must_be_stable && !stable ? " UNSTABLE!" : "");
    }
    std::println("");
}

int main() {
    std::println("comparisons for n = 20000:   random     sorted   reversed  few distinct");
    run("std::sort", [](auto f, auto l, auto c) { std::sort(f, l, c); }, false);
    run("std::stable_sort", [](auto f, auto l, auto c) { std::stable_sort(f, l, c); }, true);
    run("intro_sort", [](auto f, auto l, auto c) { intro_sort(f, l, c); }, false);
    run("merge_sort", [](auto f, auto l, auto c) { merge_sort(f, l, c); }, true);
    run("heap_sort", [](auto f, auto l, auto c) { heap_sort(f, l, c); }, false);
    std::println("n = 2000 only:");
    run("insertion_sort", [](auto f, auto l, auto c) { insertion_sort(f, l, c); }, true, 2'000);
    run("std::sort", [](auto f, auto l, auto c) { std::sort(f, l, c); }, false, 2'000);

    std::vector<std::string> words{"pear", "fig", "apple", "kiwi", "banana", "date"};
    intro_sort(words.begin(), words.end());
    for (const auto& w : words) std::print("{} ", w);
    std::println("");
}
```

**Interfaces.** Each algorithm is constrained with `std::random_access_iterator` and takes the comparator as a template parameter, exactly like `std::sort`, so it works with vectors, arrays, deques and raw pointers, for any element type, and the comparator call can be inlined. `std::iter_value_t<It>` names the element type for the merge buffer.

**Insertion sort** shifts larger elements right and drops the current one into the gap; the strict comparison keeps equal elements in order (stable). It costs about n²/4 comparisons on random data, but only n − 1 on sorted data, which is why the other algorithms use it for small ranges.

**Merge sort** sorts both halves, then merges them, moving only the left half into the buffer (the right half is already where the output goes). Taking from the right only when it is *strictly* smaller makes it stable. The "already in order" check makes it O(n) on sorted input.

**Introsort.** Quicksort with a median-of-three pivot (robust on sorted and reversed data) and Hoare partitioning (efficient with many duplicates, since equal elements are split between both sides). Recursing into the smaller part and looping on the larger bounds the stack depth by log₂ n. If the recursion goes deeper than 2 log₂ n, an adversarial input is making quicksort quadratic, so that range is finished with heapsort, which guarantees O(n log n). Small ranges go to insertion sort.

**Results.** On 20 000 random items (n log₂ n ≈ 286 000), introsort and `std::sort` need about 320 000–335 000 comparisons, merge sort and `std::stable_sort` about 275 000 (merging is comparison-efficient), and heapsort about 293 000 (libstdc++'s `pop_heap` uses Floyd's bottom-up trick); heapsort is still slower in *time*, because it jumps around the array and defeats the cache, which is why it is only the fallback. On sorted input, merge sort needs only n − 1 comparisons. Insertion sort needs about n²/4 ≈ 10⁶ comparisons on 2 000 random items, about 40× more than `std::sort`, but only n − 1 on sorted input. The stability check (equal keys must keep their original order) passes for both merge sorts, while introsort and heapsort are unstable, as expected; all results are sorted.

**Extensions.** Count element moves as well as comparisons; add radix sort for integer keys (no comparisons at all); try a pattern-defeating quicksort (pdqsort, used by Rust and Boost); measure time as well (Module 22), where branch prediction and cache effects make "fewer comparisons" not always "faster".
:::
