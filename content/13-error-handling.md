---
title: Error Handling
part: Part II · Core Modern C++
focus: ★★★ Core
time: 8 h
summary: What can go wrong and who should handle it. Exceptions: throw, try and catch; the standard exception hierarchy; custom exception types; catching by reference; rethrowing; stack unwinding with RAII; the exception-safety guarantees (no-throw, strong, basic) and how to achieve them; noexcept and when to use it; the real cost of exceptions. Value-based errors: std::optional for "maybe a value", std::expected (C++23) for "a value or an error", and their monadic operations and_then, transform and or_else; std::error_code. Assertions for programming errors. Choosing the right mechanism. Project: a robust CSV data loader that reports every bad line with its line number and summarises the good data.
---

Programs meet two very different kinds of failure. **Run-time errors** are expected: a file doesn't exist, a user types letters where a number belongs, the network drops, a matrix is singular. They must be detected and handled. **Programming errors** (bugs) are violations of a function's preconditions: an index out of range, a null pointer where one is forbidden, an invariant broken. They should be found during development and fixed, not "handled". C++ offers several mechanisms (exceptions, `std::optional`, `std::expected`, error codes, assertions), and good code uses each for what it's best at.

## 13.1 Exceptions

```cpp
#include <cmath>
#include <print>
#include <stdexcept>

double safe_sqrt(double x) {
    if (x < 0.0) throw std::domain_error("safe_sqrt: negative argument");
    return std::sqrt(x);
}

double hypot_from_strings(const std::string& a, const std::string& b) {
    double x = std::stod(a);                    // throws std::invalid_argument on bad input
    double y = std::stod(b);
    return safe_sqrt(x * x + y * y);
}

int main() {
    for (auto [a, b] : {std::pair{"3", "4"}, {"three", "4"}, {"1e400", "1"}}) {
        try {
            std::println("hypot({}, {}) = {}", a, b, hypot_from_strings(a, b));
        } catch (const std::invalid_argument& e) {
            std::println("bad number in ({}, {}): {}", a, b, e.what());
        } catch (const std::exception& e) {          // anything else from the standard hierarchy
            std::println("error for ({}, {}): {}", a, b, e.what());
        }
    }
    try {
        safe_sqrt(-1.0);
    } catch (const std::domain_error& e) {
        std::println("caught: {}", e.what());
    }
}
```

- `throw expr;` creates an exception object and starts **stack unwinding**: the program leaves the current function and every caller until it reaches a matching `catch`, destroying all local objects along the way (RAII, Module 7).
- `catch` clauses are tried in order; the first whose type matches (exactly, or as a base class) is used. Order them from most specific to most general.
- **Throw by value, catch by `const&`.** Catching by value copies the exception and slices derived types; catching by reference preserves the dynamic type, so `e.what()` gives the derived class's message.
- If no handler is found, `std::terminate` is called and the program aborts. `catch (...)` catches anything, including non-`std::exception` types; use it only at the top level (e.g. in `main` or a thread function) to log and exit.

### The standard exception hierarchy

```
std::exception                      what()
├── std::logic_error                errors in program logic (often bugs)
│   ├── std::invalid_argument
│   ├── std::domain_error
│   ├── std::length_error
│   └── std::out_of_range           vector::at, string::substr
├── std::runtime_error              errors detectable only at run time
│   ├── std::range_error, std::overflow_error, std::underflow_error
│   └── std::system_error           carries a std::error_code (filesystem, threads)
├── std::bad_alloc                  new failed
├── std::bad_cast, std::bad_variant_access, std::bad_optional_access, std::bad_expected_access
└── ...
```

Your own exception types should derive from `std::runtime_error` or `std::logic_error` (or directly from `std::exception`), so that generic handlers catch them, and they can carry extra information:

```cpp
#include <format>
#include <print>
#include <stdexcept>
#include <string>

class ParseError : public std::runtime_error {
public:
    ParseError(const std::string& file, int line, const std::string& msg)
        : std::runtime_error(std::format("{}:{}: {}", file, line, msg)), file_(file), line_(line) {}
    const std::string& file() const { return file_; }
    int line() const { return line_; }
private:
    std::string file_;
    int line_;
};

void parse(const std::string& file) {
    throw ParseError(file, 17, "expected '=' after key");
}

int main() {
    try {
        parse("settings.ini");
    } catch (const ParseError& e) {
        std::println("{} (line {} of {})", e.what(), e.line(), e.file());
    }
}
```

