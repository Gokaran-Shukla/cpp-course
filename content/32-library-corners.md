---
title: "Library Corners: Regex, Bitset, Allocators and Random Numbers"
part: Part VII · Going Further
focus: ★★ Useful
time: 6 h
summary: Four parts of the standard library that courses skip and projects need — regular expressions and their limits, bitsets, memory resources that make many small allocations cheap, and random numbers done right. Project — a log analyser.
---

The standard library is larger than any course. These four corners are worth a visit because the home-made replacements are usually wrong or slow.

## 32.1 Regular expressions

A **regular expression** describes a pattern of text. `std::regex_match` asks whether the *whole* text fits, `std::regex_search` looks for the first place that fits, and an iterator walks through all of them. Brackets in the pattern capture the parts you want. Write patterns as raw strings `R"(...)"`, so that you don't have to double each backslash.

```cpp
#include <print>
#include <regex>
#include <string>

int main() {
    const std::string line = "2026-05-17 band gap = 1.12 eV, 2026-06-02 band gap = 1.10 eV";
    static const std::regex entry(R"((\d{4})-(\d\d)-(\d\d) band gap = ([0-9.]+) eV)");   // build it once
    for (std::sregex_iterator it(line.begin(), line.end(), entry), end; it != end; ++it)
        std::println("month {} gap {}", (*it)[2].str(), std::stod((*it)[4]));
    std::println("{}", std::regex_replace(line, std::regex(R"((\d+)-(\d+)-(\d+))"), "$3.$2.$1"));
    std::println("whole text is a date? {}", std::regex_match(line, std::regex(R"(\d+-\d+-\d+)")));
}
```

Building a `std::regex` is expensive, so make it `static` or keep it outside the loop. The standard implementations are also slow and can use a lot of stack on long input. For heavy work, use a library such as RE2 or CTRE; for simple splitting, use `find` and `string_view`.

:::quiz single
`std::regex_match("abc123", std::regex("[a-z]+"))` returns…
- [ ] true, because letters are found
- [x] false, because the pattern doesn't cover the digits
- [ ] an exception
- [ ] "abc"
> `regex_match` needs the whole text. `regex_search` would return true.
:::

:::exercise Parse a unit cell line
A line looks like `a= 3.15 b = 3.15 c=12.3` with free spaces around `=`. Write `std::map<char, double> cell(const std::string& s)`, which returns all pairs of a single lowercase letter and a number.

```cpp starter
#include <map>
#include <string>
std::map<char, double> cell(const std::string&) { return {}; }
```

```cpp solution
#include <map>
#include <regex>
#include <string>
std::map<char, double> cell(const std::string& s) {
    static const std::regex pair(R"(\b([a-z])\s*=\s*(-?\d+(?:\.\d+)?))");
    std::map<char, double> m;
    for (std::sregex_iterator it(s.begin(), s.end(), pair), end; it != end; ++it)
        m[(*it)[1].str()[0]] = std::stod((*it)[2]);
    return m;
}
```

```cpp tests
int main() {
    auto m = cell("a= 3.15 b = 3.2 c=12.3");
    check_eq("three", m.size(), std::size_t{3});
    check_close("a", m['a'], 3.15, 1e-12);
    check_close("b", m['b'], 3.2, 1e-12);
    check_close("c", m['c'], 12.3, 1e-12);
    check_eq("words don't count", cell("beta=90 z=-4").size(), std::size_t{1});
    check_eq("nothing", cell("no data").size(), std::size_t{0});
    return check_done();
}
```

**Line by line.** `\b` demands a word boundary, so the `a` at the end of `beta` isn't taken. `\s*` allows spaces. The second group is a number with an optional sign and optional decimals; `(?:...)` groups without capturing. The iterator visits each match, and groups 1 and 2 become key and value.
:::

## 32.2 bitset

`std::bitset<N>` is a row of N bits with a fixed length: set, test, count, shift, and combine with `&`, `|`, `^`. It packs 64 flags into one machine word, so operations on whole sets are very fast. For a length known only at run time, there is `std::vector<bool>`, which packs bits too but is a strange container: its elements aren't real `bool` objects.

```cpp
#include <bitset>
#include <print>

int main() {
    constexpr std::size_t N = 1000;
    std::bitset<N> composite;                                    // the sieve of Eratosthenes
    composite.set(0).set(1);
    for (std::size_t p = 2; p * p < N; ++p)
        if (!composite[p]) for (std::size_t q = p * p; q < N; q += p) composite.set(q);
    std::println("primes below 1000: {}", N - composite.count());
    std::bitset<8> flags("00101100");
    std::println("{} -> {} ({})", flags.to_string(), (flags << 1).to_string(), flags.to_ulong());
}
```

:::quiz single
`std::vector<bool> v(10); auto x = v[3]; v[3] = true;` What is `x` afterwards?
- [ ] false, since `x` is a copy
- [x] true, since `x` is a proxy that refers to the bit
- [ ] It doesn't compile
- [ ] Undefined
> A single bit has no address, so `v[3]` returns a small helper object. Write `bool x = v[3];` to get a copy.
:::

## 32.3 Allocators and memory resources

Each node of a `std::map` or `std::list` is one allocation. A million small allocations cost time, and the pieces lie scattered in memory. A **memory resource** changes where a container's memory comes from. `monotonic_buffer_resource` takes large blocks and hands out pieces by moving a pointer. Freeing single pieces does nothing; everything goes at the end. That is ideal for data that is built, used and thrown away together.

