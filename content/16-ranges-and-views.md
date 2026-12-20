---
title: Ranges and Views
part: Part III · The Standard Library
focus: ★★ Important
time: 7 h
summary: Composable, lazy data pipelines. What a range is; views as lightweight, lazy adaptors combined with the pipe operator; the view toolbox: filter, transform, take and drop (and their _while forms), reverse, iota, keys/values/elements, split, join and join_with, zip and zip_transform, enumerate, chunk, chunk_by, slide, stride, pairwise and adjacent_transform, cartesian_product, repeat; materialising with std::ranges::to; fold_left and contains; laziness and its consequences; lifetime rules (borrowed ranges and std::ranges::dangling); caching in filter views and const iteration; when to use views and when plain algorithms. Project: a sensor-data analysis pipeline written almost entirely with views.
---

Module 15's algorithms are **eager**: `std::transform` writes every result into an output range right away, and a pipeline of several steps needs a temporary container between each. C++20 **views** are the lazy alternative: a view describes a computation over a range without performing it; elements are produced one at a time, on demand, as you iterate. Views compose with the pipe operator `|` into readable pipelines with **no intermediate containers**:

```cpp
#include <print>
#include <ranges>
#include <vector>

int main() {
    std::vector<int> data{5, 12, 7, 3, 18, 20, 9, 14};
    auto pipeline = data
                  | std::views::filter([](int x) { return x % 2 == 0; })     // even numbers
                  | std::views::transform([](int x) { return x * x; })       // squared
                  | std::views::take(3);                                     // the first three
    for (int x : pipeline) std::print("{} ", x);     // only now is anything computed
    std::println("");
}
```

Read it left to right like a Unix shell pipeline: take the data, keep the even numbers, square them, stop after three. Nothing is computed when `pipeline` is defined; iterating pulls elements through the chain one by one, and stops as soon as three have been produced, so `20` and `14` are never even looked at.

## 16.1 Ranges and views

A **range** is anything with `begin()` and `end()` (formally, satisfying `std::ranges::range`): containers, arrays, strings, views. A **view** is a range that is cheap to copy (O(1)) and usually doesn't own its elements: it refers to another range and transforms how it is seen. `std::string_view` and `std::span` are views; the views in `<ranges>` (namespace `std::views`, an alias for `std::ranges::views`) add computation.

Each view is a small object holding a reference to its source plus any parameters (a predicate, a count). Applying `| std::views::filter(pred)` creates a `filter_view` wrapping the source; adding `| transform(f)` wraps that, and so on. The pipeline's type is a nested template, which is why you write `auto`.

```cpp
#include <print>
#include <ranges>

int main() {
    auto squares = std::views::iota(1)                       // 1, 2, 3, ... (infinite!)
                 | std::views::transform([](long long n) { return n * n; });
    for (auto s : squares | std::views::take_while([](long long s) { return s < 100; })) std::print("{} ", s);
    std::println("");

    for (int i : std::views::iota(0, 5) | std::views::reverse) std::print("{} ", i);   // 4 3 2 1 0
    std::println("");
}
```

Laziness makes **infinite ranges** possible: `std::views::iota(1)` counts forever, and `take_while` stops consuming it when the condition fails.

## 16.2 The view toolbox

### Selecting and slicing

```cpp
#include <print>
#include <ranges>
#include <vector>

void show(const char* label, auto&& r) {
    std::print("{:<12}", label);
    for (auto&& x : r) std::print(" {}", x);
    std::println("");
}

int main() {
    std::vector<int> v{1, 2, 3, 4, 5, 6, 7, 8, 9, 10};
    show("drop(7)", v | std::views::drop(7));
    show("take(2)", v | std::views::take(2));
    show("drop_while", v | std::views::drop_while([](int x) { return x < 8; }));
    show("stride(3)", v | std::views::stride(3));                 // every third: C++23
    show("reverse", v | std::views::reverse | std::views::take(3));
    show("filter", v | std::views::filter([](int x) { return x % 3 == 0; }));
}
```

### Transforming, pairing and numbering

