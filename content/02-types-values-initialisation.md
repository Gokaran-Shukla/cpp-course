---
title: Types, Values and Initialisation
part: Part I · Foundations
focus: ★★★ Core
time: 9 h
summary: The fundamental types and what they really are in memory; integer sizes and the fixed-width types of <cstdint>; two's complement, overflow and the unsigned trap; IEEE 754 floating point, rounding, epsilon, NaN and infinity; char and bool; brace initialisation and why it forbids narrowing; implicit conversions and the usual arithmetic conversions; static_cast; auto; const, constexpr and consteval; scoped enumerations; std::numeric_limits. Project: a numeric-type explorer that prints the limits and bit patterns of every type and demonstrates where precision runs out.
---

Every value in a C++ program has a **type**, fixed at compile time. The type decides how many bytes the value occupies, which bit patterns are valid, which operations are allowed, and what those operations mean. `7 / 2` is `3` but `7.0 / 2` is `3.5`, because the types differ. Getting types right is the first step to writing programs whose numbers you can trust.

## 2.1 The fundamental types

| Type | Typical size | What it holds |
|---|---|---|
| `bool` | 1 byte | `true` or `false` |
| `char` | 1 byte | a character code (or a small integer) |
| `short` | 2 bytes | integer, at least 16 bits |
| `int` | 4 bytes | integer, at least 16 bits (32 on every modern desktop) |
| `long` | 8 bytes (Linux/macOS), 4 (Windows) | integer, at least 32 bits |
| `long long` | 8 bytes | integer, at least 64 bits |
| `float` | 4 bytes | IEEE 754 single precision, about 7 significant digits |
| `double` | 8 bytes | IEEE 754 double precision, about 16 significant digits |
| `long double` | 16 bytes (x86 Linux) | extended precision; size and precision vary by platform |

Each integer type has an `unsigned` partner (`unsigned int`, `unsigned long long`, …) that holds only non-negative values but twice as large a maximum. `sizeof(T)` gives the size of a type in bytes:

```cpp
#include <print>

int main() {
    std::println("bool        {} byte",  sizeof(bool));
    std::println("char        {} byte",  sizeof(char));
    std::println("short       {} bytes", sizeof(short));
    std::println("int         {} bytes", sizeof(int));
    std::println("long        {} bytes", sizeof(long));
    std::println("long long   {} bytes", sizeof(long long));
    std::println("float       {} bytes", sizeof(float));
    std::println("double      {} bytes", sizeof(double));
    std::println("long double {} bytes", sizeof(long double));
    std::println("a pointer   {} bytes", sizeof(int*));
}
```

The standard only fixes *minimum* sizes, and `long` really is different on Windows. When the exact width matters (file formats, network protocols, bit manipulation, hashing), use the **fixed-width types** from `<cstdint>`: `std::int8_t`, `std::int16_t`, `std::int32_t`, `std::int64_t` and the unsigned `std::uint8_t` … `std::uint64_t`. For sizes and indices the standard library uses `std::size_t`, an unsigned type big enough to hold the size of any object (64 bits on 64-bit systems).

## 2.2 Integers in memory: two's complement

Integers are stored in binary. An unsigned 8-bit value with bits b₇…b₀ means Σ bᵢ·2ⁱ, from 0 to 255. Signed integers use **two's complement** (required by the standard since C++20): the top bit has weight −2⁷ instead of +2⁷, so an 8-bit signed value runs from −128 to 127. Explore it: click bits, and watch what happens at 127 + 1.

:::widget intbits bits=8 value=127
:::

Two's complement has a convenient property: addition and subtraction are the *same* circuit for signed and unsigned numbers. Negating a number means "invert every bit and add one". `-1` is all ones.

### Overflow

What happens when a result doesn't fit?

- **Unsigned** arithmetic is defined to wrap around modulo 2ⁿ. `std::uint8_t(255) + 1` stored back in a `uint8_t` is `0`. Hash functions and random-number generators rely on this.
- **Signed** overflow is **undefined behaviour**. The compiler assumes it never happens and optimises accordingly. A loop `for (int i = 0; i >= 0; ++i)` might run forever, stop, or be deleted.