### Rethrowing and translating

Inside a `catch`, `throw;` rethrows the *current* exception unchanged (with its full dynamic type). A library often catches low-level exceptions and throws a higher-level one, keeping the original as context with `std::throw_with_nested`:

```cpp
#include <exception>
#include <print>
#include <stdexcept>
#include <string>

void load_config() {
    try {
        throw std::runtime_error("file 'app.ini' not found");
    } catch (...) {
        std::throw_with_nested(std::runtime_error("could not load configuration"));
    }
}

void print_nested(const std::exception& e, int depth = 0) {
    std::println("{}{}", std::string(depth * 2, ' '), e.what());
    try {
        std::rethrow_if_nested(e);
    } catch (const std::exception& inner) {
        print_nested(inner, depth + 1);
    }
}

int main() {
    try {
        load_config();
    } catch (const std::exception& e) {
        print_nested(e);
    }
}
```

## 13.2 Exception safety

When an exception passes through your code, what state are your objects left in? There are three standard levels of guarantee:

| Guarantee | Promise | Typical examples |
|---|---|---|
| **No-throw** (`noexcept`) | never throws | destructors, `swap`, move operations, `std::vector::size` |
| **Strong** | if it throws, the state is exactly as before (commit or rollback) | `std::vector::push_back` (with noexcept moves), copy-and-swap assignment |
| **Basic** | if it throws, all invariants hold and nothing leaks, but the state may have changed | most operations on containers of user types |

Code without even the basic guarantee leaks resources or leaves broken objects behind. The tools to achieve the guarantees:

1. **RAII everywhere**: then nothing can leak, which gives the basic guarantee almost for free.
2. **Do the work that can throw first, on the side, then commit with operations that can't throw** (assignments of built-in types, `swap`, moves). This gives the strong guarantee:

```cpp
#include <algorithm>
#include <print>
#include <stdexcept>
#include <string>
#include <vector>

class Roster {
public:
    // strong guarantee: either both lists are updated, or neither is
    void add(const std::string& name, int score) {
        std::vector<std::string> new_names = names_;      // work on copies (may throw)
        std::vector<int> new_scores = scores_;
        new_names.push_back(name);
        new_scores.push_back(score);
        if (score < 0) throw std::invalid_argument("negative score");   // a failure halfway
        names_.swap(new_names);                            // commit: swaps never throw
        scores_.swap(new_scores);
    }
    std::size_t size() const { return names_.size(); }
    bool consistent() const { return names_.size() == scores_.size(); }
private:
    std::vector<std::string> names_;
    std::vector<int> scores_;
};

int main() {
    Roster r;
    r.add("Ada", 95);
    try {
        r.add("Bob", -5);
    } catch (const std::exception& e) {
        std::println("rejected: {}", e.what());
    }
    std::println("size {}, consistent {}", r.size(), r.consistent());
}
```

Copying whole vectors to get the strong guarantee is expensive; real code often settles for the basic guarantee, or makes the risky step first (here, validating `score` before touching anything is cheaper and just as strong). The point is to *decide* which guarantee each function gives and to document it.

### noexcept

`noexcept` on a function is a promise that it doesn't throw. If an exception escapes it anyway, `std::terminate` is called immediately. Use it for:

- destructors (implicitly `noexcept`), move constructors, move assignment and `swap` functions, so that containers can use them safely (Module 8);
- small functions that obviously can't fail, where it documents intent.

Don't mark functions `noexcept` just for speed when they might throw: a broken promise kills the program. The `noexcept(expr)` operator asks at compile time whether an expression may throw.

```cpp
#include <print>
#include <string>
#include <vector>

void quiet() noexcept {}
void loud() { throw 1; }

int main() {
    std::println("quiet noexcept? {}, loud? {}", noexcept(quiet()), noexcept(loud()));
    std::println("vector<string> move ctor noexcept? {}",
                 std::is_nothrow_move_constructible_v<std::vector<std::string>>);
}
```

