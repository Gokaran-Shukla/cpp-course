---
title: Compile-Time Programming
part: Part IV · Advanced Language
focus: ★★ Important
time: 8 h
summary: Doing work in the compiler. constexpr functions and variables and the rules of constant evaluation; consteval for functions that must run at compile time; constinit for static initialisation without the "static initialisation order fiasco"; if consteval and std::is_constant_evaluated; compile-time containers (transient std::vector and std::string allocation); generating lookup tables; undefined behaviour is a compile error in constant evaluation; static_assert as free unit tests; type-level computation with type traits, integral_constant and type lists; strings and structs as template arguments; a preview of C++26 static reflection. Project: a compile-time dimensional-analysis library in which adding metres to seconds doesn't compile and physics formulas are checked by the type system.
---

C++ can run a large subset of the language **while compiling**. The results become constants baked into the program, with zero run-time cost, and errors in the computation become compile errors. This is useful for lookup tables, precomputed coefficients, validating configuration and format strings (that's how `std::format` checks its format strings), and for encoding rules such as physical dimensions in the type system. Modern C++ makes compile-time programming look like ordinary code: you write normal functions marked `constexpr`.

## 19.1 constexpr functions and variables

```cpp
#include <array>
#include <print>

constexpr long long factorial(int n) {
    long long r = 1;
    for (int i = 2; i <= n; ++i) r *= i;
    return r;
}

constexpr bool is_prime(int n) {
    if (n < 2) return false;
    for (int d = 2; d * d <= n; ++d)
        if (n % d == 0) return false;
    return true;
}

int main() {
    constexpr long long f15 = factorial(15);             // computed by the compiler
    static_assert(factorial(5) == 120);                  // a compile-time unit test
    static_assert(is_prime(7919) && !is_prime(7917));

    std::array<int, factorial(4)> buffer{};               // a constexpr call as an array size: 24
    int n = 0;
    std::println("with a run-time argument: {}! = {}", n + 10, factorial(n + 10));
    std::println("15! = {}, buffer size {}", f15, buffer.size());
}
```

- A **`constexpr` variable** must be initialised by a constant expression and is itself usable in constant expressions (array sizes, template arguments, `static_assert`).
- A **`constexpr` function** *can* be evaluated at compile time when called in a constant context with constant arguments; called with run-time values, it is an ordinary function. One function serves both uses.
- Since C++20, constexpr functions may use loops, local variables, `try` blocks, virtual calls, unions, `std::vector` and `std::string` (with transient allocation, section 19.3), and even `new`/`delete` as long as everything allocated is freed before the evaluation ends. They may not do I/O, read non-constant globals, or (until C++26) throw exceptions that escape.

### Undefined behaviour is a compile error

The compiler must diagnose undefined behaviour during constant evaluation, so constexpr evaluation doubles as a checker:

```cpp error
#include <array>
#include <climits>

constexpr int sum_first(const std::array<int, 3>& a, int n) {
    int s = 0;
    for (int i = 0; i < n; ++i) s += a[i];       // out of bounds if n > 3
    return s;
}

constexpr int add(int a, int b) { return a + b; }

int main() {
    constexpr std::array<int, 3> a{1, 2, 3};
    static_assert(sum_first(a, 3) == 6);           // fine
    static_assert(sum_first(a, 4) == 6);           // error: out-of-bounds read in a constant expression
    constexpr int big = add(INT_MAX, 1);           // error: signed overflow in a constant expression
}
```

Writing `static_assert` tests of `constexpr` functions catches out-of-bounds accesses, overflows and uses of uninitialised variables for the tested inputs, before the program ever runs.

## 19.2 consteval, constinit and if consteval

- **`consteval`** (an *immediate function*) must be evaluated at compile time; every call must produce a constant. Use it for things that make no sense at run time, such as validating a literal.
- **`constinit`** on a static or global variable guarantees it is initialised at compile time (but, unlike `constexpr`, it stays mutable). It prevents the *static initialisation order fiasco*, where one global's dynamic initialiser reads another global that hasn't been initialised yet.
- **`if consteval`** (C++23) chooses a branch depending on whether the function is being evaluated at compile time: a slow but constexpr-friendly algorithm there, a fast run-time one (an intrinsic, a library call) otherwise.

```cpp
#include <cmath>
#include <print>
#include <stdexcept>

consteval unsigned parse_hex(const char* s) {        // only callable with constants
    unsigned v = 0;
    for (; *s; ++s) {
        char c = *s;
        if (c >= '0' && c <= '9') v = v * 16 + (c - '0');
        else if (c >= 'a' && c <= 'f') v = v * 16 + (c - 'a' + 10);
        else throw std::invalid_argument("not a hex digit");   // at compile time: a compile error
    }
    return v;
}

constexpr double my_sqrt(double x) {
    if consteval {                                    // compile time: Newton's method
        double r = x > 1 ? x : 1;
        for (int i = 0; i < 60; ++i) r = 0.5 * (r + x / r);
        return r;
    } else {
        return std::sqrt(x);                          // run time: the hardware instruction
    }
}

constinit int counter = 42;                           // initialised at compile time, still modifiable

int main() {
    constexpr unsigned colour = parse_hex("ff8800");
    // constexpr unsigned bad = parse_hex("ffzz");     // compile error: the throw is reached
    constexpr double root2 = my_sqrt(2.0);
    double x = 2.0;
    ++counter;
    std::println("{:#x} {:.15f} {:.15f} {}", colour, root2, my_sqrt(x), counter);
}
```

`std::format` uses exactly this technique: its format string parameter has a `consteval` constructor that parses the string at compile time and reports errors as compile errors.

## 19.3 Compile-time data: tables and containers

Lookup tables are the classic use: compute them once, by the compiler, into read-only memory.

```cpp
#include <array>
#include <cstdint>
#include <print>
#include <string_view>

constexpr std::array<std::uint32_t, 256> make_crc_table() {
    std::array<std::uint32_t, 256> t{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        t[i] = c;
    }
    return t;
}

constexpr auto crc_table = make_crc_table();       // 1 KiB of constants, computed while compiling

constexpr std::uint32_t crc32(std::string_view s) {
    std::uint32_t c = 0xFFFFFFFFu;
    for (unsigned char b : s) c = crc_table[(c ^ b) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

static_assert(crc32("123456789") == 0xCBF43926);   // the standard CRC-32 check value

int main() {
    std::string_view msg = "The quick brown fox jumps over the lazy dog";
    std::println("crc32 = {:#010x}", crc32(msg));   // at run time, using the compile-time table
}
```

Since C++20, `std::vector` and `std::string` can be used inside constant evaluation, as long as their memory is freed before the evaluation ends (*transient allocation*). To keep the result, copy it into a fixed-size `std::array`:

```cpp
#include <algorithm>
#include <array>
#include <print>
#include <vector>

constexpr std::vector<int> primes_below(int n) {
    std::vector<bool> sieve(n, true);
    std::vector<int> out;
    for (int p = 2; p < n; ++p) {
        if (!sieve[p]) continue;
        out.push_back(p);
        for (int m = p * p; m < n; m += p) sieve[m] = false;
    }
    return out;
}

constexpr std::size_t count = primes_below(100).size();                 // 25, computed at compile time

constexpr std::array<int, count> primes = [] {                          // copy into an array to keep it
    std::array<int, count> a{};
    std::ranges::copy(primes_below(100), a.begin());
    return a;
}();

int main() {
    static_assert(primes[0] == 2 && primes.back() == 97);
    std::print("{} primes below 100:", primes.size());
    for (int p : primes) std::print(" {}", p);
    std::println("");
}
```

The vector can't escape into a `constexpr` variable (its heap memory doesn't exist at run time), which is why the "compute twice: once for the size, once for the data" pattern above is common.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] A `constexpr` function can also be called at run time with non-constant arguments
- [ ] A `consteval` function can be called with a value read from `std::cin`
- [x] Signed overflow during constant evaluation is a compile-time error
- [x] A `constinit` global is initialised at compile time but can be modified at run time
- [ ] A `constexpr std::vector<int> v{1, 2, 3};` global variable is allowed in C++20
> `constexpr` functions are dual-use; `consteval` ones must produce constants, so their arguments must be constants. UB is diagnosed during constant evaluation. `constinit` guarantees static initialisation without making the variable `const`. Allocations made during constant evaluation must be freed before it ends, so a `constexpr` vector variable that keeps heap memory is ill-formed.
:::

