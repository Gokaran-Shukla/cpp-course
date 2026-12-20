---
title: Classes and Encapsulation
part: Part I · Foundations
focus: ★★★ Core
time: 9 h
summary: Defining your own types. Structs and aggregates with designated initialisers; member functions and the this pointer; const member functions and why const-correctness matters; class invariants and private data; constructors, member initialiser lists, default member initialisers, delegating constructors and explicit; static members; object layout, alignment and padding (with an interactive widget); splitting a class into header and source; designing a good interface. Project: a Polynomial class (Horner evaluation, arithmetic, derivative, integral, Newton root finding).
---

So far you have used types other people wrote: `std::string`, `std::vector`. A **class** lets you define your own type that is as easy to use as the built-in ones: it bundles data with the operations on it, guarantees that the data always makes sense, and hides details that users shouldn't depend on. Classes are the main tool of C++ for managing complexity, and RAII (Module 7), operator overloading (Module 9) and polymorphism (Module 10) all build on them.

## 6.1 Structs and aggregates

A `struct` groups named values, its **members** (or *data members*, *fields*):

```cpp
#include <cmath>
#include <print>

struct Vec3 {
    double x = 0.0;            // default member initialisers
    double y = 0.0;
    double z = 0.0;
};

double length(const Vec3& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

int main() {
    Vec3 a;                          // 0, 0, 0
    Vec3 b{1.0, 2.0, 2.0};           // aggregate initialisation, in member order
    Vec3 c{.x = 3.0, .z = 4.0};      // designated initialisers (C++20): y keeps its default
    a.y = 5.0;                       // members are accessed with '.'
    std::println("|a| = {}, |b| = {}, |c| = {}", length(a), length(b), length(c));

    Vec3 d = b;                      // copying copies every member
    d.x = 100.0;
    std::println("d.x = {}, but b.x is still {}", d.x, b.x);
}
```

A struct with only public data and no constructors is an **aggregate**: it can be initialised with braces, member by member. Designated initialisers must follow the declaration order but may skip members. Use plain structs for simple bundles of values with no rules connecting them: a 3-D point, the result of a function, a row of a table.

## 6.2 Member functions

Functions can be members too. Inside a member function, the members of the object it was called on are accessible directly by name:

```cpp
#include <cmath>
#include <print>

struct Vec3 {
    double x = 0.0, y = 0.0, z = 0.0;

    double length() const {                     // const: doesn't modify the object
        return std::sqrt(x * x + y * y + z * z);
    }
    double dot(const Vec3& other) const {
        return x * other.x + y * other.y + z * other.z;
    }
    void scale(double factor) {                 // non-const: modifies the object
        x *= factor;
        y *= factor;
        z *= factor;
    }
};

int main() {
    Vec3 v{3.0, 4.0, 12.0};
    std::println("length {}", v.length());
    v.scale(0.5);
    std::println("after scale: {} {} {}", v.x, v.y, v.z);
    std::println("v . (1, 0, 0) = {}", v.dot({1.0, 0.0, 0.0}));
}
```

Every member function receives a hidden parameter **`this`**, a pointer to the object it was called on: `v.scale(0.5)` runs `scale` with `this == &v`, and `x` inside it means `this->x`.

### const member functions

The `const` after the parameter list promises that the function doesn't modify the object (inside it, `this` is a pointer to `const`). It matters because **on a `const` object, or through a `const&`, only `const` member functions can be called**:

```cpp error
#include <print>

struct Counter {
    int count = 0;
    int value() { return count; }               // forgot const
    void increment() { ++count; }
};

void report(const Counter& c) {
    std::println("count = {}", c.value());      // error: value() is not const
}

int main() {
    Counter c;
    c.increment();
    report(c);
}
```

Since parameters are usually passed as `const T&`, a member function that only reads but isn't marked `const` is unusable in most of the program. **Mark every member function that doesn't change the object `const`**; this habit is called *const-correctness*.

:::quiz single
`struct S { int n = 0; int get() const; void set(int); };` and `const S s;`. Which call compiles?
- [x] `s.get()`
- [ ] `s.set(1)`
- [ ] Both
- [ ] Neither, because a const object can't call member functions
> On a `const` object only `const` member functions can be called. `get` is `const`, so it is allowed; `set` might modify `n`, so calling it on a `const S` is a compile-time error.
:::