### The cost of exceptions

With the "zero-cost" model used by GCC, Clang and MSVC on 64-bit platforms, code on the normal path pays nothing for `try` blocks (the unwinding information is in separate tables), but **throwing** is slow: microseconds per throw, thousands of times slower than returning an error value. So exceptions are excellent for **rare** errors (a missing file, a malformed configuration, an allocation failure) and wrong for **expected, frequent** outcomes (a lookup that often finds nothing, parsing user input in a loop where bad lines are common). For those, return the failure as a value.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] Catching by `const std::exception&` preserves the derived type, so `what()` gives the derived message
- [ ] An exception thrown in a destructor during stack unwinding is safely ignored
- [x] If an exception escapes a `noexcept` function, `std::terminate` is called
- [x] RAII objects are destroyed during stack unwinding, so their resources are released
- [ ] Wrapping code in `try` makes the normal, non-throwing path measurably slower with modern compilers
> Catching by reference avoids slicing. A second exception during unwinding (e.g. from a destructor) calls `std::terminate`, which is why destructors are `noexcept`. A `noexcept` violation also terminates. Unwinding destroys every fully constructed automatic object. With table-based "zero-cost" exceptions, the happy path pays essentially nothing; the cost is concentrated in the throw.
:::

## 13.3 std::optional: maybe a value

**`std::optional<T>`** holds either a `T` or nothing (`std::nullopt`). Use it as a return type when "no result" is a normal outcome, not an error worth explaining: a search that may find nothing, a parse of a field that may be empty, a cache lookup.

```cpp
#include <charconv>
#include <optional>
#include <print>
#include <string_view>
#include <vector>

std::optional<int> parse_int(std::string_view s) {
    int value = 0;
    auto [ptr, ec] = std::from_chars(s.data(), s.data() + s.size(), value);
    if (ec != std::errc{} || ptr != s.data() + s.size()) return std::nullopt;   // error or trailing junk
    return value;
}

std::optional<std::size_t> find_first_negative(const std::vector<int>& v) {
    for (std::size_t i = 0; i < v.size(); ++i) if (v[i] < 0) return i;
    return {};
}

int main() {
    for (std::string_view s : {"42", "-7", "12abc", "", "99999999999"}) {
        if (auto n = parse_int(s)) {                         // contextually converts to bool
            std::println("'{}' -> {}", s, *n);               // *n: the value (no check!)
        } else {
            std::println("'{}' is not an int", s);
        }
    }
    auto idx = find_first_negative({3, 1, -4, 1});
    std::println("first negative at {}", idx.value());       // value(): checked, throws bad_optional_access
    std::println("parse_int(\"x\") or 0 = {}", parse_int("x").value_or(0));
}
```

An `optional<T>` stores the `T` inline (no heap allocation) plus a flag. Access with `*opt` / `opt->` (unchecked: undefined behaviour if empty), `opt.value()` (checked: throws), or `opt.value_or(default)`.

## 13.4 std::expected: a value or an error

When a failure needs an explanation, return **`std::expected<T, E>`** (C++23): it holds either the expected value `T` or an error `E` (an enum, a message, an error struct). Errors become part of the function's type, can't be ignored by accident (with `[[nodiscard]]`), and cost no more than a normal return:

```cpp
#include <cmath>
#include <expected>
#include <print>
#include <string>

enum class MathError { negative_input, division_by_zero };

std::string to_string(MathError e) {
    switch (e) {
        case MathError::negative_input: return "negative input";
        case MathError::division_by_zero: return "division by zero";
    }
    return "unknown";
}

std::expected<double, MathError> checked_sqrt(double x) {
    if (x < 0) return std::unexpected(MathError::negative_input);
    return std::sqrt(x);
}

std::expected<double, MathError> checked_div(double a, double b) {
    if (b == 0) return std::unexpected(MathError::division_by_zero);
    return a / b;
}

int main() {
    for (double x : {16.0, -4.0}) {
        auto r = checked_sqrt(x);
        if (r) std::println("sqrt({}) = {}", x, *r);
        else std::println("sqrt({}) failed: {}", x, to_string(r.error()));
    }

    // monadic chaining: each step runs only if the previous one succeeded
    auto compute = [](double a, double b) {
        return checked_div(a, b)
            .and_then(checked_sqrt)                                 // a function returning expected
            .transform([](double v) { return v * 10; });            // a plain function on the value
    };
    for (auto [a, b] : {std::pair{8.0, 2.0}, {8.0, 0.0}, {-8.0, 2.0}}) {
        auto r = compute(a, b);
        std::println("sqrt({}/{}) * 10 -> {}", a, b, r ? std::to_string(*r) : "error: " + to_string(r.error()));
    }
}
```

