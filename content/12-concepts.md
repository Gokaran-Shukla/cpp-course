---
title: Concepts
part: Part II · Core Modern C++
focus: ★★★ Core
time: 7 h
summary: Stating what a template requires. Why unconstrained templates give terrible errors and accept the wrong types; requires clauses and the standard concepts (integral, floating_point, same_as, convertible_to, derived_from, totally_ordered, regular, invocable, predicate, and the iterator and range concepts); writing your own concepts with requires expressions (simple, type, compound and nested requirements); constrained auto; overloading on concepts and subsumption; constraining class templates and individual members; concepts as compile-time interfaces compared with virtual functions. Project: a generic ODE solver library (RK4 and adaptive RK45) constrained by a VectorSpace concept, used with double, std::array states, a Vec3 type and dual numbers.
---

A template only says "any type `T`"; the real requirements are hidden in its body. Call it with an unsuitable type and you get an error from deep inside its implementation, often hundreds of lines long; worse, some unsuitable types compile and silently do the wrong thing. **Concepts** (C++20) let a template state its requirements in its signature: "`T` must be a floating-point type", "`F` must be callable with a `double` and return something convertible to `double`", "`R` must be a random-access range". The compiler checks them at the call site, gives short, precise errors, and can choose between overloads based on them. Concepts are compile-time interfaces: they make generic code as clear as object-oriented code, with no run-time cost.

## 12.1 The problem

```cpp error
#include <print>
#include <string>

template <typename T>
T average(const T& a, const T& b) {
    return (a + b) / 2;
}

int main() {
    std::println("{}", average(3, 4));                            // 3: integer division, silently
    std::println("{}", average(std::string("ab"), std::string("cd")));   // error deep inside the body
}
```

Two problems: `average(3, 4)` compiles and gives 3, probably not what was intended; and the string call fails with an error about `operator/` inside `average`, not about the call. With a concept:

```cpp error
#include <concepts>
#include <print>
#include <string>

template <std::floating_point T>
T average(const T& a, const T& b) {
    return (a + b) / 2;
}

int main() {
    std::println("{}", average(3.0, 4.0));                        // fine: 3.5
    std::println("{}", average(3, 4));                            // error: int doesn't satisfy floating_point
}
```

The error now says, at the call, that the constraint `std::floating_point<int>` is not satisfied.

## 12.2 Four ways to write a constraint

```cpp
#include <concepts>
#include <print>

// 1. a concept in place of 'typename'
template <std::integral T>
T gcd1(T a, T b) { while (b != 0) { T t = a % b; a = b; b = t; } return a; }

// 2. a requires clause after the template parameter list
template <typename T>
    requires std::integral<T>
T gcd2(T a, T b) { return b == 0 ? a : gcd2(b, a % b); }

// 3. a trailing requires clause (useful when the constraint mentions the parameters)
template <typename T>
T gcd3(T a, T b) requires std::integral<T> { return b == 0 ? a : gcd3(b, a % b); }

// 4. constrained auto (abbreviated template)
auto gcd4(std::integral auto a, std::integral auto b) { while (b != 0) { auto t = a % b; a = b; b = t; } return a; }

int main() {
    std::println("{} {} {} {}", gcd1(84, 36), gcd2(84L, 36L), gcd3(84u, 36u), gcd4(84, 36));
}
```

All four mean the same for a single parameter. Requires clauses can combine constraints with `&&` and `||`: `requires std::integral<T> && (sizeof(T) >= 4)`.

## 12.3 The standard concepts

The headers `<concepts>`, `<iterator>` and `<ranges>` define the concepts used by the standard library. The most useful:

| Concept | Satisfied when |
|---|---|
| `std::integral<T>`, `std::signed_integral<T>`, `std::floating_point<T>` | `T` is that kind of built-in arithmetic type |
| `std::same_as<T, U>` | `T` and `U` are the same type |
| `std::convertible_to<From, To>` | `From` converts implicitly to `To` |
| `std::derived_from<D, B>` | `D` is publicly derived from `B` |
| `std::equality_comparable<T>`, `std::totally_ordered<T>` | `==`/`!=`, or all six comparisons, are valid |
| `std::copyable<T>`, `std::movable<T>`, `std::regular<T>` | copy/move semantics; regular = default-constructible, copyable and equality-comparable (behaves like `int`) |
| `std::invocable<F, Args...>` | `F` can be called with `Args...` |
| `std::predicate<F, Args...>` | `F` is invocable and returns something usable as `bool` |
| `std::ranges::range<R>`, `random_access_range<R>`, `contiguous_range<R>` | `R` can be iterated (with `begin`/`end`), with the given iterator strength |

