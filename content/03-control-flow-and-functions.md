---
title: Control Flow and Functions
part: Part I · Foundations
focus: ★★★ Core
time: 8 h
summary: Making decisions with if, if with initialiser and switch; the loops (for, while, do-while, range-for) and break/continue; scopes and lifetimes of local variables; functions in depth: parameters and return values, pass by value versus by reference, const references, overloading and how a call is resolved, default arguments, [[nodiscard]], returning several values with structured bindings; recursion and the call stack (with a step-by-step memory diagram); static local variables. Project: a number-theory explorer (sieve of Eratosthenes, twin primes, Goldbach's conjecture and the longest Collatz chain).
---

A program is a sequence of statements, but interesting programs choose between alternatives, repeat work, and break problems into named pieces. This module covers the control statements and then functions in depth: how arguments are passed, how calls are resolved, and what happens on the **call stack**, which is the key to understanding object lifetimes later on.

## 3.1 Decisions

```cpp
#include <print>

int main() {
    double temperature = 23.5;
    if (temperature < 0.0) {
        std::println("freezing");
    } else if (temperature < 20.0) {
        std::println("cool");
    } else {
        std::println("warm");
    }

    int n = 7;
    std::println("{} is {}", n, n % 2 == 0 ? "even" : "odd");   // the conditional operator
}
```

The condition is converted to `bool`: zero, null pointers and `false` are false, everything else is true. Always use braces, even for one statement: a second line added later without braces would silently fall outside the `if`.

**`if` with an initialiser** (C++17) declares a variable that exists only for the `if` and its `else` branches, keeping it out of the surrounding scope:

```cpp
#include <print>
#include <string>

int main() {
    std::string text = "temperature=23.5";
    if (auto pos = text.find('='); pos != std::string::npos) {
        std::println("key '{}', value '{}'", text.substr(0, pos), text.substr(pos + 1));
    } else {
        std::println("no '=' found");
    }
    // pos does not exist here
}
```

### switch

`switch` jumps to the `case` label matching an integer or enumeration value:

```cpp
#include <print>

enum class Op { add, sub, mul, div };

double apply(Op op, double a, double b) {
    switch (op) {
        case Op::add: return a + b;
        case Op::sub: return a - b;
        case Op::mul: return a * b;
        case Op::div: return a / b;
    }
    return 0.0;                         // unreachable if every enumerator is handled
}

int main() {
    std::println("6 * 7 = {}", apply(Op::mul, 6, 7));

    char grade = 'B';
    switch (grade) {
        case 'A':
            std::println("excellent");
            break;
        case 'B':
        case 'C':                       // several labels share one block
            std::println("good");
            break;
        default:
            std::println("try again");
    }
}
```

Without `break`, execution **falls through** into the next case, a classic bug. GCC warns about unannotated fall-through with `-Wextra`; when you really mean it, write `[[fallthrough]];`. When switching over an `enum class` without a `default`, `-Wall` warns if you forget an enumerator, a good reason to omit `default` there.

## 3.2 Loops

```cpp
#include <print>
#include <vector>

int main() {
    // counted loop: init; condition; step
    for (int i = 0; i < 5; ++i) {
        std::print("{} ", i * i);
    }
    std::println("");

    // range-for: every element of a container (or array, or initializer list)
    std::vector<double> masses{1.0, 2.5, 0.5};
    double total = 0.0;
    for (double m : masses) {
        total += m;
    }
    std::println("total mass {}", total);

    // while: test first
    int n = 27, steps = 0;
    while (n != 1) {
        n = (n % 2 == 0) ? n / 2 : 3 * n + 1;
        ++steps;
    }
    std::println("27 reaches 1 after {} Collatz steps", steps);

    // do-while: body runs at least once
    int x = 0;
    do {
        x += 3;
    } while (x < 10);
    std::println("x = {}", x);
}
```

Prefer, in order: an algorithm from the standard library (Module 15), a range-`for`, and only then an index loop. Range-`for` can't go out of bounds and states the intent: *for each element*.

`break` leaves the innermost loop; `continue` skips to its next iteration. To leave nested loops, put them in a function and `return`, or use a flag; C++ has no labelled break.

```cpp
#include <print>

int main() {
    // first pair (a, b), 1 <= a <= b, with a*a + b*b == 25*25
    for (int a = 1; a <= 25; ++a) {
        bool found = false;
        for (int b = a; b <= 25; ++b) {
            if (a * a + b * b == 625) {
                std::println("{}^2 + {}^2 = 25^2", a, b);
                found = true;
                break;                  // leaves only the inner loop
            }
        }
        if (found) break;
    }

    for (int i = 1; i <= 10; ++i) {
        if (i % 3 == 0) continue;       // skip multiples of 3
        std::print("{} ", i);
    }
    std::println("");
}
```

:::quiz single
What does this print? `int s = 0; for (int i = 0; i < 10; ++i) { if (i % 2) continue; if (i > 6) break; s += i; }`, followed by printing `s`.
- [ ] `20`
- [x] `12`
- [ ] `6`
- [ ] `30`
> Odd `i` are skipped by `continue` (`i % 2` is non-zero, i.e. true). The even values 0, 2, 4, 6 are added, giving 12. At `i = 8` the `break` ends the loop before 8 is added.
:::

## 3.3 Scope and lifetime

A variable declared inside a block `{ … }` is **local**: its name is visible from the declaration to the closing brace, and the object is **destroyed** there. This rule, applied to objects with destructors, is the foundation of resource management in C++ (Module 7).

```cpp
#include <print>

int main() {
    int x = 1;
    {
        int y = 2;                       // y lives in this inner block
        int x = 10;                      // shadows the outer x (-Wshadow warns about this)
        std::println("inner: x = {}, y = {}", x, y);
    }                                    // the inner x and y are destroyed here
    std::println("outer: x = {}", x);
    for (int i = 0; i < 2; ++i) {        // i is local to the loop
        int square = i * i;              // a fresh 'square' each iteration
        std::println("{}", square);
    }
}
```

Keep scopes small: declare a variable as late as possible, right where it gets its first useful value. That makes code easier to read and lets `const` be used more often.

## 3.4 Functions: parameters and return values

A function has a return type, a name, a parameter list and a body. By default, **parameters are passed by value**: the function receives a copy, and modifying it doesn't affect the caller.

```cpp
#include <print>

void try_to_reset(int n) {
    n = 0;                               // changes the local copy only
    std::println("inside try_to_reset: {}", n);
}

void reset(int& n) {                     // int& : a reference to the caller's int
    n = 0;
}

int main() {
    int count = 42;
    try_to_reset(count);
    std::println("after try_to_reset: {}", count);   // still 42
    reset(count);
    std::println("after reset:        {}", count);   // 0
}
```

A **reference** `T&` is another name for an existing object; passing by reference lets the function modify the caller's variable and avoids copying. Module 5 covers references properly; for now three rules of thumb for parameters are enough:

| You want to… | Parameter type | Example |
|---|---|---|
| read a cheap value (number, pointer, small struct) | `T` by value | `double sqrt(double x)` |
| read an expensive object without copying | `const T&` | `double mean(const std::vector<double>& v)` |
| modify the caller's object (an "out" or "in-out" parameter) | `T&` | `void normalise(std::vector<double>& v)` |

"Cheap" means about two or three machine words or less. A `std::vector` or `std::string` passed by value is copied completely, element by element, so pass those by `const&` unless you need your own copy.

```cpp
#include <cmath>
#include <print>
#include <vector>

double mean(const std::vector<double>& v) {
    double s = 0.0;
    for (double x : v) s += x;
    return v.empty() ? 0.0 : s / static_cast<double>(v.size());
}

void normalise(std::vector<double>& v) {
    double norm = 0.0;
    for (double x : v) norm += x * x;
    norm = std::sqrt(norm);
    for (double& x : v) x /= norm;       // double& : modify the elements in place
}

int main() {
    std::vector<double> v{3.0, 4.0};
    std::println("mean = {}", mean(v));
    normalise(v);
    std::println("normalised: {} {}", v[0], v[1]);
}
```

Notice `for (double& x : v)`: the loop variable is a reference to each element, so assignments change the vector. With `for (double x : v)` each `x` would be a copy.

### Returning values

Return results with `return`; don't use output parameters when a return value will do. Returning a large object such as a `std::vector` is cheap: the compiler constructs it directly in the caller's variable (*copy elision*, guaranteed in many cases since C++17) or moves it (Module 8).

To return several values, return a struct or a `std::pair`/`std::tuple` and unpack it with **structured bindings**:

```cpp
#include <print>
#include <utility>
#include <vector>

std::pair<double, double> min_max(const std::vector<double>& v) {
    double lo = v.at(0), hi = v.at(0);
    for (double x : v) {
        if (x < lo) lo = x;
        if (x > hi) hi = x;
    }
    return {lo, hi};
}

struct Stats {
    double mean;
    double variance;
};

Stats stats(const std::vector<double>& v) {
    double s = 0.0, s2 = 0.0;
    for (double x : v) { s += x; s2 += x * x; }
    double n = static_cast<double>(v.size());
    double m = s / n;
    return {m, s2 / n - m * m};
}

int main() {
    std::vector<double> data{2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0};
    auto [lo, hi] = min_max(data);       // structured bindings
    auto [m, var] = stats(data);
    std::println("min {}, max {}, mean {}, variance {}", lo, hi, m, var);
}
```

A struct with named members is usually clearer than a pair: `s.mean` says more than `p.first`.

### [[nodiscard]]

Ignoring a function's result is often a bug (the function computes something and the caller drops it). Mark such functions `[[nodiscard]]` and the compiler warns:

```cpp warn
#include <print>

[[nodiscard]] int checked_divide(int a, int b, int& result) {
    if (b == 0) return -1;               // error code
    result = a / b;
    return 0;
}

int main() {
    int r = 0;
    checked_divide(10, 0, r);            // warning: ignoring return value
    std::println("r = {}", r);
}
```

## 3.5 Overloading and default arguments

Several functions may share a name if their parameter lists differ. The compiler picks the best match for each call (**overload resolution**): an exact match beats a promotion (`float → double`, `char → int`), which beats a conversion (`int → double`); if two candidates are equally good, the call is **ambiguous** and won't compile.

```cpp
#include <print>
#include <string>

double area(double radius) { return 3.141592653589793 * radius * radius; }
double area(double width, double height) { return width * height; }

void describe(int x)                { std::println("int {}", x); }
void describe(double x)             { std::println("double {}", x); }
void describe(const std::string& s) { std::println("string '{}'", s); }

double power(double base, int exponent = 2) {     // default argument
    double r = 1.0;
    for (int i = 0; i < exponent; ++i) r *= base;
    return r;
}

int main() {
    std::println("{:.3f} {:.1f}", area(1.0), area(2.0, 3.0));
    describe(3);
    describe(3.0);
    describe(3.0f);                      // float -> double is a promotion: picks double
    describe('A');                       // char -> int is a promotion: picks int (prints 65)
    describe(std::string("hi"));
    std::println("{} {}", power(3.0), power(2.0, 10));
}
```

```cpp error
#include <print>

void f(int x)  { std::println("int {}", x); }
void f(long x) { std::println("long {}", x); }

int main() {
    f(3.0);       // error: ambiguous, double -> int and double -> long are equally good
}
```

Default arguments are written in the declaration, and only trailing parameters may have them. Overloading is resolved at compile time and costs nothing at run time.

:::quiz multi
Given `void g(double)` and `void g(const std::string&)`, which calls compile? (Select all that apply.)
- [x] `g(1)`
- [x] `g(2.5f)`
- [ ] `g(nullptr)`
- [x] `g("text")`
- [ ] `g()`
> `1` (int) converts to `double`; `2.5f` is promoted to `double`; `"text"` is a C string literal that converts to `std::string` through its constructor. `nullptr` converts to neither a `double` nor a `std::string`, and `g()` has no zero-argument overload or default argument.
:::

## 3.6 Recursion and the call stack

Each function call gets a **stack frame**: a block of memory on the **call stack** holding its parameters and local variables. The frame is created when the function is called and destroyed when it returns, which is exactly why local variables live only as long as the call. A recursive function calls itself; each active call has its own frame.

:::mem Calling factorial(3): every active call has its own frame on the stack
```cpp
long long factorial(int n) {
    if (n <= 1) return 1;
    long long rest = factorial(n - 1);
    return n * rest;
}
int main() { long long r = factorial(3); }
```
@ 6 | main starts: r is not yet assigned
stack main
  r : long long = ? *
@ 2 | factorial(3) is called: a new frame with its own n
stack main
  r : long long = ?
stack factorial
  n : int = 3 *
  rest : long long = ? *
@ 2 | factorial(3) calls factorial(2): another frame on top
stack main
  r : long long = ?
stack factorial
  n : int = 3
  rest : long long = ?
stack factorial
  n : int = 2 *
  rest : long long = ? *
@ 2 | factorial(1) is the base case: it returns 1 without recursing
stack main
  r : long long = ?
stack factorial
  n : int = 3
  rest : long long = ?
stack factorial
  n : int = 2
  rest : long long = ?
stack factorial
  n : int = 1 *
@ 4 | factorial(1)'s frame is gone; factorial(2) gets rest = 1 and returns 2 * 1
stack main
  r : long long = ?
stack factorial
  n : int = 3
  rest : long long = ?
stack factorial
  n : int = 2
  rest : long long = 1 *
@ 4 | factorial(3) gets rest = 2 and returns 3 * 2
stack main
  r : long long = ?
stack factorial
  n : int = 3
  rest : long long = 2 *
@ 6 | All frames are gone; main stores the result
stack main
  r : long long = 6 *
:::

Every recursion needs a **base case** that doesn't recurse, and every recursive call must move towards it. The stack is limited (typically 8 MB on Linux, 1 MB on Windows), so very deep recursion (hundreds of thousands of frames) overflows it and crashes. Recursion is natural for divide-and-conquer algorithms and tree structures, where depth grows only like log n; for simple linear repetition, a loop is better.

```cpp
#include <print>

// Euclid's algorithm: gcd(a, b) = gcd(b, a mod b)
long long gcd(long long a, long long b) {
    return b == 0 ? a : gcd(b, a % b);
}

// fast exponentiation: x^n with O(log n) multiplications
double power(double x, unsigned n) {
    if (n == 0) return 1.0;
    double half = power(x, n / 2);
    return n % 2 == 0 ? half * half : half * half * x;
}

int main() {
    std::println("gcd(1071, 462) = {}", gcd(1071, 462));
    std::println("1.0001^10000 = {:.6f}", power(1.0001, 10000));
}
```

## 3.7 static local variables

A local variable declared `static` is created the first time control passes through its declaration and lives until the program ends, keeping its value between calls. Since C++11 its initialisation is thread-safe.

```cpp
#include <print>

int next_id() {
    static int counter = 0;              // initialised once
    return ++counter;
}

int main() {
    for (int i = 0; i < 3; ++i) std::println("id {}", next_id());
}
```

Use them sparingly: hidden state makes functions harder to test and reason about.

:::exercise Integer square root and digit sums
Write two functions:

- `long long isqrt(long long n)`: the largest integer `r` with `r*r <= n`, for `n >= 0`, using **binary search** over `0 … min(n, 3037000499)` (3037000499 is the largest `r` whose square fits in a `long long`). Don't use floating point.
- `int digital_root(long long n)`: repeatedly sum the decimal digits of `n >= 0` until a single digit remains (e.g. 9875 → 29 → 11 → 2). Write a helper `int digit_sum(long long n)` and use recursion or a loop.

```cpp starter
long long isqrt(long long n) {
    long long r = 0;
    while (r * r < n) ++r;
    return r;
}

int digit_sum(long long n) {
    return 0;
}

int digital_root(long long n) {
    return 0;
}
```

```cpp solution
#include <algorithm>

long long isqrt(long long n) {
    long long lo = 0, hi = std::min(n, 3037000499LL);
    while (lo < hi) {                       // invariant: lo*lo <= n, and the answer is in [lo, hi]
        long long mid = lo + (hi - lo + 1) / 2;
        if (mid * mid <= n) lo = mid; else hi = mid - 1;
    }
    return lo;
}

int digit_sum(long long n) {
    int s = 0;
    while (n > 0) {
        s += static_cast<int>(n % 10);
        n /= 10;
    }
    return s;
}

int digital_root(long long n) {
    if (n < 10) return static_cast<int>(n);
    return digital_root(digit_sum(n));
}
```

```cpp tests
int main() {
    check_eq("isqrt(0)", isqrt(0), 0LL);
    check_eq("isqrt(1)", isqrt(1), 1LL);
    check_eq("isqrt(15)", isqrt(15), 3LL);
    check_eq("isqrt(16)", isqrt(16), 4LL);
    check_eq("isqrt(10^12)", isqrt(1'000'000'000'000LL), 1'000'000LL);
    check_eq("isqrt(10^12 - 1)", isqrt(999'999'999'999LL), 999'999LL);
    check_eq("isqrt of the largest long long", isqrt(9'223'372'036'854'775'807LL), 3'037'000'499LL);
    check_eq("digit_sum(9875)", digit_sum(9875), 29);
    check_eq("digit_sum(0)", digit_sum(0), 0);
    check_eq("digital_root(9875)", digital_root(9875), 2);
    check_eq("digital_root(7)", digital_root(7), 7);
    check_eq("digital_root(999999999999)", digital_root(999'999'999'999LL), 9);
    return check_done();
}
```

**Line by line.** The starter's linear search is correct but takes 3 × 10⁹ steps for the largest input, and `r * r` overflows on its way there (undefined behaviour, which the sanitizer catches). Binary search keeps the invariant that the answer lies in `[lo, hi]`; `mid` rounds **up** (`+ 1`), otherwise `lo = mid` could leave the interval unchanged and loop forever. `lo + (hi - lo + 1) / 2` avoids computing `lo + hi`, which could overflow. Capping `hi` at 3037000499 guarantees `mid * mid` never overflows. It takes at most 32 iterations. `digit_sum` peels off the last digit with `% 10` and removes it with `/ 10`. `digital_root` recurses until a single digit is left; the recursion is very shallow because each step shrinks the number to at most 9 × 19 = 171.
:::

:::exercise Overloaded clamp and safe division
Write:

- `int clamp(int x, int lo, int hi)` and `double clamp(double x, double lo, double hi)`: return `lo` if `x < lo`, `hi` if `x > hi`, else `x`. (The standard library has `std::clamp`; write your own.)
- `[[nodiscard]] bool safe_divide(int a, int b, int& quotient, int& remainder)`: if `b == 0`, or the division would overflow (`INT_MIN / -1`), return `false` and leave the outputs unchanged; otherwise store `a / b` and `a % b` and return `true`.

```cpp starter
int clamp(int x, int lo, int hi) {
    return x;
}

[[nodiscard]] bool safe_divide(int a, int b, int& quotient, int& remainder) {
    quotient = a / b;
    remainder = a % b;
    return true;
}
```

```cpp solution
#include <climits>

int clamp(int x, int lo, int hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

double clamp(double x, double lo, double hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

[[nodiscard]] bool safe_divide(int a, int b, int& quotient, int& remainder) {
    if (b == 0) return false;
    if (a == INT_MIN && b == -1) return false;
    quotient = a / b;
    remainder = a % b;
    return true;
}
```

```cpp tests
#include <climits>
int main() {
    check_eq("clamp int inside", clamp(5, 0, 10), 5);
    check_eq("clamp int below", clamp(-3, 0, 10), 0);
    check_eq("clamp int above", clamp(42, 0, 10), 10);
    check_close("clamp double above", clamp(1.5, 0.0, 1.0), 1.0, 0.0);
    check_close("clamp double inside (not truncated)", clamp(0.25, 0.0, 1.0), 0.25, 0.0);
    int q = 99, r = 99;
    check("7 / 2 ok", safe_divide(7, 2, q, r));
    check_eq("7 / 2 = 3", q, 3);
    check_eq("7 % 2 = 1", r, 1);
    check("-7 / 2 ok", safe_divide(-7, 2, q, r));
    check_eq("-7 / 2 = -3", q, -3);
    check_eq("-7 % 2 = -1", r, -1);
    q = 99; r = 99;
    check("division by zero refused", !safe_divide(1, 0, q, r));
    check_eq("outputs untouched", q + r, 198);
    check("INT_MIN / -1 refused", !safe_divide(INT_MIN, -1, q, r));
    return check_done();
}
```

**Line by line.** Without the `double` overload, `clamp(0.25, 0.0, 1.0)` would call the `int` version, converting every argument to `int` (0, 0, 1) and returning 0: the test "not truncated" catches exactly that. The conversion is silent: `-Wall -Wextra` don't flag `double → int` argument conversions, but `-Wconversion` does, which is one reason many projects turn it on. Integer division by zero is undefined behaviour, and so is `INT_MIN / -1`, because the mathematical result 2³¹ doesn't fit in an `int`; both must be checked **before** dividing. On x86 both actually crash the process with a hardware exception (SIGFPE). The `int&` parameters are outputs; `[[nodiscard]]` makes the compiler warn if a caller ignores the success flag. Module 13 shows nicer ways to return "a result or an error": `std::optional` and `std::expected`.
:::

## Challenge questions

**1.** A function takes `std::vector<double> v` by value, and profiling shows it dominates the run time even though the body is a single sum. What is happening, and what is the fix? When *is* taking a vector by value the right choice?

:::answer Answer
Every call copies the whole vector: an allocation plus copying every element, which can cost far more than the sum itself. Pass by `const std::vector<double>&` (or `std::span<const double>`, Module 14) instead. Taking by value is right when the function needs its **own copy** anyway, for example to sort it or store it in an object: then the caller can `std::move` a vector it no longer needs into the parameter, avoiding any copy (Module 8, the "sink parameter" idiom).
:::

**2.** Why does C++ forbid overloading functions that differ only in their return type?

:::answer Answer
Overload resolution uses only the arguments of a call. A call's result may be ignored or converted in many ways (`f(x);`, `double d = f(x);`, `g(f(x))`), so the context often doesn't determine a unique return type, and making the choice depend on context would make the rules far more complicated and the code hard to read. When you need different return types, use different names, a template parameter given explicitly (`convert<double>(x)`), or return a type that converts.
:::

**3.** Write the recursive Fibonacci function `fib(n) = fib(n-1) + fib(n-2)`. Why does it take seconds already for n ≈ 45, and how do you make it fast?

:::answer Answer
Each call makes two more calls, and the same subproblems are recomputed again and again: the number of calls grows like φⁿ ≈ 1.618ⁿ, about 2 × 10⁹ calls for n = 45. Fixes: iterate from the bottom up keeping only the last two values (O(n) time, O(1) memory); memoise results in a table; or use the matrix/doubling formulas `F(2k) = F(k)(2F(k+1) − F(k))`, `F(2k+1) = F(k)² + F(k+1)²` for O(log n) multiplications. Also note that `F(93)` is the last Fibonacci number that fits in a signed 64-bit integer.
:::

## Module project: a number-theory explorer

**Goal.** A program that reads a limit `N` from standard input and reports:

1. the number of primes up to `N`, computed with the **sieve of Eratosthenes**, and the largest of them;
2. the number of twin-prime pairs `(p, p + 2)` up to `N`;
3. a check of **Goldbach's conjecture** (every even number 4 ≤ n ≤ N is a sum of two primes), reporting the even number that needs the largest smallest prime;
4. the starting value below `N` with the **longest Collatz chain**.

Structure the program as small functions; validate the input.

:::answer Full solution with line-by-line explanation
```cpp fast
#include <iostream>
#include <print>
#include <vector>

// is_prime[k] == true  <=>  k is prime, for 0 <= k <= n
std::vector<bool> sieve(int n) {
    std::vector<bool> is_prime(n + 1, true);
    is_prime[0] = false;
    if (n >= 1) is_prime[1] = false;
    for (long long p = 2; p * p <= n; ++p) {
        if (!is_prime[p]) continue;
        for (long long multiple = p * p; multiple <= n; multiple += p) {
            is_prime[multiple] = false;
        }
    }
    return is_prime;
}

struct PrimeSummary {
    int count = 0;
    int largest = 0;
    int twin_pairs = 0;
};

PrimeSummary summarise(const std::vector<bool>& is_prime) {
    PrimeSummary s;
    int n = static_cast<int>(is_prime.size()) - 1;
    for (int k = 2; k <= n; ++k) {
        if (!is_prime[k]) continue;
        ++s.count;
        s.largest = k;
        if (k + 2 <= n && is_prime[k + 2]) ++s.twin_pairs;
    }
    return s;
}

// smallest prime p with n - p also prime (0 if none)
int goldbach_smallest(int n, const std::vector<bool>& is_prime) {
    for (int p = 2; p <= n / 2; ++p) {
        if (is_prime[p] && is_prime[n - p]) return p;
    }
    return 0;
}

int collatz_length(long long n) {
    int steps = 0;
    while (n != 1) {
        n = (n % 2 == 0) ? n / 2 : 3 * n + 1;
        ++steps;
    }
    return steps;
}

int main() {
    int limit = 0;
    if (!(std::cin >> limit) || limit < 4 || limit > 50'000'000) {
        std::println("please give a limit between 4 and 50000000");
        return 1;
    }

    const auto is_prime = sieve(limit);
    const auto summary = summarise(is_prime);
    std::println("primes up to {}: {} (largest {})", limit, summary.count, summary.largest);
    std::println("twin-prime pairs: {}", summary.twin_pairs);

    int worst_n = 0, worst_p = 0;
    for (int n = 4; n <= limit; n += 2) {
        int p = goldbach_smallest(n, is_prime);
        if (p == 0) {
            std::println("Goldbach FAILS for {}!", n);
            return 2;
        }
        if (p > worst_p) { worst_p = p; worst_n = n; }
    }
    std::println("Goldbach holds up to {}; hardest case {} = {} + {}", limit, worst_n, worst_p, worst_n - worst_p);

    int best_start = 1, best_len = 0;
    for (int start = 1; start < limit; ++start) {
        int len = collatz_length(start);
        if (len > best_len) { best_len = len; best_start = start; }
    }
    std::println("longest Collatz chain below {}: start {} ({} steps)", limit, best_start, best_len);
}
```

```stdin
1000000
```

**The sieve.** Start by assuming every number is prime, then for each prime `p` cross out its multiples. Two observations make it fast: multiples below `p²` were already crossed out by smaller primes, so the inner loop starts at `p * p`; and the outer loop can stop once `p² > n`. The total work is O(n log log n), almost linear. `std::vector<bool>` stores one *bit* per entry, so 10⁶ flags take 125 kB (it is a special case of `vector` with some quirks, discussed in Module 14). The loop variables are `long long` so that `p * p` and `multiple += p` can't overflow near the upper limit.

**One function per question.** `summarise` walks the sieve once and fills a small struct; giving the members default values (`int count = 0;`) means a freshly created `PrimeSummary` is always valid. `goldbach_smallest` returns 0 as a "not found" signal, which can't be a real answer. The results are `const` because they never change after being computed.

**Collatz.** The intermediate values of a Collatz chain can be much larger than the starting value (starting below 10⁶ they reach about 5.7 × 10¹⁰), which is why `collatz_length` takes a `long long`. Below 10⁶ the record holder is 837 799, with 524 steps.

**Results for N = 10⁶:** 78 498 primes (the largest is 999 983), 8 169 twin-prime pairs, Goldbach holds with the hardest case needing the prime 523, and the longest Collatz chain starts at 837 799.

The program runs in well under a second with optimisation, so it is compiled with `-O2` here (sanitizer instrumentation slows it about fourfold).

**Extensions.** Cache Collatz lengths in a vector to speed up the search ~10×; count primes up to 10⁹ with a *segmented* sieve that processes blocks of 32 kB to stay in cache; time each part (Module 22); compare the prime count with the prime-number-theorem estimate N / ln N and the logarithmic integral Li(N).
:::
