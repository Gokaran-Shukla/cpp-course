---
title: Templates
part: Part II · Core Modern C++
focus: ★★★ Core
time: 10 h
summary: Generic programming, the heart of the standard library. Function templates and template argument deduction; class templates and class template argument deduction (CTAD); non-type template parameters; abbreviated templates with auto parameters; how instantiation works and why templates live in headers; full and partial specialisation; dependent names and typename; type traits and if constexpr; variadic templates, parameter packs and fold expressions; forwarding references, std::forward and perfect forwarding; reading template error messages. Project: a compile-time-dimensioned matrix library whose sizes are checked by the type system, generic over the scalar type.
---

You wrote `max` for `int`; now you need it for `double`, `std::string` and `Rational`. Copying the function for each type is error-prone; using `void*` loses type safety and speed. **Templates** let you write the code once with the type as a parameter, and the compiler generates a separate, fully typed and fully optimised version for each type you use. This is how `std::vector<T>`, `std::sort` and `std::unique_ptr<T>` work, and why they are as fast as hand-written code: there is no run-time cost at all. The cost is paid at compile time, in compile speed and sometimes in error messages; Module 12 (concepts) fixes most of the latter.

## 11.1 Function templates

```cpp
#include <print>
#include <string>

template <typename T>
T max_of(T a, T b) {
    return (a < b) ? b : a;
}

template <typename T>
void swap_values(T& a, T& b) {
    T tmp = std::move(a);
    a = std::move(b);
    b = std::move(tmp);
}

int main() {
    std::println("{}", max_of(3, 7));                   // T = int, deduced from the arguments
    std::println("{}", max_of(2.5, -1.0));              // T = double
    std::println("{}", max_of<std::string>("pear", "apple"));   // explicit: compare strings, not pointers
    // max_of(3, 7.5);                                  // error: T deduced as int AND double
    std::println("{}", max_of<double>(3, 7.5));         // explicit argument: 3 converts to double

    std::string x = "first", y = "second";
    swap_values(x, y);
    std::println("{} {}", x, y);
}
```

`template <typename T>` introduces a **template parameter** `T` (`class T` means the same). The template itself is not a function; it is a recipe. When you call `max_of(3, 7)`, the compiler **deduces** `T = int` from the arguments and **instantiates** `max_of<int>`, a real function. Requirements on `T` are implicit: `max_of` needs `a < b` to compile and `T` to be copyable; with a type that lacks `<`, instantiation fails (Module 12 shows how to state such requirements explicitly with concepts).

Notice `max_of<std::string>("pear", "apple")`: without the explicit argument, `T` would be `const char*`, and `<` would compare **addresses**, not text.

### Abbreviated templates: auto parameters

Since C++20, a function with `auto` parameters is a template, with one invented type parameter per `auto`:

```cpp
#include <print>
#include <vector>

auto sum(const auto& container) {                  // same as template <typename C> auto sum(const C&)
    typename std::remove_cvref_t<decltype(container)>::value_type total{};
    for (const auto& x : container) total += x;
    return total;
}

int main() {
    std::vector<int> a{1, 2, 3};
    std::vector<double> b{0.5, 0.25};
    std::println("{} {}", sum(a), sum(b));
}
```

## 11.2 Class templates

```cpp
#include <cstddef>
#include <print>
#include <stdexcept>
#include <vector>

template <typename T>
class Stack {
public:
    void push(const T& x) { items_.push_back(x); }
    void push(T&& x) { items_.push_back(std::move(x)); }
    T pop() {
        if (items_.empty()) throw std::out_of_range("pop from empty stack");
        T top = std::move(items_.back());
        items_.pop_back();
        return top;
    }
    const T& top() const { return items_.back(); }
    bool empty() const { return items_.empty(); }
    std::size_t size() const { return items_.size(); }
private:
    std::vector<T> items_;
};

template <typename A, typename B>
struct Pair {
    A first;
    B second;
};

int main() {
    Stack<int> s;
    for (int i = 1; i <= 3; ++i) s.push(i * 10);
    std::println("pop {}, size now {}", s.pop(), s.size());

    Stack<std::vector<double>> stack_of_vectors;           // any type works
    stack_of_vectors.push({1.0, 2.0});
    std::println("top has {} elements", stack_of_vectors.top().size());

    Pair p{1, 2.5};                                         // CTAD: Pair<int, double> deduced (C++17/20)
    std::println("{} {}", p.first, p.second);
}
```

- `Stack<int>` and `Stack<std::string>` are **different, unrelated types**, each instantiated separately.
- Only the member functions you actually **use** are instantiated, so `Stack<T>` works for a `T` that lacks some operation as long as you don't call the member that needs it.
- **Class template argument deduction (CTAD)** deduces the arguments from a constructor or aggregate initialisation: `std::vector v{1, 2, 3};` is a `std::vector<int>`, `std::pair p{1, 2.5};` a `std::pair<int, double>`.
- Inside the class, the name `Stack` alone means `Stack<T>`.