```cpp
#include <concepts>
#include <list>
#include <print>
#include <ranges>
#include <string>
#include <vector>

int main() {
    std::println("int is integral: {}", std::integral<int>);
    std::println("double is totally ordered: {}", std::totally_ordered<double>);
    std::println("string is regular: {}", std::regular<std::string>);
    std::println("vector<int> is a random-access range: {}", std::ranges::random_access_range<std::vector<int>>);
    std::println("list<int> is a random-access range: {}", std::ranges::random_access_range<std::list<int>>);
    auto is_even = [](int x) { return x % 2 == 0; };
    std::println("is_even is a predicate on int: {}", std::predicate<decltype(is_even), int>);
}
```

A concept applied to arguments is a compile-time `bool` expression, so it can be printed, used in `static_assert` and in `if constexpr`.

## 12.4 Writing your own concepts

A concept is a named compile-time predicate on types. Most are built from a **requires expression**, which lists operations that must be valid:

```cpp
#include <concepts>
#include <cstddef>
#include <print>
#include <string>
#include <vector>

template <typename T>
concept Addable = requires(T a, T b) {
    a + b;                                          // simple requirement: the expression must compile
};

template <typename C>
concept Container = requires(C c, const C& cc) {
    typename C::value_type;                         // type requirement: the nested type must exist
    { cc.size() } -> std::convertible_to<std::size_t>;   // compound: valid, and the result type satisfies a concept
    { c.begin() };
    { c.end() };
};

template <typename T>
concept Shape = requires(const T& s) {
    { s.area() } -> std::convertible_to<double>;
    { s.perimeter() } -> std::convertible_to<double>;
};

template <typename T>
concept SmallTrivial = std::is_trivially_copyable_v<T> && requires {
    requires sizeof(T) <= 16;                       // nested requirement: a boolean condition
};

struct Square {
    double side;
    double area() const { return side * side; }
    double perimeter() const { return 4 * side; }
};
struct Point { double x, y; };

double compactness(const Shape auto& s) {          // 1 for a circle, smaller for anything else
    double p = s.perimeter();
    return 4 * 3.141592653589793 * s.area() / (p * p);
}

int main() {
    std::println("Addable<std::string>: {}, Addable<Point>: {}", Addable<std::string>, Addable<Point>);
    std::println("Container<std::vector<int>>: {}, Container<int>: {}", Container<std::vector<int>>, Container<int>);
    std::println("Shape<Square>: {}, Shape<Point>: {}", Shape<Square>, Shape<Point>);
    std::println("SmallTrivial<Point>: {}, SmallTrivial<std::string>: {}", SmallTrivial<Point>, SmallTrivial<std::string>);
    std::println("compactness of a square: {:.4f}", compactness(Square{2.0}));
}
```

The four kinds of requirement:

1. **Simple:** `a + b;` must be a valid expression (it is never evaluated).
2. **Type:** `typename C::value_type;` must name a type.
3. **Compound:** `{ expr } -> concept;` must be valid, and its type must satisfy the concept (`std::same_as<int>`, `std::convertible_to<double>`). Add `noexcept` after the braces to require that the expression can't throw.
4. **Nested:** `requires condition;` must be true.

Notice that `Square` satisfies `Shape` without inheriting from anything: concepts are **structural**, like duck typing checked at compile time. A type models a concept simply by having the right operations.

:::quiz single
Given `template <typename T> concept C = requires(T x) { x.size(); };`, which type satisfies `C`?
- [ ] `int`
- [x] `std::string`
- [ ] `const char*`
- [ ] `double[4]`
> The requires expression checks that `x.size()` is a valid expression for a value of type `T`. `std::string` has a `size()` member; `int`, pointers and built-in arrays have no members at all (a built-in array's size is available through `std::size(a)`, a free function, which this concept doesn't test).
:::

