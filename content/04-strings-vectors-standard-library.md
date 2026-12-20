---
title: Strings, Vectors and the Standard Library Basics
part: Part I · Foundations
focus: ★★★ Core
time: 8 h
summary: The two types you will use more than any other. std::string: creating, joining, searching, slicing, comparing and converting text; the small-string optimisation; std::string_view for read-only access. std::vector: the dynamic array, size versus capacity, geometric growth (with a memory diagram), reserve, at versus operator[], inserting and erasing, invalidation, 2-D data. std::array for fixed sizes. A first look at the standard algorithms (sort, find, count, accumulate, min/max) and lambdas as arguments. Project: a text-statistics tool (word counts, word lengths, letter histogram).
---

The standard library is not an optional extra: it is how C++ is meant to be written. Two of its types appear in almost every program: **`std::string`** for text and **`std::vector`** for a sequence of values. Both manage their own memory: they grow when needed and free everything when they go out of scope, so you never write `new` or `delete` for them. This module teaches them thoroughly, and gives a first taste of the **algorithms** that work on them.

## 4.1 std::string

```cpp
#include <print>
#include <string>

int main() {
    std::string first = "Ada";
    std::string last{"Lovelace"};
    std::string full = first + " " + last;          // concatenation
    full += " (1815-1852)";                          // append

    std::println("{}", full);
    std::println("length {}, first char '{}', last char '{}'", full.size(), full[0], full.back());

    std::string line(20, '-');                       // 20 copies of '-'
    std::println("{}", line);

    for (char c : first) std::print("[{}]", c);      // iterate over characters
    std::println("");

    std::println("empty? {}", std::string{}.empty());
    std::println("compare: {} {}", first == "Ada", first < last);   // lexicographic comparison
}
```

A `std::string` is a sequence of `char`s that knows its own length and owns its storage. Compare this with C strings (`const char*`), which are arrays terminated by a `'\0'` byte: their length must be found by scanning, and their storage is managed by hand. String **literals** like `"Ada"` are still C strings; they convert to `std::string` automatically. With `using namespace std::literals;` you can write `"Ada"s` to get a `std::string` directly.

### Searching and slicing

```cpp
#include <print>
#include <string>

int main() {
    std::string path = "/home/ada/data/run_042.csv";

    auto slash = path.rfind('/');                   // last '/': position, or npos if absent
    std::string file = path.substr(slash + 1);       // from position to the end
    std::string dir = path.substr(0, slash);         // (position, length)
    std::println("dir '{}', file '{}'", dir, file);

    auto dot = file.find('.');
    std::string stem = file.substr(0, dot);
    std::println("stem '{}', extension '{}'", stem, file.substr(dot + 1));

    std::println("starts with /home? {}", path.starts_with("/home"));   // C++20
    std::println("ends with .csv?    {}", path.ends_with(".csv"));
    std::println("contains 'ada'?    {}", path.contains("ada"));        // C++23

    if (path.find("xyz") == std::string::npos) {
        std::println("'xyz' not found");
    }

    std::string s = "hello world";
    s.replace(0, 5, "HELLO");                         // replace 5 chars at position 0
    s.insert(5, ",");
    s.erase(s.size() - 1);                            // erase from position to the end
    std::println("{}", s);
}
```

`find` returns the position of the first match, or the special value `std::string::npos` (the largest `size_t`) if there is none. **Always test for `npos`** before using the result: `substr(npos + 1)` happens to give the whole string, but `substr(npos)` throws.

### Converting between numbers and text

```cpp
#include <charconv>
#include <print>
#include <string>

int main() {
    std::string s = std::to_string(42) + " and " + std::to_string(2.5);
    std::println("{}", s);                           // to_string uses 6 decimals for doubles

    std::string formatted = std::format("{:.3f} | {:>6} | {:#x}", 3.14159, 42, 255);
    std::println("{}", formatted);                   // std::format builds a string (C++20)

    int n = std::stoi("123");                        // throws std::invalid_argument on bad input
    double x = std::stod("6.02e23");
    std::println("{} {}", n + 1, x);

    // std::from_chars: no exceptions, no allocation, reports exactly how much was parsed
    std::string text = "2048 bytes";
    int value = 0;
    auto [ptr, ec] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (ec == std::errc{}) {
        std::println("parsed {}, rest '{}'", value, std::string_view(ptr, text.data() + text.size()));
    }
}
```