### Non-type template parameters

Template parameters can also be **values**: integers, enumerations, pointers, and since C++20 floating-point numbers and simple structs. The value becomes part of the type and is known at compile time:

```cpp
#include <array>
#include <cstddef>
#include <print>

template <typename T, std::size_t N>
class RingBuffer {
public:
    void push(const T& x) {
        data_[head_] = x;
        head_ = (head_ + 1) % N;                 // N is a compile-time constant
        if (count_ < N) ++count_;
    }
    std::size_t size() const { return count_; }
    static constexpr std::size_t capacity() { return N; }
    T average() const {
        T s{};
        for (std::size_t i = 0; i < count_; ++i) s += data_[i];
        return count_ ? s / static_cast<T>(count_) : T{};
    }
private:
    std::array<T, N> data_{};
    std::size_t head_ = 0, count_ = 0;
};

int main() {
    RingBuffer<double, 4> last4;                // the size is part of the type: no heap
    for (double x : {1.0, 2.0, 3.0, 4.0, 5.0, 6.0}) last4.push(x);
    std::println("capacity {}, size {}, average of the last 4 = {}", last4.capacity(), last4.size(), last4.average());
}
```

`std::array<T, N>` is exactly such a template. Because `N` is known at compile time, loops over it can be fully unrolled, and mismatched sizes are type errors.

## 11.3 Instantiation, headers and compile time

The compiler needs the **full definition** of a template at the point where it instantiates it, because it generates the code then. Therefore template definitions normally go entirely in **headers**, unlike ordinary functions, whose definitions live in `.cpp` files. If the same instantiation (`Stack<int>`) appears in many translation units, the linker keeps one copy.

The flip side: every translation unit that includes a heavy template header re-parses it and re-instantiates what it uses, which is why template-heavy code compiles slowly. Tools to manage this: C++20 modules (Module 21), `extern template` declarations to instantiate common cases once, and keeping templates small.

Templates are checked in **two phases**: when the template is defined, the compiler checks everything that doesn't depend on `T`; at instantiation, it checks the rest. That's why a template with a typo in code that depends on `T` may compile fine until someone uses it.

### Dependent names and typename

Inside a template, a name that depends on a template parameter, such as `T::value_type`, could be a type or a value; the compiler assumes a value unless you say **`typename`**:

```cpp
#include <list>
#include <print>
#include <vector>

template <typename Container>
typename Container::value_type first_or_default(const Container& c) {   // 'typename': it's a type
    typename Container::value_type fallback{};
    return c.empty() ? fallback : *c.begin();
}

int main() {
    std::println("{} {}", first_or_default(std::vector<int>{7, 8}), first_or_default(std::list<double>{}));
}
```

(C++20 relaxed this in many places, such as return types, but you still need `typename` inside function bodies.)

:::quiz multi
Which statements about templates are true? (Select all that apply.)
- [x] `std::vector<int>` and `std::vector<long>` are distinct, unrelated types
- [ ] A function template is compiled once and works for all types at run time, like a function taking `void*`
- [x] Template definitions are usually placed in headers so that each translation unit can instantiate them
- [x] A member function of a class template is only instantiated if it is used
- [ ] `template <typename T>` and `template <class T>` mean different things
> Templates generate separate code per instantiation, fully typed and optimised, at compile time; nothing is decided at run time. Because the compiler needs the definition to instantiate, it lives in the header. Unused members aren't instantiated, which is why `std::vector<T>` works for types without `operator==` as long as you don't compare vectors. `typename` and `class` are interchangeable in a template parameter list.
:::

## 11.4 Specialisation

A template can be **specialised** for particular arguments, providing a different implementation:

```cpp
#include <cstring>
#include <print>
#include <string>

template <typename T>
struct TypeName { static std::string get() { return "unknown"; } };

template <> struct TypeName<int> { static std::string get() { return "int"; } };       // full specialisations
template <> struct TypeName<double> { static std::string get() { return "double"; } };

template <typename T>
struct TypeName<T*> {                                                                    // partial: any pointer
    static std::string get() { return TypeName<T>::get() + "*"; }
};

template <typename T>
bool equal(const T& a, const T& b) { return a == b; }

template <>
bool equal<const char*>(const char* const& a, const char* const& b) {   // compare text, not addresses
    return std::strcmp(a, b) == 0;
}

int main() {
    std::println("{} {} {} {}", TypeName<int>::get(), TypeName<double**>::get(),
                 TypeName<char>::get(), TypeName<int*>::get());
    char buf[] = "hello";
    const char* p = buf;
    const char* q = "hello";
    std::println("equal C strings: {}", equal(p, q));
}
```