```cpp
#include <cstdint>
#include <limits>
#include <print>

int main() {
    std::uint32_t u = std::numeric_limits<std::uint32_t>::max();
    u = u + 1;                                   // defined: wraps to 0
    std::println("uint32 max + 1 = {}", u);

    std::uint8_t small = 200;
    small = small + 100;                         // 300 mod 256 = 44
    std::println("uint8 200 + 100 = {}", small);

    std::int64_t big = std::numeric_limits<std::int32_t>::max();
    big = big + 1;                               // fine: computed in 64 bits
    std::println("int32 max + 1 in int64 = {}", big);
}
```

### The unsigned trap

Unsigned types are tempting for "things that can't be negative", but mixing them with signed values is a classic source of bugs, because in a comparison or arithmetic with an `unsigned int`, an `int` is converted to unsigned first:

```cpp warn
#include <print>
#include <vector>

int main() {
    std::vector<int> v{1, 2, 3};
    int i = -1;
    if (i < v.size()) {                          // -1 becomes 18446744073709551615!
        std::println("-1 is less than 3");
    } else {
        std::println("surprise: -1 is NOT less than v.size()");
    }
    unsigned int n = 0;
    std::println("0u - 1 = {}", n - 1);          // wraps to 4294967295
}
```

The compiler warns (`-Wsign-compare`); never ignore that warning. Good habits: use signed `int`/`std::int64_t` (or `std::ptrdiff_t`) for arithmetic, counts and differences; compare against sizes with **`std::ssize(v)`** (C++20), which returns a *signed* size; and use range-`for` loops, which have no index at all. C++20 also offers `std::cmp_less(a, b)` and friends in `<utility>`, which compare mixed signed and unsigned values correctly.

:::quiz single
With 8-bit two's complement, what is `std::int8_t(-128)` in binary, and what is `-(-128)` mathematically representable as?
- [ ] `11111111`; it is representable as 128
- [x] `10000000`; +128 is not representable in 8 bits (the range is −128…127)
- [ ] `00000000`; −128 and 0 share a pattern
- [ ] `10000001`; it is representable as 128
> In two's complement the top bit weighs −128, so `10000000` is −128. The range is asymmetric, −128…127, so negating the most negative value has no representable result. With `int`, `-INT_MIN` is signed overflow and therefore undefined behaviour; `std::abs(INT_MIN)` has the same problem.
:::

## 2.3 Floating point

`float` and `double` follow **IEEE 754**: a sign bit, an exponent and a fraction (mantissa), representing ±1.f × 2ᵉ. A `double` has 52 fraction bits (about 16 decimal digits) and exponents from about 10⁻³⁰⁸ to 10³⁰⁸. Type a value into the widget and look at its bits. Try `0.1`, `1`, `-2`, `0.5`, `1e308` and `1e-320`.

:::widget floatbits value=0.1
:::

Most decimal fractions, including `0.1`, have no exact binary representation, so they are rounded to the nearest representable number. Consequences you must know:

```cpp
#include <cmath>
#include <limits>
#include <print>

int main() {
    double a = 0.1 + 0.2;
    std::println("0.1 + 0.2 = {:.17f}", a);
    std::println("0.1 + 0.2 == 0.3 ? {}", a == 0.3);

    // compare with a tolerance instead
    double tol = 1e-12;
    std::println("close to 0.3 ? {}", std::abs(a - 0.3) < tol);

    // machine epsilon: the gap between 1 and the next double
    double eps = std::numeric_limits<double>::epsilon();
    std::println("epsilon = {}", eps);
    std::println("1 + eps/2 == 1 ? {}", 1.0 + eps / 2 == 1.0);

    // float has far less precision
    float f = 16'777'216.0f;                     // 2^24
    std::println("2^24 + 1 in float = {}", f + 1.0f);
}
```

- **Never compare floating-point results with `==`** unless you know both are exact. Compare with a tolerance, relative when values can be large: `std::abs(a - b) <= rtol * std::max(std::abs(a), std::abs(b))`.
- **Machine epsilon** ε ≈ 2.2 × 10⁻¹⁶ for `double` is the relative precision: each operation is correctly rounded to within ε/2 relative error.
- `float` runs out of integers at 2²⁴ = 16 777 216; `double` at 2⁵³. Use `double` by default; use `float` only when memory or bandwidth matters (graphics, GPUs, ML) and you have checked the precision is enough.
- The digit separator `'` (C++14) makes long literals readable: `16'777'216`.