## 19.4 Computing with types

Before `constexpr` functions became powerful, compile-time computation was done with templates: **template metaprogramming**. Its main use today is computing with **types**: the standard type traits are such metafunctions, and you can write your own:

```cpp
#include <cstddef>
#include <print>
#include <string>
#include <type_traits>

// a list of types, and operations on it
template <typename... Ts> struct type_list {};

template <typename List> struct size_of;
template <typename... Ts>
struct size_of<type_list<Ts...>> : std::integral_constant<std::size_t, sizeof...(Ts)> {};

template <typename T, typename List> struct contains;
template <typename T, typename... Ts>
struct contains<T, type_list<Ts...>> : std::bool_constant<(std::is_same_v<T, Ts> || ...)> {};

template <typename T, typename List> struct index_of;
template <typename T, typename... Ts>
struct index_of<T, type_list<T, Ts...>> : std::integral_constant<std::size_t, 0> {};
template <typename T, typename U, typename... Ts>
struct index_of<T, type_list<U, Ts...>>
    : std::integral_constant<std::size_t, 1 + index_of<T, type_list<Ts...>>::value> {};

template <typename List> struct largest;
template <typename T> struct largest<type_list<T>> { using type = T; };
template <typename T, typename... Ts>
struct largest<type_list<T, Ts...>> {
    using rest = typename largest<type_list<Ts...>>::type;
    using type = std::conditional_t<(sizeof(T) >= sizeof(rest)), T, rest>;
};

using Numbers = type_list<char, short, int, long long, float, double>;

int main() {
    static_assert(size_of<Numbers>::value == 6);
    static_assert(contains<double, Numbers>::value && !contains<std::string, Numbers>::value);
    static_assert(index_of<int, Numbers>::value == 2);
    static_assert(std::is_same_v<largest<Numbers>::type, long long>);   // first of the 8-byte types
    std::println("all checks passed at compile time");
}
```