- **Full specialisation** (`template <>`) provides an implementation for one exact set of arguments.
- **Partial specialisation** (class templates only) provides one for a family, such as "any pointer" or "any `std::vector<U>`".
- Function templates can't be partially specialised; **overload** them instead. In fact, for functions prefer overloading to full specialisation too: an overload `bool equal(const char*, const char*)` would be simpler.

`std::vector<bool>` is a (somewhat infamous) specialisation that packs bits; `std::hash<T>` and `std::formatter<T>` are designed to be specialised for your own types (Module 9).

## 11.5 Type traits and if constexpr

The header `<type_traits>` provides compile-time queries and transformations of types: `std::is_integral_v<T>`, `std::is_floating_point_v<T>`, `std::is_same_v<T, U>`, `std::is_trivially_copyable_v<T>`, `std::remove_cvref_t<T>`, `std::make_unsigned_t<T>`, `std::common_type_t<A, B>`, and many more. Combined with **`if constexpr`**, a template can choose an implementation per type, with the discarded branch not even instantiated:

```cpp
#include <cmath>
#include <cstdint>
#include <print>
#include <string>
#include <type_traits>

template <typename T>
std::string describe(const T& x) {
    if constexpr (std::is_integral_v<T>) {
        return std::format("integer {} ({} bytes, {})", x, sizeof(T), std::is_signed_v<T> ? "signed" : "unsigned");
    } else if constexpr (std::is_floating_point_v<T>) {
        return std::format("floating {} (finite: {})", x, std::isfinite(x));
    } else if constexpr (std::is_convertible_v<T, std::string>) {
        return std::format("text '{}'", std::string(x));
    } else {
        static_assert(false, "describe: unsupported type");   // fails only if this branch is instantiated (C++23 rule)
    }
}

template <typename T>
bool approx_equal(T a, T b) {
    if constexpr (std::is_floating_point_v<T>) {
        return std::abs(a - b) <= 1e-9 * std::max(std::abs(a), std::abs(b));
    } else {
        return a == b;                        // exact for integers and other types
    }
}

int main() {
    std::println("{}", describe(42));
    std::println("{}", describe(std::uint8_t{200}));
    std::println("{}", describe(0.1 + 0.2));
    std::println("{}", describe("hi"));
    std::println("{} {}", approx_equal(0.1 + 0.2, 0.3), approx_equal(7, 7));
}
```

With an ordinary `if`, both branches must compile for every `T`: `std::isfinite(x)` would fail for strings. `if constexpr` discards the branches whose condition is false at compile time.

## 11.6 Variadic templates and fold expressions

A **parameter pack** (`typename... Ts`, `Ts... args`) stands for zero or more template arguments. **Fold expressions** apply an operator across all of them:

```cpp
#include <print>
#include <string>
#include <vector>

template <typename... Ts>
auto sum(const Ts&... xs) {
    return (xs + ... + 0);                         // ((x1 + x2) + x3) + ... + 0: a binary fold
}

template <typename T, typename... Ts>
bool all_equal(const T& first, const Ts&... rest) {
    return ((first == rest) && ...);               // true for a single argument
}

template <typename... Ts>
void print_all(const Ts&... xs) {
    ((std::print("[{}]", xs)), ...);               // a comma fold: one print per argument
    std::println("  ({} arguments)", sizeof...(xs));
}

template <typename T, typename... Args>
std::vector<T> make_vector(Args&&... args) {
    std::vector<T> v;
    v.reserve(sizeof...(args));
    (v.emplace_back(std::forward<Args>(args)), ...);
    return v;
}

int main() {
    std::println("{}", sum(1, 2, 3, 4.5));
    std::println("{} {}", all_equal(3, 3, 3), all_equal(3, 3, 4));
    print_all(1, 2.5, "three", std::string("four"), 'x');
    auto names = make_vector<std::string>("Ada", std::string(5, 'z'), "Grace");
    std::println("{} names, last {}", names.size(), names.back());
}
```

`sizeof...(pack)` gives the number of elements. Before C++17, packs were processed by recursion (a template handling the first argument and calling itself with the rest); folds are much simpler.

## 11.7 Forwarding references and perfect forwarding

In a template, a parameter of the form **`T&&`** where `T` is deduced is a **forwarding reference** (also called a *universal reference*), not an rvalue reference: it binds to anything. If the argument is an lvalue of type `X`, `T` is deduced as `X&` (and `X& &&` collapses to `X&`); if it is an rvalue, `T` is `X`. **`std::forward<T>(arg)`** then passes the argument on with its original value category, so an rvalue is moved and an lvalue copied: **perfect forwarding**.

