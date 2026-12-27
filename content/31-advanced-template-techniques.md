---
title: "Template Techniques in Depth"
part: Part VII · Going Further
focus: ★ Advanced
time: 7 h
summary: What sits below concepts and the standard library — SFINAE and detection, typelists and a home-made tuple, expression templates that remove temporaries, and policy-based classes. Project — a vector class whose formulas compile to one loop.
---

Modules 11 and 12 taught templates for everyday work. This module opens the hood. You'll read such code in libraries long before you need to write it.

## 31.1 SFINAE and detection

When the compiler tries a template and the *signature* makes no sense for the given type, that isn't an error. The candidate is dropped, and the search goes on. The rule is called **SFINAE** (substitution failure is not an error). Before C++20 it was the only way to say "this overload is for integers only".

```cpp
#include <print>
#include <string>
#include <type_traits>
#include <vector>

// Old style: enable_if makes the signature invalid when the condition is false
template <class T> std::enable_if_t<std::is_integral_v<T>, std::string> kind(T) { return "integer"; }
template <class T> std::enable_if_t<std::is_floating_point_v<T>, std::string> kind(T) { return "real"; }

// Detection: does T have a member function size()?
template <class T, class = void> struct has_size : std::false_type {};
template <class T> struct has_size<T, std::void_t<decltype(std::declval<const T&>().size())>> : std::true_type {};

// The same two today
template <class T> concept Sized = requires(const T& t) { t.size(); };
std::string kind20(std::integral auto) { return "integer"; }

int main() {
    std::println("{} {} {}", kind(3), kind(3.0), kind20(3));
    std::println("{} {} {}", has_size<std::vector<int>>::value, has_size<int>::value, Sized<std::string>);
}
```

Read `has_size` slowly. The second template is preferred if its last argument can be formed. For a type without `size()`, `decltype(...)` fails, the specialisation is dropped, and the first template answers `false`. Use concepts in new code: same power, readable errors.

:::quiz single
Where must the invalid expression stand for SFINAE to work?
- [ ] Anywhere in the function body
- [x] In the declaration: return type, parameters or template parameters
- [ ] In a comment
- [ ] In the calling code
> The body is only compiled after the overload has been chosen. An error there is a real error.
:::

## 31.2 Typelists and a tuple of your own

A **typelist** is a type that does nothing but hold other types. Functions on it are templates; the "loop" is recursion or pack expansion. `std::tuple` rests on the same idea: a class that derives from one small box for each element.

```cpp
#include <cstddef>
#include <print>
#include <string>
#include <type_traits>
#include <utility>

template <class... T> struct list {};
template <class L> struct length;
template <class... T> struct length<list<T...>> { static constexpr std::size_t value = sizeof...(T); };
template <class X, class L> struct contains;
template <class X, class... T> struct contains<X, list<T...>> { static constexpr bool value = (std::is_same_v<X, T> || ...); };

template <std::size_t I, class T> struct Box { T value; };          // the index makes equal types distinct
template <class Seq, class... T> struct TupleImpl;
template <std::size_t... I, class... T>
struct TupleImpl<std::index_sequence<I...>, T...> : Box<I, T>... {
    explicit TupleImpl(T... v) : Box<I, T>{std::move(v)}... {}
};
template <class... T> struct Tuple : TupleImpl<std::index_sequence_for<T...>, T...> {
    using TupleImpl<std::index_sequence_for<T...>, T...>::TupleImpl;
};
template <class... T> Tuple(T...) -> Tuple<T...>;
template <std::size_t I, class T> T& get(Box<I, T>& b) { return b.value; }   // the compiler finds the right base

int main() {
    using L = list<int, double, char>;
    static_assert(length<L>::value == 3 && contains<double, L>::value && !contains<float, L>::value);
    Tuple t{1, 2.5, std::string("three")};
    get<0>(t) += 41;
    std::println("{} {} {}", get<0>(t), get<1>(t), get<2>(t));
}
```

The trick is in `get<1>(t)`: the function wants a `Box<1, T>` for some `T`. Exactly one base class of the tuple fits, and the compiler deduces `T` from it.

:::quiz single
Why does `Box` carry the index `I`, although it stores only a `T`?
- [ ] To save memory
- [x] Because `Tuple<int, int>` would otherwise have the same base class twice, which isn't allowed
- [ ] Because `get` needs a loop variable at run time
- [ ] It is only documentation
> The index also lets `get<1>` name the element that you want.
:::

:::exercise Index of a type
Write `template <class X, class... T> constexpr int index_of()`: the position of the first type equal to `X` among `T...`, or −1.

```cpp starter
template <class X, class... T> constexpr int index_of() { return 0; }
```