The vocabulary: a *metafunction* is a class template whose result is a nested `::value` (a constant) or `::type` (a type); `std::integral_constant<T, v>` and `std::bool_constant<b>` wrap constants; partial specialisations pattern-match on template arguments; recursion and folds iterate. The `_v` and `_t` aliases (`std::is_same_v`, `std::conditional_t`) save typing. Use these techniques sparingly: concepts and `constexpr` functions are clearer for most purposes. Libraries like Boost.Mp11 provide a complete toolkit when you do need them.

### Values of class type as template arguments

Since C++20, template arguments can be floating-point values and objects of "structural" class types (all public members, all structural). That allows **strings as template arguments**, by wrapping a character array:

```cpp
#include <algorithm>
#include <cstddef>
#include <print>
#include <string_view>

template <std::size_t N>
struct FixedString {
    char data[N]{};
    constexpr FixedString(const char (&s)[N]) { std::copy_n(s, N, data); }
    constexpr std::string_view view() const { return {data, N - 1}; }
};

template <FixedString Name, typename T>
struct Field {
    T value;
    static constexpr std::string_view name() { return Name.view(); }
};

int main() {
    Field<"temperature", double> t{21.5};
    Field<"pressure", double> p{1013.2};
    std::println("{} = {}, {} = {}", t.name(), t.value, p.name(), p.value);
    static_assert(!std::is_same_v<decltype(t), decltype(p)>);   // different names: different types
}
```

**C++26 static reflection** (`^^T`, `std::meta::members_of`, `template for`) goes much further: a program can iterate over a struct's members, get their names, and generate code such as serialisers and formatters, which until now required macros or external code generators. It is the biggest change to compile-time programming since templates.

:::quiz single
`constexpr int f(int n) { return n * n; }` and `int x = read_int();`. Which statement is true?
- [ ] `f(x)` doesn't compile, because `f` is `constexpr`
- [x] `f(x)` is an ordinary run-time call; `constexpr int y = f(x);` doesn't compile
- [ ] `f(x)` is evaluated at compile time with a default value of `x`
- [ ] `f` must be marked `consteval` to be usable at compile time
> A `constexpr` function can be called with run-time arguments, as a normal function. It is evaluated at compile time only when the result is required in a constant expression, and then all its inputs must be constants, which `x` isn't. `consteval` would forbid the run-time call altogether.
:::