## 12.5 Overloading on concepts

When several constrained overloads match, the compiler prefers the **more constrained** one, if one constraint *subsumes* the other (it includes it, via named concepts combined with `&&`). This replaces old tricks like tag dispatch and `std::enable_if`:

```cpp
#include <concepts>
#include <iterator>
#include <list>
#include <print>
#include <vector>

template <std::input_iterator It>
void advance_by(It& it, int n) {
    std::println("  input iterator: {} single steps", n);
    while (n-- > 0) ++it;
}

template <std::random_access_iterator It>        // random_access_iterator subsumes input_iterator
void advance_by(It& it, int n) {
    std::println("  random-access iterator: one jump");
    it += n;
}

template <typename T> concept Number = std::integral<T> || std::floating_point<T>;

void show(const auto&) { std::println("something"); }
void show(const Number auto& x) { std::println("a number: {}", x); }
void show(const std::integral auto& x) { std::println("an integer: {}", x); }   // more specific? see below

int main() {
    std::vector<int> v{1, 2, 3, 4, 5};
    std::list<int> l{1, 2, 3, 4, 5};
    auto vi = v.begin();
    auto li = l.begin();
    advance_by(vi, 3);
    advance_by(li, 3);
    std::println("{} {}", *vi, *li);

    show(2.5);
    show("text");
    show(7);         // integral is part of Number's disjunction, so it subsumes: the integer overload wins
}
```

Subsumption only works through **named concepts**: two requires clauses that happen to contain the same expression written out twice are not recognised as related, and the call is ambiguous. Build concepts from other concepts.

## 12.6 Constraining class templates and members

```cpp
#include <concepts>
#include <print>
#include <vector>

template <std::floating_point T>
class Histogram {
public:
    Histogram(T lo, T hi, int bins) : lo_(lo), hi_(hi), counts_(bins, 0) {}
    void add(T x) {
        if (x < lo_ || x >= hi_) return;
        auto b = static_cast<std::size_t>((x - lo_) / (hi_ - lo_) * counts_.size());
        ++counts_[b];
    }
    template <std::ranges::input_range R>
        requires std::convertible_to<std::ranges::range_value_t<R>, T>
    void add_all(const R& values) { for (const auto& x : values) add(static_cast<T>(x)); }

    const std::vector<long>& counts() const { return counts_; }
private:
    T lo_, hi_;
    std::vector<long> counts_;
};

int main() {
    Histogram<double> h(0.0, 1.0, 4);
    h.add_all(std::vector<float>{0.1f, 0.3f, 0.35f, 0.9f, 0.95f, 0.99f});
    for (long c : h.counts()) std::print("{} ", c);
    std::println("");
    // Histogram<int> bad(0, 10, 5);      // error: int doesn't satisfy floating_point
}
```

A member function can also have its own `requires` clause using the class's parameters, so that it exists only for some instantiations, as `identity()` did for square matrices in Module 11.

## 12.7 Concepts versus virtual functions

Both express an interface. The difference is when the choice is made:

| | Virtual functions (Module 10) | Concepts and templates |
|---|---|---|
| Dispatch | at run time, through the vtable | at compile time; calls are direct and can be inlined |
| Types must | inherit from the base class | just have the operations (structural) |
| Heterogeneous collections | yes: `vector<unique_ptr<Base>>` | no: each instantiation is a separate type (use `variant` or type erasure) |
| Code size | one copy of the code | one copy per type |
| Errors | at the call site, simple | at the call site, with concepts; awful without them |

Numerical libraries use concepts and templates (zero overhead in inner loops); plug-in systems and GUIs use virtual functions. **Type erasure** (`std::function`, `std::any`, `std::move_only_function`) combines them: a template constructor accepts any type that models a concept and stores it behind an internal virtual interface.