## 6.3 Invariants and access control

A plain struct can't stop anyone from putting nonsense into it. Many types have rules that their data must always satisfy, called **invariants**: a fraction's denominator is never zero and the fraction is in lowest terms; a date is a real calendar date; a probability lies in [0, 1]; a sorted container is sorted. To guarantee an invariant, make the data **private** and allow changes only through member functions that keep it true:

```cpp
#include <numeric>
#include <print>
#include <stdexcept>

class Fraction {
public:
    Fraction(long long num, long long den) : num_(num), den_(den) {
        if (den_ == 0) throw std::invalid_argument("zero denominator");
        normalise();
    }

    long long numerator() const { return num_; }
    long long denominator() const { return den_; }
    double value() const { return static_cast<double>(num_) / static_cast<double>(den_); }

    Fraction plus(const Fraction& o) const {
        return Fraction(num_ * o.den_ + o.num_ * den_, den_ * o.den_);
    }

private:
    void normalise() {                       // establishes the invariant
        if (den_ < 0) { num_ = -num_; den_ = -den_; }
        long long g = std::gcd(num_, den_);
        if (g != 0) { num_ /= g; den_ /= g; }
    }

    long long num_;                          // invariant: den_ > 0 and gcd(num_, den_) == 1
    long long den_;
};

int main() {
    Fraction a(6, -8);
    std::println("6/-8 = {}/{}", a.numerator(), a.denominator());
    Fraction b = a.plus(Fraction(1, 4));
    std::println("-3/4 + 1/4 = {}/{} = {}", b.numerator(), b.denominator(), b.value());
    // a.den_ = 0;                           // error: den_ is private
}
```

- **`public:`** members can be used by anyone; **`private:`** members only by the class's own member functions (and friends, section 6.7).
- `class` and `struct` are identical except that members of a `class` are private by default, and of a `struct` public. By convention, use `struct` for plain data and `class` when there is an invariant.
- Because only `Fraction`'s own functions can touch `num_` and `den_`, it is enough to check that each of them preserves the invariant. That is the point of **encapsulation**: the correctness argument is local to the class.
- Many code bases mark private members with a trailing underscore (`num_`), so that they can't be confused with parameters or locals.

Note that encapsulation is not about adding a getter and a setter for every member: a `setDenominator(0)` would defeat the whole purpose. Expose operations that make sense for the type.

## 6.4 Constructors

A **constructor** is a member function with the class's name and no return type, run automatically whenever an object is created. Its job is to establish the invariant.

```cpp
#include <print>
#include <stdexcept>
#include <string>

class Account {
public:
    Account() : Account("anonymous", 0.0) {}             // default constructor, delegating

    Account(std::string owner, double balance)
        : owner_(std::move(owner)), balance_(balance) {   // member initialiser list
        if (balance_ < 0.0) throw std::invalid_argument("negative opening balance");
    }

    explicit Account(double balance) : Account("anonymous", balance) {}

    void deposit(double amount) {
        if (amount <= 0.0) throw std::invalid_argument("deposit must be positive");
        balance_ += amount;
    }
    bool withdraw(double amount) {
        if (amount <= 0.0 || amount > balance_) return false;
        balance_ -= amount;
        return true;
    }
    const std::string& owner() const { return owner_; }
    double balance() const { return balance_; }

private:
    std::string owner_;
    double balance_ = 0.0;
    int transactions_ = 0;                                 // default member initialiser
};

int main() {
    Account a;                                 // default constructor
    Account b{"Ada", 100.0};
    Account c{50.0};                           // explicit constructor, called directly: fine
    // Account d = 50.0;                       // error: explicit forbids implicit conversion
    b.deposit(25.0);
    std::println("{}: {}", b.owner(), b.balance());
    std::println("withdraw 500 from {}? {}", c.owner(), c.withdraw(500.0));
    std::println("{} has {}", a.owner(), a.balance());
}
```

Things to know:

- The **member initialiser list** (`: owner_(…), balance_(…)`) initialises members *before* the constructor body runs. Assigning in the body instead would first default-construct each member, then overwrite it, which is slower and impossible for `const` members, references and types without a default constructor. **Always initialise members in the initialiser list or with a default member initialiser.**
- Members are initialised in their **declaration order** in the class, not in the order written in the list; GCC warns (`-Wreorder`) when the two differ.
- A **delegating constructor** calls another constructor of the same class in its initialiser list, avoiding duplicated code.
- If you declare no constructor at all, the compiler provides a default one. As soon as you declare any constructor, it doesn't, so write `Account() = default;` or your own if you want one.
- A constructor with one parameter also defines an **implicit conversion**: without `explicit`, `Account d = 50.0;` and passing `50.0` to a function expecting an `Account` would silently build an account. **Make single-argument constructors `explicit`** unless the conversion is natural (like `std::string` from a C string).
- Taking `std::string owner` by value and `std::move`-ing it into the member is the efficient way to store a parameter (Module 8 explains why).

:::quiz multi
Which statements about constructors are true? (Select all that apply.)
- [x] Members are initialised in the order they are declared in the class
- [ ] Members are initialised in the order they appear in the initialiser list
- [x] A reference member or a `const` member must be initialised in the initialiser list (or by a default member initialiser)
- [x] Declaring any constructor stops the compiler from generating a default constructor
- [ ] `explicit` prevents a constructor from being called at all with braces
> Declaration order always wins (hence `-Wreorder`). References and `const` members can't be assigned in the body, only initialised. Declaring a constructor suppresses the implicit default constructor (write `= default` to get it back). `explicit` only forbids *implicit* conversions such as `Account a = 50.0;`; direct initialisation `Account a{50.0};` is fine.
:::

## 6.5 Static members

A **static** data member belongs to the class, not to any object: there is one copy shared by all objects. A static member function has no `this` and can only use static members.

```cpp
#include <print>

class Particle {
public:
    explicit Particle(double mass) : id_(next_id_++), mass_(mass) { ++alive_; }
    ~Particle() { --alive_; }                          // destructor (Module 7)

    int id() const { return id_; }
    static int alive() { return alive_; }

    static constexpr double electron_mass = 9.1093837015e-31;   // a class constant

private:
    inline static int next_id_ = 1;                   // inline: defined right here (C++17)
    inline static int alive_ = 0;
    int id_;
    double mass_;
};

int main() {
    Particle a(1.0), b(2.0);
    {
        Particle c(Particle::electron_mass);
        std::println("c has id {}, {} alive", c.id(), Particle::alive());
    }
    std::println("{} alive after the block", Particle::alive());
}
```

## 6.6 Object layout

The members of an object are stored in declaration order, but each member must start at an address that is a multiple of its **alignment** (8 for a `double`, 4 for an `int`, 1 for a `char` on x86-64), so the compiler inserts **padding** bytes. The object's size is rounded up to a multiple of its largest alignment so that arrays stay aligned. Try different orders below and press *Reorder*:

:::widget structpad fields=char,double,char,int,short
:::

```cpp
#include <cstddef>
#include <print>

struct Bad  { char a; double b; char c; int d; short e; };
struct Good { double b; int d; short e; char a; char c; };

int main() {
    std::println("Bad:  sizeof {}, alignof {}", sizeof(Bad), alignof(Bad));
    std::println("Good: sizeof {}, alignof {}", sizeof(Good), alignof(Good));
    std::println("offsets in Bad: a {}, b {}, c {}, d {}, e {}",
                 offsetof(Bad, a), offsetof(Bad, b), offsetof(Bad, c), offsetof(Bad, d), offsetof(Bad, e));
}
```

Ordering members from the largest alignment to the smallest minimises padding. It matters when you store millions of objects; a 40 % smaller struct means 40 % less memory traffic. Member functions take no space in the object, and neither do static members. (Virtual functions add one hidden pointer, Module 10.)

## 6.7 Friends, and classes across files

A class can declare a function or another class its **friend**, giving it access to private members. Use it sparingly, typically for operators that must be non-members (Module 9), or tightly coupled helper classes.

