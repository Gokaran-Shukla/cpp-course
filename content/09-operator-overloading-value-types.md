---
title: Operator Overloading and Value Types
part: Part II · Core Modern C++
focus: ★★ Important
time: 8 h
summary: Making your own types behave like built-in ones. Which operators can be overloaded and the conventions each must follow; member versus non-member operators and hidden friends; arithmetic operators built from compound assignment; comparisons with the defaulted operator== and the three-way comparison operator <=> (strong, weak and partial ordering); printing with operator<< and with a std::formatter specialisation so that std::println works; subscript (including C++23 multidimensional operator[]), the call operator and function objects; explicit conversion operators; increment and decrement; user-defined literals. Project: forward-mode automatic differentiation with dual numbers, used for derivatives, Newton's method and gradients.
---

A well-designed C++ type can be used just like `int` or `double`: you can add two vectors with `+`, compare dates with `<`, print a matrix with `std::println` and index a grid with `g[i, j]`. **Operator overloading** makes this possible: an operator applied to a class type calls a function named `operator+`, `operator<`, and so on. Used well, it makes numerical and generic code read like mathematics. Used badly (an `operator+` that subtracts, a `<` that isn't an ordering), it makes code impossible to trust. This module teaches both the mechanics and the conventions.

## 9.1 The basics

```cpp
#include <cmath>
#include <print>

struct Vec2 {
    double x = 0.0, y = 0.0;

    Vec2& operator+=(const Vec2& o) { x += o.x; y += o.y; return *this; }   // member: modifies *this
    Vec2& operator*=(double s) { x *= s; y *= s; return *this; }
    Vec2 operator-() const { return {-x, -y}; }                              // unary minus
};

// binary operators as non-members, implemented with the compound ones
Vec2 operator+(Vec2 a, const Vec2& b) { a += b; return a; }
Vec2 operator*(Vec2 v, double s) { v *= s; return v; }
Vec2 operator*(double s, Vec2 v) { v *= s; return v; }                      // so that 2.0 * v works
double dot(const Vec2& a, const Vec2& b) { return a.x * b.x + a.y * b.y; }

int main() {
    Vec2 position{1.0, 2.0}, velocity{0.5, -1.0};
    const double dt = 0.1;
    position += velocity * dt;                  // operator*= inside operator*, then operator+=
    Vec2 p2 = position + 2.0 * velocity;
    Vec2 back = -p2;
    std::println("position = ({}, {}), p2 = ({}, {}), -p2 = ({}, {})",
                 position.x, position.y, p2.x, p2.y, back.x, back.y);
    std::println("|velocity| = {}", std::sqrt(dot(velocity, velocity)));
}
```

`a + b` calls `operator+(a, b)` (a non-member) or `a.operator+(b)` (a member). Rules and conventions:

- You can overload almost every operator except `::`, `.`, `.*`, `?:`, `sizeof` and a few others; you can't invent new operators, change precedence, or overload operators for built-in types only.
- **Keep the usual meaning.** `+` adds and has no side effects, `+=` modifies its left operand and returns it by reference, `==` is an equivalence, `<` is a strict ordering.
- Implement `+=` as a member (it modifies the object), then `+` as a non-member in terms of `+=`. Taking the left operand **by value** gives `+` its own copy to modify, and makes `a + b + c` efficient for temporaries.
- **Symmetric binary operators should be non-members**, so that conversions work on both sides: `2.0 * v` can't call a member of `double`.

## 9.2 Comparisons: == and <=>

Before C++20, a comparable type needed six operators (`==`, `!=`, `<`, `<=`, `>`, `>=`). Now you write at most two, and often you just **default** them:

```cpp
#include <compare>
#include <print>
#include <string>

struct Version {
    int major = 0, minor = 0, patch = 0;
    auto operator<=>(const Version&) const = default;   // lexicographic: major, then minor, then patch
    // a defaulted <=> also gives a defaulted ==, and the compiler rewrites !=, <, <=, >, >=
};

struct Employee {
    std::string name;
    int id;
    bool operator==(const Employee& o) const { return id == o.id; }     // equality by id only
};

int main() {
    Version a{1, 4, 2}, b{1, 10, 0};
    std::println("a < b: {}, a == b: {}, a >= b: {}", a < b, a == b, a >= b);
    auto cmp = a <=> b;
    std::println("a <=> b is less? {}", cmp < 0);

    Employee e1{"Ada", 7}, e2{"A. Lovelace", 7};
    std::println("same employee? {}, different? {}", e1 == e2, e1 != e2);   // != is rewritten from ==
}
```

The **three-way comparison** `a <=> b` (the "spaceship operator") returns an object that compares to `0`: less than zero if `a < b`, zero if equivalent, greater than zero if `a > b`. Its type says what kind of ordering the type has:

| Result type | Meaning | Example |
|---|---|---|
| `std::strong_ordering` | equivalent values are identical; all values comparable | integers, `std::string`, `Version` |
| `std::weak_ordering` | equivalent values may differ (e.g. case-insensitive strings) | comparing names ignoring case |
| `std::partial_ordering` | some values are unordered | `double` (NaN is unordered with everything) |

The defaulted `<=>` compares members in declaration order, and its result type is the weakest ordering among the members. Write `operator==` yourself only when equality differs from "all members equal", and `operator<=>` when the order differs from member order.

```cpp
#include <cctype>
#include <compare>
#include <print>
#include <string>

struct CaseInsensitive {
    std::string s;
    std::weak_ordering operator<=>(const CaseInsensitive& o) const {
        for (std::size_t i = 0; i < s.size() && i < o.s.size(); ++i) {
            int a = std::tolower(static_cast<unsigned char>(s[i]));
            int b = std::tolower(static_cast<unsigned char>(o.s[i]));
            if (a != b) return a <=> b;                      // int <=> int is strong, converts to weak
        }
        return s.size() <=> o.s.size();
    }
    bool operator==(const CaseInsensitive& o) const { return (*this <=> o) == 0; }
};

int main() {
    CaseInsensitive x{"Fortran"}, y{"FORTRAN"}, z{"Julia"};
    std::println("x == y: {}, x < z: {}", x == y, x < z);
}
```

:::quiz single
`struct P { double x, y; auto operator<=>(const P&) const = default; };` What is the type of `P{1, 2} <=> P{1, 3}`?
- [ ] `std::strong_ordering`
- [ ] `std::weak_ordering`
- [x] `std::partial_ordering`
- [ ] `bool`
> A defaulted `<=>` returns the weakest category among the members' comparisons. `double <=> double` is `std::partial_ordering`, because NaN is unordered with every value, so `P`'s ordering is partial too. That is correct: two points containing NaN coordinates can't be ordered.
:::

## 9.3 Printing your types

There are two ways to make a type printable, and a good library type supports both.

**Streams:** overload `operator<<` taking an `std::ostream&`:

```cpp
#include <iostream>

struct Vec2 { double x, y; };

std::ostream& operator<<(std::ostream& os, const Vec2& v) {
    return os << '(' << v.x << ", " << v.y << ')';
}

int main() {
    Vec2 v{1.5, -2.0};
    std::cout << "v = " << v << '\n';
}
```

**`std::format` and `std::println`:** specialise `std::formatter`. The simplest way is to inherit the parsing of an existing formatter, so that format specifications such as `{:.3f}` apply to each component:

```cpp
#include <format>
#include <print>

struct Vec2 { double x, y; };

template <>
struct std::formatter<Vec2> : std::formatter<double> {          // reuse double's format spec
    auto format(const Vec2& v, std::format_context& ctx) const {
        auto out = ctx.out();
        out = std::format_to(out, "(");
        out = std::formatter<double>::format(v.x, ctx);          // honours e.g. {:.3f}
        out = std::format_to(out, ", ");
        out = std::formatter<double>::format(v.y, ctx);
        return std::format_to(out, ")");
    }
};

int main() {
    Vec2 v{1.0 / 3.0, 2.0};
    std::println("v = {}", v);
    std::println("v = {:.3f}", v);
    std::println("v = {:>8.2f}", v);
}
```

`template <> struct std::formatter<Vec2>` is an *explicit specialisation* of a standard template for your type (Module 11), one of the few things you are allowed to add to namespace `std`. The `format` member must be `const`.

## 9.4 Subscript, call and conversion operators

**`operator[]`** usually comes in a `const` and a non-`const` version: the first returns a value or `const&` for reading, the second a reference for writing. Since C++23 it may take several arguments, which finally gives matrices a natural syntax:

```cpp
#include <cstddef>
#include <print>
#include <stdexcept>
#include <vector>

class Grid {
public:
    Grid(std::size_t rows, std::size_t cols) : rows_(rows), cols_(cols), data_(rows * cols, 0.0) {}
    double& operator[](std::size_t i, std::size_t j) { return data_[i * cols_ + j]; }        // C++23
    double operator[](std::size_t i, std::size_t j) const { return data_[i * cols_ + j]; }
    double& at(std::size_t i, std::size_t j) {
        if (i >= rows_ || j >= cols_) throw std::out_of_range("Grid::at");
        return (*this)[i, j];
    }
    std::size_t rows() const { return rows_; }
    std::size_t cols() const { return cols_; }
private:
    std::size_t rows_, cols_;
    std::vector<double> data_;
};

int main() {
    Grid g(3, 4);
    for (std::size_t i = 0; i < g.rows(); ++i)
        for (std::size_t j = 0; j < g.cols(); ++j) g[i, j] = 10.0 * i + j;
    const Grid& view = g;
    std::println("g[2, 3] = {}", view[2, 3]);
}
```

Before C++23, matrix classes used `operator()(i, j)`, which you'll see in Eigen, Armadillo and most existing code.

**`operator()`** turns an object into a **function object** (a *functor*): it can be called like a function but also carry state. Standard algorithms accept any callable, and lambdas (Module 17) are a shorthand for exactly such classes:

```cpp
#include <algorithm>
#include <print>
#include <vector>

class Affine {                                   // f(x) = a x + b, with parameters stored in the object
public:
    Affine(double a, double b) : a_(a), b_(b) {}
    double operator()(double x) const { return a_ * x + b_; }
private:
    double a_, b_;
};

struct CountCalls {
    int calls = 0;
    bool operator()(int a, int b) { ++calls; return a < b; }
};

int main() {
    Affine celsius_to_f(1.8, 32.0);
    std::println("100 C = {} F", celsius_to_f(100.0));

    std::vector<int> v{5, 1, 4, 2, 3, 9, 7};
    CountCalls counter;
    std::ranges::sort(v, std::ref(counter));     // pass by reference so we see the count afterwards
    std::println("sorting 7 elements took {} comparisons", counter.calls);
}
```

**Conversion operators** let an object convert to another type. Make them **`explicit`**, so the conversion happens only when asked for (or in a condition, for `explicit operator bool`):

```cpp
#include <print>

class Handle {
public:
    explicit Handle(int fd) : fd_(fd) {}
    explicit operator bool() const { return fd_ >= 0; }    // usable in if (h), not in int x = h
private:
    int fd_;
};

int main() {
    Handle good(3), bad(-1);
    if (good) std::println("good is valid");
    if (!bad) std::println("bad is invalid");
    // int n = good;                                       // error: explicit
}
```

An implicit `operator bool` would let `good + 1` or `good == bad` compile with surprising meanings; this was a famous bug class before C++11 introduced `explicit` conversions.

## 9.5 Increment, decrement and literals

Prefix `++x` and postfix `x++` are distinguished by a dummy `int` parameter. The prefix version modifies and returns `*this` by reference; the postfix version returns the old value by value, so it is never cheaper:

```cpp
#include <print>

class Counter {
public:
    Counter& operator++() { ++n_; return *this; }               // prefix
    Counter operator++(int) { Counter old = *this; ++n_; return old; }   // postfix
    int value() const { return n_; }
private:
    int n_ = 0;
};

int main() {
    Counter c;
    ++c;
    Counter before = c++;
    std::println("before = {}, now = {}", before.value(), c.value());
}
```

**User-defined literals** attach units or types to literal values. The suffix must start with an underscore (suffixes without one are reserved for the standard library, e.g. `"text"s`, `10ms`, `2i`):

```cpp
#include <print>

struct Length {
    double metres;
};
constexpr Length operator""_km(long double v) { return {static_cast<double>(v * 1000.0)}; }
constexpr Length operator""_m(long double v) { return {static_cast<double>(v)}; }
constexpr Length operator""_mi(long double v) { return {static_cast<double>(v * 1609.344)}; }
constexpr Length operator+(Length a, Length b) { return {a.metres + b.metres}; }

int main() {
    constexpr Length run = 42.195_km;
    constexpr Length total = run + 400.0_m + 1.0_mi;
    std::println("total distance {:.1f} m", total.metres);
}
```

With a dedicated type per physical quantity, adding metres to seconds becomes a compile-time error. Libraries such as **mp-units** take this to its conclusion; the Mars Climate Orbiter, lost in 1999 to a pound-seconds versus newton-seconds mix-up, is the classic argument for it.

## 9.6 Hidden friends

A common modern style defines non-member operators **inside** the class as `friend` functions. They are still non-members, but they can access private members, and they are found only by argument-dependent lookup (when an argument has the class type), which keeps overload sets small and error messages short:

```cpp
#include <print>

class Money {
public:
    explicit Money(long long cents) : cents_(cents) {}
    friend Money operator+(Money a, Money b) { return Money(a.cents_ + b.cents_); }
    friend auto operator<=>(const Money&, const Money&) = default;
    friend bool operator==(const Money&, const Money&) = default;
    long long cents() const { return cents_; }
private:
    long long cents_;
};

int main() {
    Money a(1999), b(2501);
    Money c = a + b;
    std::println("total {}.{:02}, a < b: {}", c.cents() / 100, c.cents() % 100, a < b);
}
```

:::quiz multi
Which are good operator-overloading practice? (Select all that apply.)
- [x] Implementing `operator+` as a non-member in terms of the member `operator+=`
- [ ] Making `operator==` compare only some members and `operator<=>` all of them, so they disagree
- [x] Marking a conversion to `bool` as `explicit`
- [x] Returning `*this` by reference from compound assignment operators
- [ ] Overloading `operator&&` for a custom type, so that it short-circuits like the built-in one
> `+` via `+=` avoids duplicated logic and gives symmetric conversions. `==` and `<=>` must agree (equivalence by `<=>` should match `==`), or sorting and searching behave inconsistently. `explicit operator bool` prevents accidental arithmetic with the object. Compound assignments return `*this` by reference like the built-ins. An overloaded `&&` is an ordinary function call, so both operands are always evaluated: it can't short-circuit, which is why overloading `&&`, `||` and `,` is discouraged.
:::

:::exercise A 3-D vector type
Complete `Vec3` (components `x`, `y`, `z`, all `double`) with:

- member `+=`, `-=`, `*=` (by a scalar), `/=` (by a scalar), and unary `-`;
- non-member `+`, `-`, `v * s`, `s * v`, `v / s`;
- defaulted `==`;
- free functions `dot(a, b)`, `cross(a, b)` and `norm(a)`.

```cpp starter
struct Vec3 {
    double x = 0.0, y = 0.0, z = 0.0;
};

double dot(const Vec3& a, const Vec3& b) { return 0.0; }
Vec3 cross(const Vec3& a, const Vec3& b) { return {}; }
double norm(const Vec3& a) { return 0.0; }
```

```cpp solution
#include <cmath>

struct Vec3 {
    double x = 0.0, y = 0.0, z = 0.0;

    Vec3& operator+=(const Vec3& o) { x += o.x; y += o.y; z += o.z; return *this; }
    Vec3& operator-=(const Vec3& o) { x -= o.x; y -= o.y; z -= o.z; return *this; }
    Vec3& operator*=(double s) { x *= s; y *= s; z *= s; return *this; }
    Vec3& operator/=(double s) { x /= s; y /= s; z /= s; return *this; }
    Vec3 operator-() const { return {-x, -y, -z}; }
    bool operator==(const Vec3&) const = default;
};

Vec3 operator+(Vec3 a, const Vec3& b) { return a += b; }
Vec3 operator-(Vec3 a, const Vec3& b) { return a -= b; }
Vec3 operator*(Vec3 v, double s) { return v *= s; }
Vec3 operator*(double s, Vec3 v) { return v *= s; }
Vec3 operator/(Vec3 v, double s) { return v /= s; }

double dot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 cross(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
double norm(const Vec3& a) { return std::sqrt(dot(a, a)); }
```

```cpp tests
int main() {
    Vec3 a{1, 2, 3}, b{4, 5, 6};
    check("a + b", a + b == Vec3{5, 7, 9});
    check("b - a", b - a == Vec3{3, 3, 3});
    check("2 * a", 2.0 * a == Vec3{2, 4, 6});
    check("a * 2", a * 2.0 == Vec3{2, 4, 6});
    check("b / 2", b / 2.0 == Vec3{2, 2.5, 3});
    check("unary minus", -a == Vec3{-1, -2, -3});
    Vec3 c = a;
    c += b;
    c -= Vec3{1, 1, 1};
    c *= 0.5;
    check("compound ops", c == Vec3{2, 3, 4});
    check("a + b leaves a unchanged", a == Vec3{1, 2, 3});
    check_close("dot", dot(a, b), 32.0, 0.0);
    check("cross x^y = z", cross(Vec3{1, 0, 0}, Vec3{0, 1, 0}) == Vec3{0, 0, 1});
    check("cross a^b", cross(a, b) == Vec3{-3, 6, -3});
    check_close("cross is orthogonal", dot(cross(a, b), a), 0.0, 1e-12);
    check_close("norm", norm(Vec3{2, 3, 6}), 7.0, 1e-12);
    check("not equal", a != b);
    return check_done();
}
```

**Line by line.** The compound operators do the real work and return `*this`; the binary operators take their left operand by value, modify that copy with the compound operator and return it (`return a += b;` returns a reference to the local `a`, which is copied into the return value; writing `a += b; return a;` would allow NRVO, a micro-difference for three doubles). `s * v` needs its own non-member because the left operand is a `double`. The defaulted `operator==` compares all three components and the compiler generates `!=` from it. `cross` follows the determinant formula; the test that `cross(a, b)` is orthogonal to `a` checks the signs.
:::

:::exercise An exact rational number type
Write `class Rational` (numerator and denominator as `long long`, always normalised: denominator positive, gcd 1) with:

- a constructor `Rational(long long n = 0, long long d = 1)` (throw `std::invalid_argument` on zero denominator), `num()`, `den()`;
- `+`, `-`, `*`, `/` (and the compound forms) as hidden friends or members;
- `==` and `<=>` with **strong** ordering, comparing values exactly (without converting to `double`, which can't represent most rationals exactly and loses precision for large ones);
- `explicit operator double() const`;
- a `std::formatter<Rational>` printing `3/4`, or just `5` when the denominator is 1.

```cpp starter
#include <compare>
#include <format>
#include <numeric>
#include <stdexcept>

class Rational {
public:
    Rational(long long n = 0, long long d = 1) : n_(n), d_(d) {}
    long long num() const { return n_; }
    long long den() const { return d_; }
private:
    long long n_, d_;
};

template <>
struct std::formatter<Rational> : std::formatter<std::string> {
    auto format(const Rational& r, std::format_context& ctx) const {
        return std::formatter<std::string>::format("?", ctx);
    }
};
```

```cpp solution
#include <compare>
#include <format>
#include <numeric>
#include <stdexcept>
#include <string>

class Rational {
public:
    Rational(long long n = 0, long long d = 1) : n_(n), d_(d) {
        if (d_ == 0) throw std::invalid_argument("zero denominator");
        if (d_ < 0) { n_ = -n_; d_ = -d_; }
        long long g = std::gcd(n_, d_);
        n_ /= g;
        d_ /= g;
    }
    long long num() const { return n_; }
    long long den() const { return d_; }

    Rational& operator+=(const Rational& o) { return *this = Rational(n_ * o.d_ + o.n_ * d_, d_ * o.d_); }
    Rational& operator-=(const Rational& o) { return *this = Rational(n_ * o.d_ - o.n_ * d_, d_ * o.d_); }
    Rational& operator*=(const Rational& o) { return *this = Rational(n_ * o.n_, d_ * o.d_); }
    Rational& operator/=(const Rational& o) { return *this = Rational(n_ * o.d_, d_ * o.n_); }

    friend Rational operator+(Rational a, const Rational& b) { return a += b; }
    friend Rational operator-(Rational a, const Rational& b) { return a -= b; }
    friend Rational operator*(Rational a, const Rational& b) { return a *= b; }
    friend Rational operator/(Rational a, const Rational& b) { return a /= b; }

    friend bool operator==(const Rational&, const Rational&) = default;   // normalised: members equal <=> values equal
    friend std::strong_ordering operator<=>(const Rational& a, const Rational& b) {
        return a.n_ * b.d_ <=> b.n_ * a.d_;         // denominators are positive, so cross-multiplying is safe
    }

    explicit operator double() const { return static_cast<double>(n_) / static_cast<double>(d_); }

private:
    long long n_, d_;                                // invariant: d_ > 0, gcd(n_, d_) == 1
};

template <>
struct std::formatter<Rational> : std::formatter<std::string> {
    auto format(const Rational& r, std::format_context& ctx) const {
        std::string s = r.den() == 1 ? std::format("{}", r.num()) : std::format("{}/{}", r.num(), r.den());
        return std::formatter<std::string>::format(s, ctx);
    }
};
```

```cpp tests
#include <algorithm>
#include <format>
#include <stdexcept>
#include <vector>
int main() {
    Rational a(1, 2), b(1, 3);
    check_eq("1/2 + 1/3", std::format("{}", a + b), std::string("5/6"));
    check_eq("1/2 - 1/3", std::format("{}", a - b), std::string("1/6"));
    check_eq("1/2 * 1/3", std::format("{}", a * b), std::string("1/6"));
    check_eq("1/2 / 1/3", std::format("{}", a / b), std::string("3/2"));
    check_eq("normalised", std::format("{}", Rational(6, -8)), std::string("-3/4"));
    check_eq("integer prints without denominator", std::format("{}", Rational(10, 5)), std::string("2"));
    check_eq("formatter honours width", std::format("[{:>6}]", Rational(1, 4)), std::string("[   1/4]"));
    check("equality of equal values", Rational(2, 4) == Rational(1, 2));
    check("ordering", Rational(1, 3) < Rational(1, 2) && Rational(-1, 2) < Rational(-1, 3));
    // 1/3 and 333333333333333/1000000000000000 are distinct values but very close as doubles
    check("exact comparison", Rational(333333333, 1000000000) < Rational(1, 3));
    check_close("conversion to double", static_cast<double>(Rational(3, 8)), 0.375, 0.0);
    std::vector<Rational> v{Rational(3, 4), Rational(-1, 2), Rational(2, 3), Rational(0)};
    std::ranges::sort(v);
    check_eq("sorting uses <=>", std::format("{} {} {} {}", v[0], v[1], v[2], v[3]), std::string("-1/2 0 2/3 3/4"));
    Rational h;
    for (int k = 1; k <= 10; ++k) h += Rational(1, k);
    check_eq("harmonic number H10", std::format("{}", h), std::string("7381/2520"));
    bool threw = false;
    try { Rational bad(1, 0); } catch (const std::invalid_argument&) { threw = true; }
    check("zero denominator throws", threw);
    return check_done();
}
```

**Line by line.** All normalisation happens in the constructor, and every operation builds its result through the constructor, so the invariant holds everywhere. Because the representation is unique, the defaulted `==` (member-wise) is exactly value equality. For `<=>`, a/b < c/d ⇔ ad < cb when b, d > 0, so the comparison is exact with integers; `long long <=> long long` already yields `std::strong_ordering`. (For large numerators the products could overflow; production code uses 128-bit products or `std::gcd`-based reduction first.) The formatter inherits from `std::formatter<std::string>`, so width and alignment specifications such as `{:>6}` work on the produced text. `explicit operator double` permits `static_cast<double>(r)` but prevents accidental conversion in arithmetic. H₁₀ = 7381/2520 is computed exactly, something no floating-point type can do.
:::

## Challenge questions

**1.** Why does `std::sort` require `<` to be a *strict weak ordering*, and what can happen with `[](double a, double b) { return a <= b; }` as the comparator, or with NaNs in the data?

:::answer Answer
Sorting algorithms rely on properties of `<`: irreflexivity (`!(a < a)`), transitivity, and transitivity of equivalence. With `<=`, `comp(a, a)` is true, so the algorithm's assumptions break: implementations may read past the end of the range (a real crash in libstdc++'s unguarded insertion sort with many equal elements) or produce unsorted output. With NaNs, `x < NaN` and `NaN < x` are both false, so NaN is "equivalent" to everything while other values aren't equivalent to each other, violating transitivity of equivalence: the result is unspecified and can also be undefined behaviour. Remove or partition NaNs first, or use `std::ranges::sort(v, {}, ...)` with `std::strong_order` (C++20), which places NaNs consistently.
:::

**2.** A `Matrix` class implements `operator*` for matrix multiplication. Why might `C = A * B` be slower than calling `multiply(A, B, C)` into preallocated storage, and how do libraries like Eigen solve it?

:::answer Answer
`A * B` must return a new `Matrix`, so it allocates memory for the result every time (and in a chain like `A * B * C`, for every intermediate). Move semantics avoid *copies*, but not the allocation itself. With `multiply(A, B, C)` the caller can reuse `C`'s storage in a loop. Expression templates (Eigen, Blaze) make `A * B` return a lightweight object that only *describes* the product; the actual computation happens in the assignment `C = …`, directly into `C`, and for element-wise expressions like `a + b * c` it fuses everything into one loop with no temporaries. (Eigen also offers `C.noalias() = A * B` to promise that `C` doesn't alias the operands.)
:::