Use `std::format` (or `std::println` directly) for output, `std::stoi`/`std::stod` for quick parsing with exceptions, and `std::from_chars` for fast, careful parsing (it is the fastest and the only one that is locale-independent).

### Inside a string: the small-string optimisation

A `std::string` object is typically 32 bytes. Long strings keep their characters in a heap buffer; short strings (up to 15 characters in GCC's library) are stored **inside** the object itself, so creating them needs no allocation at all. This *small-string optimisation* is why short strings are cheap.

:::mem A short string lives inside the object; a long one points to the heap
```cpp
std::string a = "hi";
std::string b = "a string longer than fifteen chars";
```
@ 1 | a fits in the object's internal buffer: no heap allocation
stack main
  a : std::string = size=2 | cap=15 | data='hi' *
@ 2 | b is too long: its characters are on the heap, and b holds a pointer, the size and the capacity
stack main
  a : std::string = size=2 | cap=15 | data='hi'
  b : std::string = size=34 | cap=34 | ptr->#h1 *
heap
  #h1 : char[35] = 'a string longer than fifteen chars\0' *
:::

## 4.2 std::string_view

A **`std::string_view`** (C++17) is a lightweight, read-only *view* of characters stored somewhere else: just a pointer and a length. It is the best parameter type for functions that only read text, because it accepts a `std::string`, a string literal or part of a string, without copying anything:

```cpp
#include <print>
#include <string>
#include <string_view>

int count_vowels(std::string_view text) {
    int n = 0;
    for (char c : text) {
        if (std::string_view{"aeiouAEIOU"}.contains(c)) ++n;
    }
    return n;
}

int main() {
    std::string s = "Programming in C++";
    std::println("{}", count_vowels(s));            // from a std::string: no copy
    std::println("{}", count_vowels("Hello"));      // from a literal: no std::string created
    std::string_view word{s};
    word.remove_prefix(12);                          // just moves the view's start
    std::println("'{}' has {} vowels", word, count_vowels(word));
}
```

:::warn
**A view doesn't own its characters.** If the string it looks at is destroyed or modified, the view dangles. Never return a `string_view` to a local string, and never store one longer than the string it refers to. Use `std::string_view` for parameters; use `std::string` for anything you keep.
:::

```cpp error
#include <print>
#include <string>
#include <string_view>

std::string_view make_greeting(std::string_view name) {
    std::string result = "Hello, " + std::string(name) + "!";
    return result;                    // BUG: the view points into a string destroyed on return
}

int main() {
    std::println("{}", make_greeting("a reader with a long name"));
}
```

AddressSanitizer reports a *stack-use-after-return* or *heap-use-after-free*: the characters were freed when `result` was destroyed. The fix is to return `std::string`.

:::quiz multi
Which of these are safe? (Select all that apply.)
- [x] `void log(std::string_view msg)` called as `log("starting")`
- [ ] `std::string_view v = std::string("temp");` then printing `v` on the next line
- [x] `std::string s = "abc"; std::string_view v = s; std::println("{}", v);`
- [ ] Storing a `std::string_view` member in an object that outlives the string it was made from
- [x] Returning `std::string` by value from a function that builds text
> A literal lives for the whole program, so a view of it is always valid. `std::string("temp")` is a temporary destroyed at the end of the full statement, leaving `v` dangling on the next line. Viewing a live named string is fine as long as the string outlives the view and isn't modified in a way that reallocates. Returning a `std::string` by value is cheap (move or copy elision) and always safe.
:::

## 4.3 std::vector

`std::vector<T>` is a **dynamic array**: elements of type `T` stored contiguously in memory, with a size that can change.

```cpp
#include <print>
#include <vector>

// print a label and the elements (overloaded for int and double vectors)
void show(const char* label, const std::vector<int>& v) {
    std::print("{}:", label);
    for (int x : v) std::print(" {}", x);
    std::println("");
}

void show(const char* label, const std::vector<double>& v) {
    std::print("{}:", label);
    for (double x : v) std::print(" {}", x);
    std::println("");
}

int main() {
    std::vector<int> v;                      // empty
    for (int i = 1; i <= 5; ++i) v.push_back(i * i);    // append at the end

    std::vector<double> zeros(4);            // 4 elements, value-initialised to 0.0
    std::vector<double> ones(3, 1.0);        // 3 copies of 1.0
    std::vector<int> primes{2, 3, 5, 7, 11}; // these elements

    show("v", v);
    std::println("size {}", v.size());
    show("zeros", zeros);
    show("ones", ones);
    show("primes", primes);
    std::println("front {}, back {}, v[2] = {}", v.front(), v.back(), v[2]);

    v.pop_back();                            // remove the last element
    v.insert(v.begin(), 0);                  // insert at the front (shifts everything)
    v.erase(v.begin() + 2);                  // erase the element at index 2
    show("v", v);

    v.clear();
    std::println("after clear: size {}, empty {}", v.size(), v.empty());
}
```

C++23 also lets `std::println("{}", v)` format a whole vector as `[1, 4, 9]` (*range formatting*). GCC supports it from version 15; this course compiles with GCC 14, so examples print elements with a loop.

### Size and capacity

A vector keeps a heap buffer that is usually larger than needed: **`size()`** is the number of elements, **`capacity()`** the number that fit before a new buffer is needed. When `push_back` finds the buffer full, the vector allocates a bigger one (GCC doubles it), **moves** every element across and frees the old buffer. Because the capacity grows geometrically, n `push_back`s cost O(n) in total: **amortised constant time** each.

:::mem push_back on a full vector: allocate, move, free
```cpp
std::vector<int> v{10, 20};   // capacity 2
v.push_back(30);
```
@ 1 | v owns a heap buffer with size 2 and capacity 2
stack main
  v : std::vector<int> = size=2 | cap=2 | data->#b1 *
heap
  #b1 : int[2] = 10 | 20 *
@ 2 | push_back(30): no room. A new buffer of capacity 4 is allocated and the elements are moved
stack main
  v : std::vector<int> = size=2 | cap=2 | data->#b1
heap
  #b1 : int[2] = 10 | 20
  #b2 : int[4] = 10 | 20 | ? | ? *
@ 2 | 30 is constructed in place, the old buffer is freed, v points at the new one
stack main
  v : std::vector<int> = size=3 | cap=4 | data->#b2 *
heap
  #b1 (freed) : int[2] = 10 | 20
  #b2 : int[4] = 10 | 20 | 30 | ? *
:::

```cpp
#include <print>
#include <vector>

int main() {
    std::vector<int> v;
    std::size_t last_cap = 0;
    for (int i = 0; i < 100; ++i) {
        v.push_back(i);
        if (v.capacity() != last_cap) {
            std::println("size {:3} -> capacity {:3}", v.size(), v.capacity());
            last_cap = v.capacity();
        }
    }
    std::vector<int> w;
    w.reserve(100);                      // allocate once, up front
    std::println("after reserve(100): size {}, capacity {}", w.size(), w.capacity());
}
```

If you know (roughly) how many elements are coming, call **`reserve(n)`** first: one allocation instead of about log₂ n, and no element moves. `resize(n)` is different: it changes the *size*, creating or destroying elements.

### Iterator and reference invalidation

Reallocation has a serious consequence: **pointers, references and iterators to elements become invalid** when the vector reallocates, because the elements have moved. Using one afterwards is undefined behaviour:

```cpp error
#include <print>
#include <vector>

int main() {
    std::vector<int> v{1, 2, 3};
    int& first = v[0];        // a reference into v's buffer
    v.push_back(4);           // capacity was 3: reallocation, first now dangles
    std::println("{}", first);
}
```

Rules to remember: `push_back`, `insert`, `emplace_back`, `resize` and `reserve` may invalidate everything if they reallocate; `erase` and `insert` invalidate everything at or after the position. Don't hold references into a vector across operations that change its size; hold **indices** instead.

### Checked and unchecked access

`v[i]` doesn't check `i` (undefined behaviour when out of range; caught by AddressSanitizer). `v.at(i)` checks and throws `std::out_of_range`. Prefer loops and algorithms that can't go out of range; use `at` when an index comes from outside (input, a file) and might be wrong.

:::quiz single
A vector has size 5 and capacity 8. You call `push_back` three times, then once more. How many reallocations happen (with GCC's doubling)?
- [ ] 0
- [x] 1, on the fourth `push_back`
- [ ] 1, on the first `push_back`
- [ ] 4, one per `push_back`
> The first three fill the free capacity (size 8, capacity 8) without reallocating. The fourth finds the buffer full, allocates capacity 16 and moves the 8 elements. After that, the next 7 `push_back`s are again free.
:::

### Two-dimensional data

A `std::vector<std::vector<double>>` works for a matrix, but each row is a separate heap allocation, scattered in memory. For numerical work, store the matrix in **one** vector and compute the index yourself (row-major: element (i, j) is at `i * cols + j`). That layout is contiguous, cache-friendly and what libraries expect:

```cpp
#include <print>
#include <vector>

int main() {
    const int rows = 3, cols = 4;
    std::vector<double> a(rows * cols);
    for (int i = 0; i < rows; ++i)
        for (int j = 0; j < cols; ++j)
            a[i * cols + j] = 10 * i + j;

    for (int i = 0; i < rows; ++i) {
        for (int j = 0; j < cols; ++j) std::print("{:5}", a[i * cols + j]);
        std::println("");
    }
}
```

Module 9 wraps this in a `Matrix` class with `operator()`, and Module 14 introduces `std::mdspan` (C++23), the standard multi-dimensional view.

## 4.4 std::array

When the size is fixed at compile time, use **`std::array<T, N>`**: the elements live directly inside the object (on the stack for a local), with no heap allocation at all. It knows its size, can be copied and compared, and works with all algorithms, unlike a built-in C array `T a[N]`, which decays to a pointer when passed to a function.

```cpp
#include <array>
#include <print>

int main() {
    std::array<double, 3> position{1.0, 2.0, 3.0};
    std::array<double, 3> velocity{0.5, 0.0, -1.0};
    const double dt = 0.1;
    for (std::size_t k = 0; k < position.size(); ++k) position[k] += velocity[k] * dt;
    std::println("position {} {} {}", position[0], position[1], position[2]);
    std::println("sizeof = {} bytes (3 doubles, no heap)", sizeof(position));

    std::array<int, 26> letter_count{};    // 26 zeros
    for (char c : std::string_view{"hello world"}) {
        if (c >= 'a' && c <= 'z') ++letter_count[c - 'a'];
    }
    std::println("l appears {} times", letter_count['l' - 'a']);
}
```

## 4.5 A first look at algorithms

`<algorithm>` and `<numeric>` provide over a hundred tested, optimised algorithms. The C++20 **ranges** versions in `std::ranges` take a whole container:

```cpp
#include <algorithm>
#include <numeric>
#include <print>
#include <string>
#include <vector>

void show(const char* label, const std::vector<int>& v) {
    std::print("{:<11}", label);
    for (int x : v) std::print(" {}", x);
    std::println("");
}

int main() {
    std::vector<int> v{5, 3, 9, 1, 7, 3, 8};

    std::ranges::sort(v);
    show("sorted:", v);

    auto it = std::ranges::find(v, 7);
    if (it != v.end()) std::println("found 7 at index {}", it - v.begin());

    std::println("count of 3: {}", std::ranges::count(v, 3));
    std::println("sum:        {}", std::accumulate(v.begin(), v.end(), 0));
    std::println("max:        {}", std::ranges::max(v));

    bool sorted = std::ranges::is_sorted(v);
    bool has_even = std::ranges::any_of(v, [](int x) { return x % 2 == 0; });
    std::println("is sorted: {}, any even: {}", sorted, has_even);

    std::ranges::sort(v, std::greater{});           // descending
    show("descending:", v);

    std::vector<std::string> words{"pear", "fig", "banana", "kiwi"};
    std::ranges::sort(words, [](const std::string& a, const std::string& b) {
        return a.size() < b.size();                   // by length
    });
    std::print("by length:  ");
    for (const auto& w : words) std::print(" {}", w);
    std::println("");

    std::erase_if(v, [](int x) { return x < 5; });   // C++20: remove all matching elements
    show("only >= 5:", v);
}
```

The expressions `[](int x) { return x % 2 == 0; }` are **lambdas**: small unnamed functions written right where they're needed. `[]` starts a lambda, `(int x)` is its parameter list, `{ … }` its body. Module 17 covers them fully; for now, use them to tell an algorithm *what* to test or *how* to compare.

**Iterators**: `v.begin()` refers to the first element and `v.end()` to *one past the last*. Algorithms report "not found" by returning `end()`. Module 15 explains iterators and the algorithm library in depth.

:::exercise String utilities
Write four functions on text:

- `std::string to_upper(std::string_view s)`: a copy with `a`–`z` replaced by `A`–`Z` (other characters unchanged).
- `std::string trim(std::string_view s)`: the text without leading and trailing spaces, tabs and newlines.
- `bool is_palindrome(std::string_view s)`: true if `s` reads the same backwards, **ignoring case and every non-letter** ("A man, a plan, a canal: Panama!" is a palindrome).
- `std::vector<std::string> split(std::string_view s, char sep)`: the pieces between separators, keeping empty pieces (`"a,,b"` → `{"a", "", "b"}`).

```cpp starter
#include <string>
#include <string_view>
#include <vector>

std::string to_upper(std::string_view s) {
    return std::string(s);
}

std::string trim(std::string_view s) {
    return std::string(s);
}

bool is_palindrome(std::string_view s) {
    return false;
}

std::vector<std::string> split(std::string_view s, char sep) {
    return {std::string(s)};
}
```

```cpp solution
#include <string>
#include <string_view>
#include <vector>

std::string to_upper(std::string_view s) {
    std::string out(s);
    for (char& c : out) {
        if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    }
    return out;
}

std::string trim(std::string_view s) {
    constexpr std::string_view space = " \t\n\r";
    auto first = s.find_first_not_of(space);
    if (first == std::string_view::npos) return "";
    auto last = s.find_last_not_of(space);
    return std::string(s.substr(first, last - first + 1));
}

bool is_palindrome(std::string_view s) {
    std::string letters;
    for (char c : s) {
        if (c >= 'a' && c <= 'z') letters += c;
        else if (c >= 'A' && c <= 'Z') letters += static_cast<char>(c - 'A' + 'a');
    }
    std::size_t i = 0, j = letters.size();
    while (i + 1 < j) {
        if (letters[i] != letters[j - 1]) return false;
        ++i;
        --j;
    }
    return true;
}

std::vector<std::string> split(std::string_view s, char sep) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    while (true) {
        auto pos = s.find(sep, start);
        if (pos == std::string_view::npos) {
            parts.emplace_back(s.substr(start));
            return parts;
        }
        parts.emplace_back(s.substr(start, pos - start));
        start = pos + 1;
    }
}
```

```cpp tests
int main() {
    check_eq("to_upper", to_upper("Hello, World 42!"), std::string("HELLO, WORLD 42!"));
    check_eq("trim both ends", trim("  \t hi there \n"), std::string("hi there"));
    check_eq("trim nothing to do", trim("x"), std::string("x"));
    check_eq("trim all spaces", trim("   "), std::string(""));
    check_eq("trim empty", trim(""), std::string(""));
    check("palindrome: racecar", is_palindrome("racecar"));
    check("palindrome: Panama", is_palindrome("A man, a plan, a canal: Panama!"));
    check("not a palindrome", !is_palindrome("palindrome"));
    check("empty is a palindrome", is_palindrome(""));
    check("punctuation only", is_palindrome("?!"));
    check_eq("split csv", split("a,b,c", ','), std::vector<std::string>{"a", "b", "c"});
    check_eq("split keeps empties", split("a,,b,", ','), std::vector<std::string>{"a", "", "b", ""});
    check_eq("split without separator", split("abc", ','), std::vector<std::string>{"abc"});
    check_eq("split empty", split("", ','), std::vector<std::string>{""});
    return check_done();
}
```

**Line by line.** `to_upper` copies the view into a `std::string` and modifies the copy through `char& c`. ASCII letters are contiguous, so `c - 'a' + 'A'` maps lower to upper case (`std::toupper` from `<cctype>` does the same but needs its argument cast to `unsigned char` to be safe). `trim` uses `find_first_not_of` / `find_last_not_of`, which search for any character *not* in a set; an all-space string returns `npos` and must be handled first. `is_palindrome` first builds a normalised string of lower-case letters, then compares from both ends towards the middle; `i + 1 < j` avoids an unsigned underflow when the string is empty. `split` finds each separator from `start`, adds the piece before it, and continues after it; the last piece (after the final separator, possibly empty) is added when no more separators are found. `emplace_back` constructs the `std::string` directly inside the vector.
:::

:::exercise Vector statistics
Write:

- `double median(std::vector<double> v)`: the median (the middle value after sorting, or the mean of the two middle values for an even size). Take the vector **by value**, since you need to sort a copy. Return `0.0` for an empty vector.
- `std::vector<int> unique_sorted(const std::vector<int>& v)`: the distinct values of `v` in increasing order.
- `std::vector<double> moving_average(const std::vector<double>& v, int window)`: element k is the mean of `v[k] … v[k + window − 1]`; the result has `v.size() − window + 1` elements (empty if `window` is larger than the size or less than 1).

```cpp starter
#include <vector>

double median(std::vector<double> v) {
    return v.empty() ? 0.0 : v[v.size() / 2];
}

std::vector<int> unique_sorted(const std::vector<int>& v) {
    return v;
}

std::vector<double> moving_average(const std::vector<double>& v, int window) {
    return {};
}
```

```cpp solution
#include <algorithm>
#include <vector>

double median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::ranges::sort(v);
    std::size_t n = v.size();
    return n % 2 == 1 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

std::vector<int> unique_sorted(const std::vector<int>& v) {
    std::vector<int> out = v;
    std::ranges::sort(out);
    auto dup = std::ranges::unique(out);      // moves duplicates to the end, returns that tail
    out.erase(dup.begin(), dup.end());
    return out;
}

std::vector<double> moving_average(const std::vector<double>& v, int window) {
    std::vector<double> out;
    if (window < 1 || window > static_cast<int>(v.size())) return out;
    out.reserve(v.size() - window + 1);
    double sum = 0.0;
    for (int k = 0; k < window; ++k) sum += v[k];
    out.push_back(sum / window);
    for (std::size_t k = window; k < v.size(); ++k) {
        sum += v[k] - v[k - window];             // slide: add the new element, drop the old one
        out.push_back(sum / window);
    }
    return out;
}
```

```cpp tests
int main() {
    check_close("median odd", median({3.0, 1.0, 2.0}), 2.0, 0.0);
    check_close("median even", median({4.0, 1.0, 3.0, 2.0}), 2.5, 0.0);
    check_close("median single", median({7.0}), 7.0, 0.0);
    check_close("median empty", median({}), 0.0, 0.0);
    check_eq("unique_sorted", unique_sorted({3, 1, 3, 2, 1, 3}), std::vector<int>{1, 2, 3});
    check_eq("unique_sorted empty", unique_sorted({}), std::vector<int>{});
    check_eq("unique_sorted negatives", unique_sorted({0, -5, 0, -5}), std::vector<int>{-5, 0});
    check_close("moving average", moving_average({1, 2, 3, 4, 5}, 2), std::vector<double>{1.5, 2.5, 3.5, 4.5}, 1e-12);
    check_close("window = size", moving_average({2, 4, 6}, 3), std::vector<double>{4.0}, 1e-12);
    check_eq("window too large", moving_average({1, 2}, 3).size(), std::size_t{0});
    check_eq("window zero", moving_average({1, 2}, 0).size(), std::size_t{0});
    return check_done();
}
```

**Line by line.** `median` receives its own copy, so sorting it doesn't disturb the caller's data; with an odd size the middle element is at `n / 2`. `std::ranges::unique` doesn't shrink the vector (an algorithm can't change a container's size); it moves the unique values to the front and returns the leftover tail, which `erase` then removes. This *erase-unique* idiom is very common. The moving average keeps a **running sum**: instead of re-adding `window` elements for every output (O(n·w) work), it adds the entering element and subtracts the leaving one (O(n)). `reserve` allocates the result once. The window checks come first, so the loops never read out of bounds.
:::

## Challenge questions

**1.** Why does `std::vector::push_back` grow the capacity by a *factor* (×2 in GCC, ×1.5 in MSVC) rather than by a fixed amount such as 16 elements? What would the total cost of n appends be with the fixed increment?

:::answer Answer
With a fixed increment k, a reallocation happens every k appends and copies all current elements, so the total work is k + 2k + 3k + … ≈ n²/(2k): **quadratic**. With geometric growth by a factor g, the copies form a geometric series n + n/g + n/g² + … ≤ n·g/(g−1), so the total is O(n) and each append is amortised O(1). Factors below 2 (such as 1.5) waste less memory and let a later allocation reuse the space freed by earlier, smaller buffers.
:::

**2.** A function returns `const std::string&` to one of its local variables, and the caller prints it. Sometimes this prints correctly. Why is it still wrong, and why might it "work"?

:::answer Answer
The local `std::string` is destroyed when the function returns, so the reference dangles, and using it is undefined behaviour. It may appear to work because the memory hasn't been reused yet (especially for a short string stored in the stack frame by the small-string optimisation), but any later call can overwrite it, and the optimiser may assume it never happens. GCC warns (`-Wreturn-local-addr`), and AddressSanitizer reports `stack-use-after-return` (with the corresponding option) or `heap-use-after-free`. Return `std::string` by value: it is moved or constructed directly in the caller.
:::

**3.** When would you choose `std::array` over `std::vector`, and when not?

:::answer Answer
`std::array<T, N>` when N is a small compile-time constant: 3-D vectors, fixed lookup tables, a 26-letter histogram, the four corners of a cell. It needs no allocation, its size is part of the type (so the compiler can unroll loops and check sizes), and it can be `constexpr`. Use `std::vector` when the size is known only at run time or changes, or when the data is large: a big `std::array` local variable can overflow the stack (typically 8 MB), and moving a `std::array` copies every element, whereas moving a vector just transfers a pointer.
:::

## Module project: a text-statistics tool

**Goal.** Read text from standard input until the end and report:

- the number of lines, words and characters (like the Unix `wc`);
- the longest word and the average word length, where a *word* is a maximal run of letters (so "don't" is two words: "don" and "t"; keep it simple);
- a histogram of word lengths 1–12+, drawn with `#` characters scaled so the longest bar has 40 marks;
- the five most frequent letters (case-insensitive) with their percentages.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <array>
#include <iostream>
#include <print>
#include <string>
#include <string_view>
#include <vector>

bool is_letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
char lower(char c) { return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : c; }

// Split one line into words made of letters only.
std::vector<std::string> words_in(std::string_view line) {
    std::vector<std::string> words;
    std::string current;
    for (char c : line) {
        if (is_letter(c)) {
            current += c;
        } else if (!current.empty()) {
            words.push_back(current);
            current.clear();
        }
    }
    if (!current.empty()) words.push_back(current);
    return words;
}

int main() {
    constexpr int max_len = 12;                          // lengths >= 12 share the last bin
    std::array<long, max_len + 1> length_hist{};         // index = word length (0 unused)
    std::array<long, 26> letters{};
    long lines = 0, chars = 0, word_count = 0, letter_total = 0, total_len = 0;
    std::string longest, line;

    while (std::getline(std::cin, line)) {
        ++lines;
        chars += static_cast<long>(line.size()) + 1;    // +1 for the newline getline removed
        for (const auto& w : words_in(line)) {
            ++word_count;
            total_len += static_cast<long>(w.size());
            ++length_hist[std::min<std::size_t>(w.size(), max_len)];
            if (w.size() > longest.size()) longest = w;
            for (char c : w) {
                ++letters[lower(c) - 'a'];
                ++letter_total;
            }
        }
    }

    std::println("{} lines, {} words, {} characters", lines, word_count, chars);
    if (word_count == 0) return 0;
    std::println("longest word: '{}' ({} letters), average length {:.2f}",
                 longest, longest.size(), static_cast<double>(total_len) / word_count);

    std::println("\nword lengths:");
    long biggest = std::ranges::max(length_hist);
    for (int len = 1; len <= max_len; ++len) {
        long n = length_hist[len];
        int bar = static_cast<int>(40 * n / biggest);
        std::println("{:>3}{} {:>5} {}", len, len == max_len ? "+" : " ", n, std::string(bar, '#'));
    }

    std::vector<int> order(26);
    for (int k = 0; k < 26; ++k) order[k] = k;
    std::ranges::stable_sort(order, [&](int a, int b) { return letters[a] > letters[b]; });
    std::println("\nmost frequent letters:");
    for (int k = 0; k < 5; ++k) {
        int idx = order[k];
        std::println("  {}  {:5.2f} %", static_cast<char>('a' + idx), 100.0 * letters[idx] / letter_total);
    }
}
```

```stdin
It was the best of times, it was the worst of times, it was the age of wisdom,
it was the age of foolishness, it was the epoch of belief, it was the epoch of
incredulity, it was the season of Light, it was the season of Darkness, it was
the spring of hope, it was the winter of despair, we had everything before us,
we had nothing before us, we were all going direct to Heaven, we were all going
direct the other way - in short, the period was so far like the present period,
that some of its noisiest authorities insisted on its being received, for good
or for evil, in the superlative degree of comparison only.
```

**Reading.** `std::getline` reads one line at a time (without its newline) until the input ends, so the counts work for any amount of text. `words_in` scans characters, collecting letters into `current` and finishing a word at each non-letter. The words are returned in a vector and iterated with `const auto&`, which avoids copying each string.

**Fixed-size tables.** Both histograms have sizes known at compile time, so they are `std::array`s initialised to zero with `{}`. Letters map to indices with `lower(c) - 'a'`. Long words go into the last bin with `std::min<std::size_t>(w.size(), max_len)`; the explicit template argument makes both operands `size_t`.

**Scaling the bars.** Integer arithmetic `40 * n / biggest` multiplies first, so small counts are not truncated to zero before scaling; the result is between 0 and 40. `std::string(bar, '#')` builds the bar.

**Ranking letters.** Rather than sorting the counts (which would lose which letter each belongs to), the program sorts a vector of indices 0–25 with a lambda that compares the counts they refer to. `[&]` lets the lambda read the `letters` array by reference. `stable_sort` keeps alphabetical order among equal counts, so the output is deterministic. With this passage (the opening of *A Tale of Two Cities*, 119 words), the top letters are e, t, o, i and s.

**Extensions.** Count each distinct word with `std::map<std::string, int>` (Module 14) and list the ten most common; ignore a list of stop words ("the", "of", "a"); support UTF-8 text properly (Module 18); compare English, French and German texts by their letter frequencies.
:::