```cpp
#include <map>
#include <print>
#include <ranges>
#include <string>
#include <vector>

int main() {
    std::vector<std::string> names{"H", "He", "Li", "Be"};
    std::vector<double> masses{1.008, 4.0026, 6.94, 9.0122};

    for (auto [i, name] : names | std::views::enumerate)          // (index, element): C++23
        std::print("{}:{} ", i + 1, name);
    std::println("");

    for (auto [name, mass] : std::views::zip(names, masses))      // pairs up ranges; stops at the shortest
        std::print("{}={} ", name, mass);
    std::println("");

    auto ratios = std::views::zip_transform([](double m, int z) { return m / z; }, masses, std::views::iota(1));
    for (double r : ratios) std::print("{:.3f} ", r);
    std::println("");

    std::map<std::string, int> ages{{"Ada", 36}, {"Alan", 41}, {"Grace", 85}};
    for (const auto& n : ages | std::views::keys) std::print("{} ", n);
    for (int a : ages | std::views::values) std::print("{} ", a);
    std::println("");
}
```

`views::keys` and `views::values` select the first and second element of pair-like elements (`views::elements<N>` is the general form for tuples).

### Splitting, joining and grouping

```cpp
#include <print>
#include <ranges>
#include <string>
#include <string_view>
#include <vector>

int main() {
    std::string_view csv = "3.5,4.25,,7";
    for (auto field : csv | std::views::split(','))
        std::print("[{}]", std::string_view(field));               // each piece is a subrange of chars
    std::println("");

    std::vector<std::vector<int>> rows{{1, 2}, {3}, {}, {4, 5, 6}};
    for (int x : rows | std::views::join) std::print("{} ", x);     // flatten one level
    std::println("");

    std::vector<std::string> words{"modern", "cpp", "ranges"};
    auto sentence = words | std::views::join_with(' ') | std::ranges::to<std::string>();
    std::println("'{}'", sentence);

    std::vector<int> runs{1, 1, 2, 2, 2, 3, 1, 1};
    for (auto group : runs | std::views::chunk_by(std::ranges::equal_to{}))   // runs of equal elements
        std::print("{}x{} ", std::ranges::distance(group), group.front());
    std::println("");

    std::vector<int> seq{1, 2, 3, 4, 5, 6, 7};
    for (auto c : seq | std::views::chunk(3)) std::print("{} ", std::ranges::distance(c));   // 3 3 1
    std::println("");
}
```

### Windows over neighbours

```cpp
#include <algorithm>
#include <print>
#include <ranges>
#include <vector>

int main() {
    std::vector<double> temps{14.1, 14.8, 15.9, 15.2, 17.4, 18.0, 16.5};
    for (auto window : temps | std::views::slide(3)) {               // overlapping windows of 3
        double s = 0;
        for (double t : window) s += t;
        std::print("{:.2f} ", s / 3);
    }
    std::println("(3-point moving average)");

    for (auto [a, b] : temps | std::views::pairwise) std::print("{:+.1f} ", b - a);   // consecutive pairs
    std::println("(changes)");

    auto diffs = temps | std::views::adjacent_transform<2>([](double a, double b) { return b - a; });
    std::println("largest rise {:.1f}", std::ranges::max(diffs));
}
```

### Combinations

```cpp
#include <print>
#include <ranges>

int main() {
    // all (a, b, c) with a < b < c <= 20 and a^2 + b^2 = c^2
    auto n = std::views::iota(1, 21);
    for (auto [a, b, c] : std::views::cartesian_product(n, n, n)) {
        if (a < b && b < c && a * a + b * b == c * c) std::print("({},{},{}) ", a, b, c);
    }
    std::println("");
    for (auto s : std::views::repeat('-') | std::views::take(20)) std::print("{}", s);
    std::println("");
}
```

## 16.3 Materialising and folding

A view isn't a container. To keep the results, or to use an algorithm that needs a real container, **materialise** with `std::ranges::to` (C++23):

```cpp
#include <algorithm>
#include <map>
#include <print>
#include <ranges>
#include <string>
#include <vector>

int main() {
    auto evens = std::views::iota(1, 21)
               | std::views::filter([](int x) { return x % 2 == 0; })
               | std::ranges::to<std::vector>();                      // std::vector<int>
    std::println("{} evens, last {}", evens.size(), evens.back());

    std::vector<std::string> words{"apple", "fig", "banana"};
    auto lengths = words
                 | std::views::transform([](const std::string& w) { return std::pair{w, w.size()}; })
                 | std::ranges::to<std::map>();                      // std::map<std::string, std::size_t>
    std::println("banana has {} letters", lengths["banana"]);

    auto total = std::ranges::fold_left(evens, 0, std::plus<>{});     // C++23: a range-based accumulate
    std::println("sum {}, contains 14: {}", total, std::ranges::contains(evens, 14));
}
```