### Special values: infinity and NaN

```cpp
#include <cmath>
#include <limits>
#include <print>

int main() {
    double zero = 0.0;
    double inf = 1.0 / zero;                     // +inf: defined for floating point
    double nan = zero / zero;                    // NaN: "not a number"
    std::println("1/0 = {}, 0/0 = {}", inf, nan);
    std::println("isinf: {}, isnan: {}", std::isinf(inf), std::isnan(nan));
    std::println("nan == nan ? {}", nan == nan); // NaN is unequal to everything, even itself
    std::println("sqrt(-1) = {}", std::sqrt(-1.0));
    std::println("max double = {}", std::numeric_limits<double>::max());
    std::println("max * 10   = {}", std::numeric_limits<double>::max() * 10);
}
```

Floating-point division by zero gives ±∞ or NaN (with IEEE semantics, which GCC follows), while **integer** division by zero is undefined behaviour. NaN propagates through every calculation, so one bad value can silently poison a whole simulation; check results with `std::isfinite`. The tick-box **🛡 Sanitizers** doesn't flag NaN, since it is a legitimate IEEE value; Module 20 shows how to trap floating-point exceptions.

## 2.4 Characters and booleans

A `char` holds a small integer that is interpreted as a character code. In ASCII, `'A'` is 65, `'a'` is 97 and `'0'` is 48, so arithmetic on characters works:

```cpp
#include <print>

int main() {
    char c = 'A';
    std::println("'{}' has code {}", c, static_cast<int>(c));
    char next = c + 2;
    std::println("two letters later: {}", next);
    char digit = '7';
    int value = digit - '0';                     // the standard way to convert a digit character
    std::println("'7' - '0' = {}", value);
    bool ok = (c >= 'A' && c <= 'Z');
    std::println("is upper case? {}", ok);
    std::println("true + true = {}", true + true); // bool converts to int: true is 1
}
```

Whether plain `char` is signed or unsigned depends on the platform, so for raw bytes use `unsigned char`, `std::uint8_t` or `std::byte`. Text in C++ is a large subject (encodings, UTF-8, `char8_t`); Module 18 covers it. `std::string` (Module 4) is what you use for text.

## 2.5 Initialisation

C++ has several ways to initialise a variable, a result of its long history:

```cpp
#include <print>

int main() {
    int a = 5;          // copy initialisation
    int b(5);           // direct initialisation
    int c{5};           // brace ("uniform", "list") initialisation  <- prefer
    int d = {5};        // copy-list initialisation
    int e{};            // value initialisation: zero
    std::println("{} {} {} {} {}", a, b, c, d, e);
}
```

**Prefer braces.** Brace initialisation is the only form that **forbids narrowing**: a conversion that could lose information is a compile-time error instead of a silent truncation.

```cpp error
#include <print>

int main() {
    constexpr double pi = 3.14159;
    int a = pi;          // compiles: a == 3, the fraction is silently lost
    int b{pi};           // error: narrowing conversion from double to int
    std::println("{} {}", a, b);
}
```

(For a narrowing conversion from a value known only at run time, GCC reports a warning rather than an error; add `-Werror=narrowing` to make it a hard error, as Clang and MSVC already do.)

`T x{};` zero-initialises fundamental types, which makes "always initialise" easy. One caution: for containers, braces mean "these are the elements": `std::vector<int> v{10, 1}` holds two elements, 10 and 1, while `std::vector<int> v(10, 1)` holds ten 1s.

:::quiz multi
Which of these are compile-time errors? (Select all that apply.)
- [x] `int n{2.5};`
- [ ] `int n = 2.5;`
- [x] `std::uint8_t b{300};`
- [ ] `double x{2};`
- [x] `char c{1000};` (with an 8-bit `char`)
> Brace initialisation rejects narrowing: `double → int`, and integer constants that don't fit the target (300 in a `uint8_t`, 1000 in an 8-bit `char`). `int n = 2.5;` is legal and silently stores 2. `double x{2};` is not narrowing: the integer constant 2 is exactly representable as a `double`.
:::