**3.** Why do the standard library and the C++ Core Guidelines advise against implicit conversion operators and non-`explicit` single-argument constructors in value types?

:::answer Answer
Implicit conversions create surprising overload resolutions and silent bugs: a `Rational` that converts implicitly to `double` makes `r == 0.1` compare inexactly instead of failing to compile; a class with implicit `operator bool` makes `h1 + h2` compile as integer addition; a non-explicit `Matrix(int n)` lets `m = 5;` silently create a 5×5 matrix; and two types with converting constructors to each other make calls ambiguous. Explicit conversions keep the type system honest: conversions happen exactly where the programmer writes them. The exceptions are conversions that lose nothing and are expected, such as `std::string` from a string literal or `std::span` from a vector.
:::

## Module project: automatic differentiation with dual numbers

**Goal.** Implement **forward-mode automatic differentiation**. A *dual number* `a + b ε` with `ε² = 0` carries a value `a` and a derivative `b`. If every operation obeys the rules of calculus on the ε part, then evaluating any function `f` at `x + 1ε` gives `f(x) + f′(x) ε`: the **exact** derivative (to rounding), with no symbolic algebra and no finite-difference step size.

Write a `Dual` class with:

- arithmetic `+ - * /` with `Dual` and with `double` on either side, unary minus, compound assignment, comparisons by value;
- elementary functions `sin`, `cos`, `exp`, `log`, `sqrt`, `pow(Dual, double)` with their derivatives;
- a `std::formatter<Dual>`;
- a function template `derivative(f, x)` that differentiates any callable written generically.