:::quiz single
`template <std::integral T> void g(T);` and `template <typename T> void g(T);` are both declared. Which one does `g(3.5)` call, and which does `g(7)` call?
- [ ] The unconstrained one for both
- [x] `g(3.5)` calls the unconstrained one; `g(7)` calls the `std::integral` one
- [ ] `g(7)` is ambiguous
- [ ] `g(3.5)` doesn't compile
> For `3.5`, only the unconstrained template is viable. For `7`, both are viable with identical conversions, and the constrained one is more specialised (its constraint subsumes the absence of a constraint), so it wins. This is how concepts replace `enable_if` tricks for selecting overloads.
:::

:::exercise Writing concepts
Define three concepts and two constrained functions:

- `Arithmetic<T>`: `T` is an integral or floating-point type (built from the standard concepts).
- `Sized<T>`: `t.size()` is valid for a `const T&` and its result converts to `std::size_t`.
- `Indexable<T>`: `Sized<T>`, and for a `const T& t` and `std::size_t i`, `t[i]` is valid.
- `double mean(const Indexable auto& xs)`: the mean of the elements (`0.0` if empty), requiring that the elements convert to `double`.
- `auto clamp_to(Arithmetic auto x, Arithmetic auto lo, Arithmetic auto hi)`: clamp after converting all three to their common type (`std::common_type_t`).

```cpp starter
#include <concepts>
#include <cstddef>

template <typename T> concept Arithmetic = true;
template <typename T> concept Sized = true;
template <typename T> concept Indexable = true;

double mean(const auto& xs) { return 0.0; }
auto clamp_to(auto x, auto lo, auto hi) { return x; }
```

```cpp solution
#include <concepts>
#include <cstddef>
#include <type_traits>

template <typename T>
concept Arithmetic = std::integral<T> || std::floating_point<T>;

template <typename T>
concept Sized = requires(const T& t) {
    { t.size() } -> std::convertible_to<std::size_t>;
};

template <typename T>
concept Indexable = Sized<T> && requires(const T& t, std::size_t i) {
    t[i];
};

template <Indexable C>
    requires requires(const C& c) { { c[0] } -> std::convertible_to<double>; }
double mean(const C& xs) {
    if (xs.size() == 0) return 0.0;
    double s = 0.0;
    for (std::size_t i = 0; i < xs.size(); ++i) s += static_cast<double>(xs[i]);
    return s / static_cast<double>(xs.size());
}

auto clamp_to(Arithmetic auto x, Arithmetic auto lo, Arithmetic auto hi) {
    using C = std::common_type_t<decltype(x), decltype(lo), decltype(hi)>;
    C v = static_cast<C>(x), l = static_cast<C>(lo), h = static_cast<C>(hi);
    return v < l ? l : (h < v ? h : v);
}
```

```cpp tests
#include <array>
#include <list>
#include <string>
#include <type_traits>
#include <vector>
int main() {
    check("int is Arithmetic", Arithmetic<int>);
    check("double is Arithmetic", Arithmetic<double>);
    check("string is not Arithmetic", !Arithmetic<std::string>);
    check("bool is Arithmetic (it is integral)", Arithmetic<bool>);
    check("vector is Sized", Sized<std::vector<int>>);
    check("int is not Sized", !Sized<int>);
    check("list is Sized but not Indexable", Sized<std::list<int>> && !Indexable<std::list<int>>);
    check("array is Indexable", Indexable<std::array<double, 3>>);
    check("string is Indexable", Indexable<std::string>);
    check_close("mean of vector<int>", mean(std::vector<int>{1, 2, 3, 4}), 2.5, 1e-12);
    check_close("mean of array<float>", mean(std::array<float, 2>{0.5f, 1.5f}), 1.0, 1e-12);
    check_close("mean of empty", mean(std::vector<double>{}), 0.0, 0.0);
    check_close("clamp mixed types", clamp_to(5, 0.5, 2.5), 2.5, 0.0);
    check("clamp returns the common type", std::is_same_v<decltype(clamp_to(1, 2L, 3)), long>);
    check_eq("clamp ints", clamp_to(-3, 0, 10), 0);
    return check_done();
}
```