The **monadic operations** (also available on `std::optional` since C++23) let you chain steps without nested `if`s:

| Operation | On a value | On an error / empty |
|---|---|---|
| `and_then(f)` | returns `f(value)`, which must itself return an `expected`/`optional` | passes the error on |
| `transform(f)` | returns `expected` holding `f(value)` | passes the error on |
| `or_else(f)` | passes the value on | returns `f(error)` (recover or translate) |
| `transform_error(f)` | passes the value on | maps the error to another error type |

:::quiz single
`std::expected<int, std::string> r = std::unexpected("bad");` What does `r.transform([](int x) { return x * 2; })` return?
- [ ] An `expected` holding 0
- [x] An `expected` holding the error `"bad"`
- [ ] It throws `std::bad_expected_access`
- [ ] It doesn't compile, because the lambda can't handle strings
> `transform` applies the function only when a value is present; otherwise the error is propagated unchanged, without calling the function. Only accessing the value of an error-holding `expected` with `.value()` throws (`std::bad_expected_access`).
:::

### std::error_code

Operating-system and low-level errors are represented by `std::error_code` (an integer plus a category such as `std::generic_category()`). APIs like `<filesystem>` offer two overloads: one that throws `std::filesystem::filesystem_error`, and one taking a `std::error_code&` that is set instead. Use the second in loops where failures are common.

```cpp
#include <filesystem>
#include <print>
#include <system_error>

int main() {
    std::error_code ec;
    auto size = std::filesystem::file_size("/definitely/not/here.txt", ec);
    if (ec) std::println("error {}: {}", ec.value(), ec.message());
    else std::println("size {}", size);
}
```

## 13.5 Assertions: programming errors

A precondition violation is a **bug in the caller**. Throwing an exception for it invites the caller to "handle" its own bug at run time; usually the right response is to stop immediately during development, with a clear message:

```cpp exit
#include <cassert>
#include <print>
#include <vector>

double mean(const std::vector<double>& v) {
    assert(!v.empty() && "mean() of an empty vector");     // precondition: checked in debug builds
    double s = 0.0;
    for (double x : v) s += x;
    return s / static_cast<double>(v.size());
}

int main() {
    std::println("{}", mean({1.0, 2.0, 3.0}));
    std::println("{}", mean({}));                           // a bug: the assertion fires and aborts
}
```

`assert(cond)` aborts with the file, line and expression if `cond` is false. It is **compiled out** when `NDEBUG` is defined (typical in release builds), so never put side effects in it. `static_assert` checks conditions at compile time. C++26 adds **contracts** (`pre(…)`, `post(…)`, `contract_assert(…)`) with configurable checking, standardising this practice.

### Choosing a mechanism

| Situation | Use |
|---|---|
| A bug: violated precondition or broken invariant | `assert` / contracts (and fix the bug) |
| "No result" is a normal outcome, no explanation needed | `std::optional<T>` |
| A failure the caller must react to, often, close to where it happened | `std::expected<T, E>` |
| A rare failure, handled far up the call stack, or in a constructor | exceptions |
| OS or C-library interfaces | `std::error_code`, converted to the above at the boundary |

Constructors can't return a value, so a constructor that can't establish its invariant should **throw** (or the class should offer a factory function returning `std::expected`).

:::exercise Parsing with std::expected
Write a parser for configuration lines of the form `key = value` (spaces around `=` optional), where the value is an integer.