:::exercise A compile-time table of binomial coefficients
Write `constexpr` code that builds **Pascal's triangle** up to row `N` at compile time:

- `template <int N> constexpr std::array<std::array<long long, N + 1>, N + 1> pascal()`: entry `[n][k]` is C(n, k) for `k <= n`, and 0 above the diagonal.
- `constexpr long long binomial(int n, int k)` using a table `constexpr auto table = pascal<60>();` (return 0 if `k < 0` or `k > n`; assume `n <= 60`).
- `consteval long long catalan(int n)`: the n-th Catalan number, C(2n, n) / (n + 1), using `binomial`.

The tests use `static_assert` as well as run-time checks.

```cpp starter
#include <array>

template <int N>
constexpr std::array<std::array<long long, N + 1>, N + 1> pascal() {
    return {};
}

constexpr long long binomial(int n, int k) { return 0; }
consteval long long catalan(int n) { return 0; }
```

```cpp solution
#include <array>

template <int N>
constexpr std::array<std::array<long long, N + 1>, N + 1> pascal() {
    std::array<std::array<long long, N + 1>, N + 1> t{};
    for (int n = 0; n <= N; ++n) {
        t[n][0] = 1;
        for (int k = 1; k <= n; ++k) t[n][k] = t[n - 1][k - 1] + t[n - 1][k];
    }
    return t;
}

constexpr auto table = pascal<60>();

constexpr long long binomial(int n, int k) {
    if (k < 0 || k > n) return 0;
    return table[n][k];
}

consteval long long catalan(int n) {
    return binomial(2 * n, n) / (n + 1);
}
```

```cpp tests
int main() {
    static_assert(binomial(5, 2) == 10);
    static_assert(binomial(60, 30) == 118264581564861424LL);
    static_assert(catalan(10) == 16796);
    check_eq("C(10, 3)", binomial(10, 3), 120LL);
    check_eq("C(n, 0)", binomial(37, 0), 1LL);
    check_eq("C(n, n)", binomial(37, 37), 1LL);
    check_eq("k > n", binomial(4, 5), 0LL);
    check_eq("k < 0", binomial(4, -1), 0LL);
    long long row_sum = 0;
    for (int k = 0; k <= 20; ++k) row_sum += binomial(20, k);
    check_eq("row 20 sums to 2^20", row_sum, 1LL << 20);
    constexpr long long c15 = catalan(15);
    check_eq("Catalan(15)", c15, 9694845LL);
    return check_done();
}
```

**Line by line.** `pascal<N>()` fills the triangle with the recurrence C(n, k) = C(n−1, k−1) + C(n−1, k), using additions only, so there is no risk of the overflow that computing factorials would cause (60! overflows a `long long`, while C(60, 30) ≈ 1.18 × 10¹⁷ still fits). The table is a `constexpr` global: about 29 kB of constants computed by the compiler. The `t[n - 1][k]` term for `k = n` reads the zero above the diagonal, which value-initialisation (`{}`) guarantees. `catalan` is `consteval`, so it can only be called in constant contexts; the test stores its result in a `constexpr` variable before comparing. Had any index gone out of bounds, the `static_assert`s would have failed to compile rather than reading garbage.
:::

:::exercise Validating literals at compile time
Write a `consteval` function `unsigned long long parse_binary(const char* s)` that parses a string of `0`, `1` and `'` digit separators (ignored) into a number, and **fails to compile** (by reaching a `throw`) on any other character, an empty string, or more than 64 binary digits. Then write a user-defined literal `operator""_bin(const char* s, std::size_t)` that calls it, so that `"1010'1010"_bin == 170` is checked at compile time.

```cpp starter
#include <cstddef>

consteval unsigned long long parse_binary(const char* s) {
    return 0;
}

consteval unsigned long long operator""_bin(const char* s, std::size_t) {
    return parse_binary(s);
}
```