Then use it: differentiate a complicated function and compare with the analytic derivative and with finite differences for several step sizes; run Newton's method on `f(x) = x·eˣ − 2` with derivatives from `Dual`; and compute the gradient of a function of three variables by seeding one variable at a time.

:::answer Full solution with line-by-line explanation
```cpp
#include <cmath>
#include <compare>
#include <format>
#include <print>

class Dual {
public:
    constexpr Dual(double value = 0.0, double deriv = 0.0) : v_(value), d_(deriv) {}   // implicit from double: a constant
    constexpr double value() const { return v_; }
    constexpr double deriv() const { return d_; }

    constexpr Dual& operator+=(const Dual& o) { v_ += o.v_; d_ += o.d_; return *this; }
    constexpr Dual& operator-=(const Dual& o) { v_ -= o.v_; d_ -= o.d_; return *this; }
    constexpr Dual& operator*=(const Dual& o) {                 // product rule
        d_ = d_ * o.v_ + v_ * o.d_;
        v_ *= o.v_;
        return *this;
    }
    constexpr Dual& operator/=(const Dual& o) {                 // quotient rule
        d_ = (d_ * o.v_ - v_ * o.d_) / (o.v_ * o.v_);
        v_ /= o.v_;
        return *this;
    }
    constexpr Dual operator-() const { return {-v_, -d_}; }

    friend constexpr Dual operator+(Dual a, const Dual& b) { return a += b; }
    friend constexpr Dual operator-(Dual a, const Dual& b) { return a -= b; }
    friend constexpr Dual operator*(Dual a, const Dual& b) { return a *= b; }
    friend constexpr Dual operator/(Dual a, const Dual& b) { return a /= b; }

    friend constexpr bool operator==(const Dual& a, const Dual& b) { return a.v_ == b.v_; }
    friend constexpr std::partial_ordering operator<=>(const Dual& a, const Dual& b) { return a.v_ <=> b.v_; }

private:
    double v_, d_;
};

// chain rule for each elementary function: f(a + b eps) = f(a) + f'(a) b eps
Dual sin(const Dual& x) { return {std::sin(x.value()), std::cos(x.value()) * x.deriv()}; }
Dual cos(const Dual& x) { return {std::cos(x.value()), -std::sin(x.value()) * x.deriv()}; }
Dual exp(const Dual& x) { double e = std::exp(x.value()); return {e, e * x.deriv()}; }
Dual log(const Dual& x) { return {std::log(x.value()), x.deriv() / x.value()}; }
Dual sqrt(const Dual& x) { double s = std::sqrt(x.value()); return {s, x.deriv() / (2.0 * s)}; }
Dual pow(const Dual& x, double p) {
    return {std::pow(x.value(), p), p * std::pow(x.value(), p - 1.0) * x.deriv()};
}

template <>
struct std::formatter<Dual> : std::formatter<double> {
    auto format(const Dual& x, std::format_context& ctx) const {
        auto out = std::formatter<double>::format(x.value(), ctx);
        out = std::format_to(out, " + ");
        out = std::formatter<double>::format(x.deriv(), ctx);
        return std::format_to(out, " eps");
    }
};

template <typename F>
double derivative(F f, double x) {
    return f(Dual(x, 1.0)).deriv();                             // seed dx/dx = 1
}

// a generic function: works for double and for Dual
template <typename T>
T g(T x) {
    using std::sin, std::exp, std::sqrt;                         // so that the double overloads are found too
    return sin(x * x) * exp(-x / 2.0) + sqrt(1.0 + x * x) / (2.0 + cos(3.0 * x));
}

double g_prime_exact(double x) {
    double num = std::sqrt(1 + x * x), den = 2 + std::cos(3 * x);
    return 2 * x * std::cos(x * x) * std::exp(-x / 2) - 0.5 * std::sin(x * x) * std::exp(-x / 2)
         + (x / num) / den + num * 3 * std::sin(3 * x) / (den * den);
}

int main() {
    Dual x(2.0, 1.0);
    std::println("x = {:.4f}", x);
    std::println("x^2 + 3x = {:.4f}  (value 10, derivative 7)", x * x + 3.0 * x);
    std::println("1 / x = {:.4f}", 1.0 / x);

    // 1. accuracy: AD versus the analytic derivative and finite differences
    const double x0 = 1.3;
    double exact = g_prime_exact(x0);
    std::println("\ng'(1.3): exact {:.15f}", exact);
    std::println("  automatic differentiation  {:.15f}  error {:.1e}", derivative(g<Dual>, x0),
                 std::abs(derivative(g<Dual>, x0) - exact));
    for (double h : {1e-2, 1e-5, 1e-8, 1e-11}) {
        double fd = (g(x0 + h) - g(x0 - h)) / (2 * h);           // central difference
        std::println("  central difference h={:.0e}  {:.15f}  error {:.1e}", h, fd, std::abs(fd - exact));
    }

    // 2. Newton's method with AD derivatives: solve x e^x = 2
    auto f = [](auto t) { using std::exp; return t * exp(t) - 2.0; };
    double r = 1.0;
    for (int it = 1; it <= 8; ++it) {
        Dual fr = f(Dual(r, 1.0));
        r -= fr.value() / fr.deriv();
        std::println("Newton step {}: x = {:.16f}, f = {:.1e}", it, r, f(r));
        if (std::abs(f(r)) < 1e-15) break;
    }

    // 3. gradient of a function of three variables: one forward pass per variable
    auto h = [](auto a, auto b, auto c) { using std::sin; return a * b * c + sin(a) * b * b - c / a; };
    double p[3] = {1.0, 2.0, 3.0};
    double grad[3];
    for (int k = 0; k < 3; ++k) {
        Dual a(p[0], k == 0), b(p[1], k == 1), c(p[2], k == 2);  // seed the k-th variable
        grad[k] = h(a, b, c).deriv();
    }
    std::println("\ngrad h(1, 2, 3) = ({:.6f}, {:.6f}, {:.6f})", grad[0], grad[1], grad[2]);
    std::println("exact:            ({:.6f}, {:.6f}, {:.6f})",
                 2 * 3 + std::cos(1.0) * 4 + 3.0, 1 * 3 + 2 * std::sin(1.0) * 2, 1 * 2 - 1.0);
}
```