In a project, a class is usually split: the **class definition** (with member declarations) goes in a header, and the **member function definitions** go in a `.cpp` file, qualified with `ClassName::`:

```cpp norun
// stopwatch.hpp
#pragma once
#include <chrono>

class Stopwatch {
public:
    void start();
    double elapsed_seconds() const;
private:
    std::chrono::steady_clock::time_point start_{};
};

// stopwatch.cpp
#include "stopwatch.hpp"

void Stopwatch::start() { start_ = std::chrono::steady_clock::now(); }

double Stopwatch::elapsed_seconds() const {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
}
```

Member functions defined *inside* the class body are implicitly `inline`, which allows the definition to appear in a header included by many files. Keep short functions in the class, longer ones in the `.cpp` file. (Templates are the exception: their definitions must normally be visible in the header, Module 11.)

:::exercise A clock-time class
Write a class `TimeOfDay` representing a time on a 24-hour clock with the invariant `0 <= seconds since midnight < 86400`.

- `TimeOfDay(int h, int m, int s)` throws `std::invalid_argument` unless `0 <= h < 24`, `0 <= m < 60`, `0 <= s < 60`.
- `int hours() const`, `int minutes() const`, `int seconds() const`.
- `void advance(long long secs)`: move forward (or backward if negative) by any number of seconds, wrapping around midnight.
- `std::string str() const`: `"HH:MM:SS"` with leading zeros.
- `int seconds_until(const TimeOfDay& later) const`: seconds from this time forward to `later` (in `[0, 86400)`).

Store a single `int` (seconds since midnight) privately.

```cpp starter
#include <stdexcept>
#include <string>

class TimeOfDay {
public:
    TimeOfDay(int h, int m, int s) : t_(h * 3600 + m * 60 + s) {}
    int hours() const { return 0; }
    int minutes() const { return 0; }
    int seconds() const { return 0; }
    void advance(long long secs) { t_ += static_cast<int>(secs); }
    std::string str() const { return ""; }
    int seconds_until(const TimeOfDay& later) const { return later.t_ - t_; }
private:
    int t_;
};
```

```cpp solution
#include <format>
#include <stdexcept>
#include <string>

class TimeOfDay {
public:
    TimeOfDay(int h, int m, int s) {
        if (h < 0 || h >= 24 || m < 0 || m >= 60 || s < 0 || s >= 60)
            throw std::invalid_argument("invalid time of day");
        t_ = h * 3600 + m * 60 + s;
    }
    int hours() const { return t_ / 3600; }
    int minutes() const { return t_ / 60 % 60; }
    int seconds() const { return t_ % 60; }

    void advance(long long secs) {
        long long t = (t_ + secs % day) % day;      // in (-day, day)
        if (t < 0) t += day;                        // C++'s % keeps the sign: fix negatives
        t_ = static_cast<int>(t);
    }
    std::string str() const {
        return std::format("{:02}:{:02}:{:02}", hours(), minutes(), seconds());
    }
    int seconds_until(const TimeOfDay& later) const {
        return ((later.t_ - t_) % day + day) % day;
    }

private:
    static constexpr int day = 86'400;
    int t_ = 0;                                     // invariant: 0 <= t_ < day
};
```

```cpp tests
#include <stdexcept>
int main() {
    TimeOfDay t(9, 5, 7);
    check_eq("hours", t.hours(), 9);
    check_eq("minutes", t.minutes(), 5);
    check_eq("seconds", t.seconds(), 7);
    check_eq("str with leading zeros", t.str(), std::string("09:05:07"));
    t.advance(3600 * 15);
    check_eq("advance past midnight", t.str(), std::string("00:05:07"));
    t.advance(-308);
    check_eq("advance backwards past midnight", t.str(), std::string("23:59:59"));
    t.advance(86'400LL * 1'000'000 + 1);
    check_eq("advance by a million days and a second", t.str(), std::string("00:00:00"));
    TimeOfDay a(23, 0, 0), b(1, 30, 0);
    check_eq("seconds_until across midnight", a.seconds_until(b), 9000);
    check_eq("seconds_until same time", a.seconds_until(a), 0);
    bool threw = false;
    try { TimeOfDay bad(24, 0, 0); } catch (const std::invalid_argument&) { threw = true; }
    check("24:00:00 rejected", threw);
    threw = false;
    try { TimeOfDay bad(12, -1, 0); } catch (const std::invalid_argument&) { threw = true; }
    check("negative minutes rejected", threw);
    return check_done();
}
```