- `enum class ConfigError { missing_equals, empty_key, bad_number };`
- `std::expected<std::pair<std::string, int>, ConfigError> parse_line(std::string_view line)`: trim spaces around the key and the value; `"a=1"` and `"  rate =  42 "` are valid; no `=` → `missing_equals`; nothing before `=` → `empty_key`; a value that isn't entirely an integer → `bad_number` (use `std::from_chars`).
- `std::expected<int, ConfigError> sum_values(const std::vector<std::string>& lines)`: the sum of all values, or the **first** error encountered.

```cpp starter
#include <expected>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

enum class ConfigError { missing_equals, empty_key, bad_number };

std::expected<std::pair<std::string, int>, ConfigError> parse_line(std::string_view line) {
    return std::unexpected(ConfigError::missing_equals);
}

std::expected<int, ConfigError> sum_values(const std::vector<std::string>& lines) {
    return 0;
}
```

```cpp solution
#include <charconv>
#include <expected>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

enum class ConfigError { missing_equals, empty_key, bad_number };

std::string_view trim(std::string_view s) {
    auto first = s.find_first_not_of(" \t");
    if (first == std::string_view::npos) return {};
    auto last = s.find_last_not_of(" \t");
    return s.substr(first, last - first + 1);
}

std::expected<std::pair<std::string, int>, ConfigError> parse_line(std::string_view line) {
    auto eq = line.find('=');
    if (eq == std::string_view::npos) return std::unexpected(ConfigError::missing_equals);
    std::string_view key = trim(line.substr(0, eq));
    std::string_view value = trim(line.substr(eq + 1));
    if (key.empty()) return std::unexpected(ConfigError::empty_key);
    int n = 0;
    auto [ptr, ec] = std::from_chars(value.data(), value.data() + value.size(), n);
    if (value.empty() || ec != std::errc{} || ptr != value.data() + value.size())
        return std::unexpected(ConfigError::bad_number);
    return std::pair{std::string(key), n};
}

std::expected<int, ConfigError> sum_values(const std::vector<std::string>& lines) {
    int total = 0;
    for (const auto& line : lines) {
        auto r = parse_line(line);
        if (!r) return std::unexpected(r.error());
        total += r->second;
    }
    return total;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    auto a = parse_line("a=1");
    check("simple line parses", a.has_value() && a->first == "a" && a->second == 1);
    auto b = parse_line("  rate =  42 ");
    check("spaces trimmed", b.has_value() && b->first == "rate" && b->second == 42);
    auto c = parse_line("depth = -7");
    check("negative value", c.has_value() && c->second == -7);
    check("missing equals", parse_line("no equals here").error() == ConfigError::missing_equals);
    check("empty key", parse_line("  = 5").error() == ConfigError::empty_key);
    check("bad number", parse_line("x = 12abc").error() == ConfigError::bad_number);
    check("empty value", parse_line("x = ").error() == ConfigError::bad_number);
    check("value out of range", parse_line("x = 99999999999").error() == ConfigError::bad_number);
    auto s = sum_values({"a = 1", "b=2", "c = 39"});
    check_eq("sum of values", s.value(), 42);
    auto bad = sum_values({"a = 1", "b 2", "c = x"});
    check("first error reported", !bad && bad.error() == ConfigError::missing_equals);
    check_eq("empty input sums to 0", sum_values({}).value(), 0);
    return check_done();
}
```

**Line by line.** `trim` works on `std::string_view`s, so no strings are copied until the key is stored. `std::from_chars` reports whether parsing succeeded (`ec`) and where it stopped (`ptr`); requiring `ptr` to reach the end rejects trailing junk such as `12abc`, and an out-of-range value gives `std::errc::result_out_of_range`. Errors are returned with `std::unexpected(...)` and successes as plain values (here a `std::pair`, implicitly converted). `sum_values` stops at the first failure and forwards its error, the value-based equivalent of letting an exception propagate, but visible in the type and without the cost of a throw.
:::

:::exercise The strong guarantee
`insert_sorted_unique(std::vector<T>& v, std::vector<T> items)` must insert every element of `items` into the sorted vector `v`, keeping it sorted and without duplicates, with the **strong guarantee**: if copying or comparing any element throws, `v` must be left exactly as it was. Return the number of elements actually inserted. Implement it as a template.

The tests use a type `Fragile` whose copy constructor throws when its value is 13.