`std::ranges::fold_left(r, init, op)` is the range version of `accumulate`; `fold_left_first` uses the first element as the initial value (returning an `optional`).

:::quiz multi
Which statements about views are true? (Select all that apply.)
- [x] Creating a pipeline like `v | std::views::transform(f)` doesn't call `f` yet
- [ ] A view always owns a copy of the elements it shows
- [x] `std::views::iota(1)` is infinite, and can be used safely with `take` or `take_while`
- [x] `std::ranges::to<std::vector>()` evaluates the pipeline and stores the results
- [ ] A `transform` view calls `f` exactly once per element, no matter how many times it is iterated
> Views are lazy and normally refer to their source rather than owning it. Infinite views are fine as long as something stops the iteration. `ranges::to` materialises. A `transform` view calls `f` every time an element is dereferenced, so iterating twice (or dereferencing an iterator twice) calls it again: materialise if `f` is expensive.
:::

## 16.4 Laziness has consequences

**Repeated work.** A view recomputes on every iteration. Filtering a million elements and iterating the view three times filters three times. If you'll use results several times, materialise them once.

**Side effects in the functions.** Lambdas in `filter` and `transform` may be called more or fewer times than you expect (a `filter` followed by a `transform` evaluates the predicate while searching, and `transform` per dereference). Keep them pure: no counters, no I/O.