```cpp solution
#include <type_traits>
template <class X, class... T> constexpr int index_of() {
    int i = 0;
    bool found = ((std::is_same_v<X, T> || (++i, false)) || ...);
    return found ? i : -1;
}
```

```cpp tests
int main() {
    check_eq("first", index_of<int, int, char>(), 0);
    check_eq("third", index_of<double, int, char, double, double>(), 2);
    check_eq("missing", index_of<float, int, char>(), -1);
    check_eq("empty", index_of<int>(), -1);
    static_assert(index_of<char, int, char>() == 1);
    return check_done();
}
```

**Line by line.** The fold expression runs through the types from left to right. For a type that doesn't fit, the comma operator adds one to `i` and gives `false`, so the search goes on. `||` stops at the first hit. An empty pack folds over `||` to `false`.
:::

## 31.3 Expression templates

With ordinary operators, `d = a + b + c` for vectors makes two temporary vectors and three loops. An **expression template** lets `a + b` return a small object that *remembers* its operands and computes nothing. The assignment asks for element i, and the whole formula runs in one loop. Eigen and many other libraries work this way.

```cpp
#include <cstddef>
#include <print>
#include <vector>

template <class E> struct Expr { const E& self() const { return static_cast<const E&>(*this); } };

template <class L, class R> struct Sum : Expr<Sum<L, R>> {
    L l; R r;                                                 // small nodes are kept by value, vectors by reference
    Sum(L a, R b) : l(a), r(b) {}
    double operator[](std::size_t i) const { return l[i] + r[i]; }
    std::size_t size() const { return l.size(); }
};
struct Vec;
template <class E> struct Hold { using type = E; };
template <> struct Hold<Vec> { using type = const Vec&; };

struct Vec : Expr<Vec> {
    std::vector<double> d;
    explicit Vec(std::vector<double> v) : d(std::move(v)) {}
    template <class E> Vec(const Expr<E>& e) : d(e.self().size()) {
        for (std::size_t i = 0; i < d.size(); ++i) d[i] = e.self()[i];      // the only loop
    }
    double operator[](std::size_t i) const { return d[i]; }
    std::size_t size() const { return d.size(); }
};
template <class L, class R> auto operator+(const Expr<L>& a, const Expr<R>& b) {
    return Sum<typename Hold<L>::type, typename Hold<R>::type>(a.self(), b.self());
}

int main() {
    Vec a{{1, 2, 3}}, b{{10, 20, 30}}, c{{100, 200, 300}};
    Vec d = a + b + c;                                        // type of the right side: Sum<Sum<Vec, Vec>, Vec>
    std::println("{} {} {}", d[0], d[1], d[2]);
}
```

:::warn auto and expression templates
`auto e = a + b;` keeps an *expression*, not a vector. It refers to `a` and `b`. Change `a` later, and `e` changes too; let `a` die, and `e` dangles. With such libraries, write the vector type instead of `auto`.
:::

:::quiz multi
What do expression templates achieve?
- [x] No temporary vectors for intermediate results
- [x] One loop instead of one per operator
- [ ] Shorter compile times
- [ ] Matrix products become faster in the same way
> A matrix product reads each element many times, so libraries compute it into a temporary first. And the types make compiling slower.
:::

## 31.4 Policy classes

A **policy** is a template argument that decides one aspect of behaviour. Combine a few independent policies and you get many classes from little code. `std::unique_ptr` has one: the deleter. The choice is made at compile time, so an empty policy costs neither time nor space.

```cpp
#include <mutex>
#include <print>
#include <stdexcept>
#include <vector>

struct NoCheck { static void check(std::size_t, std::size_t) {} };
struct Throwing { static void check(std::size_t i, std::size_t n) { if (i >= n) throw std::out_of_range("index"); } };
struct NoLock { void lock() {} void unlock() {} };

template <class T, class Check = Throwing, class Lock = NoLock>
class Array {
    std::vector<T> v_;
    [[no_unique_address]] mutable Lock m_;
public:
    explicit Array(std::size_t n) : v_(n) {}
    void set(std::size_t i, T x) { std::scoped_lock g(m_); Check::check(i, v_.size()); v_[i] = std::move(x); }
    T get(std::size_t i) const { std::scoped_lock g(m_); Check::check(i, v_.size()); return v_[i]; }
};

int main() {
    Array<int> safe(3);
    Array<int, NoCheck, std::mutex> shared(3);
    shared.set(1, 7);
    std::println("{}", shared.get(1));
    try { safe.set(3, 1); } catch (const std::out_of_range& e) { std::println("caught {}", e.what()); }
    std::println("the empty lock adds nothing: {}", sizeof(Array<int>) == sizeof(std::vector<int>));
}
```