```cpp starter
#include <algorithm>
#include <vector>

template <typename T>
std::size_t insert_sorted_unique(std::vector<T>& v, std::vector<T> items) {
    std::size_t added = 0;
    for (const T& x : items) {
        auto it = std::lower_bound(v.begin(), v.end(), x);
        if (it == v.end() || *it != x) { v.insert(it, x); ++added; }
    }
    return added;
}
```

```cpp solution
#include <algorithm>
#include <iterator>
#include <vector>

template <typename T>
std::size_t insert_sorted_unique(std::vector<T>& v, std::vector<T> items) {
    std::sort(items.begin(), items.end());
    items.erase(std::unique(items.begin(), items.end()), items.end());

    std::vector<T> merged;                            // build the result on the side (may throw)
    merged.reserve(v.size() + items.size());
    std::set_union(v.begin(), v.end(), items.begin(), items.end(), std::back_inserter(merged));

    std::size_t added = merged.size() - v.size();
    v.swap(merged);                                   // commit: noexcept
    return added;
}
```

```cpp tests
#include <stdexcept>
#include <vector>
struct Fragile {
    int v;
    Fragile(int x) : v(x) {}
    Fragile(const Fragile& o) : v(o.v) { if (v == 13) throw std::runtime_error("unlucky copy"); }
    Fragile& operator=(const Fragile& o) { if (o.v == 13) throw std::runtime_error("unlucky copy"); v = o.v; return *this; }
    Fragile(Fragile&&) noexcept = default;
    Fragile& operator=(Fragile&&) noexcept = default;
    auto operator<=>(const Fragile&) const = default;
};
int main() {
    std::vector<int> v{1, 4, 9};
    check_eq("inserted count", insert_sorted_unique(v, {5, 1, 2, 5, 10}), std::size_t{3});
    check_eq("sorted, unique", v, std::vector<int>{1, 2, 4, 5, 9, 10});
    check_eq("nothing new", insert_sorted_unique(v, {4, 9}), std::size_t{0});

    std::vector<Fragile> f;
    f.emplace_back(2); f.emplace_back(6); f.emplace_back(20);
    std::vector<Fragile> batch;
    batch.emplace_back(4); batch.emplace_back(13); batch.emplace_back(8);
    bool threw = false;
    try { insert_sorted_unique(f, std::move(batch)); } catch (const std::runtime_error&) { threw = true; }
    check("the exception propagates", threw);
    check_eq("unchanged size after failure", f.size(), std::size_t{3});
    check("unchanged contents after failure", f[0].v == 2 && f[1].v == 6 && f[2].v == 20);
    return check_done();
}
```

**Line by line.** The starter inserts element by element into `v` itself: when the copy of 13 throws, 4 has already been inserted, so `v` is left half-modified (only the basic guarantee). The solution sorts and de-duplicates its own copy of `items` (taken by value, so the caller's data isn't touched), then merges `v` and `items` into a brand-new vector with `std::set_union`, which copies elements and may throw at any point, but only ever modifies `merged`. If anything throws, `merged` is destroyed during unwinding and `v` was never touched. Only after everything has succeeded does `v.swap(merged)` commit the result; swapping two vectors only exchanges their pointers and can't throw. As a bonus, the merge is O(n + m) instead of the starter's O(n·m) repeated insertions.
:::

## Challenge questions

**1.** Why should a function that only validates its inputs and then commits the change often give the strong guarantee "for free"?

:::answer Answer
If every operation that can fail (validation, allocation, copying, conversions) happens before the first modification of the object's state, and the remaining "commit" operations can't throw (assigning built-in types, swapping, moving with `noexcept` moves), then a failure always occurs while the object is still untouched. Ordering the code as "do everything that can throw, then commit with non-throwing operations" gives the strong guarantee without copying the whole state; copy-and-swap is the general version of the same idea for when the work can't be separated.
:::