```cpp
#include <memory>
#include <print>
#include <string>
#include <utility>

struct Widget {
    std::string name;
    explicit Widget(const std::string& n) : name(n) { std::println("Widget: copied the name"); }
    explicit Widget(std::string&& n) : name(std::move(n)) { std::println("Widget: moved the name"); }
};

template <typename T, typename... Args>
std::unique_ptr<T> my_make_unique(Args&&... args) {          // a forwarding reference pack
    return std::unique_ptr<T>(new T(std::forward<Args>(args)...));
}

int main() {
    std::string n = "gadget";
    auto a = my_make_unique<Widget>(n);                     // lvalue: forwarded as an lvalue, copied
    auto b = my_make_unique<Widget>(std::string("gizmo"));  // rvalue: forwarded as an rvalue, moved
    std::println("{} {}", a->name, b->name);
}
```

This is how `std::make_unique`, `emplace_back`, `std::thread` and `std::invoke` pass arguments through untouched. Rules of thumb: use `std::forward` on forwarding references (`T&&` with `T` deduced, or `auto&&`), `std::move` on rvalue references (`Widget&&`), and forward each argument at most once.

## 11.8 Reading template errors

A failed instantiation reports the whole chain of where it happened, which can be long. Read it like this: find the **first** `error:` line (the actual problem), then look for the `required from here` line in **your** code (where the bad instantiation started). Everything in between is the path through library internals.

```cpp error
#include <algorithm>
#include <list>

int main() {
    std::list<int> l{3, 1, 2};
    std::sort(l.begin(), l.end());       // std::sort needs random-access iterators; list has bidirectional ones
}
```

GCC 14 (and Clang) report concept failures from the standard library much more readably than older compilers, especially with the `std::ranges` algorithms, whose requirements are stated as concepts: `std::ranges::sort(l)` fails with "the required expression … random_access_range". Module 12 explains concepts.

:::quiz single
Given `template <typename T> void f(T x);`, what is `T` deduced as for the call `f("hello")`?
- [ ] `std::string`
- [ ] `const char[6]`
- [x] `const char*`
- [ ] `char`
> A parameter taken *by value* decays arrays to pointers (and drops top-level `const`), so the string literal of type `const char[6]` deduces `T = const char*`. With `template <typename T> void f(const T& x)`, no decay happens and `T` would be `char[6]`. To get a `std::string`, pass one or call `f<std::string>("hello")`.
:::

:::exercise A generic bounded queue
Write a class template `BoundedQueue<T, N>`: a FIFO queue holding at most `N` elements, stored in a `std::array<T, N>` (no heap), as a circular buffer.

- `bool push(T x)`: add at the back; return `false` (and do nothing) if full.
- `std::optional<T> pop()`: remove and return the front element, or `std::nullopt` if empty.
- `std::size_t size() const`, `bool empty() const`, `bool full() const`, `static constexpr std::size_t capacity()`.
- `template <typename F> void for_each(F f) const`: call `f(element)` on each element from front to back.

It must work for move-only types such as `std::unique_ptr<int>` (take `x` by value and move it in; move elements out in `pop`).

```cpp starter
#include <array>
#include <cstddef>
#include <optional>

template <typename T, std::size_t N>
class BoundedQueue {
public:
    bool push(T x) { return false; }
    std::optional<T> pop() { return std::nullopt; }
    std::size_t size() const { return 0; }
    bool empty() const { return true; }
    bool full() const { return false; }
    static constexpr std::size_t capacity() { return N; }
    template <typename F> void for_each(F f) const {}
};
```

```cpp solution
#include <array>
#include <cstddef>
#include <optional>
#include <utility>

template <typename T, std::size_t N>
class BoundedQueue {
    static_assert(N > 0, "capacity must be positive");
public:
    bool push(T x) {
        if (full()) return false;
        data_[(head_ + count_) % N] = std::move(x);
        ++count_;
        return true;
    }
    std::optional<T> pop() {
        if (empty()) return std::nullopt;
        std::optional<T> out(std::move(data_[head_]));
        head_ = (head_ + 1) % N;
        --count_;
        return out;
    }
    std::size_t size() const { return count_; }
    bool empty() const { return count_ == 0; }
    bool full() const { return count_ == N; }
    static constexpr std::size_t capacity() { return N; }

    template <typename F>
    void for_each(F f) const {
        for (std::size_t i = 0; i < count_; ++i) f(data_[(head_ + i) % N]);
    }

private:
    std::array<T, N> data_{};
    std::size_t head_ = 0;               // index of the front element
    std::size_t count_ = 0;
};
```