**Line by line.** Storing one number instead of three makes the invariant trivial to state and arithmetic easy; hours, minutes and seconds are *computed* on demand. The constructor validates before establishing `t_`, so an invalid `TimeOfDay` can never exist. In C++, `%` with a negative left operand gives a negative remainder (`-5 % 3 == -2`), so `advance` reduces `secs` first (which also keeps the sum far from overflow for huge arguments) and then adds `day` if the result is negative. `seconds_until` uses the common idiom `((x % m) + m) % m` for a non-negative remainder. The starter's version converts a huge `long long` to `int`, breaking the invariant, which is exactly what a class should make impossible.
:::

:::exercise A running-statistics accumulator
Write a class `RunningStats` that accumulates numbers one at a time and reports their count, mean, variance (sample variance, dividing by n − 1), minimum and maximum, **without storing the numbers**. Use **Welford's algorithm**, which is numerically stable: keep `n`, `mean` and `m2` (the sum of squared deviations), and for each new `x`:

`n += 1;  delta = x − mean;  mean += delta / n;  m2 += delta · (x − mean)`

Members: `void add(double x)`, `long long count() const`, `double mean() const`, `double variance() const` (0 if n < 2), `double min() const`, `double max() const` (both 0 if empty), and `void merge(const RunningStats& other)`, which combines two accumulators as if all values had been added to one (Chan's formula: with `d = other.mean − mean` and `n = n_a + n_b`: `mean = mean_a + d·n_b/n`, `m2 = m2_a + m2_b + d²·n_a·n_b/n`).

```cpp starter
class RunningStats {
public:
    void add(double x) { ++n_; sum_ += x; sum2_ += x * x; }
    long long count() const { return n_; }
    double mean() const { return sum_ / n_; }
    double variance() const { return (sum2_ - sum_ * sum_ / n_) / (n_ - 1); }
    double min() const { return 0.0; }
    double max() const { return 0.0; }
    void merge(const RunningStats& other) {}
private:
    long long n_ = 0;
    double sum_ = 0.0, sum2_ = 0.0;
};
```

```cpp solution
#include <algorithm>

class RunningStats {
public:
    void add(double x) {
        ++n_;
        double delta = x - mean_;
        mean_ += delta / static_cast<double>(n_);
        m2_ += delta * (x - mean_);
        min_ = (n_ == 1) ? x : std::min(min_, x);
        max_ = (n_ == 1) ? x : std::max(max_, x);
    }
    long long count() const { return n_; }
    double mean() const { return mean_; }
    double variance() const { return n_ < 2 ? 0.0 : m2_ / static_cast<double>(n_ - 1); }
    double min() const { return min_; }
    double max() const { return max_; }

    void merge(const RunningStats& o) {
        if (o.n_ == 0) return;
        if (n_ == 0) { *this = o; return; }
        double na = static_cast<double>(n_), nb = static_cast<double>(o.n_), n = na + nb;
        double d = o.mean_ - mean_;
        mean_ += d * nb / n;
        m2_ += o.m2_ + d * d * na * nb / n;
        n_ += o.n_;
        min_ = std::min(min_, o.min_);
        max_ = std::max(max_, o.max_);
    }

private:
    long long n_ = 0;
    double mean_ = 0.0, m2_ = 0.0, min_ = 0.0, max_ = 0.0;
};
```

```cpp tests
int main() {
    RunningStats s;
    check_close("empty mean", s.mean(), 0.0, 0.0);
    check_close("empty variance", s.variance(), 0.0, 0.0);
    for (double x : {2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0}) s.add(x);
    check_eq("count", s.count(), 8LL);
    check_close("mean", s.mean(), 5.0, 1e-12);
    check_close("sample variance", s.variance(), 32.0 / 7.0, 1e-12);
    check_close("min", s.min(), 2.0, 0.0);
    check_close("max", s.max(), 9.0, 0.0);
    RunningStats neg;
    neg.add(-3.0); neg.add(-1.0);
    check_close("max of negatives", neg.max(), -1.0, 0.0);

    // values with a huge offset: the naive sum-of-squares formula loses everything
    RunningStats big;
    for (double x : {1e9 + 4, 1e9 + 7, 1e9 + 13, 1e9 + 16}) big.add(x);
    check_close("stable variance with offset 1e9", big.variance(), 30.0, 1e-6);

    RunningStats a, b, all;
    for (int i = 1; i <= 10; ++i) { a.add(i); all.add(i); }
    for (int i = 100; i <= 105; ++i) { b.add(i); all.add(i); }
    a.merge(b);
    check_eq("merged count", a.count(), all.count());
    check_close("merged mean", a.mean(), all.mean(), 1e-10);
    check_close("merged variance", a.variance(), all.variance(), 1e-9);
    check_close("merged max", a.max(), 105.0, 0.0);
    RunningStats empty;
    empty.merge(b);
    check_close("merge into empty", empty.mean(), b.mean(), 0.0);
    return check_done();
}
```

**Line by line.** The starter uses the textbook formula Σx² − (Σx)²/n, which subtracts two nearly equal huge numbers: with values near 10⁹, Σx² ≈ 4 × 10¹⁸ and the difference, 90, is far below the 10³ rounding error of numbers that size, so the result is garbage (it also divides by zero when empty). Welford's update works with deviations from the running mean, which stay small, and is accurate to near machine precision. The min/max special case for the first value avoids starting from 0, which is wrong for all-negative data. `merge` (Chan et al.'s parallel formula) is what makes the class useful for parallel computing: each thread accumulates its own statistics and the results are merged at the end (Module 23). `*this = o;` copies the whole object when this one is empty.
:::