**2.** A team bans exceptions in their codebase (as Google's style guide historically did and many embedded and game projects do). What do they lose, and what do they use instead?

:::answer Answer
They lose the ability to signal failure from constructors and operators (so they need two-phase initialisation or factory functions returning `expected`), automatic propagation through many layers (each layer must check and forward errors explicitly), and parts of the standard library that report errors by throwing (`std::vector` growth reports allocation failure with `bad_alloc`; with exceptions disabled it aborts). They gain predictable performance and binary size, no hidden control flow, and compatibility with code compiled with `-fno-exceptions`. Replacements: `std::expected`/`std::optional`, error codes, `[[nodiscard]]` to force checks, and assertions or termination for truly unrecoverable conditions.
:::

**3.** Why is `std::optional<T&>` not allowed in C++23 (it arrives in C++26), and what do people use instead for an optional reference?

:::answer Answer
Assignment semantics were contentious: should assigning to an engaged `optional<T&>` rebind it or assign through to the referenced object? Both answers surprise someone, so the standard left it out until C++26 settled on rebinding. Before that, the idiomatic "optional reference" is a plain pointer, `T*`, with `nullptr` meaning "absent": exactly what a non-owning, nullable observer is. Alternatives are `std::optional<std::reference_wrapper<T>>` (verbose) or returning an index or iterator (with `end()` for "not found"), as the standard algorithms do.
:::

## Module project: a robust CSV data loader

**Goal.** Real data is messy. Write a loader for a CSV file of measurements with the header `time,temperature,pressure` that:

- reads the text from standard input, line by line, skipping blank lines and lines starting with `#`;
- parses each line into a `Record` with `parse_record(line)` returning `std::expected<Record, std::string>` whose error explains exactly what is wrong (wrong number of fields, a field that isn't a number, a temperature below absolute zero, a non-positive pressure, a time that doesn't increase);
- collects all errors with their line numbers instead of stopping at the first;
- throws a `DataError` exception (derived from `std::runtime_error`) only if the **header** is wrong or more than half of the data lines are bad, since then the file is clearly not what was expected;
- prints a summary of the good data (count, time span, min/mean/max of temperature and pressure) and the list of errors.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <charconv>
#include <cstddef>
#include <expected>
#include <format>
#include <iostream>
#include <print>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

struct Record {
    double time, temperature, pressure;
};

class DataError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;          // inherit the constructors
};

std::string_view trim(std::string_view s) {
    auto a = s.find_first_not_of(" \t\r");
    if (a == std::string_view::npos) return {};
    auto b = s.find_last_not_of(" \t\r");
    return s.substr(a, b - a + 1);
}

std::vector<std::string_view> split(std::string_view s, char sep) {
    std::vector<std::string_view> out;
    std::size_t start = 0;
    while (true) {
        auto pos = s.find(sep, start);
        out.push_back(trim(s.substr(start, pos == std::string_view::npos ? std::string_view::npos : pos - start)));
        if (pos == std::string_view::npos) return out;
        start = pos + 1;
    }
}

std::expected<double, std::string> parse_number(std::string_view field, std::string_view name) {
    double x = 0.0;
    auto [ptr, ec] = std::from_chars(field.data(), field.data() + field.size(), x);
    if (field.empty()) return std::unexpected(std::format("{} is empty", name));
    if (ec != std::errc{} || ptr != field.data() + field.size())
        return std::unexpected(std::format("{} '{}' is not a number", name, field));
    return x;
}

std::expected<Record, std::string> parse_record(std::string_view line) {
    auto fields = split(line, ',');
    if (fields.size() != 3) return std::unexpected(std::format("expected 3 fields, found {}", fields.size()));
    auto t = parse_number(fields[0], "time");
    if (!t) return std::unexpected(t.error());
    auto temp = parse_number(fields[1], "temperature");
    if (!temp) return std::unexpected(temp.error());
    auto p = parse_number(fields[2], "pressure");
    if (!p) return std::unexpected(p.error());
    if (*temp < -273.15) return std::unexpected(std::format("temperature {} is below absolute zero", *temp));
    if (*p <= 0.0) return std::unexpected(std::format("pressure {} must be positive", *p));
    return Record{*t, *temp, *p};
}

struct LoadResult {
    std::vector<Record> records;
    std::vector<std::string> errors;
};