```cpp solution
#include <cstddef>
#include <stdexcept>

consteval unsigned long long parse_binary(const char* s) {
    unsigned long long v = 0;
    int digits = 0;
    for (; *s; ++s) {
        if (*s == '\'') continue;
        if (*s != '0' && *s != '1') throw std::invalid_argument("binary literal: invalid digit");
        if (++digits > 64) throw std::out_of_range("binary literal: more than 64 digits");
        v = (v << 1) | static_cast<unsigned long long>(*s - '0');
    }
    if (digits == 0) throw std::invalid_argument("binary literal: no digits");
    return v;
}

consteval unsigned long long operator""_bin(const char* s, std::size_t) {
    return parse_binary(s);
}
```

```cpp tests
int main() {
    static_assert("1010'1010"_bin == 170);
    static_assert("1"_bin == 1);
    static_assert(parse_binary("1111111111111111111111111111111111111111111111111111111111111111") == ~0ULL);
    // "1012"_bin;      would not compile: invalid digit
    // ""_bin;          would not compile: no digits
    constexpr auto mask = "1111'0000"_bin;
    check_eq("mask", mask, 240ULL);
    check_eq("leading zeros", "0000'0101"_bin, 5ULL);
    check_eq("64 ones", "1111111111111111111111111111111111111111111111111111111111111111"_bin, ~0ULL);
    return check_done();
}
```

**Line by line.** A `consteval` function runs only in the compiler. When the parser meets a bad character it reaches a `throw`, and since a `throw` can't be part of a constant expression, the *call site* fails to compile, with the exception's message usually shown in the diagnostic. The digit counter rejects literals longer than 64 bits before the shift could silently discard bits. The literal operator is also `consteval`, so every `_bin` literal in the program is validated and converted while compiling and costs nothing at run time. This is the same mechanism that makes `std::format("{:d}", "text")` a compile error.
:::

## Challenge questions

**1.** Why can't a `constexpr` function read a non-`const` global variable, and why may it still *modify* local variables?

:::answer Answer
A constant expression must have a single, well-defined value at compile time. The value of a mutable global depends on what the program has done at run time, which the compiler can't know; reading it would make the result depend on run-time state. Local variables of a constexpr evaluation, by contrast, exist entirely within that evaluation: the compiler's interpreter creates them, modifies them and destroys them, so their values are fully known. Since C++14 constexpr functions may therefore use mutable locals and loops freely; the restriction is only on state that outlives the evaluation.
:::

**2.** A team precomputes a 64 MB lookup table with `constexpr`. Compilation now takes minutes and uses gigabytes of memory. Why, and what are the alternatives?

:::answer Answer
Compilers evaluate constant expressions with an interpreter that is orders of magnitude slower than compiled code and tracks every object's lifetime and type to detect UB, using much more memory than the data itself; GCC and Clang also have step limits (`-fconstexpr-ops-limit`, `-fconstexpr-steps`). The table then also bloats the executable. Alternatives: compute the table at program start-up (a fast run-time loop, maybe a few milliseconds); generate it once with a build-time tool and embed it as a binary blob (C23/C++26 `#embed`); or load it from a data file. Use compile-time tables for small tables (kilobytes) or when constant-ness itself matters.
:::

**3.** How does `std::format` report a mismatched format string as a compile error, even though `format` itself is an ordinary function?

:::answer Answer
Its first parameter has type `std::format_string<Args...>`, whose constructor is `consteval` and takes the format string. Because the constructor is an immediate function, it runs at compile time for every call: it parses the string and checks each replacement field against the argument types, which are known from the template parameters. When it finds an error it calls a non-constexpr function (or throws), which makes the call expression not a constant expression, so the program fails to compile at the call site. For format strings known only at run time, `std::vformat` and `std::runtime_format` (C++26) skip the check.
:::

## Module project: compile-time dimensional analysis

**Goal.** Build a small units library in which **physical dimensions are part of the type**:

- `Dim<M, L, T>`: exponents of mass, length and time as template parameters (an extension adds current, temperature, amount);
- `Quantity<D>` holds a `double` in SI base units; `+` and `-` require the *same* dimension, `*` and `/` add and subtract exponents, all computed by the compiler;
- named aliases (`Length`, `Time`, `Velocity`, `Force`, `Energy`, …) and user-defined literals (`5.0_m`, `2.0_s`, `3.0_kg`, `1.0_km`, `1.0_h`);
- `sqrt` that halves exponents (and only compiles if they are even), and formatting that prints the SI unit string computed at compile time;
- everything `constexpr`, with `static_assert`s checking physics (the units of kinetic energy are those of work), and a demonstration: a projectile's range, an orbit's period from Kepler's third law, and a commented-out line showing that adding a length to a time doesn't compile.

