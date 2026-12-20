---
title: C++ in Practice
part: Part VI · Capstones and Practice
focus: ★★ Important
time: 9 h
summary: "From knowing C++ to writing professional C++. The C++ Core Guidelines and the handful of rules that prevent most bugs; designing interfaces that are easy to use correctly (strong types, value semantics, clear ownership, honest error handling); a code-review checklist; modernising legacy code safely, one step at a time; the library ecosystem (Boost, Eigen, fmt, spdlog, Abseil, Catch2, Qt, Kokkos and more); memory safety, hardening and the safety debate; what C++26 brings (static reflection, contracts, std::execution, inplace_vector, linear algebra); and how to keep learning. Project: modernising a legacy C-style program into idiomatic, tested C++23."
---

You now know the language, its standard library and its tools. This last module is about judgement: which features to reach for, how to design code that other people can use and maintain, how to improve old code without breaking it, and where C++ is heading. The C++ community has distilled decades of experience into the **C++ Core Guidelines** (edited by Bjarne Stroustrup and Herb Sutter, at isocpp.github.io/CppCoreGuidelines); this module highlights the rules that matter most and shows them in action.

## 29.1 The rules that prevent most bugs

Almost every rule in this course reduces to a few principles:

1. **Express ownership in types.** Values and containers own; `std::unique_ptr` owns exclusively; `std::shared_ptr` shares; raw pointers and references never own. No naked `new`/`delete`. (R.1–R.11)
2. **Use RAII for every resource**, and aim for the rule of zero. (R.1, C.20)
3. **Make interfaces precisely and strongly typed.** Prefer `std::span`, `std::string_view`, `std::chrono::duration` and small wrapper types over raw pointers, `int`s and `double`s whose meaning lives in a comment. (I.4, I.13)
4. **Initialise every object; make everything `const` you can.** (ES.20, Con.1)
5. **Prefer the standard library** (containers and algorithms) to hand-written loops and data structures. (SL.1, P.13)
6. **Signal errors with exceptions or `std::expected`, not with error codes that can be ignored**, and state your exception-safety guarantees. (E.2, E.12)
7. **Don't share mutable data between threads without synchronisation**; prefer message passing and tasks to raw threads and locks. (CP.2, CP.4)
8. **Compile with warnings, test with sanitizers, and let tools (clang-tidy's `cppcoreguidelines-*` checks) enforce the rest.**

## 29.2 Designing good interfaces

Scott Meyers' rule: *make interfaces easy to use correctly and hard to use incorrectly.* Compare:

```cpp norun
// hard to use correctly
void set_timer(int t, bool repeat, void* user, int flags);       // t in what unit? which flags? who owns user?
double* compute(double* in, int n, int* out_n);                   // who frees the result? what if in is null?

// easy to use correctly
void set_timer(std::chrono::milliseconds interval, Repeat repeat, std::function<void()> callback);
std::vector<double> compute(std::span<const double> in);           // ownership and sizes are obvious
```

**Strong types** turn mix-ups into compile errors at zero run-time cost. A tiny generic wrapper is enough:

```cpp
#include <compare>
#include <print>

template <typename T, typename Tag>
class Strong {
public:
    constexpr explicit Strong(T v) : v_(v) {}
    constexpr T get() const { return v_; }
    friend constexpr Strong operator+(Strong a, Strong b) { return Strong(a.v_ + b.v_); }
    friend constexpr auto operator<=>(Strong, Strong) = default;
private:
    T v_;
};

using Meters = Strong<double, struct MetersTag>;
using Seconds = Strong<double, struct SecondsTag>;
using UserId = Strong<long, struct UserIdTag>;
using OrderId = Strong<long, struct OrderIdTag>;

double speed(Meters d, Seconds t) { return d.get() / t.get(); }
void cancel(UserId, OrderId) {}

int main() {
    std::println("speed {}", speed(Meters(100), Seconds(9.58)));
    // speed(Seconds(9.58), Meters(100));      // error: the arguments are in the wrong order
    // cancel(OrderId(42), UserId(7));          // error: same mistake, caught at compile time
    std::println("{}", Meters(2) + Meters(3) > Meters(4));
}
```

Other interface guidelines:

- **Parameters**: cheap types by value; read-only large types by `const&` (or `std::span`/`std::string_view`); sink parameters by value and move; out-parameters only when you can't return (return a struct or `std::pair` instead).
- **Return values**: return by value; don't return references to locals; use `std::optional` for "maybe nothing" and `std::expected` for "value or error"; mark functions whose result must be used `[[nodiscard]]`.
- **Bool parameters** are unreadable at the call site (`render(true, false)`): use enums (`render(Mode::wireframe, Shadows::off)`).
- **Keep interfaces small and minimal**: non-member functions where possible (Module 6), no getters and setters for everything, no "manager" classes doing ten things.
- **Document preconditions** (in comments now, with contracts in C++26) and check them with assertions.

:::quiz multi
Which interface changes make misuse harder? (Select all that apply.)
- [x] Replacing `void resize(int w, int h)` with `void resize(Width w, Height h)` using strong types
- [x] Replacing `double* load(const char* path, int* n)` with `std::vector<double> load(const std::filesystem::path& p)`
- [ ] Replacing `std::expected<Config, Error> parse()` with `Config parse(int* error_code)`
- [x] Replacing `void draw(bool filled, bool shadow)` with `void draw(Fill f, Shadow s)` using enum classes
- [ ] Adding a public setter for every private member of a class with an invariant
> Strong types and enums make argument mix-ups compile errors; returning a vector makes ownership and size explicit. An out-parameter error code can be ignored, while `expected` keeps the error in the type. Public setters for everything let callers break the class's invariant.
:::

## 29.3 A code-review checklist

When reading C++ (your own or someone else's), check:

- **Lifetimes**: any reference, pointer, `string_view`, `span`, iterator or lambda capture that might outlive what it refers to? Any iterator used after the container changed size?
- **Ownership**: any `new` without an owning smart pointer? Any raw pointer that owns? Any copying of a type that owns a resource (rule of three/five)?
- **Initialisation**: any uninitialised variables or members? Constructors initialising in declaration order?
- **Integer issues**: signed/unsigned mixing, overflow, `size_t` loops counting down, narrowing conversions?
- **Error handling**: ignored return values, swallowed exceptions (`catch (...) {}`), exceptions escaping destructors or `noexcept` functions?
- **Concurrency**: shared mutable data without a lock or atomic, lock-order inversions, unjoined threads?
- **Performance**: accidental copies (pass-by-value of large objects, `for (auto x : container)` over strings), allocations in hot loops, O(n²) where O(n log n) is easy?
- **Clarity**: names that say what things are, functions that do one thing, comments that say *why*.

Most of these are detected automatically by warnings, sanitizers and clang-tidy; human review should focus on design, naming, and what tools can't see.

## 29.4 Modernising legacy code

Much C++ in the world was written before C++11, and much "C++" is really C. Rewriting it from scratch is risky (old code embodies years of bug fixes). Modernise incrementally, with tests:

1. **Get it building with warnings and sanitizers**, and write characterisation tests that capture its current behaviour.
2. **Mechanical, safe transformations** (clang-tidy's `modernize-*` checks automate many): `NULL` → `nullptr`, `typedef` → `using`, macros → `constexpr` and inline functions, C casts → named casts, `override` on overriding functions, range-`for` loops, `auto` where it helps.
3. **Ownership**: replace `new`/`delete` with containers and `std::unique_ptr`, one type at a time; replace `char*` buffers and `strcpy` with `std::string`; replace `malloc`'d arrays with `std::vector`.
4. **Interfaces**: replace pointer-and-length pairs with `std::span`, output parameters with return values, error codes with `std::expected`, `printf` with `std::print`.
5. **Structure**: replace global state with explicit objects, `switch`es on type codes with `std::variant` or virtual functions, hand-written loops with algorithms.

After each step: build, run the tests, commit. The project does this on a small program.

## 29.5 The ecosystem

The standard library is deliberately small; real projects use well-tested libraries for everything else:

| Area | Libraries |
|---|---|
| general purpose | **Boost** (dozens of high-quality libraries, many later standardised), **Abseil** (Google), **Folly** (Meta) |
| formatting and logging | **fmt** (the origin of `std::format`), **spdlog** |
| linear algebra and numerics | **Eigen**, **Blaze**, **Armadillo**, **xtensor**; BLAS/LAPACK via **OpenBLAS**, **MKL**, **BLIS** |
| parallel and HPC | **oneTBB**, **OpenMP**, **MPI**, **Kokkos**, **RAJA**, **SYCL**, **CUDA**, **HIP** |
| testing and benchmarking | **GoogleTest**, **Catch2**, **doctest**, **Google Benchmark**, **nanobench** |
| networking and async | **Asio** (and Boost.Beast for HTTP/WebSocket), **gRPC**, **libcurl** |
| data formats | **nlohmann/json**, **simdjson**, **Protocol Buffers**, **HDF5**, **NetCDF**, **Apache Arrow** |
| GUIs and graphics | **Qt**, **Dear ImGui**, **SFML**, **SDL**, **Vulkan**, **OpenGL** |
| Python interoperability | **pybind11**, **nanobind** |

Get them through **vcpkg** or **Conan**, or CMake's `FetchContent` (Module 21).

## 29.6 Memory safety and the future of C++

Memory-safety bugs (out-of-bounds accesses, use-after-free) cause most security vulnerabilities in large C and C++ code bases, and governments and companies now recommend memory-safe languages for new code. The C++ community's response combines several lines:

- **Using the language well** (everything in this course): containers instead of raw arrays, smart pointers, `span`, RAII, value semantics. Modern C++ written this way has far fewer such bugs.
- **Hardening**: hardened standard library modes (`_GLIBCXX_ASSERTIONS`, libc++'s hardening modes, standardised in C++26) that bounds-check `operator[]`, `front()` and friends in production with little cost; compiler hardening (`-ftrivial-auto-var-init`, `-D_FORTIFY_SOURCE=3`, stack protectors, control-flow integrity).
- **Erroneous behaviour** (C++26): reading an uninitialised variable is no longer undefined but "erroneous", with a well-defined value and permission for implementations to diagnose it.
- **Profiles** (being designed): opt-in sets of enforced rules, such as banning unchecked pointer arithmetic or requiring bounds checks, verified by the compiler.
- **Interoperability with memory-safe languages**, especially Rust, for new components.

### C++26 highlights

- **Static reflection**: `^^T` gives a compile-time description of a type, `std::meta::members_of`, `identifier_of` and friends inspect it, and `template for` iterates over the results, so serialisation, formatting, command-line parsing and ORMs can be written once for all types without macros.
- **Contracts**: `pre(cond)`, `post(r: cond)` and `contract_assert(cond)` state preconditions, postconditions and assertions with configurable enforcement.
- **`std::execution`** (senders and receivers): a standard model for asynchronous and parallel work across CPUs and accelerators.
- **`std::inplace_vector`** (a fixed-capacity vector without heap allocation, like Module 20's exercise), `std::linalg` (BLAS-style linear algebra on `mdspan`), `std::hive`, hazard pointers and RCU for concurrent data structures, `#embed` for embedding binary files, saturation arithmetic (`std::add_sat`), and `std::optional<T&>`.

## 29.7 Keep learning

- **Reference**: cppreference.com (precise, current; your daily companion), the C++ Core Guidelines, the standard draft (eel.is/c++draft).
- **Books**: *A Tour of C++* (Stroustrup) for the big picture; *Effective Modern C++* (Meyers) and *C++ Software Design* (Iglberger) for design; *C++ Concurrency in Action* (Williams); *Beautiful C++* (Davidson and Gregory) on the Core Guidelines.
- **Talks**: CppCon, C++Now, Meeting C++ and ACCU conference talks are freely available online, many from the authors of the features they explain.
- **Practice**: Compiler Explorer (godbolt.org) to see what the compiler does with your code; quick-bench.com for micro-benchmarks; contributing to open-source C++ projects.
- **Habits**: read other people's good code (LLVM, Abseil, fmt, Eigen); review code; write tests; measure before optimising; keep sanitizers on in development.

:::quiz single
When modernising a large legacy code base, which first step is most important?
- [ ] Rewrite everything from scratch in modern C++
- [ ] Apply every clang-tidy `modernize-*` fix in one big commit
- [x] Get it building with warnings and sanitizers, and add tests that capture its current behaviour
- [ ] Replace all raw pointers with `std::shared_ptr`
> Without tests you can't tell whether a change preserved behaviour, and warnings plus sanitizers show where the real bugs are. Then modernise in small, reviewable steps. A rewrite throws away years of bug fixes; blanket `shared_ptr` obscures ownership rather than expressing it.
:::

:::exercise Modernising a legacy function
The starter contains C-style code: `char*` strings, a fixed-size buffer, `malloc`/`free`, `strtok` and an output parameter. Rewrite the three functions in modern C++ with the **same observable behaviour** (as specified):

- `std::vector<std::string> split_words(std::string_view text)`: words separated by any of `" ,;\t"` (no empty words);
- `std::string longest_word(std::string_view text)`: the first longest word, or `""`;
- `std::optional<double> average_length(std::string_view text)`: the mean word length, or `std::nullopt` if there are no words.

```cpp starter
#include <cstdlib>
#include <cstring>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// legacy C-style versions (buggy and unsafe): replace them
std::vector<std::string> split_words(std::string_view text) {
    char buf[64];
    std::strcpy(buf, std::string(text).c_str());        // overflows for long input!
    std::vector<std::string> out;
    for (char* tok = std::strtok(buf, " ,;\t"); tok; tok = std::strtok(nullptr, " ,;\t")) out.push_back(tok);
    return out;
}

std::string longest_word(std::string_view text) {
    auto words = split_words(text);
    char* best = static_cast<char*>(std::malloc(64));
    best[0] = '\0';
    for (auto& w : words) if (std::strlen(w.c_str()) > std::strlen(best)) std::strcpy(best, w.c_str());
    std::string r = best;
    std::free(best);
    return r;
}

std::optional<double> average_length(std::string_view text) {
    auto words = split_words(text);
    int total = 0;
    for (auto& w : words) total += static_cast<int>(w.size());
    return static_cast<double>(total) / words.size();   // divides by zero when there are no words
}
```

```cpp solution
#include <algorithm>
#include <numeric>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

std::vector<std::string> split_words(std::string_view text) {
    constexpr std::string_view seps = " ,;\t";
    std::vector<std::string> out;
    std::size_t pos = 0;
    while (true) {
        std::size_t start = text.find_first_not_of(seps, pos);
        if (start == std::string_view::npos) break;
        std::size_t end = text.find_first_of(seps, start);
        out.emplace_back(text.substr(start, end == std::string_view::npos ? std::string_view::npos : end - start));
        if (end == std::string_view::npos) break;
        pos = end;
    }
    return out;
}

std::string longest_word(std::string_view text) {
    auto words = split_words(text);
    auto it = std::ranges::max_element(words, {}, &std::string::size);   // first of the longest
    return it == words.end() ? std::string{} : *it;
}

std::optional<double> average_length(std::string_view text) {
    auto words = split_words(text);
    if (words.empty()) return std::nullopt;
    auto total = std::transform_reduce(words.begin(), words.end(), std::size_t{0}, std::plus<>{},
                                       [](const std::string& w) { return w.size(); });
    return static_cast<double>(total) / static_cast<double>(words.size());
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    check_eq("split", split_words("alpha, beta;gamma\tdelta"), std::vector<std::string>{"alpha", "beta", "gamma", "delta"});
    check_eq("no empty words", split_words(",, a ;; b ,"), std::vector<std::string>{"a", "b"});
    check_eq("empty input", split_words("").size(), std::size_t{0});
    std::string long_text(500, 'x');
    long_text += " short";
    check_eq("long input is safe", split_words(long_text).size(), std::size_t{2});
    check_eq("longest (first of ties)", longest_word("ab cd efg hij"), std::string("efg"));
    check_eq("longest of long input", longest_word(long_text).size(), std::size_t{500});
    check_eq("longest of nothing", longest_word(" ;, "), std::string(""));
    check_close("average", average_length("a bb ccc").value(), 2.0, 1e-12);
    check("average of nothing", !average_length("  ").has_value());
    return check_done();
}
```

**Line by line.** The legacy code copies the text into a 64-byte stack buffer (overflow for longer input, which the sanitizer reports as `stack-buffer-overflow`), uses `strtok` (which modifies its input and keeps hidden global state, so it isn't thread-safe), manages a heap buffer by hand with a fixed size (another overflow), and divides by zero when there are no words. The modern version scans a `std::string_view` with `find_first_not_of`/`find_first_of`, so it never copies the input or overflows, and returns owned `std::string`s. `std::ranges::max_element` with the projection `&std::string::size` returns the *first* maximal element, matching the legacy "strictly greater" behaviour. The average returns `std::optional` so that "no words" is a value the caller must handle, rather than a division by zero.
:::

:::exercise Strong types for physical quantities
Extend the `Strong<T, Tag>` idea into `Quantity<Tag>` (holding a `double`) with: `explicit` construction, `value()`, `+` and `-` between the same tag, multiplication and division by a plain `double`, the ratio of two quantities of the same tag as a plain `double`, and comparisons. Define `Celsius`, `Kelvin` and `Pascal` tags, and functions `Kelvin to_kelvin(Celsius)` and `Celsius to_celsius(Kelvin)`. Adding a `Celsius` to a `Kelvin` must not compile (the tests only check what must compile; the compile errors are documented in comments).

```cpp starter
template <typename Tag>
class Quantity {
public:
    double v = 0;
};
struct CelsiusTag {};
struct KelvinTag {};
struct PascalTag {};
using Celsius = Quantity<CelsiusTag>;
using Kelvin = Quantity<KelvinTag>;
using Pascal = Quantity<PascalTag>;
Kelvin to_kelvin(Celsius c) { return {}; }
Celsius to_celsius(Kelvin k) { return {}; }
```

```cpp solution
#include <compare>

template <typename Tag>
class Quantity {
public:
    constexpr explicit Quantity(double v) : v_(v) {}
    constexpr double value() const { return v_; }

    friend constexpr Quantity operator+(Quantity a, Quantity b) { return Quantity(a.v_ + b.v_); }
    friend constexpr Quantity operator-(Quantity a, Quantity b) { return Quantity(a.v_ - b.v_); }
    friend constexpr Quantity operator*(Quantity a, double k) { return Quantity(a.v_ * k); }
    friend constexpr Quantity operator*(double k, Quantity a) { return Quantity(k * a.v_); }
    friend constexpr Quantity operator/(Quantity a, double k) { return Quantity(a.v_ / k); }
    friend constexpr double operator/(Quantity a, Quantity b) { return a.v_ / b.v_; }       // a dimensionless ratio
    friend constexpr auto operator<=>(Quantity, Quantity) = default;
    friend constexpr bool operator==(Quantity, Quantity) = default;

private:
    double v_;
};

struct CelsiusTag {};
struct KelvinTag {};
struct PascalTag {};
using Celsius = Quantity<CelsiusTag>;
using Kelvin = Quantity<KelvinTag>;
using Pascal = Quantity<PascalTag>;

constexpr Kelvin to_kelvin(Celsius c) { return Kelvin(c.value() + 273.15); }
constexpr Celsius to_celsius(Kelvin k) { return Celsius(k.value() - 273.15); }
```

```cpp tests
int main() {
    Celsius room(21.0);
    Kelvin k = to_kelvin(room);
    check_close("to kelvin", k.value(), 294.15, 1e-12);
    check_close("round trip", to_celsius(k).value(), 21.0, 1e-12);
    check_close("same-tag addition", (Celsius(1.5) + Celsius(2.0)).value(), 3.5, 0.0);
    check_close("scaling", (2.0 * Pascal(101325.0)).value(), 202650.0, 0.0);
    check_close("ratio of pressures", Pascal(202650.0) / Pascal(101325.0), 2.0, 0.0);
    check("comparison", Kelvin(300) > Kelvin(273.15));
    check("equality", Celsius(5) == Celsius(5));
    // Celsius c = 21.0;                    error: explicit constructor
    // auto bad = Celsius(1) + Kelvin(1);   error: no operator+ for different tags
    // double t = room;                     error: no implicit conversion to double
    static_assert(to_kelvin(Celsius(0)).value() == 273.15);
    return check_done();
}
```

**Line by line.** The `Tag` parameter exists only to make `Quantity<CelsiusTag>` and `Quantity<KelvinTag>` distinct types; it has no data and no cost (`sizeof(Celsius) == sizeof(double)`). The hidden-friend operators take two quantities of the *same* type, so mixing tags finds no viable operator; the `explicit` constructor prevents a bare `double` from silently becoming a temperature, and there is no conversion back except through `value()`. Dividing two quantities of the same kind gives a plain ratio, while multiplying by a number keeps the kind. Conversions between units are explicit functions, `constexpr` so that they can be checked at compile time. Module 19's dimensional-analysis project extends this idea so that multiplying quantities produces new dimensions.
:::

## Challenge questions

**1.** A large legacy code base uses `int` for all sizes and indices, and a new requirement means arrays can exceed 2³¹ elements. What is a safe migration strategy?

:::answer Answer
Introduce a named type for sizes and indices (`using index_t = std::ptrdiff_t;` or `std::int64_t`) and migrate module by module, starting from data structures and their interfaces; turn on `-Wconversion -Wsign-conversion` (and clang-tidy's `bugprone-narrowing-conversions`) to find every narrowing point; add tests with large inputs (or compile tests with a small-int type to provoke overflows); run UBSan to catch signed overflow in the paths exercised. Avoid switching to unsigned `size_t` for arithmetic-heavy code (subtraction and counting down become error-prone, Module 2); a signed 64-bit type, compared against `std::ssize(container)`, is usually the best choice.
:::

**2.** Why do the Core Guidelines recommend `gsl::not_null<T*>` or references over plain pointers in interfaces, and what does C++ offer instead of a "nullable reference"?

:::answer Answer
A plain `T*` parameter doesn't say whether null is allowed, so either every callee checks (defensive clutter) or some don't (crashes). A reference `T&` can't be null, so it states "an object is required"; `gsl::not_null<T*>` does the same for pointers that must be re-seatable or stored, and checks at construction. For "maybe an object", a raw `T*` (documented as nullable) or `std::optional<T&>` (C++26) expresses intent; `std::optional<std::reference_wrapper<T>>` works before that. Making nullability visible in the type moves a class of run-time errors to the interface.
:::

**3.** Static reflection is often called the most important addition since templates. Give two problems it solves that previously needed macros or code generators.

:::answer Answer
(1) **Serialisation and formatting of arbitrary structs**: iterating over a type's members and their names at compile time lets one generic function write any struct as JSON, read it back, compare it member by member, or print it, without macros like `BOOST_DESCRIBE_STRUCT` or external generators like protoc. (2) **Enum-to-string and command-line/configuration parsing**: enumerating an enum's enumerators and their names, or a struct's fields with their types, to generate parsers, `to_string` functions, Python bindings or database mappings automatically. Reflection plus code injection also lets libraries generate boilerplate (operators, visitors, bindings) that today is hand-written and drifts out of sync.
:::

## Module project: modernising a legacy program

**Goal.** Below is a legacy C-style "grade book" program, typical of code still found in many projects: global arrays with fixed limits, `char` buffers and `strcpy`, `malloc`/`free`, `printf`, magic numbers, a manual bubble sort, error codes that are ignored, and a subtle bug or two. Your task: rewrite it as idiomatic C++23 with the same features, **in reviewable steps**: (1) types and ownership, (2) interfaces and error handling, (3) algorithms, (4) output. The final version must:

- store students in `std::vector<Student>` with `std::string` names and `std::vector<double>` scores;
- parse input lines `name score score …` with validation, reporting bad lines with `std::expected`;
- compute each student's mean, the class mean and the top student with standard algorithms;
- print a sorted, aligned report with `std::println`;
- have no fixed limits, no manual memory management, and no global state.

The legacy version is kept for comparison (it doesn't run here, because it is unsafe).

```cpp norun
/* legacy.c-style C++ -- for comparison only */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_STUDENTS 50
#define MAX_SCORES 10

char names[MAX_STUDENTS][20];
double* scores[MAX_STUDENTS];
int nscores[MAX_STUDENTS];
int nstudents = 0;

int add_student(const char* line) {
    char name[20];
    double s[MAX_SCORES];
    int n = sscanf(line, "%s %lf %lf %lf %lf %lf", name, &s[0], &s[1], &s[2], &s[3], &s[4]);  /* max 5 scores! */
    if (n < 2) return -1;
    strcpy(names[nstudents], name);                   /* overflow if the name has 20+ chars */
    scores[nstudents] = (double*)malloc((n - 1) * sizeof(double));
    memcpy(scores[nstudents], s, (n - 1) * sizeof(double));
    nscores[nstudents] = n - 1;
    nstudents++;                                      /* no check against MAX_STUDENTS */
    return 0;
}

double mean(int i) {
    double t = 0;
    for (int k = 0; k <= nscores[i]; k++) t += scores[i][k];   /* off-by-one: reads past the end */
    return t / nscores[i];
}

void report(void) {
    for (int i = 0; i < nstudents; i++)                /* bubble sort by mean, swapping three arrays */
        for (int j = 0; j < nstudents - 1; j++)
            if (mean(j) < mean(j + 1)) {
                char tn[20]; strcpy(tn, names[j]); strcpy(names[j], names[j + 1]); strcpy(names[j + 1], tn);
                double* ts = scores[j]; scores[j] = scores[j + 1]; scores[j + 1] = ts;
                int tc = nscores[j]; nscores[j] = nscores[j + 1]; nscores[j + 1] = tc;
            }
    for (int i = 0; i < nstudents; i++) printf("%-10s %6.2f\n", names[i], mean(i));
}                                                     /* the malloc'd scores are never freed */
```

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <charconv>
#include <expected>
#include <format>
#include <iostream>
#include <numeric>
#include <print>
#include <ranges>
#include <string>
#include <string_view>
#include <vector>

// ---- step 1: types and ownership ---------------------------------------------------------------------
struct Student {
    std::string name;
    std::vector<double> scores;          // any number of scores, owned, freed automatically

    double mean() const {
        return std::reduce(scores.begin(), scores.end(), 0.0) / static_cast<double>(scores.size());   // scores is never empty
    }
};

// ---- step 2: interfaces and error handling -------------------------------------------------------------
std::expected<Student, std::string> parse_student(std::string_view line) {
    auto words = line | std::views::split(' ')
                      | std::views::transform([](auto&& w) { return std::string_view(w); })
                      | std::views::filter([](std::string_view w) { return !w.empty(); })
                      | std::ranges::to<std::vector>();
    if (words.empty()) return std::unexpected("empty line");
    if (words.size() < 2) return std::unexpected(std::format("'{}' has no scores", words[0]));
    Student s{std::string(words[0]), {}};
    for (std::string_view w : words | std::views::drop(1)) {
        double v = 0;
        auto [ptr, ec] = std::from_chars(w.data(), w.data() + w.size(), v);
        if (ec != std::errc{} || ptr != w.data() + w.size()) return std::unexpected(std::format("bad score '{}' for {}", w, s.name));
        if (v < 0 || v > 100) return std::unexpected(std::format("score {} for {} is outside 0..100", v, s.name));
        s.scores.push_back(v);
    }
    return s;
}

struct GradeBook {
    std::vector<Student> students;
    std::vector<std::string> errors;
};

GradeBook read_grade_book(std::istream& in) {
    GradeBook book;
    std::string line;
    for (int line_no = 1; std::getline(in, line); ++line_no) {
        if (line.find_first_not_of(" \t") == std::string::npos) continue;
        if (auto s = parse_student(line)) book.students.push_back(std::move(*s));
        else book.errors.push_back(std::format("line {}: {}", line_no, s.error()));
    }
    return book;
}

// ---- step 3: algorithms ------------------------------------------------------------------------------------
void sort_by_mean(std::vector<Student>& students) {
    std::ranges::stable_sort(students, std::ranges::greater{}, &Student::mean);   // highest first, ties keep input order
}

double class_mean(const std::vector<Student>& students) {
    auto all = students | std::views::transform(&Student::scores) | std::views::join;
    auto [count, total] = std::ranges::fold_left(all, std::pair{0, 0.0}, [](auto acc, double v) {
        return std::pair{acc.first + 1, acc.second + v};
    });
    return count ? total / count : 0.0;
}

// ---- step 4: output ----------------------------------------------------------------------------------------
void print_report(const GradeBook& book) {
    std::vector<Student> sorted = book.students;          // the report doesn't modify the book
    sort_by_mean(sorted);
    std::size_t width = 4;
    for (const auto& s : sorted) width = std::max(width, s.name.size());
    std::println("{:<4} {:<{}} {:>7} {:>6} {:>6}", "rank", "name", width, "mean", "best", "n");
    for (auto [rank, s] : sorted | std::views::enumerate)
        std::println("{:<4} {:<{}} {:7.2f} {:6.1f} {:6}", rank + 1, s.name, width, s.mean(),
                     std::ranges::max(s.scores), s.scores.size());
    if (!sorted.empty())
        std::println("\nclass mean {:.2f} over {} students; top student: {}", class_mean(sorted), sorted.size(), sorted.front().name);
    if (!book.errors.empty()) {
        std::println("\n{} line(s) skipped:", book.errors.size());
        for (const auto& e : book.errors) std::println("  {}", e);
    }
}

int main() {
    print_report(read_grade_book(std::cin));
}
```

```stdin
Ada 92 88 95 100 97 91
Bartholomew_with_a_very_long_name 71 80 77
Grace 88 94
Alan 65 72 70 68

Emmy 99 x 97
Katherine 85 90 105
Linus
Margaret 95 89 92 90
```

**What changed, step by step.**

1. **Types and ownership.** Three parallel global arrays become one `std::vector<Student>`, where each student owns a `std::string` and a `std::vector<double>`. Fixed limits (50 students, 20-character names, 5 scores parsed by `sscanf`) disappear, and so do `malloc`, `free` and the leak (the legacy program never freed the scores). Swapping students is one `std::swap` of objects, not three hand-written swaps that must be kept in sync.
2. **Interfaces and errors.** `parse_student` takes a `std::string_view` and returns `std::expected<Student, std::string>`: validation is explicit (non-numeric scores, out-of-range scores, a name without scores), and errors carry a message instead of a `-1` that callers ignored. Reading is separated from reporting, and there's no global state: `read_grade_book` returns a value.
3. **Algorithms.** The off-by-one loop that read past the end of each score array (`k <= nscores`) is replaced by `std::reduce` over the vector. The O(n²) bubble sort, which also recomputed every mean inside its comparison, becomes `std::ranges::stable_sort` with a projection on `Student::mean`, and is stable, so ties keep their input order. The class mean flattens all scores with `views::join` and folds them.
4. **Output.** `printf` with a hard-coded `%-10s` (which misaligns long names) becomes `std::println` with a column width computed from the data.

The result is shorter than the legacy code, has no fixed limits, can't overflow a buffer or leak, reports every bad line with its number, and is easy to test piece by piece (each function is a pure transformation, except the input and output at the edges).

**Extensions.** Write doctest-style tests for `parse_student` and `class_mean` (Module 21's framework); read a CSV file given on the command line (Module 18); add letter grades with a configurable `std::map<double, char>` of thresholds; export the report as JSON; run clang-tidy with `modernize-*,cppcoreguidelines-*` on both versions and compare the warnings.
:::