```cpp tests
#include <memory>
#include <string>
int main() {
    BoundedQueue<int, 3> q;
    check("starts empty", q.empty() && q.size() == 0);
    check("push 1", q.push(1));
    check("push 2", q.push(2));
    check("push 3", q.push(3));
    check("full", q.full());
    check("push to full queue fails", !q.push(4));
    check_eq("pop front", q.pop().value(), 1);
    check("push after pop wraps around", q.push(4));
    std::string order;
    q.for_each([&](int x) { order += std::to_string(x); });
    check_eq("for_each order", order, std::string("234"));
    check_eq("pop 2", q.pop().value(), 2);
    check_eq("pop 3", q.pop().value(), 3);
    check_eq("pop 4", q.pop().value(), 4);
    check("pop from empty", !q.pop().has_value());
    static_assert(BoundedQueue<double, 16>::capacity() == 16);

    BoundedQueue<std::unique_ptr<std::string>, 2> owners;          // move-only element type
    owners.push(std::make_unique<std::string>("first"));
    owners.push(std::make_unique<std::string>("second"));
    auto p = owners.pop();
    check_eq("move-only pop", *p.value(), std::string("first"));
    check_eq("one left", owners.size(), std::size_t{1});
    return check_done();
}
```

**Line by line.** The elements live in a `std::array<T, N>`, so the whole queue is one object of fixed size with no allocation; `N` is a compile-time constant, so `% N` is cheap (a mask when `N` is a power of two) and `capacity()` can be `static constexpr`. `head_` is the front and `(head_ + count_) % N` the next free slot, so indices wrap around the array. Taking `T x` by value and moving it in works for copyable and move-only types alike (the caller copies or moves into the parameter). `pop` moves the element out into an `std::optional`, a value that may be absent (Module 13). `for_each` is a member *function template*: it accepts any callable, including a lambda that captures. The `static_assert` rejects `N == 0` at compile time with a clear message.
:::

:::exercise Variadic utilities
Write three variadic function templates:

- `min_of(x1, x2, …)`: the smallest of one or more arguments of the same type (use a fold or recursion).
- `count_if_args(pred, x1, x2, …)`: how many arguments satisfy the predicate `pred` (use a fold).
- `join(sep, x1, x2, …)`: a `std::string` of all arguments formatted with `std::format("{}", x)`, separated by `sep` (no separator before the first; empty string for no arguments).

```cpp starter
#include <string>

template <typename T, typename... Ts>
T min_of(T first, Ts... rest) {
    return first;
}

template <typename Pred, typename... Ts>
int count_if_args(Pred pred, const Ts&... xs) {
    return 0;
}

template <typename... Ts>
std::string join(const std::string& sep, const Ts&... xs) {
    return "";
}
```

```cpp solution
#include <format>
#include <string>

template <typename T, typename... Ts>
T min_of(T first, Ts... rest) {
    T m = first;
    ((m = rest < m ? rest : m), ...);          // a comma fold over the rest
    return m;
}

template <typename Pred, typename... Ts>
int count_if_args([[maybe_unused]] Pred pred, const Ts&... xs) {
    return (0 + ... + (pred(xs) ? 1 : 0));
}

template <typename... Ts>
std::string join(const std::string& sep, const Ts&... xs) {
    std::string out;
    bool first = true;
    [[maybe_unused]] auto append = [&](const auto& x) {
        if (!first) out += sep;
        out += std::format("{}", x);
        first = false;
    };
    (append(xs), ...);
    return out;
}
```

```cpp tests
#include <string>
int main() {
    check_eq("min of one", min_of(5), 5);
    check_eq("min of several", min_of(5, 3, 9, -2, 7), -2);
    check_close("min of doubles", min_of(2.5, 1.5, 3.0), 1.5, 0.0);
    check_eq("min of strings", min_of(std::string("pear"), std::string("apple"), std::string("fig")), std::string("apple"));
    auto is_even = [](auto x) { return x % 2 == 0; };
    check_eq("count even", count_if_args(is_even, 1, 2, 3, 4, 6), 3);
    check_eq("count of nothing", count_if_args(is_even), 0);
    auto positive = [](auto x) { return x > 0; };
    check_eq("mixed types", count_if_args(positive, 1, -2.5, 3L, 0.1f), 3);
    check_eq("join", join(", ", 1, 2.5, "three", 'x'), std::string("1, 2.5, three, x"));
    check_eq("join one", join("-", 42), std::string("42"));
    check_eq("join none", join("-"), std::string(""));
    return check_done();
}
```

**Line by line.** In `min_of`, the comma fold `((m = rest < m ? rest : m), ...)` expands to one assignment per element of `rest`, evaluated left to right; with a single argument the pack is empty and the fold does nothing. `count_if_args` uses a binary fold with initial value `0` (needed so that an empty pack gives 0), adding 1 for each argument that satisfies the predicate; the predicate is a generic lambda, so it accepts arguments of different types in one call. `join` defines a generic lambda that captures the result string and a "first" flag by reference, and calls it once per argument with a comma fold, which is the cleanest way to run a statement for each pack element. With an empty pack the predicate and the lambda are never used, so they are marked `[[maybe_unused]]` to silence the warning GCC gives for that instantiation.
:::