LoadResult load(std::istream& in) {
    LoadResult result;
    std::string line;
    int line_no = 0;
    bool header_seen = false;
    int data_lines = 0;
    while (std::getline(in, line)) {
        ++line_no;
        std::string_view text = trim(line);
        if (text.empty() || text.starts_with('#')) continue;
        if (!header_seen) {
            if (text != "time,temperature,pressure")
                throw DataError(std::format("line {}: unexpected header '{}'", line_no, text));
            header_seen = true;
            continue;
        }
        ++data_lines;
        auto rec = parse_record(text)
            .and_then([&](const Record& r) -> std::expected<Record, std::string> {
                if (!result.records.empty() && r.time <= result.records.back().time)
                    return std::unexpected(std::format("time {} does not increase (previous {})",
                                                       r.time, result.records.back().time));
                return r;
            });
        if (rec) result.records.push_back(*rec);
        else result.errors.push_back(std::format("line {}: {}", line_no, rec.error()));
    }
    if (!header_seen) throw DataError("no header found");
    if (data_lines > 0 && 2 * static_cast<int>(result.errors.size()) > data_lines)
        throw DataError(std::format("{} of {} data lines are invalid", result.errors.size(), data_lines));
    return result;
}

void summarise(const std::vector<Record>& rs) {
    if (rs.empty()) { std::println("no valid records"); return; }
    auto stats = [&](auto member, const char* name, const char* unit) {
        double lo = rs[0].*member, hi = lo, sum = 0.0;
        for (const auto& r : rs) { lo = std::min(lo, r.*member); hi = std::max(hi, r.*member); sum += r.*member; }
        std::println("  {:<12} min {:8.2f}  mean {:8.2f}  max {:8.2f} {}", name, lo, sum / rs.size(), hi, unit);
    };
    std::println("{} valid records, time {} s to {} s", rs.size(), rs.front().time, rs.back().time);
    stats(&Record::temperature, "temperature", "C");
    stats(&Record::pressure, "pressure", "hPa");
}

int main() {
    try {
        LoadResult data = load(std::cin);
        summarise(data.records);
        std::println("\n{} problem(s):", data.errors.size());
        for (const auto& e : data.errors) std::println("  {}", e);
    } catch (const DataError& e) {
        std::println("cannot use this file: {}", e.what());
        return 1;
    }
}
```

```stdin
# weather station 7, 2026-03-14
time,temperature,pressure
0, 12.5, 1013.2
60, 12.7, 1013.0
120, 12.6
180, 13.1, 1012.8
180, 13.2, 1012.7
240, abc, 1012.5

300, -300, 1012.4
360, 13.8, 0
420, 14.0, 1012.1
480, 14.2,1011.9
```

**Two error channels.** Per-line problems are *expected* in real data, so they are values: `parse_record` returns `std::expected<Record, std::string>` with a precise message, and the loader collects them with their line numbers and carries on. Problems that make the whole file unusable (a wrong header, mostly garbage) are *exceptional* for this program and are thrown as `DataError`, caught once in `main`. `DataError` inherits `std::runtime_error`'s constructors with a `using` declaration.

**Parsing.** `split` and `trim` work on `std::string_view`s into the current line, so no field is copied. `parse_number` uses `std::from_chars` for doubles (locale-independent, no exceptions) and checks that the whole field was consumed. `parse_record` checks each step and returns the first problem; the physical-range checks come after parsing.

**Chaining.** The cross-record check (time must increase) needs the previous good record, so it is attached with `and_then`: it runs only if the line parsed, and it captures `result` by reference to look at the last accepted record.

**The summary** uses *pointers to data members* (`&Record::temperature`), applied with `r.*member`, so one lambda computes statistics for any column.

**Output for the sample.** Five valid records (times 0, 60, 180, 420 and 480 s, with temperatures from 12.5 to 14.2 °C) and five problems: line 5 (two fields), line 7 (time 180 doesn't increase), line 8 (temperature `abc`), line 10 (below absolute zero) and line 11 (pressure 0). That is 5 bad lines out of 10 data lines, exactly half, so the file is still accepted; one more bad line would make the loader throw `DataError`.

**Extensions.** Report *all* problems of a line instead of the first (collect a vector of messages); accept the columns in any order by reading the header; detect outliers (more than 5 standard deviations from a running mean, Module 6's `RunningStats`) as warnings; read the file with `std::ifstream` given as a command-line argument (Module 18).
:::