## 2.6 Conversions

When operands of an arithmetic operator have different types, C++ applies the **usual arithmetic conversions**:

1. Types smaller than `int` (`bool`, `char`, `short`, `uint8_t`, …) are first **promoted** to `int`.
2. If one operand is floating point, the other is converted to that floating type (the wider of the two if both are).
3. Otherwise the integer with lower rank is converted to the higher one, and if the signed and unsigned operands have the same rank, the signed one becomes **unsigned** (the trap of section 2.2).

```cpp
#include <print>

int main() {
    std::println("7 / 2     = {}", 7 / 2);        // int / int: truncates toward zero
    std::println("-7 / 2    = {}", -7 / 2);       // -3, not -4
    std::println("-7 % 2    = {}", -7 % 2);       // the remainder takes the sign of the dividend
    std::println("7.0 / 2   = {}", 7.0 / 2);      // double / int -> double
    int total = 7, count = 2;
    double mean = static_cast<double>(total) / count;  // convert explicitly
    std::println("mean      = {}", mean);
    char a = 100, b = 100;
    std::println("char + char = {}", a + b);      // promoted to int: 200, no overflow
}
```

To convert on purpose, use **`static_cast<T>(x)`**. It is explicit, easy to search for, and refuses dangerous conversions (between unrelated pointer types, or casting away `const`). Avoid C-style casts `(double)x` in C++: they silently do whichever of the dangerous casts is needed to compile. Module 20 covers the other casts.

Converting a floating-point value to an integer **truncates toward zero**; use `std::round`, `std::floor` or `std::lround` when you want rounding. If the value doesn't fit in the integer type, the conversion is undefined behaviour.

:::exercise Safe averages and rounding
Write three functions:

- `double mean(int total, int count)`: the exact mean as a `double` (avoid integer division); return `0.0` when `count` is zero.
- `long long round_half_away(double x)`: round to the nearest integer, halves away from zero (2.5 → 3, −2.5 → −3).
- `int percent(int part, int whole)`: `part` as a percentage of `whole`, rounded to the nearest integer (use the previous function); return `0` when `whole` is zero.

```cpp starter
double mean(int total, int count) {
    return total / count;
}

long long round_half_away(double x) {
    return static_cast<long long>(x);
}

int percent(int part, int whole) {
    return part * 100 / whole;
}
```

```cpp solution
#include <cmath>

double mean(int total, int count) {
    if (count == 0) return 0.0;
    return static_cast<double>(total) / count;
}

long long round_half_away(double x) {
    return std::llround(x);
}

int percent(int part, int whole) {
    if (whole == 0) return 0;
    return static_cast<int>(round_half_away(100.0 * part / whole));
}
```

```cpp tests
int main() {
    check_close("mean(7, 2)", mean(7, 2), 3.5, 1e-12);
    check_close("mean(-7, 2)", mean(-7, 2), -3.5, 1e-12);
    check_close("mean with zero count", mean(5, 0), 0.0, 0.0);
    check_eq("round 2.5", round_half_away(2.5), 3LL);
    check_eq("round -2.5", round_half_away(-2.5), -3LL);
    check_eq("round 2.4999", round_half_away(2.4999), 2LL);
    check_eq("round -0.4", round_half_away(-0.4), 0LL);
    check_eq("round 1e15 + 0.5", round_half_away(1e15 + 0.5), 1000000000000001LL);
    check_eq("percent 1/3", percent(1, 3), 33);
    check_eq("percent 2/3", percent(2, 3), 67);
    check_eq("percent 1/8 = 12.5 -> 13", percent(1, 8), 13);
    check_eq("percent with zero whole", percent(3, 0), 0);
    check_eq("percent of large values", percent(2'000'000'000, 2'000'000'000), 100);
    return check_done();
}
```

**Line by line.** `static_cast<double>(total) / count` converts *before* dividing, so the division is done in floating point; `static_cast<double>(total / count)` would convert the already-truncated integer result. `std::llround` (from `<cmath>`) rounds halves away from zero and returns a `long long`; the plain cast in the starter truncates, so 2.5 became 2 and −2.5 became −2. In `percent`, `100.0 * part / whole` starts with a `double`, so the whole expression is floating point; the starter's `part * 100` is computed in `int` and overflows (undefined behaviour) for the last test, which the sanitizer reports.
:::