**Line by line.** `Arithmetic` combines two standard concepts with `||`; `bool` counts because it is an integral type (a design decision some libraries reject explicitly with `!std::same_as<T, bool>`). `Sized` uses a compound requirement, so a `size()` returning something unrelated wouldn't satisfy it. `Indexable` reuses `Sized` with `&&`, which also makes it subsume `Sized` for overloading. `mean` adds a second constraint with the `requires requires` form: a requires clause whose condition is a requires expression, checking that elements convert to `double` (so `mean(std::vector<std::string>{})` is rejected at the call). `std::list` isn't `Indexable`, so passing one to `mean` gives a clear "constraints not satisfied" error. `clamp_to` converts all three arguments to their common type, so `clamp_to(5, 0.5, 2.5)` works in `double`, while the starter returned `x` unchanged with its own type.
:::

:::exercise Overloading by concept
Write `std::string describe(const auto& x)` with **constrained overloads** so that:

- a type that is `std::integral` (other than `bool`) gives `"integer"`;
- `bool` gives `"boolean"`;
- `std::floating_point` gives `"floating"`;
- anything convertible to `std::string_view` gives `"text"`;
- a `std::ranges::range` (that isn't text) gives `"range of N"` where N is the number of elements (use `std::ranges::distance`);
- anything else gives `"other"`.

Use named concepts and subsumption where overloads overlap; no `if constexpr`.

```cpp starter
#include <string>

std::string describe(const auto& x) {
    return "other";
}
```

```cpp solution
#include <concepts>
#include <format>
#include <ranges>
#include <string>
#include <string_view>

template <typename T> concept Boolean = std::same_as<T, bool>;
template <typename T> concept Integer = std::integral<T> && !Boolean<T>;
template <typename T> concept Text = std::convertible_to<const T&, std::string_view>;
template <typename T> concept NonTextRange = std::ranges::range<const T> && !Text<T>;

std::string describe(const auto&) { return "other"; }
std::string describe(const Boolean auto&) { return "boolean"; }
std::string describe(const Integer auto&) { return "integer"; }
std::string describe(const std::floating_point auto&) { return "floating"; }
std::string describe(const Text auto&) { return "text"; }
std::string describe(const NonTextRange auto& r) { return std::format("range of {}", std::ranges::distance(r)); }
```

```cpp tests
#include <list>
#include <map>
#include <string>
#include <vector>
struct Opaque {};
int main() {
    check_eq("int", describe(42), std::string("integer"));
    check_eq("unsigned char", describe(static_cast<unsigned char>(7)), std::string("integer"));
    check_eq("bool", describe(true), std::string("boolean"));
    check_eq("double", describe(2.5), std::string("floating"));
    check_eq("C string", describe("hello"), std::string("text"));
    check_eq("std::string", describe(std::string("hi")), std::string("text"));
    check_eq("vector", describe(std::vector<int>{1, 2, 3}), std::string("range of 3"));
    check_eq("list", describe(std::list<double>{1.0}), std::string("range of 1"));
    check_eq("map", describe(std::map<int, int>{{1, 2}, {3, 4}}), std::string("range of 2"));
    check_eq("struct", describe(Opaque{}), std::string("other"));
    return check_done();
}
```

**Line by line.** The unconstrained overload is the fallback: any constrained overload that is satisfied is a better match, so it wins. The tricky overlaps are made disjoint or ordered with named concepts: `bool` is integral, so `Integer` excludes it explicitly, and string types are ranges, so `NonTextRange` excludes `Text`. Without those exclusions, `describe(true)` would be ambiguous between `Boolean` and `std::integral` (neither subsumes the other), and `describe(std::string(...))` ambiguous between text and range. A C string literal (`const char[6]`) is also a range, which `NonTextRange` correctly excludes because it converts to `std::string_view`. `std::ranges::distance` counts elements for any range, by subtraction for random-access ones and by walking for lists and maps.
:::

## Challenge questions

**1.** A concept says `requires(T a) { a < a; }`. A type satisfies it, but sorting such objects still crashes. What can't a concept check?

:::answer Answer
Concepts check **syntax** (which expressions compile and their types), not **semantics**. A requires expression can't verify that `<` is a strict weak ordering, that `+` is associative, that `==` agrees with `<`, or that a function has no side effects. The standard concepts document *semantic requirements* (e.g. `std::totally_ordered` requires that the comparisons actually form a total order), but satisfying them is the programmer's responsibility: the compiler only checks the syntactic part. Violating the semantic part, such as a `<` that isn't an ordering, makes the program ill-formed with no diagnostic, which in practice means undefined behaviour.
:::

**2.** Before C++20, constraints were written with `std::enable_if` (SFINAE). Why are concepts better?

:::answer Answer
`enable_if` relies on *substitution failure is not an error*: a template whose signature fails to form for some type silently drops out of overload resolution. It works, but it is hard to write and read (constraints hidden in a defaulted template parameter or return type), it can't express ordering between overloads (no subsumption, so overlapping constraints are ambiguous and need manual exclusions), and when nothing matches, the error message lists every candidate with cryptic substitution failures. Concepts put named, readable requirements in the signature, support subsumption, produce errors that name the unsatisfied concept, and can constrain non-template members of class templates.
:::

**3.** Why does the standard library define `std::ranges::sort` with concepts in addition to the old `std::sort`?

:::answer Answer
The old `std::sort(first, last)` has implicit requirements on its iterators, and violations (like passing `std::list` iterators) produce long errors from inside the algorithm. `std::ranges::sort(r)` is constrained (`std::random_access_range<R>`, `std::sortable<iterator_t<R>, Comp, Proj>`), so misuse is diagnosed at the call with a readable message. The ranges version also takes a whole range instead of two iterators (no mismatched begin/end), supports projections (`std::ranges::sort(people, {}, &Person::age)`), works with sentinels of a different type from the iterator, and returns useful information. The old version is kept for compatibility.
:::

## Module project: a generic ODE solver library

**Goal.** Write ODE integrators that work for any state type that behaves like a vector, checked by a concept:

- a concept `VectorSpace<V>`: `V` is copyable, and supports `v + v`, `v - v`, `s * v` with `double s`, plus a free function `norm(v)` returning a `double`;
- `rk4_step(f, t, y, h)` and `integrate_rk4(f, y0, t0, t1, n)` where `f` must be invocable as `f(double, V) -> V` (a constrained template parameter);
- an adaptive Dormand–Prince RK45 integrator `integrate_adaptive(f, y0, t0, t1, tol)` with error control;
- state types: `double`, a `Vec3` class, and a `State<N>` alias for `std::array<double, N>` with the operators added; show that a type missing `norm` is rejected with a readable message (commented out).

Test it on exponential decay (exact solution), the harmonic oscillator (energy conservation), and the Lorenz system.

:::answer Full solution with line-by-line explanation
```cpp
#include <array>
#include <cmath>
#include <concepts>
#include <cstddef>
#include <print>

double norm(double x) { return std::abs(x); }  // double is a 1-D vector space (declared first: see below)

// ---- the concept --------------------------------------------------------------------------
template <typename V>
concept VectorSpace = std::copyable<V> && requires(const V& a, const V& b, double s) {
    { a + b } -> std::convertible_to<V>;
    { a - b } -> std::convertible_to<V>;
    { s * a } -> std::convertible_to<V>;
    { norm(a) } -> std::convertible_to<double>;
};

template <typename F, typename V>
concept OdeRhs = VectorSpace<V> && std::invocable<const F&, double, const V&> &&
                 std::convertible_to<std::invoke_result_t<const F&, double, const V&>, V>;

// ---- state types --------------------------------------------------------------------------

struct Vec3 {
    double x = 0, y = 0, z = 0;
    friend Vec3 operator+(const Vec3& a, const Vec3& b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
    friend Vec3 operator-(const Vec3& a, const Vec3& b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
    friend Vec3 operator*(double s, const Vec3& a) { return {s * a.x, s * a.y, s * a.z}; }
    friend double norm(const Vec3& a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
};

template <std::size_t N>
struct State : std::array<double, N> {                                  // array + vector-space operations
    friend State operator+(State a, const State& b) { for (std::size_t i = 0; i < N; ++i) a[i] += b[i]; return a; }
    friend State operator-(State a, const State& b) { for (std::size_t i = 0; i < N; ++i) a[i] -= b[i]; return a; }
    friend State operator*(double s, State a) { for (double& x : a) x *= s; return a; }
    friend double norm(const State& a) { double s = 0; for (double x : a) s += x * x; return std::sqrt(s); }
};

static_assert(VectorSpace<double> && VectorSpace<Vec3> && VectorSpace<State<4>>);

// ---- fixed-step RK4 ---------------------------------------------------------------------------
template <VectorSpace V, OdeRhs<V> F>
V rk4_step(const F& f, double t, const V& y, double h) {
    V k1 = f(t, y);
    V k2 = f(t + h / 2, y + (h / 2) * k1);
    V k3 = f(t + h / 2, y + (h / 2) * k2);
    V k4 = f(t + h, y + h * k3);
    return y + (h / 6) * (k1 + 2.0 * k2 + 2.0 * k3 + k4);
}

template <VectorSpace V, OdeRhs<V> F>
V integrate_rk4(const F& f, V y, double t0, double t1, int n) {
    double h = (t1 - t0) / n;
    for (int i = 0; i < n; ++i) y = rk4_step(f, t0 + i * h, y, h);
    return y;
}

// ---- adaptive Dormand-Prince 5(4) ---------------------------------------------------------------
struct AdaptiveResult { int accepted = 0, rejected = 0; };

template <VectorSpace V, OdeRhs<V> F>
V integrate_adaptive(const F& f, V y, double t0, double t1, double tol, AdaptiveResult* stats = nullptr) {
    double t = t0, h = (t1 - t0) / 100;
    AdaptiveResult r;
    while (t < t1) {
        if (t + h > t1) h = t1 - t;
        V k1 = f(t, y);
        V k2 = f(t + h / 5, y + (h / 5) * k1);
        V k3 = f(t + 3 * h / 10, y + h * ((3.0 / 40) * k1 + (9.0 / 40) * k2));
        V k4 = f(t + 4 * h / 5, y + h * ((44.0 / 45) * k1 - (56.0 / 15) * k2 + (32.0 / 9) * k3));
        V k5 = f(t + 8 * h / 9, y + h * ((19372.0 / 6561) * k1 - (25360.0 / 2187) * k2 + (64448.0 / 6561) * k3
                                         - (212.0 / 729) * k4));
        V k6 = f(t + h, y + h * ((9017.0 / 3168) * k1 - (355.0 / 33) * k2 + (46732.0 / 5247) * k3
                                 + (49.0 / 176) * k4 - (5103.0 / 18656) * k5));
        V y5 = y + h * ((35.0 / 384) * k1 + (500.0 / 1113) * k3 + (125.0 / 192) * k4
                        - (2187.0 / 6784) * k5 + (11.0 / 84) * k6);
        V k7 = f(t + h, y5);
        V y4 = y + h * ((5179.0 / 57600) * k1 + (7571.0 / 16695) * k3 + (393.0 / 640) * k4
                        - (92097.0 / 339200) * k5 + (187.0 / 2100) * k6 + (1.0 / 40) * k7);
        double err = norm(y5 - y4) / (1.0 + norm(y5));                    // mixed relative/absolute error
        if (err <= tol) { t += h; y = y5; ++r.accepted; } else { ++r.rejected; }
        double factor = err == 0.0 ? 5.0 : 0.9 * std::pow(tol / err, 0.2); // step-size controller
        h *= std::min(5.0, std::max(0.2, factor));
    }
    if (stats) *stats = r;
    return y;
}

// a type that isn't a vector space: uncommenting the call below gives
// "constraints not satisfied ... the required expression 'norm(a)' is invalid"
struct NoNorm { double v; friend NoNorm operator+(NoNorm a, NoNorm b) { return {a.v + b.v}; } };

int main() {
    // 1. exponential decay y' = -2y, y(0) = 1: exact y(1) = e^-2
    auto decay = [](double, double y) { return -2.0 * y; };
    double exact = std::exp(-2.0);
    std::println("decay, RK4:");
    for (int n : {10, 20, 40, 80}) {
        double y = integrate_rk4(decay, 1.0, 0.0, 1.0, n);
        std::println("  n = {:3}: error {:.3e}", n, std::abs(y - exact));
    }

    // 2. harmonic oscillator x'' = -x as a 2-D system; energy should be conserved
    auto oscillator = [](double, const State<2>& s) { State<2> d; d[0] = s[1]; d[1] = -s[0]; return d; };
    State<2> s0; s0[0] = 1.0; s0[1] = 0.0;
    auto s = integrate_rk4(oscillator, s0, 0.0, 100.0, 2000);
    std::println("\noscillator after t = 100: x = {:.6f} (exact {:.6f}), energy drift {:.2e}",
                 s[0], std::cos(100.0), 0.5 * (s[0] * s[0] + s[1] * s[1]) - 0.5);

    // 3. the Lorenz system with Vec3 and the adaptive integrator
    auto lorenz = [](double, const Vec3& p) {
        constexpr double sigma = 10, rho = 28, beta = 8.0 / 3.0;
        return Vec3{sigma * (p.y - p.x), p.x * (rho - p.z) - p.y, p.x * p.y - beta * p.z};
    };
    for (double tol : {1e-6, 1e-9, 1e-12}) {
        AdaptiveResult stats;
        Vec3 p = integrate_adaptive(lorenz, Vec3{1, 1, 1}, 0.0, 10.0, tol, &stats);
        std::println("Lorenz t=10, tol {:.0e}: ({:+.6f}, {:+.6f}, {:+.6f})  {} steps, {} rejected",
                     tol, p.x, p.y, p.z, stats.accepted, stats.rejected);
    }
    // integrate_rk4([](double, NoNorm v) { return v; }, NoNorm{1.0}, 0.0, 1.0, 10);   // rejected by the concept
}
```

**The concept.** `VectorSpace` states exactly what the integrators use: copying, addition, subtraction, multiplication by a `double` and a `norm`. The `norm(a)` requirement is an unqualified call, so it finds free functions by argument-dependent lookup, including hidden friends. `OdeRhs<F, V>` requires that the right-hand side can be called with `(double, const V&)` and returns something convertible to `V`. With these, calling `integrate_rk4` with the `NoNorm` type fails at the call with a message naming the missing `norm`, instead of an error deep inside `rk4_step`.

**Three state types, no inheritance.** `double` needs only a `norm` overload, and it must be declared *before* the concept: for a fundamental type like `double` there is no argument-dependent lookup, so only functions visible where the concept is defined are found (class types like `Vec3` don't have this problem, because ADL finds their hidden friends). `Vec3` provides its operators as hidden friends. `State<N>` inherits from `std::array<double, N>` (to get indexing and iteration) and adds the vector-space operators. The `static_assert` documents and checks that all three model the concept. Each call instantiates fully specialised code: for `double`, `rk4_step` compiles to a handful of floating-point instructions.

**RK4.** The classic fourth-order method: doubling the number of steps divides the error by about 16 (2⁴), visible in the decay test. For the oscillator over 100 time units (about 16 periods) with h = 0.05, the energy drifts by only about 2 × 10⁻⁷, but RK4 is not symplectic, so the drift grows slowly over very long runs (Module 28 uses a symplectic integrator).

**Adaptive Dormand–Prince.** Each step computes fifth- and fourth-order solutions from the same seven stages (the Butcher tableau coefficients), and their difference estimates the local error. Steps with an error above the tolerance are rejected and retried with a smaller `h`; the controller `h ← h · 0.9 (tol/err)^{1/5}` (limited to a factor between 0.2 and 5) keeps the error near the tolerance. This is the algorithm behind MATLAB's `ode45` and SciPy's `RK45`. The Lorenz system is chaotic: tighter tolerances need more steps (about 300, 1 200 and 4 600 here), and the final point depends on the tolerance, because tiny differences grow exponentially. At t = 10 the 10⁻⁶ run already differs from the others in the third decimal place, while the 10⁻⁹ and 10⁻¹² runs agree to about six digits; integrate to t = 40 and even they disagree completely. That is not a bug but the nature of chaos.

**Extensions.** Make the scalar type a template parameter too (so states of `float` or `Dual` work); add dense output (interpolation between steps); write an implicit method for stiff problems (needing a linear solver, so a richer concept); constrain on `std::ranges::range` to also accept `std::vector<double>` states with sizes known at run time.
:::