## Challenge questions

**1.** Why does `std::max(1, 2.5)` fail to compile while `1 + 2.5` works, and how can you make a `max_of` template accept mixed arguments?

:::answer Answer
`std::max` is `template <class T> const T& max(const T&, const T&)`: deduction from the first argument gives `T = int`, from the second `T = double`, and since the deductions conflict, deduction fails. Template deduction never applies implicit conversions. Built-in `+` instead applies the usual arithmetic conversions. Solutions: specify the type (`std::max<double>(1, 2.5)`), convert an argument, or write `template <typename A, typename B> auto max_of(A a, B b) -> std::common_type_t<A, B>` that converts both to their common type (careful with mixing signed and unsigned, whose common type is unsigned).
:::

**2.** What is "code bloat" with templates, and when does it matter?

:::answer Answer
Each distinct instantiation generates its own machine code: `Stack<int>`, `Stack<long>`, `Stack<Widget>` each have their own `push` and `pop`, and every `std::sort` call with a different comparator lambda generates a new sort. Usually this is the price of speed (each copy is specialised and inlined) and the linker merges duplicates of the same instantiation. It matters for binary size (embedded systems, many instantiations of large templates), instruction-cache pressure and compile time. Mitigations: factor type-independent code into a non-template base or helper (e.g. a `void*`-based core with a thin typed wrapper), use type erasure (`std::function`, `std::any`) where speed doesn't matter, and `extern template` to instantiate common cases once.
:::

**3.** In `template <typename T> void f(T&& x)`, what are `T` and the type of `x` for the calls `f(n)` with `int n`, `f(42)`, and `f(std::move(n))`? Why does `f` need `std::forward<T>(x)` rather than `std::move(x)` to pass `x` on?