## Challenge questions

**1.** Why is it a design smell for a class to have a public getter *and* setter for every private member?

:::answer Answer
Then the class has no invariant that it actually protects: any caller can put the data into any state, just as with a public struct, while the code becomes longer and the representation is still effectively public (changing it breaks every caller of the getters and setters). Either the data really is free-form, in which case a plain `struct` with public members is more honest, or there are rules, in which case the interface should offer *meaningful operations* that preserve them (`deposit`, `advance`, `add`) rather than raw access.
:::

**2.** A class has members `std::vector<double> data_; std::size_t n_;` declared in that order, and the constructor is `Grid(std::size_t n) : n_(n), data_(n_ * n_) {}`. What goes wrong?

:::answer Answer
Members are initialised in declaration order, so `data_` is initialised first, using `n_` *before* `n_` has been initialised: an uninitialised read, undefined behaviour (the vector might get a random huge size or none). The initialiser list's order doesn't matter, and GCC warns with `-Wreorder` (part of `-Wall`). Fixes: declare `n_` before `data_`, or better, initialise `data_(n * n)` from the parameter, not from the other member.
:::

**3.** When should a function be a member function, and when a free (non-member) function? Consider `length(Vec3)`, `Fraction::plus` and a function that prints a `Fraction`.

:::answer Answer
A guideline (Scott Meyers, the C++ Core Guidelines): make a function a member only if it needs access to private data or must be a member (constructors, assignment, `operator[]`, virtual functions). Everything that can be written using the public interface is better as a free function in the same namespace: it reduces the code that can break the invariant, and free functions are found by argument-dependent lookup anyway. So `length(const Vec3&)` for a struct with public data is naturally free; `plus` could be a free function `operator+` (Module 9) implemented with public accessors or as a friend; printing uses only the public accessors, so it should be free.
:::

## Module project: a Polynomial class

**Goal.** Write a class `Polynomial` with real coefficients, stored lowest degree first (`c[0] + c[1]x + c[2]x² + …`), with the invariant that there are no trailing zero coefficients (the zero polynomial has an empty vector). Provide:

- construction from a list of coefficients, `degree()` (−1 for zero), `coefficient(k)`;
- evaluation by **Horner's scheme**, `derivative()`, `integral(c0)` (with constant term `c0`);
- `plus`, `times` (as `const` member functions returning new polynomials);
- a member function `str()` producing readable text such as `2x^3 - x + 0.5`;
- `newton_root(x0)`: Newton's method from `x0`, returning the root, or throwing if it doesn't converge in 100 iterations.

Test it on Legendre polynomials: build P₀ … P₅ with the recurrence (n+1)Pₙ₊₁ = (2n+1)x Pₙ − n Pₙ₋₁, and find all roots of P₅ (they are the nodes of 5-point Gauss–Legendre quadrature).

:::answer Full solution with line-by-line explanation
```cpp
#include <cmath>
#include <format>
#include <initializer_list>
#include <print>
#include <stdexcept>
#include <string>
#include <vector>

class Polynomial {
public:
    Polynomial() = default;                                    // the zero polynomial
    Polynomial(std::initializer_list<double> coeffs) : c_(coeffs) { trim(); }
    explicit Polynomial(std::vector<double> coeffs) : c_(std::move(coeffs)) { trim(); }

    int degree() const { return static_cast<int>(c_.size()) - 1; }
    double coefficient(int k) const {
        return (k >= 0 && k < static_cast<int>(c_.size())) ? c_[k] : 0.0;
    }

    double operator()(double x) const {                       // evaluation: p(x)
        double result = 0.0;
        for (auto it = c_.rbegin(); it != c_.rend(); ++it) result = result * x + *it;   // Horner
        return result;
    }

    Polynomial derivative() const {
        std::vector<double> d;
        for (std::size_t k = 1; k < c_.size(); ++k) d.push_back(static_cast<double>(k) * c_[k]);
        return Polynomial(std::move(d));
    }

    Polynomial integral(double c0 = 0.0) const {
        std::vector<double> r{c0};
        for (std::size_t k = 0; k < c_.size(); ++k) r.push_back(c_[k] / static_cast<double>(k + 1));
        return Polynomial(std::move(r));
    }

    Polynomial plus(const Polynomial& o) const {
        std::vector<double> r(std::max(c_.size(), o.c_.size()), 0.0);
        for (std::size_t k = 0; k < c_.size(); ++k) r[k] += c_[k];
        for (std::size_t k = 0; k < o.c_.size(); ++k) r[k] += o.c_[k];
        return Polynomial(std::move(r));
    }

    Polynomial times(const Polynomial& o) const {
        if (c_.empty() || o.c_.empty()) return {};
        std::vector<double> r(c_.size() + o.c_.size() - 1, 0.0);
        for (std::size_t i = 0; i < c_.size(); ++i)
            for (std::size_t j = 0; j < o.c_.size(); ++j) r[i + j] += c_[i] * o.c_[j];
        return Polynomial(std::move(r));
    }

    Polynomial scaled(double s) const {
        std::vector<double> r = c_;
        for (double& x : r) x *= s;
        return Polynomial(std::move(r));
    }

    std::string str() const {
        if (c_.empty()) return "0";
        std::string out;
        for (int k = degree(); k >= 0; --k) {
            double a = c_[k];
            if (a == 0.0) continue;
            if (out.empty()) out += (a < 0 ? "-" : "");
            else out += (a < 0 ? " - " : " + ");
            double m = std::abs(a);
            if (m != 1.0 || k == 0) out += std::format("{:g}", m);
            if (k >= 1) out += "x";
            if (k >= 2) out += std::format("^{}", k);
        }
        return out;
    }

    double newton_root(double x0, double tol = 1e-14) const {
        Polynomial d = derivative();
        double x = x0;
        for (int iter = 0; iter < 100; ++iter) {
            double fx = (*this)(x), dfx = d(x);
            if (dfx == 0.0) break;
            double step = fx / dfx;
            x -= step;
            if (std::abs(step) <= tol * std::max(1.0, std::abs(x))) return x;
        }
        throw std::runtime_error(std::format("Newton did not converge from x0 = {}", x0));
    }

private:
    void trim() {                                             // restore the invariant
        while (!c_.empty() && c_.back() == 0.0) c_.pop_back();
    }
    std::vector<double> c_;                                   // invariant: no trailing zeros
};

int main() {
    Polynomial p{-1.0, 0.0, 0.0, 2.0};                        // 2x^3 - 1
    Polynomial q{0.5, -1.0};                                  // -x + 0.5
    std::println("p = {}   (degree {})", p.str(), p.degree());
    std::println("q = {}", q.str());
    std::println("p + q = {}", p.plus(q).str());
    std::println("p * q = {}", p.times(q).str());
    std::println("p' = {},  integral of p = {}", p.derivative().str(), p.integral().str());
    std::println("p(2) = {},  root of p: {:.15f} (exact {:.15f})", p(2.0), p.newton_root(1.0), std::cbrt(0.5));
    std::println("p + (-p) = {} (degree {})", p.plus(p.scaled(-1)).str(), p.plus(p.scaled(-1)).degree());

    // Legendre polynomials: (n+1) P_{n+1} = (2n+1) x P_n - n P_{n-1}
    std::vector<Polynomial> P{Polynomial{1.0}, Polynomial{0.0, 1.0}};
    const Polynomial x{0.0, 1.0};
    for (int n = 1; n < 5; ++n) {
        Polynomial next = x.times(P[n]).scaled(2 * n + 1).plus(P[n - 1].scaled(-n)).scaled(1.0 / (n + 1));
        P.push_back(next);
    }
    for (int n = 0; n <= 5; ++n) std::println("P{} = {}", n, P[n].str());

    std::println("roots of P5 (Gauss-Legendre nodes):");
    for (int k = 1; k <= 5; ++k) {
        double guess = std::cos(3.141592653589793 * (k - 0.25) / (5 + 0.5));  // a classical starting guess
        std::println("  {:+.15f}", P[5].newton_root(guess));
    }
    std::println("integral of P2*P3 over [-1, 1] = {:.2e} (orthogonality)",
                 [&] { auto I = P[2].times(P[3]).integral(); return I(1.0) - I(-1.0); }());
}
```