:::answer Full solution with line-by-line explanation
```cpp
#include <cmath>
#include <format>
#include <numbers>
#include <print>
#include <string>
#include <type_traits>

template <int M, int L, int T>
struct Dim {
    static constexpr int m = M, l = L, t = T;
};

template <typename D1, typename D2> using DimMul = Dim<D1::m + D2::m, D1::l + D2::l, D1::t + D2::t>;
template <typename D1, typename D2> using DimDiv = Dim<D1::m - D2::m, D1::l - D2::l, D1::t - D2::t>;

template <typename D>
class Quantity {
public:
    constexpr Quantity() = default;
    constexpr explicit Quantity(double si) : v_(si) {}
    constexpr double si() const { return v_; }

    constexpr Quantity& operator+=(Quantity o) { v_ += o.v_; return *this; }
    constexpr Quantity& operator-=(Quantity o) { v_ -= o.v_; return *this; }
    friend constexpr Quantity operator+(Quantity a, Quantity b) { return a += b; }   // same D only
    friend constexpr Quantity operator-(Quantity a, Quantity b) { return a -= b; }
    friend constexpr Quantity operator*(double k, Quantity q) { return Quantity(k * q.v_); }
    friend constexpr Quantity operator*(Quantity q, double k) { return Quantity(k * q.v_); }
    friend constexpr Quantity operator/(Quantity q, double k) { return Quantity(q.v_ / k); }
    friend constexpr auto operator<=>(Quantity, Quantity) = default;

private:
    double v_ = 0.0;
};

template <typename D1, typename D2>
constexpr Quantity<DimMul<D1, D2>> operator*(Quantity<D1> a, Quantity<D2> b) {
    return Quantity<DimMul<D1, D2>>(a.si() * b.si());
}
template <typename D1, typename D2>
constexpr Quantity<DimDiv<D1, D2>> operator/(Quantity<D1> a, Quantity<D2> b) {
    return Quantity<DimDiv<D1, D2>>(a.si() / b.si());
}

constexpr double csqrt(double x) {                       // constexpr square root (Newton)
    if (x == 0) return 0;
    double r = x > 1 ? x : 1;
    for (int i = 0; i < 100; ++i) r = 0.5 * (r + x / r);
    return r;
}
template <typename D>
    requires (D::m % 2 == 0 && D::l % 2 == 0 && D::t % 2 == 0)       // only even exponents have a root
constexpr Quantity<Dim<D::m / 2, D::l / 2, D::t / 2>> sqrt(Quantity<D> q) {
    return Quantity<Dim<D::m / 2, D::l / 2, D::t / 2>>(csqrt(q.si()));
}

// ---- named dimensions and literals ------------------------------------------------------------------
using Dimensionless = Quantity<Dim<0, 0, 0>>;
using Mass = Quantity<Dim<1, 0, 0>>;
using Length = Quantity<Dim<0, 1, 0>>;
using Time = Quantity<Dim<0, 0, 1>>;
using Velocity = Quantity<Dim<0, 1, -1>>;
using Acceleration = Quantity<Dim<0, 1, -2>>;
using Force = Quantity<Dim<1, 1, -2>>;
using Energy = Quantity<Dim<1, 2, -2>>;

constexpr Mass operator""_kg(long double v) { return Mass(static_cast<double>(v)); }
constexpr Length operator""_m(long double v) { return Length(static_cast<double>(v)); }
constexpr Length operator""_km(long double v) { return Length(static_cast<double>(v) * 1e3); }
constexpr Time operator""_s(long double v) { return Time(static_cast<double>(v)); }
constexpr Time operator""_h(long double v) { return Time(static_cast<double>(v) * 3600); }

// ---- formatting: the unit string is derived from the exponents ------------------------------------------
template <typename D>
std::string unit_string() {
    std::string s;
    auto part = [&](const char* sym, int e) {
        if (e == 0) return;
        if (!s.empty()) s += "·";
        s += sym;
        if (e != 1) s += std::format("^{}", e);
    };
    part("kg", D::m); part("m", D::l); part("s", D::t);
    return s.empty() ? "1" : s;
}

template <typename D>
struct std::formatter<Quantity<D>> : std::formatter<double> {
    auto format(const Quantity<D>& q, std::format_context& ctx) const {
        auto out = std::formatter<double>::format(q.si(), ctx);
        return std::format_to(out, " {}", unit_string<D>());
    }
};

// ---- physics, checked by the type system ---------------------------------------------------------------
constexpr Acceleration g = Acceleration(9.80665);
constexpr Quantity<Dim<-1, 3, -2>> G = Quantity<Dim<-1, 3, -2>>(6.67430e-11);   // gravitational constant

constexpr Energy kinetic(Mass m, Velocity v) { return 0.5 * (m * v * v); }
static_assert(std::is_same_v<decltype(kinetic(1.0_kg, Velocity(1.0))), decltype(Force{} * Length{})>);   // J = N·m
static_assert(kinetic(2.0_kg, Velocity(3.0)).si() == 9.0);

int main() {
    // projectile range R = v^2 sin(2 theta) / g
    constexpr Velocity v0 = 20.0_m / 1.0_s;
    const double theta = std::numbers::pi / 4;
    Length range = (v0 * v0 / g) * std::sin(2 * theta);
    Time flight = 2.0 * (v0 / g) * std::sin(theta);
    std::println("projectile: range {:.3f}, flight time {:.3f}", range, flight);

    // Kepler's third law: T = 2 pi sqrt(a^3 / (G M)) for the International Space Station
    constexpr Mass earth = Mass(5.9722e24);
    constexpr Length a = 6371.0_km + 420.0_km;
    constexpr auto period = 2 * std::numbers::pi * sqrt(a * a * a / (G * earth));
    static_assert(std::is_same_v<std::remove_const_t<decltype(period)>, Time>);    // the units come out right
    std::println("ISS orbital period: {:.1f} = {:.1f} minutes", period, period.si() / 60);

    Energy e = kinetic(420'000.0_kg, Velocity(7660.0));
    std::println("ISS kinetic energy: {:.3e}", e);
    std::println("1 h is longer than 3000 s: {}", 1.0_h > 3000.0_s);

    // Length wrong = 5.0_m + 2.0_s;          // error: no operator+ for Length and Time
    // auto bad = sqrt(5.0_m);                // error: constraints not satisfied (odd exponent)
    // Velocity w = 5.0_m * 2.0_s;            // error: Quantity<Dim<0,1,1>> isn't Quantity<Dim<0,1,-1>>
}
```