**Filter views cache and can't be iterated as `const`.** To make `begin()` O(1) on repeated calls, `filter_view` (and `drop_while_view`, `chunk_by_view`, …) caches the first matching position after the first `begin()` call. Consequences: such a view can't be iterated through a `const&` (a function taking `const auto& r` won't accept it; take `auto&& r` instead), and modifying the underlying data after iterating can leave the cache stale.

```cpp error
#include <print>
#include <ranges>
#include <vector>

void print_all(const auto& r) {                      // const: begin() of a filter_view isn't const
    for (auto x : r) std::print("{} ", x);
}

int main() {
    std::vector<int> v{1, 2, 3, 4};
    auto odd = v | std::views::filter([](int x) { return x % 2; });
    print_all(odd);                                  // error: no matching begin() for a const filter_view
}
```

Functions that accept views should take them as **forwarding references** (`auto&& r`) or by value (views are cheap to copy).

## 16.5 Lifetimes: views don't keep things alive

A view refers to its source, so the source must outlive it. Building a view over a temporary container is a classic bug:

```cpp error
#include <print>
#include <ranges>
#include <vector>

std::vector<int> make_data() { return {1, 2, 3, 4, 5}; }

int main() {
    auto first_three = make_data() | std::views::take(3);   // OK since C++23: the view owns the temporary
    for (int x : first_three) std::print("{} ", x);
    std::println("");

    auto it = std::ranges::find(make_data(), 3);             // the vector dies at the end of this line
    std::println("{}", *it);                                 // error: 'it' is std::ranges::dangling
}
```

The first case is safe: when you pipe an **rvalue** container, C++23 moves it into an `owning_view`, so the pipeline owns it. The second shows the library's protection: a ranges algorithm called on a temporary that would return an iterator into it returns `std::ranges::dangling` instead, which can't be dereferenced, so the bug is a compile error. Types whose iterators remain valid after the range object is destroyed (`std::string_view`, `std::span`, `iota`) are **borrowed ranges** and don't get this treatment.

But a view over an **lvalue** only refers to it, so storing such a view longer than the container lives (in a member, or by returning it from a function whose local it views) dangles, exactly like a `string_view` would. Return materialised containers from functions, or views over data you received by reference.

## 16.6 Views or algorithms?

Use views to express **pipelines** of element-wise steps (filter, transform, take, zip, windows) without temporaries, especially when only part of the data is needed. Use algorithms for operations that need the whole range at once (sorting, `nth_element`, `unique`) and for performance-critical inner loops on plain arrays, where a simple loop or algorithm sometimes optimises better than a deep view stack (compilers are good at flattening views, but not perfect, and debug builds are slow). As always, measure.

:::quiz single
What is printed by `for (int x : std::views::iota(1, 10) | std::views::filter([](int n) { return n % 3 == 0; }) | std::views::transform([](int n) { return n * n; })) std::print("{} ", x);`?
- [ ] `1 4 9 16 25 36 49 64 81`
- [x] `9 36 81`
- [ ] `3 6 9`
- [ ] Nothing: views must be materialised with `ranges::to` first
> `iota(1, 10)` yields 1 to 9; the filter keeps 3, 6 and 9; the transform squares them. Views can be iterated directly with range-`for`; `ranges::to` is only needed to store the results in a container.
:::

:::exercise Pipelines
Write each function with views (and at most a final `std::ranges::to`, `fold_left` or algorithm call); no explicit loops:

- `long long sum_odd_squares(int n)`: the sum of `k²` for odd `k` in `[1, n]`.
- `std::vector<std::string> long_words_upper(const std::vector<std::string>& words, std::size_t min_len)`: words with at least `min_len` characters, in upper case, in the original order.
- `std::vector<double> parse_numbers(std::string_view csv)`: split on `','`, skip empty fields, parse each with `std::stod` (convert each piece to `std::string` first).
- `std::vector<std::pair<std::size_t, char>> positions_of_vowels(std::string_view s)`: `(index, letter)` for each lowercase vowel.

```cpp starter
#include <string>
#include <string_view>
#include <utility>
#include <vector>

long long sum_odd_squares(int n) { return 0; }
std::vector<std::string> long_words_upper(const std::vector<std::string>& words, std::size_t min_len) { return {}; }
std::vector<double> parse_numbers(std::string_view csv) { return {}; }
std::vector<std::pair<std::size_t, char>> positions_of_vowels(std::string_view s) { return {}; }
```

```cpp solution
#include <algorithm>
#include <cctype>
#include <functional>
#include <ranges>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

long long sum_odd_squares(int n) {
    return std::ranges::fold_left(
        std::views::iota(1LL, static_cast<long long>(n) + 1)
            | std::views::filter([](long long k) { return k % 2 == 1; })
            | std::views::transform([](long long k) { return k * k; }),
        0LL, std::plus<>{});
}

std::vector<std::string> long_words_upper(const std::vector<std::string>& words, std::size_t min_len) {
    auto upper = [](std::string w) {
        for (char& c : w) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        return w;
    };
    return words
         | std::views::filter([min_len](const std::string& w) { return w.size() >= min_len; })
         | std::views::transform(upper)
         | std::ranges::to<std::vector>();
}

std::vector<double> parse_numbers(std::string_view csv) {
    return csv
         | std::views::split(',')
         | std::views::filter([](auto&& field) { return !std::ranges::empty(field); })
         | std::views::transform([](auto&& field) { return std::stod(std::string(std::string_view(field))); })
         | std::ranges::to<std::vector>();
}

std::vector<std::pair<std::size_t, char>> positions_of_vowels(std::string_view s) {
    return s
         | std::views::enumerate
         | std::views::filter([](auto&& p) { return std::string_view("aeiou").contains(std::get<1>(p)); })
         | std::views::transform([](auto&& p) {
               return std::pair{static_cast<std::size_t>(std::get<0>(p)), std::get<1>(p)};
           })
         | std::ranges::to<std::vector>();
}
```

```cpp tests
#include <string>
#include <utility>
#include <vector>
int main() {
    check_eq("sum of odd squares to 5", sum_odd_squares(5), 35LL);
    check_eq("sum to 0", sum_odd_squares(0), 0LL);
    check_eq("sum to 100000", sum_odd_squares(100'000), 166'666'666'650'000LL);
    check_eq("long words upper", long_words_upper({"a", "range", "is", "lazy"}, 4),
             std::vector<std::string>{"RANGE", "LAZY"});
    check_close("parse numbers", parse_numbers("1.5,,2,-3e2"), std::vector<double>{1.5, 2.0, -300.0}, 0.0);
    check_eq("parse empty", parse_numbers("").size(), std::size_t{0});
    auto v = positions_of_vowels("views");
    check("vowels in 'views'", v.size() == 2 && v[0] == std::pair<std::size_t, char>{1, 'i'} && v[1] == std::pair<std::size_t, char>{2, 'e'});
    return check_done();
}
```

**Line by line.** In `sum_odd_squares`, `iota` produces `long long`s (both bounds must have the same type), so squaring can't overflow for large n; `fold_left` with `0LL` sums in 64 bits. The upper-casing lambda takes its `std::string` **by value**, modifies its own copy and returns it, so the caller's words are untouched. `split` produces subranges of characters; converting one to `std::string_view` and then to `std::string` is needed because `std::stod` takes a string. Empty fields are dropped with `std::ranges::empty`. `enumerate` yields tuples `(index, element)` whose index is a signed `difference_type`; the tuple elements are read with `std::get`, since structured bindings aren't allowed in a lambda's parameter list. The predicates and transforms are pure, as views require.
:::

:::exercise Windows and groups
Using `slide`, `pairwise`, `chunk_by` and friends:

- `std::vector<double> moving_average(const std::vector<double>& v, std::size_t w)`: the means of all windows of `w` consecutive elements (empty if `w == 0` or `w > v.size()`).
- `std::size_t longest_increasing_run(const std::vector<int>& v)`: the length of the longest strictly increasing run of consecutive elements (0 for an empty vector).
- `std::string run_length_encode(std::string_view s)`: `"aaabccdddd"` → `"3a1b2c4d"`.

```cpp starter
#include <string>
#include <string_view>
#include <vector>

std::vector<double> moving_average(const std::vector<double>& v, std::size_t w) { return {}; }
std::size_t longest_increasing_run(const std::vector<int>& v) { return 0; }
std::string run_length_encode(std::string_view s) { return ""; }
```

```cpp solution
#include <algorithm>
#include <format>
#include <numeric>
#include <ranges>
#include <string>
#include <string_view>
#include <vector>

std::vector<double> moving_average(const std::vector<double>& v, std::size_t w) {
    if (w == 0 || w > v.size()) return {};
    return v
         | std::views::slide(static_cast<std::ptrdiff_t>(w))
         | std::views::transform([w](auto&& win) {
               return std::accumulate(win.begin(), win.end(), 0.0) / static_cast<double>(w);
           })
         | std::ranges::to<std::vector>();
}

std::size_t longest_increasing_run(const std::vector<int>& v) {
    if (v.empty()) return 0;
    auto runs = v | std::views::chunk_by([](int a, int b) { return a < b; });
    return std::ranges::max(runs | std::views::transform([](auto&& r) {
        return static_cast<std::size_t>(std::ranges::distance(r));
    }));
}

std::string run_length_encode(std::string_view s) {
    std::string out;
    for (auto group : s | std::views::chunk_by(std::ranges::equal_to{}))
        out += std::format("{}{}", std::ranges::distance(group), group.front());
    return out;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    check_close("moving average", moving_average({1, 2, 3, 4, 5}, 2), std::vector<double>{1.5, 2.5, 3.5, 4.5}, 1e-12);
    check_close("window = size", moving_average({2, 4, 6}, 3), std::vector<double>{4.0}, 1e-12);
    check_eq("window too large", moving_average({1, 2}, 3).size(), std::size_t{0});
    check_eq("window zero", moving_average({1, 2}, 0).size(), std::size_t{0});
    check_eq("longest run", longest_increasing_run({1, 2, 3, 1, 2, 3, 4, 0}), std::size_t{4});
    check_eq("all decreasing", longest_increasing_run({5, 4, 3}), std::size_t{1});
    check_eq("equal values break runs", longest_increasing_run({1, 1, 1}), std::size_t{1});
    check_eq("empty", longest_increasing_run({}), std::size_t{0});
    check_eq("rle", run_length_encode("aaabccdddd"), std::string("3a1b2c4d"));
    check_eq("rle single", run_length_encode("x"), std::string("1x"));
    check_eq("rle empty", run_length_encode(""), std::string(""));
    return check_done();
}
```

**Line by line.** `slide(w)` yields every window of `w` consecutive elements as a subrange of the original vector (no copying), and `accumulate` sums each one. That is O(n·w); Module 4's running-sum version is O(n), a reminder that elegant isn't always fastest. `chunk_by(pred)` splits wherever `pred(previous, next)` is false, so `a < b` yields maximal strictly increasing runs, and `equal_to` yields runs of equal characters: exactly run-length encoding. One explicit loop remains in `run_length_encode`, appending to a string, which is the clearest way to build text.
:::

## Challenge questions

**1.** Why does `v | std::views::filter(p) | std::views::reverse` work, but `std::views::iota(1) | std::views::reverse` doesn't compile?

:::answer Answer
`reverse` needs a bidirectional range with a reachable end (a *common* range, or one whose end iterator can be computed): it must start iterating from the last element. A filter over a vector is bidirectional and finite, so it can walk backwards from the end (skipping non-matching elements). `iota(1)` is infinite: its end is an `unreachable_sentinel`, so there is no last element to start from and the view's constraints aren't satisfied. `iota(1, 100) | reverse` works.
:::

**2.** A pipeline `data | filter(expensive_test) | transform(f) | take(10)` runs slower than expected when the result is iterated twice. Explain, and give two fixes.

:::answer Answer
Views are recomputed on each iteration: iterating twice calls `expensive_test` again on every element up to the tenth match, and `transform` calls `f` again for each element. (Within one iteration, `transform` also calls `f` on each dereference.) Fixes: materialise once with `| std::ranges::to<std::vector>()` and iterate the vector as often as needed; or restructure so the pipeline is consumed in a single pass (e.g. compute everything needed in one loop or one `fold_left`).
:::

**3.** Why can't you sort a `filter_view` with `std::ranges::sort`, while you can sort `v | std::views::take(5)`?

:::answer Answer
`ranges::sort` requires a random-access range whose elements can be swapped. A `filter_view` is at most bidirectional: to find the k-th matching element it must walk from the start, so it can't offer O(1) `it + n`. `take(5)` over a vector preserves random access (it just limits the size) and its elements are references to the vector's elements, so sorting it sorts the first five elements of the vector in place. To "sort the filtered elements", materialise them into a vector first, or partition the original data.
:::

## Module project: a sensor-data analysis pipeline

**Goal.** A weather station logs one temperature reading per minute, as text lines `minute,temperature` (some lines are corrupt). Write the analysis with views wherever possible:

1. parse the lines (`split`, `transform`, skip invalid lines with `filter` on an `std::optional`);
2. hourly statistics: group readings by hour with `chunk_by` on the hour, and print min/mean/max per hour;
3. anomaly detection: a reading is an anomaly if it differs from the mean of the 5 readings before it by more than 3 °C (`slide`, `zip`);
4. the longest warming streak (consecutive increasing readings, `chunk_by`);
5. a sparkline of hourly means using `▁▂▃▄▅▆▇█`.

The input is generated in the program (a daily cycle plus noise plus a few injected spikes and corrupt lines), so the run is reproducible.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <format>
#include <numeric>
#include <optional>
#include <print>
#include <ranges>
#include <string>
#include <string_view>
#include <vector>

namespace views = std::views;

struct Reading { int minute; double temp; };

// ---- synthetic input: 6 hours of minute data ---------------------------------------------------
std::vector<std::string> generate_log() {
    std::vector<std::string> lines;
    std::uint64_t s = 42;
    auto noise = [&s] { s = s * 6364136223846793005ULL + 1442695040888963407ULL;
                        return static_cast<double>(s >> 11) / 9007199254740992.0 - 0.5; };
    for (int m = 0; m < 360; ++m) {
        double t = 12.0 + 6.0 * std::sin((m - 90) * 3.141592653589793 / 360.0) + 0.8 * noise();
        if (m == 77 || m == 201 || m == 299) t += 9.0;                          // injected spikes
        if (m % 97 == 50) { lines.push_back(std::format("{},ERR", m)); continue; }   // corrupt lines
        lines.push_back(std::format("{},{:.2f}", m, t));
    }
    lines.push_back("garbage line");
    return lines;
}

std::optional<Reading> parse(std::string_view line) {
    auto comma = line.find(',');
    if (comma == std::string_view::npos) return std::nullopt;
    Reading r{};
    auto f1 = std::from_chars(line.data(), line.data() + comma, r.minute);
    auto f2 = std::from_chars(line.data() + comma + 1, line.data() + line.size(), r.temp);
    if (f1.ec != std::errc{} || f2.ec != std::errc{} || f2.ptr != line.data() + line.size()) return std::nullopt;
    return r;
}

int main() {
    const auto log = generate_log();

    // 1. parse: keep only valid lines
    auto readings = log
                  | views::transform(parse)
                  | views::filter([](const auto& o) { return o.has_value(); })
                  | views::transform([](const auto& o) { return *o; })
                  | std::ranges::to<std::vector>();
    std::println("{} lines, {} valid readings\n", log.size(), readings.size());

    // 2. hourly statistics
    std::vector<double> hourly_means;
    std::println("hour   n    min   mean    max");
    for (auto hour : readings | views::chunk_by([](const Reading& a, const Reading& b) {
                                    return a.minute / 60 == b.minute / 60; })) {
        auto temps = hour | views::transform(&Reading::temp);
        auto [lo, hi] = std::ranges::minmax(temps);
        double n = static_cast<double>(std::ranges::distance(temps));
        double mean = std::ranges::fold_left(temps, 0.0, std::plus<>{}) / n;
        hourly_means.push_back(mean);
        std::println("{:>4} {:>3} {:6.2f} {:6.2f} {:6.2f}", hour.front().minute / 60, n, lo, mean, hi);
    }

    // 3. anomalies: compare each reading with the mean of the 5 before it
    std::println("\nanomalies (> 3 C from the previous 5-reading mean):");
    auto previous_means = readings | views::slide(5) | views::transform([](auto&& w) {
        return std::ranges::fold_left(w | views::transform(&Reading::temp), 0.0, std::plus<>{}) / 5.0;
    });
    for (auto [mean, r] : views::zip(previous_means, readings | views::drop(5))) {
        if (std::abs(r.temp - mean) > 3.0)
            std::println("  minute {:3}: {:.2f} C vs recent mean {:.2f} C", r.minute, r.temp, mean);
    }

    // 4. longest warming streak
    auto streaks = readings | views::chunk_by([](const Reading& a, const Reading& b) { return b.temp > a.temp; });
    auto longest = std::ranges::max(streaks, {}, [](auto&& s) { return std::ranges::distance(s); });
    std::println("\nlongest warming streak: {} readings, minutes {} to {}, {:.2f} -> {:.2f} C",
                 std::ranges::distance(longest), longest.front().minute,
                 (*std::ranges::prev(std::ranges::end(longest))).minute,
                 longest.front().temp, (*std::ranges::prev(std::ranges::end(longest))).temp);

    // 5. sparkline of hourly means
    const std::string_view bars[] = {"▁", "▂", "▃", "▄", "▅", "▆", "▇", "█"};
    auto [lo, hi] = std::ranges::minmax(hourly_means);
    auto spark = hourly_means | views::transform([&](double m) {
        auto level = static_cast<std::size_t>(std::lround((m - lo) / (hi - lo) * 7));
        return bars[level];
    }) | views::join | std::ranges::to<std::string>();
    std::println("hourly means {:.1f}..{:.1f} C: {}", lo, hi, spark);
}
```

**Parsing as a pipeline.** `transform(parse)` turns each line into an `optional<Reading>`, `filter` keeps the engaged ones, and a second `transform` unwraps them; `ranges::to` materialises the result once, because it is used several times afterwards. (`views::filter` then `views::transform(*)` is the C++23 idiom; C++26 adds a more direct way.)

**Grouping by hour.** `chunk_by` with "same hour" as the predicate splits the minute series into hourly subranges without copying. Inside each group, `transform(&Reading::temp)` projects the readings to temperatures (a pointer to a data member is callable), and `minmax` and `fold_left` compute the statistics.

**Anomalies.** `slide(5)` gives the windows of five consecutive readings, so the k-th window's mean is "the mean of the five readings before reading k + 5". `zip` pairs those means with `readings | drop(5)`, aligning each reading with the window that precedes it. Exactly the three injected spikes, at minutes 77, 201 and 299, are reported. The readings right after a spike are compared with a window that *contains* the spike, whose mean is pulled up by about 1.8 °C: here that isn't enough to flag them, but with larger spikes a mean-based detector raises false alarms after each one, which a median of the window would avoid.

**Streaks and sparkline.** `chunk_by` with `b > a` splits the series into maximal increasing runs, and `ranges::max` with a projection on the run length finds the longest. The sparkline maps each hourly mean to one of eight Unicode bars and `views::join` concatenates them into one string. Over the six simulated hours, the temperature rises like a morning and peaks in the afternoon, which the sparkline shows at a glance.

**Extensions.** Read the log from a file (Module 18); replace the mean-based anomaly test with a median of the window; compute the hourly statistics in a single pass with `fold_left` over a struct accumulator; parallelise the parsing with `std::transform(std::execution::par, …)` (Module 24).
:::