## 2.7 auto, const and constexpr

`auto` deduces a variable's type from its initialiser. It removes repetition and can't be left uninitialised:

```cpp
#include <print>
#include <vector>

int main() {
    auto n = 42;            // int
    auto x = 42.0;          // double
    auto f = 42.0f;         // float
    auto big = 42LL;        // long long
    auto u = 42u;           // unsigned int
    std::vector<double> v{1.5, 2.5};
    auto first = v[0];      // double (a copy)
    auto it = v.begin();    // std::vector<double>::iterator: auto saves typing
    std::println("{} {} {} {} {} {} {}", n, x, f, big, u, first, *it);
}
```

Literal suffixes choose the type: `u` unsigned, `L` long, `LL` long long, `f` float, and prefixes `0x` hexadecimal, `0b` binary, `0` octal (`010` is eight, a classic surprise).

C++ has three levels of "constant":

- **`const`**: the variable can't be modified after initialisation. The value may be known only at run time (`const int n = read_input();`).
- **`constexpr`**: the value must be computable **at compile time**, so it can be used for array sizes, template arguments and other constant expressions. A `constexpr` function *may* be evaluated at compile time when its arguments are constants.
- **`consteval`** (C++20): a function that *must* be evaluated at compile time.

```cpp
#include <array>
#include <print>

constexpr long long factorial(int n) {
    long long result = 1;
    for (int i = 2; i <= n; ++i) result *= i;
    return result;
}

consteval int square(int x) { return x * x; }

int main() {
    constexpr long long f20 = factorial(20);         // computed by the compiler
    static_assert(factorial(5) == 120);              // checked at compile time
    std::array<int, square(4)> table{};               // size 16, known at compile time
    int n = 10;
    std::println("20! = {}, table size = {}, 10! = {}", f20, table.size(), factorial(n)); // last one at run time
}
```

`static_assert(condition)` checks a condition **at compile time**: if it is false, the program doesn't compile. It is a free test. Module 19 is devoted to compile-time programming.

## 2.8 Scoped enumerations

An enumeration defines a type with a fixed set of named values. Use **`enum class`** (scoped): its names don't leak into the surrounding scope and it doesn't silently convert to an integer.

```cpp
#include <print>

enum class Spin { up, down };
enum class Colour : unsigned char { red = 1, green = 2, blue = 4 };  // explicit underlying type

double sz(Spin s) {
    return s == Spin::up ? 0.5 : -0.5;
}

int main() {
    Spin s = Spin::down;
    std::println("Sz = {}", sz(s));
    // int bad = s;                                  // error: no implicit conversion
    auto code = static_cast<int>(Colour::blue);       // explicit is fine
    std::println("blue has code {}", code);
    std::println("sizeof(Colour) = {}", sizeof(Colour));
}
```