**The invariant.** Every constructor and every operation that creates a polynomial goes through `trim()`, which removes trailing zeros. So `degree()` is always correct: adding `p` and `-p` gives an empty coefficient vector, degree −1, printed as `0`. Operations return *new* polynomials and are `const`, so a `Polynomial` is never left in an intermediate state.

**Construction.** An `std::initializer_list<double>` constructor allows `Polynomial p{-1.0, 0.0, 0.0, 2.0};`. The `std::vector` constructor is `explicit`, so a vector doesn't silently turn into a polynomial; it takes its argument by value and moves it into the member, so passing a temporary vector costs no copy.

**Horner's scheme** evaluates a₀ + a₁x + … + aₙxⁿ as (…((aₙx + aₙ₋₁)x + aₙ₋₂)…)x + a₀: n multiplications and n additions, with no powers, and better rounding behaviour than summing powers. It walks the coefficients from the highest degree using reverse iterators. It is written as `operator()`, so a polynomial can be called like a function, `p(2.0)`; Module 9 covers operator overloading properly.

**Newton's method** iterates x ← x − p(x)/p′(x). Near a simple root, the number of correct digits doubles every step, so convergence takes a handful of iterations. The relative step test stops when the update falls below about 10⁻¹⁴; a zero derivative or 100 iterations without convergence throws.

**Legendre polynomials.** The three-term recurrence builds P₅ = (63x⁵ − 70x³ + 15x)/8 = 7.875x⁵ − 8.75x³ + 1.875x. The starting guesses cos(π(k − ¼)/(n + ½)) are so close to the true roots that Newton converges in about three steps. The roots, ±0.906179845938664, ±0.538469310105683 and 0, are the Gauss–Legendre nodes. The last line checks the orthogonality ∫₋₁¹ P₂P₃ dx = 0 with the exact `integral()`; the immediately invoked lambda `[&] { … }()` computes a value in place (Module 17).

**Extensions.** Polynomial division with remainder; all roots via deflation (divide out each root found); Gauss–Legendre weights wₖ = 2 / ((1 − xₖ²) P′ₙ(xₖ)²) and a quadrature function; Chebyshev polynomials with their own recurrence; replace `plus` and `times` with `+` and `*` after Module 9.
:::