:::quiz single
`Array<int, Throwing>` and `Array<int, NoCheck>` are…
- [ ] the same type with a different setting
- [x] two different types that can't be assigned to each other
- [ ] derived from each other
- [ ] an error, since policies must be virtual
> That is the price: a function that takes one doesn't take the other unless it is a template too. `shared_ptr` therefore hides its deleter by type erasure (30.2) instead.
:::

## Module project: formulas in one loop

:::exercise Add scaling and dot products
Extend the idea of 31.3. Complete `Scaled` so that `2.0 * a + b` works without temporaries, and write `double dot(const Expr<L>&, const Expr<R>&)` that computes the scalar product of two *expressions* directly. The counter `Vec::allocations` counts vectors that were filled from an expression; `dot(2.0 * a + b, a)` must not increase it.

```cpp starter
#include <cstddef>
#include <vector>
template <class E> struct Expr { const E& self() const { return static_cast<const E&>(*this); } };
struct Vec;
template <class E> struct Hold { using type = E; };
template <> struct Hold<Vec> { using type = const Vec&; };
template <class L, class R> struct Sum : Expr<Sum<L, R>> {
    L l; R r;
    Sum(L a, R b) : l(a), r(b) {}
    double operator[](std::size_t i) const { return l[i] + r[i]; }
    std::size_t size() const { return l.size(); }
};
struct Vec : Expr<Vec> {
    static inline int allocations = 0;
    std::vector<double> d;
    explicit Vec(std::vector<double> v) : d(std::move(v)) {}
    template <class E> Vec(const Expr<E>& e) : d(e.self().size()) { ++allocations; for (std::size_t i = 0; i < d.size(); ++i) d[i] = e.self()[i]; }
    double operator[](std::size_t i) const { return d[i]; }
    std::size_t size() const { return d.size(); }
};
template <class L, class R> auto operator+(const Expr<L>& a, const Expr<R>& b) {
    return Sum<typename Hold<L>::type, typename Hold<R>::type>(a.self(), b.self());
}
template <class E> Vec operator*(double, const Expr<E>& e) { return Vec(e); }
template <class L, class R> double dot(const Expr<L>&, const Expr<R>&) { return 0; }
```

```cpp solution
#include <cstddef>
#include <vector>
template <class E> struct Expr { const E& self() const { return static_cast<const E&>(*this); } };
struct Vec;
template <class E> struct Hold { using type = E; };
template <> struct Hold<Vec> { using type = const Vec&; };
template <class L, class R> struct Sum : Expr<Sum<L, R>> {
    L l; R r;
    Sum(L a, R b) : l(a), r(b) {}
    double operator[](std::size_t i) const { return l[i] + r[i]; }
    std::size_t size() const { return l.size(); }
};
struct Vec : Expr<Vec> {
    static inline int allocations = 0;
    std::vector<double> d;
    explicit Vec(std::vector<double> v) : d(std::move(v)) {}
    template <class E> Vec(const Expr<E>& e) : d(e.self().size()) { ++allocations; for (std::size_t i = 0; i < d.size(); ++i) d[i] = e.self()[i]; }
    double operator[](std::size_t i) const { return d[i]; }
    std::size_t size() const { return d.size(); }
};
template <class L, class R> auto operator+(const Expr<L>& a, const Expr<R>& b) {
    return Sum<typename Hold<L>::type, typename Hold<R>::type>(a.self(), b.self());
}
template <class E> struct Scaled : Expr<Scaled<E>> {
    double s; E e;
    Scaled(double f, E x) : s(f), e(x) {}
    double operator[](std::size_t i) const { return s * e[i]; }
    std::size_t size() const { return e.size(); }
};
template <class E> auto operator*(double s, const Expr<E>& e) { return Scaled<typename Hold<E>::type>(s, e.self()); }
template <class L, class R> double dot(const Expr<L>& a, const Expr<R>& b) {
    double sum = 0;
    for (std::size_t i = 0; i < a.self().size(); ++i) sum += a.self()[i] * b.self()[i];
    return sum;
}
```

```cpp tests
int main() {
    Vec a{{1, 2, 3}}, b{{4, 5, 6}};
    Vec c = 2.0 * a + b;
    check_eq("2a + b", c.d, std::vector<double>{6, 9, 12});
    check_eq("one vector made", Vec::allocations, 1);
    check_close("dot of expressions", dot(2.0 * a + b, a), 60.0, 1e-12);
    check_eq("still one", Vec::allocations, 1);
    Vec d = 0.5 * (a + b) + 3.0 * a;
    check_eq("nested", d.d, std::vector<double>{5.5, 9.5, 13.5});
    return check_done();
}
```

**Line by line.** `Scaled` is `Sum` with one operand and a factor. `Hold` keeps vectors by reference and expression nodes by value, because the nodes are temporaries that would be gone at the end of a full expression. `dot` asks both sides for element i, so the whole formula is evaluated inside a single loop.
:::