:::answer Answer
`f(n)` (lvalue): `T = int&`, and `int& &&` collapses to `int&`, so `x` is `int&`. `f(42)` and `f(std::move(n))` (rvalues): `T = int`, so `x` is `int&&`. Inside `f`, `x` is a named variable and hence always an lvalue expression. `std::move(x)` would unconditionally cast it to an rvalue, so an lvalue argument (the caller's `n`) could be moved from, a nasty surprise. `std::forward<T>(x)` casts to an rvalue only when `T` is a non-reference type, i.e. only when the original argument was an rvalue, preserving the caller's value category exactly.
:::

## Module project: a compile-time-dimensioned matrix library

**Goal.** Write `Matrix<T, R, C>`, a fixed-size matrix whose dimensions are template parameters, so that dimension errors are **compile-time** errors:

- storage in a `std::array<T, R * C>`, element access `m[i, j]`, `rows()`/`cols()` as `static constexpr`;
- construction from a nested initializer list, `zeros()`, `identity()` (only for square matrices);
- `+`, `-`, scalar `*`, matrix product `Matrix<T, R, K> * Matrix<T, K, C>` → `Matrix<T, R, C>` (mismatched inner dimensions don't compile), `transpose()`;
- `determinant()` for square matrices, using an explicit formula for 1×1, 2×2 and 3×3 (chosen with `if constexpr`) and Gaussian elimination with partial pivoting otherwise;
- a `std::formatter`;
- demonstrate it with `double`, with exact `Rational` arithmetic (an integer matrix's determinant computed exactly), and show a rotation-matrix identity.

:::answer Full solution with line-by-line explanation
```cpp
#include <array>
#include <cmath>
#include <cstddef>
#include <format>
#include <initializer_list>
#include <numbers>
#include <numeric>
#include <print>
#include <stdexcept>
#include <string>
#include <utility>

template <typename T, std::size_t R, std::size_t C>
class Matrix {
public:
    constexpr Matrix() = default;                                    // value-initialised: zeros
    constexpr Matrix(std::initializer_list<std::initializer_list<T>> rows) {
        if (rows.size() != R) throw std::invalid_argument("wrong number of rows");
        std::size_t i = 0;
        for (const auto& row : rows) {
            if (row.size() != C) throw std::invalid_argument("wrong number of columns");
            std::size_t j = 0;
            for (const T& x : row) (*this)[i, j++] = x;
            ++i;
        }
    }

    static constexpr std::size_t rows() { return R; }
    static constexpr std::size_t cols() { return C; }
    constexpr T& operator[](std::size_t i, std::size_t j) { return a_[i * C + j]; }
    constexpr const T& operator[](std::size_t i, std::size_t j) const { return a_[i * C + j]; }

    static constexpr Matrix zeros() { return Matrix{}; }
    static constexpr Matrix identity() requires (R == C) {           // only exists for square matrices
        Matrix m;
        for (std::size_t i = 0; i < R; ++i) m[i, i] = T{1};
        return m;
    }

    constexpr Matrix& operator+=(const Matrix& o) { for (std::size_t k = 0; k < R * C; ++k) a_[k] += o.a_[k]; return *this; }
    constexpr Matrix& operator-=(const Matrix& o) { for (std::size_t k = 0; k < R * C; ++k) a_[k] -= o.a_[k]; return *this; }
    constexpr Matrix& operator*=(const T& s) { for (auto& x : a_) x *= s; return *this; }
    friend constexpr Matrix operator+(Matrix a, const Matrix& b) { return a += b; }
    friend constexpr Matrix operator-(Matrix a, const Matrix& b) { return a -= b; }
    friend constexpr Matrix operator*(Matrix a, const T& s) { return a *= s; }
    friend constexpr Matrix operator*(const T& s, Matrix a) { return a *= s; }
    friend constexpr bool operator==(const Matrix&, const Matrix&) = default;

    constexpr Matrix<T, C, R> transpose() const {
        Matrix<T, C, R> t;
        for (std::size_t i = 0; i < R; ++i)
            for (std::size_t j = 0; j < C; ++j) t[j, i] = (*this)[i, j];
        return t;
    }

    constexpr T determinant() const requires (R == C) {
        const Matrix& m = *this;
        if constexpr (R == 1) {
            return m[0, 0];
        } else if constexpr (R == 2) {
            return m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0];
        } else if constexpr (R == 3) {                                  // rule of Sarrus
            return m[0, 0] * (m[1, 1] * m[2, 2] - m[1, 2] * m[2, 1])
                 - m[0, 1] * (m[1, 0] * m[2, 2] - m[1, 2] * m[2, 0])
                 + m[0, 2] * (m[1, 0] * m[2, 1] - m[1, 1] * m[2, 0]);
        } else {                                                        // Gaussian elimination, partial pivoting
            Matrix u = m;
            T det{1};
            for (std::size_t k = 0; k < R; ++k) {
                std::size_t p = k;
                for (std::size_t i = k + 1; i < R; ++i)
                    if (abs_value(u[i, k]) > abs_value(u[p, k])) p = i;
                if (u[p, k] == T{0}) return T{0};
                if (p != k) {
                    for (std::size_t j = 0; j < R; ++j) std::swap(u[k, j], u[p, j]);
                    det = -det;
                }
                det *= u[k, k];
                for (std::size_t i = k + 1; i < R; ++i) {
                    T f = u[i, k] / u[k, k];
                    for (std::size_t j = k; j < R; ++j) u[i, j] -= f * u[k, j];
                }
            }
            return det;
        }
    }

private:
    static constexpr T abs_value(const T& x) { return x < T{0} ? -x : x; }
    std::array<T, R * C> a_{};
};

// product: the inner dimensions must agree, or no operator* matches and the code doesn't compile
template <typename T, std::size_t R, std::size_t K, std::size_t C>
constexpr Matrix<T, R, C> operator*(const Matrix<T, R, K>& a, const Matrix<T, K, C>& b) {
    Matrix<T, R, C> out;
    for (std::size_t i = 0; i < R; ++i)
        for (std::size_t k = 0; k < K; ++k)                            // i-k-j order: contiguous inner loop
            for (std::size_t j = 0; j < C; ++j) out[i, j] += a[i, k] * b[k, j];
    return out;
}

template <typename T, std::size_t R, std::size_t C>
struct std::formatter<Matrix<T, R, C>> : std::formatter<T> {
    auto format(const Matrix<T, R, C>& m, std::format_context& ctx) const {
        auto out = ctx.out();
        for (std::size_t i = 0; i < R; ++i) {
            out = std::format_to(out, "{}", i == 0 ? "[" : " ");
            for (std::size_t j = 0; j < C; ++j) {
                out = std::format_to(out, " ");
                out = std::formatter<T>::format(m[i, j], ctx);
            }
            out = std::format_to(out, "{}", i + 1 == R ? " ]" : "\n");
        }
        return out;
    }
};

// ---- a minimal exact Rational (Module 9's exercise), enough for the determinant ----------------
class Rational {
public:
    constexpr Rational(long long n = 0, long long d = 1) : n_(n), d_(d) {
        if (d_ < 0) { n_ = -n_; d_ = -d_; }
        long long g = std::gcd(n_, d_);
        if (g > 1) { n_ /= g; d_ /= g; }
    }
    constexpr Rational& operator+=(Rational o) { return *this = Rational(n_ * o.d_ + o.n_ * d_, d_ * o.d_); }
    constexpr Rational& operator-=(Rational o) { return *this = Rational(n_ * o.d_ - o.n_ * d_, d_ * o.d_); }
    constexpr Rational& operator*=(Rational o) { return *this = Rational(n_ * o.n_, d_ * o.d_); }
    constexpr Rational& operator/=(Rational o) { return *this = Rational(n_ * o.d_, d_ * o.n_); }
    friend constexpr Rational operator*(Rational a, Rational b) { return a *= b; }
    friend constexpr Rational operator/(Rational a, Rational b) { return a /= b; }
    friend constexpr Rational operator-(Rational a) { return Rational(-a.n_, a.d_); }
    friend constexpr bool operator==(const Rational&, const Rational&) = default;
    friend constexpr auto operator<=>(const Rational& a, const Rational& b) { return a.n_ * b.d_ <=> b.n_ * a.d_; }
    std::string str() const { return d_ == 1 ? std::to_string(n_) : std::format("{}/{}", n_, d_); }
private:
    long long n_, d_;
};
template <>
struct std::formatter<Rational> : std::formatter<std::string> {
    auto format(const Rational& r, std::format_context& ctx) const { return std::formatter<std::string>::format(r.str(), ctx); }
};

int main() {
    Matrix<double, 2, 3> a{{1, 2, 3}, {4, 5, 6}};
    Matrix<double, 3, 2> b{{7, 8}, {9, 10}, {11, 12}};
    auto c = a * b;                                     // Matrix<double, 2, 2>
    std::println("A * B =\n{:6.1f}", c);
    std::println("A^T =\n{:5.1f}", a.transpose());
    // auto bad = a * a;                                // compile error: (2x3) * (2x3) has no matching operator*
    static_assert(decltype(c)::rows() == 2 && decltype(c)::cols() == 2);

    constexpr double th = std::numbers::pi / 6;
    Matrix<double, 2, 2> rot{{std::cos(th), -std::sin(th)}, {std::sin(th), std::cos(th)}};
    auto should_be_identity = rot * rot.transpose();
    std::println("R R^T =\n{:8.5f}\ndet R = {:.15f}", should_be_identity, rot.determinant());

    Matrix<double, 4, 4> h;                             // the 4x4 Hilbert matrix: notoriously ill-conditioned
    for (std::size_t i = 0; i < 4; ++i)
        for (std::size_t j = 0; j < 4; ++j) h[i, j] = 1.0 / static_cast<double>(i + j + 1);
    Matrix<Rational, 4, 4> hq;
    for (std::size_t i = 0; i < 4; ++i)
        for (std::size_t j = 0; j < 4; ++j) hq[i, j] = Rational(1, static_cast<long long>(i + j + 1));
    std::println("\nHilbert 4x4 determinant: double {:.17g}, exact {}", h.determinant(), hq.determinant());
    std::println("exact as double:                {:.17g}", 1.0 / 6048000.0);

    constexpr Matrix<int, 3, 3> m{{2, -1, 0}, {-1, 2, -1}, {0, -1, 2}};
    static_assert(m.determinant() == 4);                // evaluated by the compiler
    std::println("\ncompile-time determinant of the 3x3 Laplacian: {}", m.determinant());
    std::println("I3 =\n{:2}", Matrix<int, 3, 3>::identity());
}
```

**Dimensions in the type.** `Matrix<double, 2, 3>` and `Matrix<double, 3, 2>` are different types. The product is a function template with four parameters: given `Matrix<T, R, K>` and `Matrix<T, K, C>`, deduction succeeds only if the two `K`s match, so `a * a` (2×3 times 2×3) has no viable `operator*` and is a compile error. The result type `Matrix<T, R, C>` is computed by the compiler, so `auto c = a * b;` is a 2×2 matrix and a `static_assert` can check it.

**Square-only members.** `identity()` and `determinant()` carry a `requires (R == C)` clause (a constraint, Module 12): they don't exist for non-square matrices, and calling them is a clear compile-time error. Inside `determinant`, `if constexpr` selects a closed formula for sizes 1–3 and Gaussian elimination with partial pivoting for larger sizes; only the selected branch is instantiated.

**Generic over the scalar.** The code uses only `+`, `-`, `*`, `/`, `<`, `T{0}`, `T{1}` on elements, so it works for `double`, `int` (the 3×3 integer determinant is computed **at compile time** through `constexpr`, and checked by `static_assert`) and the exact `Rational` type. The Hilbert matrix shows why that matters: its exact determinant is 1/6048000, while the `double` computation loses a few digits to rounding (Hilbert matrices are the classic ill-conditioned example; for larger sizes, the floating-point result becomes meaningless).

**Formatting.** The `std::formatter` partial specialisation is itself a template over `T, R, C`, inheriting `std::formatter<T>` so that `{:6.1f}` applies to each element.

**Extensions.** Add `inverse()` via Gauss–Jordan, LU decomposition with a `solve(b)` member; add `Matrix<T, R, 1>` aliases for vectors with `dot` and `norm`; benchmark 4×4 `double` products against a loop over `std::vector` (fixed sizes let the compiler fully unroll); use `Dual` from Module 9 as the scalar to differentiate a determinant.
:::