**The algebra.** With ε² = 0, (a + bε)(c + dε) = ac + (ad + bc)ε: the ε part follows the product rule automatically, and division follows the quotient rule. For an elementary function, the Taylor expansion f(a + bε) = f(a) + f′(a)bε + (terms in ε², which vanish) gives the chain rule. So any composition of these operations propagates exact derivatives.

**Mixing with doubles.** The constructor `Dual(double value = 0.0, double deriv = 0.0)` is deliberately *not* `explicit`: a plain number converts to a `Dual` with zero derivative, i.e. a constant. Because the arithmetic operators are hidden friends taking `Dual` parameters, both `x * 3.0` and `3.0 * x` work through that conversion; this is the textbook case where an implicit conversion is right, since nothing is lost.

**Comparisons** use only the value (two duals are "equal" when their values are), which is what control flow like `if (x < 0)` inside a differentiated function needs. The ordering is partial because the value is a `double`.

**Generic code.** `g`, `f` and `h` are written once as templates or generic lambdas (`auto` parameters) and work with both `double` and `Dual`. The line `using std::sin, std::exp, std::sqrt;` brings the `double` overloads into scope; for `Dual` arguments, argument-dependent lookup finds our overloads. This "write once, evaluate with different number types" pattern is how real AD libraries (autodiff, CppAD, Ceres's Jet type, Stan's math library) work.

**Results.** The AD derivative agrees with the analytic one to about 10⁻¹⁶. Central differences show the classic trade-off: with h = 10⁻² the truncation error (∝ h²) dominates, about 8 × 10⁻⁴; the best of these results, at h = 10⁻⁵, is still only accurate to about 10⁻⁹; smaller h lets rounding error (∝ ε/h) take over, and with h = 10⁻¹¹ the error is back up to 6 × 10⁻⁶. Newton's method on x eˣ = 2 converges quadratically to x = 0.85260550201372… (the Lambert W function W(2)) in five steps: the residual goes 7 × 10⁻², 8 × 10⁻⁴, 10⁻⁷, 10⁻¹⁵, the number of correct digits doubling each step. The gradient needs one forward pass per input variable; for functions of many inputs, reverse mode (backpropagation, as in PyTorch) computes the whole gradient in one backward pass instead.

**Extensions.** Make `Dual` a template over the scalar type, so that `Dual<Dual<double>>` gives second derivatives (try it: the ε part of the ε part is f″); add `tan`, `atan2`, `tanh` and `abs`; carry a fixed-size array of derivatives (`std::array<double, N>`) to get the whole gradient in one pass; use it to compute the Jacobian for Newton's method on a system of two nonlinear equations.
:::