The old unscoped `enum Spin { up, down };` puts `up` and `down` directly into the enclosing scope (so two enums can't both have `up`) and converts to `int` without being asked. You'll meet it in older code and C libraries.

:::quiz single
Which statement about `const` and `constexpr` is correct?
- [ ] `constexpr` variables can be modified at run time, `const` ones can't
- [x] A `constexpr` variable must have a value known at compile time; a `const` variable may be initialised from a run-time value
- [ ] `const` and `constexpr` are synonyms since C++20
- [ ] A `constexpr` function is always evaluated at compile time
> Both are unmodifiable after initialisation. `constexpr` adds the requirement that the initialiser is a constant expression, so the value can be used where the language needs a compile-time constant. A `constexpr` *function* is evaluated at compile time only when it is used in a constant expression; otherwise it is a normal run-time call. `consteval` functions are the ones that must always run at compile time.
:::

## 2.9 numeric_limits

`<limits>` describes every arithmetic type through `std::numeric_limits<T>`:

```cpp
#include <cstdint>
#include <limits>
#include <print>

int main() {
    using L = std::numeric_limits<std::int32_t>;
    std::println("int32: {} .. {}", L::min(), L::max());
    using D = std::numeric_limits<double>;
    std::println("double: max {}, smallest normal {}, denorm_min {}", D::max(), D::min(), D::denorm_min());
    std::println("double: digits10 = {}, epsilon = {}", D::digits10, D::epsilon());
    std::println("lowest double = {}", D::lowest());   // the most negative value (min() is the smallest positive!)
    std::println("float digits10 = {}", std::numeric_limits<float>::digits10);
}
```

Beware the naming: for integers `min()` is the most negative value, but for floating-point types `min()` is the smallest *positive normalised* value; the most negative is `lowest()`.

:::exercise Checked arithmetic
Signed overflow is undefined behaviour, so you must detect it **before** it happens. Write `bool add_would_overflow(int a, int b)` that returns `true` exactly when `a + b` is outside the range of `int`, **without** computing `a + b` in `int`. Then write `std::int64_t sum_squares(int n)` returning 1² + 2² + … + n² computed in 64-bit arithmetic (the starter has a hidden overflow for large `n`).

Hint: if `b > 0`, overflow happens exactly when `a > INT_MAX − b`.

```cpp starter
#include <cstdint>
#include <limits>

bool add_would_overflow(int a, int b) {
    return false;
}

std::int64_t sum_squares(int n) {
    int total = 0;
    for (int i = 1; i <= n; ++i) total += i * i;
    return total;
}
```

```cpp solution
#include <cstdint>
#include <limits>

bool add_would_overflow(int a, int b) {
    constexpr int max = std::numeric_limits<int>::max();
    constexpr int min = std::numeric_limits<int>::min();
    if (b > 0) return a > max - b;
    if (b < 0) return a < min - b;
    return false;
}

std::int64_t sum_squares(int n) {
    std::int64_t total = 0;
    for (std::int64_t i = 1; i <= n; ++i) total += i * i;
    return total;
}
```

```cpp tests
#include <climits>
int main() {
    check("1 + 2 is fine", !add_would_overflow(1, 2));
    check("INT_MAX + 1 overflows", add_would_overflow(INT_MAX, 1));
    check("INT_MAX + 0 is fine", !add_would_overflow(INT_MAX, 0));
    check("INT_MIN + -1 overflows", add_would_overflow(INT_MIN, -1));
    check("INT_MIN + INT_MAX is fine", !add_would_overflow(INT_MIN, INT_MAX));
    check("big + big overflows", add_would_overflow(2'000'000'000, 2'000'000'000));
    check("-big + -big overflows", add_would_overflow(-2'000'000'000, -2'000'000'000));
    check("INT_MAX + INT_MIN is fine", !add_would_overflow(INT_MAX, INT_MIN));
    check_eq("sum of squares to 10", sum_squares(10), std::int64_t{385});
    check_eq("sum of squares to 0", sum_squares(0), std::int64_t{0});
    check_eq("sum of squares to 100000", sum_squares(100'000), std::int64_t{333'338'333'350'000});
    return check_done();
}
```

**Line by line.** `max - b` with `b > 0` can't overflow (it only gets smaller), and `a + b > max` is equivalent to `a > max - b`, so the test is exact and safe. Symmetrically for negative `b`. GCC and Clang also provide `__builtin_add_overflow(a, b, &result)`, and C++26 adds `std::add_sat` (saturating arithmetic); writing it yourself once shows why they exist. In `sum_squares`, the starter's `i * i` and `total` are `int`: with n = 100 000, `i * i` reaches 10¹⁰ and the total 3.3 × 10¹⁴, far beyond 2³¹ ≈ 2.1 × 10⁹. Making both the loop variable and the accumulator `std::int64_t` makes every operation 64-bit. The exact answer n(n+1)(2n+1)/6 checks the loop.
:::

## Challenge questions

**1.** Why does `for (std::size_t i = v.size() - 1; i >= 0; --i)` never terminate (and with an empty `v`, start from a huge index)? Write two correct ways to loop over a vector backwards.

:::answer Answer
`std::size_t` is unsigned, so `i >= 0` is always true: after `i == 0`, `--i` wraps to the largest `size_t` value, and the loop continues reading far out of bounds. With an empty vector, `v.size() - 1` already wraps. Correct versions: (1) a signed index, `for (auto i = std::ssize(v) - 1; i >= 0; --i)`; (2) a reverse range, `for (int x : std::views::reverse(v))` (C++20) or reverse iterators `for (auto it = v.rbegin(); it != v.rend(); ++it)`. A third idiom is `for (std::size_t i = v.size(); i-- > 0; )`, which tests before decrementing.
:::

**2.** Summing 10⁸ copies of `0.1` in a `double` doesn't give exactly 10⁷, and in a `float` the result is wildly wrong (about 2 × 10⁶). Explain both effects, and name a technique that greatly reduces the error.

:::answer Answer
Each addition is rounded to the nearest representable number, with relative error up to ε/2. `0.1` itself is not exact, and as the running sum grows, each small addend is rounded relative to the *large* sum, so errors accumulate (up to roughly n·ε in the worst case). In `float` (ε ≈ 6 × 10⁻⁸) it is worse still: once the sum reaches 2²¹ = 2 097 152, the spacing of floats there is 0.25, so adding 0.1 rounds back to the same value and the sum **stops growing**. Remedies: accumulate in `double` (or wider); **pairwise summation** (sum halves recursively; error grows like log n); or **Kahan compensated summation**, which carries the lost low-order bits in a correction variable and gives an error almost independent of n.
:::

**3.** Why is it useful that signed overflow is undefined, from a compiler's point of view? Give an example of an optimisation it enables.

:::answer Answer
Because the compiler may assume it never happens, it can reason about integers as mathematical integers. For example, `x + 1 > x` can be folded to `true`; `for (int i = 0; i < n; ++i)` is known to run exactly `n` times without wrapping, so the loop can be vectorised, unrolled, or its index widened to a 64-bit register for addressing without re-checking for wrap-around. `(a * 2) / 2` can be simplified to `a`. With wrapping semantics (as for unsigned types) these transformations would be invalid. The cost is that overflow bugs become silent and unpredictable, hence UBSan and checked-arithmetic helpers.
:::

## Module project: a numeric-type explorer

**Goal.** Write a program that teaches you your platform's numbers:

1. A table of every fundamental and fixed-width type: size in bytes, whether signed, minimum, maximum and (for floating point) epsilon and decimal digits. Use a function template so that each row is one line of code (templates are introduced properly in Module 11; here you just use the pattern).
2. The bit pattern of a few `int`s and `double`s, printed as binary.
3. Precision experiments: the first integer that `float` and `double` can't represent, the smallest `x` with `1 + x != 1`, and the sum of 10⁶ copies of 0.1 in `float`, in `double` and with Kahan summation in `float`.

:::answer Full solution with line-by-line explanation
```cpp
#include <bit>
#include <cstdint>
#include <limits>
#include <print>
#include <string_view>

// ---- 1. one table row per type ---------------------------------------------------
template <typename T>
void row(std::string_view name) {
    using L = std::numeric_limits<T>;
    if constexpr (L::is_integer) {
        std::println("{:<14} {:>2} B  {:<8} {:>22} {:>22}", name, sizeof(T),
                     L::is_signed ? "signed" : "unsigned",
                     static_cast<long long>(L::min()), static_cast<unsigned long long>(L::max()));
    } else {
        std::println("{:<14} {:>2} B  {:<8} {:>22.6g} {:>22.6g}  eps {:.3g}  digits {}", name, sizeof(T),
                     "float", L::lowest(), L::max(), L::epsilon(), L::digits10);
    }
}

// ---- 2. bit patterns ----------------------------------------------------------------
void show_int(std::int32_t x) {
    auto bits = std::bit_cast<std::uint32_t>(x);
    std::println("{:>12}  {:032b}", x, bits);
}

void show_double(double x) {
    auto bits = std::bit_cast<std::uint64_t>(x);
    std::uint64_t sign = bits >> 63;
    std::uint64_t exponent = (bits >> 52) & 0x7FF;
    std::uint64_t fraction = bits & ((std::uint64_t{1} << 52) - 1);
    std::println("{:>12g}  sign {}  exponent {:011b} ({:>5})  fraction {:013x}",
                 x, sign, exponent, static_cast<int>(exponent) - 1023, fraction);
}

// ---- 3. precision experiments -------------------------------------------------------
template <typename T>
long long first_unrepresentable_integer() {
    T x = 1;
    while (x + 1 - x == 1) x *= 2;   // find the power of two where the spacing becomes 2
    return static_cast<long long>(x) + 1;
}

template <typename T>
T machine_epsilon() {
    T eps = 1;
    while (T(1) + eps / 2 != T(1)) eps /= 2;
    return eps;
}

float kahan_sum(float value, int n) {
    float sum = 0.0f, c = 0.0f;           // c holds the lost low-order part
    for (int i = 0; i < n; ++i) {
        float y = value - c;
        float t = sum + y;
        c = (t - sum) - y;                // what was lost in sum + y
        sum = t;
    }
    return sum;
}

int main() {
    std::println("{:<14} {:>4}  {:<8} {:>22} {:>22}", "type", "size", "kind", "min/lowest", "max");
    row<bool>("bool");
    row<char>("char");
    row<signed char>("signed char");
    row<unsigned char>("unsigned char");
    row<short>("short");
    row<int>("int");
    row<unsigned>("unsigned");
    row<long>("long");
    row<long long>("long long");
    row<std::int8_t>("int8_t");
    row<std::uint16_t>("uint16_t");
    row<std::int64_t>("int64_t");
    row<std::size_t>("size_t");
    row<float>("float");
    row<double>("double");
    row<long double>("long double");

    std::println("\nInteger bit patterns (two's complement):");
    for (std::int32_t x : {0, 1, -1, 127, -128, std::numeric_limits<std::int32_t>::min()}) show_int(x);

    std::println("\nDouble bit patterns (exponent bias 1023):");
    for (double x : {1.0, -2.0, 0.1, 0.5, 1e308, 5e-324}) show_double(x);

    std::println("\nFirst integer not representable: float {}, double {}",
                 first_unrepresentable_integer<float>(), first_unrepresentable_integer<double>());
    std::println("Machine epsilon: float {:g}, double {:g}", machine_epsilon<float>(), machine_epsilon<double>());

    constexpr int n = 1'000'000;
    float sf = 0.0f;
    double sd = 0.0;
    for (int i = 0; i < n; ++i) { sf += 0.1f; sd += 0.1; }
    std::println("\nSum of 10^6 x 0.1 (exact 100000):");
    std::println("  float          {:.6f}", sf);
    std::println("  double         {:.6f}", sd);
    std::println("  float + Kahan  {:.6f}", kahan_sum(0.1f, n));
}
```

**The table.** `row<T>` is a **function template**: the compiler generates one version per type you use it with. `if constexpr` (C++17) chooses a branch at compile time, so the integer branch is never compiled for `double` (where it would print limits as integers) and vice versa. Converting `min()` to `long long` and `max()` to `unsigned long long` gives one printable type for every integer, including `bool` and `char`, which would otherwise print as text. Floating-point limits are printed in their own type: converting the `long double` maximum (about 1.19 × 10⁴⁹³²) to `double` would overflow to infinity. Note that `char` is signed on x86 Linux but unsigned on ARM Linux.

**Bit patterns.** `std::bit_cast<To>(from)` (C++20, `<bit>`) reinterprets the bytes of a value as another type of the same size, safely. (The old trick of casting pointers or using a `union` is undefined behaviour in C++.) `{:032b}` formats an integer in binary, padded to 32 digits. For a `double`, shifts and masks extract the sign (1 bit), the biased exponent (11 bits, bias 1023) and the fraction (52 bits, printed in hex). `5e-324` is the smallest subnormal: exponent field 0, fraction 1.

**Precision experiments.** `first_unrepresentable_integer` doubles `x` until `x + 1 - x` is no longer 1, which happens at 2²⁴ for `float` and 2⁵³ for `double`; that power plus one is the first integer that can't be stored. `machine_epsilon` halves `eps` while `1 + eps/2` still differs from 1, reproducing `numeric_limits::epsilon()`. The sums show accumulated rounding: the plain `float` sum is off by about 1 % (it prints about 100958.3), the `double` sum agrees to about 10 significant digits, and Kahan summation in `float` gets as close as `float` can represent (100000.000).

**Extensions.** Print the bit pattern of `float` too; list the gap between consecutive doubles (`std::nextafter`) at 1, 10⁶ and 10¹⁵; add `std::int128` support via GCC's `__int128`; time the plain and Kahan sums (Module 22).
:::