```cpp
#include <array>
#include <cstddef>
#include <memory_resource>
#include <print>
#include <string>
#include <vector>

struct Counting : std::pmr::memory_resource {                    // a resource that reports what it does
    int calls = 0;
    void* do_allocate(std::size_t n, std::size_t al) override { ++calls; return std::pmr::new_delete_resource()->allocate(n, al); }
    void do_deallocate(void* p, std::size_t n, std::size_t al) override { std::pmr::new_delete_resource()->deallocate(p, n, al); }
    bool do_is_equal(const memory_resource& o) const noexcept override { return this == &o; }
};

int main() {
    Counting heap;
    {
        std::pmr::vector<std::pmr::string> v(&heap);
        for (int i = 0; i < 100; ++i) v.emplace_back("a text that is too long for the small-string buffer");
    }
    std::println("directly: {} allocations", heap.calls);
    heap.calls = 0;
    {
        std::array<std::byte, 32768> buffer;                     // on the stack
        std::pmr::monotonic_buffer_resource pool(buffer.data(), buffer.size(), &heap);
        std::pmr::vector<std::pmr::string> v(&pool);             // the strings use the pool too
        for (int i = 0; i < 100; ++i) v.emplace_back("a text that is too long for the small-string buffer");
    }
    std::println("with a pool: {} allocations", heap.calls);
}
```

:::quiz multi
When is a monotonic buffer a good choice?
- [x] Many small objects are created and all thrown away together
- [ ] A container that grows and shrinks for days
- [x] The work for one request of a server
- [x] You know an upper limit for the total size
> In a container that lives for days, memory that is never reused would grow without end. `unsynchronized_pool_resource` reuses pieces and fits better there.
:::

## 32.4 Random numbers

Three objects work together: a **seed**, an **engine** that produces random bits, and a **distribution** that turns bits into the numbers you want. Never write `rand() % 6`. Its quality isn't specified, and the remainder favours small numbers.

```cpp
#include <complex>
#include <cmath>
#include <print>
#include <random>
#include <vector>

int main() {
    std::mt19937_64 rng(12345);                                  // a fixed seed: the same run each time
    std::normal_distribution<double> gauss(0.0, 1.0);
    const int n = 200000;
    double sum = 0, sq = 0;
    for (int i = 0; i < n; ++i) { double x = gauss(rng); sum += x; sq += x * x; }
    std::println("mean near 0: {}, variance near 1: {}", std::abs(sum / n) < 0.01, std::abs(sq / n - 1) < 0.02);
    std::uniform_real_distribution<double> phase(0.0, 6.283185307179586);
    std::complex<double> walk = 0;                               // a random walk in the plane
    for (int i = 0; i < 10000; ++i) walk += std::polar(1.0, phase(rng));
    std::println("after 10000 steps the distance is of order 100: {}", std::abs(walk) < 500);
}
```

Keep one engine per thread, pass it by reference, and store the seed with your results. The engines are fixed by the standard, but the distributions aren't: another compiler may give other numbers for the same seed. For secrets, use the operating system or a cryptographic library, not `mt19937`.

:::quiz single
A function creates `std::mt19937 rng(42);` as a local variable and returns one number from it. What goes wrong?
- [x] Every call returns the same number
- [ ] The numbers are biased
- [ ] It doesn't compile
- [ ] Nothing
> A new engine with the same seed starts the same sequence. Create the engine once and pass it on.
:::

## Module project: a log analyser

:::exercise Errors per hour
Lines look like `[13:07:55] ERROR disk: write failed`, with levels INFO, WARN or ERROR. Write `Stats analyse(const std::string& log)`. `Stats` has `std::map<int, int> errors` (errors per hour), `std::map<std::string, int> source` (all messages per source, such as `disk`) and `int bad` (non-empty lines that don't fit). Hours above 23 and minutes or seconds above 59 are bad.

```cpp starter
#include <map>
#include <string>
struct Stats { std::map<int, int> errors; std::map<std::string, int> source; int bad = 0; };
Stats analyse(const std::string&) { return {}; }
```

```cpp solution
#include <map>
#include <regex>
#include <sstream>
#include <string>
struct Stats { std::map<int, int> errors; std::map<std::string, int> source; int bad = 0; };
Stats analyse(const std::string& log) {
    static const std::regex form(R"(\[([01]\d|2[0-3]):[0-5]\d:[0-5]\d\] (INFO|WARN|ERROR) (\w+): .*)");
    Stats s;
    std::istringstream in(log);
    for (std::string line; std::getline(in, line);) {
        if (line.empty()) continue;
        std::smatch m;
        if (!std::regex_match(line, m, form)) { ++s.bad; continue; }
        if (m[2] == "ERROR") ++s.errors[std::stoi(m[1])];
        ++s.source[m[3]];
    }
    return s;
}
```

```cpp tests
int main() {
    auto s = analyse("[13:07:55] ERROR disk: write failed\n[13:59:59] ERROR net: timeout\n"
                     "[14:00:00] INFO disk: ok\n\n[24:00:00] INFO disk: ok\ngarbage\n[00:01:02] ERROR disk: full");
    check_eq("errors at 13", s.errors[13], 2);
    check_eq("errors at 0", s.errors[0], 1);
    check_eq("hours", s.errors.size(), std::size_t{2});
    check_eq("disk", s.source["disk"], 3);
    check_eq("net", s.source["net"], 1);
    check_eq("bad lines", s.bad, 2);
    return check_done();
}
```

**Line by line.** The hour is `[01]\d|2[0-3]`: 00 to 19, or 20 to 23. The pattern itself rejects impossible times, so no numbers need checking later. `regex_match` demands that the whole line fits. Group 1 is the hour, 2 the level, 3 the source. `std::map` sorts the hours for free.
:::