**Dimensions as types.** `Dim<M, L, T>` carries the exponents as compile-time integers, and `Quantity<D>` stores only a `double`: `sizeof(Length) == sizeof(double)`, and every operation compiles to the plain arithmetic it represents, so the units cost nothing at run time. `+` and `-` are hidden friends taking two `Quantity<D>` with the same `D`, so adding a length to a time has no matching operator and fails to compile. `*` and `/` are templates whose result type is computed by `DimMul`/`DimDiv` from the operands' exponents.

**Square root with a constraint.** `sqrt` is only defined when all exponents are even (a `requires` clause); √(m³/(kg·m³·kg⁻¹·s⁻²)) = √(s²) = s, which the compiler works out, and a `static_assert` confirms that the ISS period really has the type `Time`. The computation itself uses a constexpr Newton square root, so the whole period is computed at compile time (`constexpr auto period`).

**Unit strings** are generated from the exponents, so `{}` prints `kg·m^2·s^-2` for an energy without any table of names. The formatter inherits `std::formatter<double>`, so `{:.3e}` applies to the number.

**Results.** A projectile launched at 20 m/s and 45° flies 40.79 m in 2.88 s; the ISS orbits once every 92.8 minutes (the real value is about 92.7, the difference coming from the rounded altitude); its kinetic energy is about 1.2 × 10¹³ J. The commented lines show the errors the library prevents: they are type errors, caught by the compiler, the most reliable place to catch a units bug.

**Extensions.** Add the remaining SI base dimensions (current, temperature, amount, luminosity); use rational exponents (`std::ratio`) to allow √m; give derived units their names (`N`, `J`, `W`) when the exponents match; add scaled units (km, h) as distinct types that convert explicitly; compare with the mp-units library, which is being proposed for standardisation.
:::
