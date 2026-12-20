---
title: Lambdas and Functional Programming
part: Part III · The Standard Library
focus: ★★★ Core
time: 7 h
summary: Functions as values. Lambda syntax and what the compiler generates (a closure class with operator()); captures by value and by reference, init-captures, capturing this and *this, mutable lambdas; generic lambdas and template lambdas; immediately invoked lambdas; recursive lambdas with deducing this (C++23); dangling captures and how to avoid them; std::function and std::move_only_function (type erasure, and what it costs); std::invoke, std::bind_front and pointers to members; higher-order functions: composition, currying, memoisation. Project: a functional numerical toolkit where derivatives, integrals, root finders and function composition are all higher-order functions.
---

A **lambda expression** creates a function object right where you need it: a comparator for `sort`, a predicate for `find_if`, a callback for an event, a step of a pipeline. Lambdas made the standard algorithms pleasant to use, and they let C++ code adopt the best ideas of **functional programming**: functions passed to and returned from other functions, small pure functions composed into bigger ones, and state captured explicitly. Unlike in many languages, C++ lambdas have no hidden cost: each is a small class the compiler can inline completely.

## 17.1 Syntax and what it means

```cpp
#include <algorithm>
#include <print>
#include <vector>

int main() {
    auto square = [](int x) { return x * x; };            // a lambda stored in a variable
    std::println("square(7) = {}", square(7));

    auto add = [](double a, double b) -> double {          // explicit return type
        return a + b;
    };
    std::println("add = {}", add(1, 2.5));

    std::vector<int> v{5, -3, 8, -1, 0};
    std::ranges::sort(v, [](int a, int b) { return std::abs(a) < std::abs(b); });   // inline comparator
    for (int x : v) std::print("{} ", x);
    std::println("");
}
```

The parts: `[captures](parameters) specifiers -> return_type { body }`. The return type is usually deduced. Each lambda expression creates a **closure**: an object of a unique, unnamed class type with an `operator()`. Conceptually, `[](int x) { return x * x; }` is

```cpp norun
class __lambda_1 {
public:
    int operator()(int x) const { return x * x; }   // const by default
};
```

and the captured variables become data members. That's why lambdas are as fast as hand-written function objects: the call is a direct, inlinable member function call.

## 17.2 Captures

A lambda can use its parameters, global and `static` variables, and constants; to use **local variables** of the enclosing function, it must **capture** them:

```cpp
#include <print>
#include <string>
#include <vector>

int main() {
    double threshold = 2.5;
    int calls = 0;
    std::string label = "big";

    auto by_value = [threshold](double x) { return x > threshold; };     // copies threshold now
    auto by_ref = [&calls](double x) { ++calls; return x; };             // refers to calls
    auto all_val = [=](double x) { return x > threshold ? label : "small"; };   // copy whatever is used
    auto all_ref = [&] { ++calls; };                                      // refer to whatever is used
    auto mixed = [=, &calls](double x) { ++calls; return x * threshold; };

    threshold = 100.0;                                   // doesn't affect by_value's copy
    std::println("by_value(3) = {}", by_value(3.0));
    by_ref(1); all_ref(); mixed(2);
    std::println("calls = {}, all_val(3) = {}", calls, all_val(3.0));

    // init-capture: create a new member, possibly by moving
    std::vector<int> big(1'000'000, 1);
    auto owner = [data = std::move(big)] { return data.size(); };        // the closure owns the vector
    std::println("closure holds {} elements, big now has {}", owner(), big.size());

    auto counter = [n = 0]() mutable { return ++n; };                   // mutable: may modify its copies
    counter(); counter();
    std::println("third call returns {}", counter());
}
```

- `[x]` captures by **value**: a copy made when the lambda is *created*. Later changes to `x` aren't seen.
- `[&x]` captures by **reference**: the lambda refers to the variable itself, which must outlive the lambda.
- `[=]` and `[&]` capture, by value or by reference, every local variable the body uses. Explicit lists are clearer and safer; many style guides prefer them.
- An **init-capture** `[name = expr]` creates a member initialised from any expression, which allows moving (`[v = std::move(v)]`) and renaming.
- The call operator is `const` by default, so by-value captures can't be modified; **`mutable`** lifts that, and the lambda then keeps state between calls (each copy of the lambda has its own state).

### Capturing this

Inside a member function, `[this]` captures the object pointer, so the lambda can use members; `[*this]` (C++17) captures a **copy** of the whole object. Note that `[=]` used to capture `this` implicitly, which is deprecated since C++20 because it looks like a copy but isn't.

```cpp
#include <functional>
#include <print>
#include <vector>

class Thermostat {
public:
    explicit Thermostat(double target) : target_(target) {}
    std::function<bool(double)> too_cold_checker() const {
        return [this](double t) { return t < target_; };          // refers to *this: must outlive the lambda
    }
    std::function<bool(double)> snapshot_checker() const {
        return [*this](double t) { return t < target_; };         // a copy: independent of the original
    }
    void set(double t) { target_ = t; }
private:
    double target_;
};

int main() {
    Thermostat th(20.0);
    auto live = th.too_cold_checker();
    auto snap = th.snapshot_checker();
    th.set(15.0);
    std::println("18 too cold? live: {}, snapshot: {}", live(18.0), snap(18.0));
}
```

### Dangling captures

A reference capture (or a captured `this`, pointer or `string_view`) dangles if the lambda outlives the variable, which happens when a lambda is **returned**, **stored** (as a callback) or **run later** (in another thread):

```cpp error
#include <functional>
#include <print>

std::function<int()> make_counter() {
    int count = 0;
    return [&count] { return ++count; };       // BUG: count dies when make_counter returns
}

int main() {
    auto c = make_counter();
    std::println("{}", c());
}
```

AddressSanitizer reports a *stack-use-after-return* (or the program prints garbage). The rule: **if a lambda escapes the scope it was created in, capture by value (or by move).** Use reference captures for lambdas that are called immediately, such as algorithm arguments.

:::quiz multi
`int x = 1; auto f = [x]() mutable { return ++x; }; auto g = f;` Which statements are true? (Select all that apply.)
- [x] `f()` returns 2, and a second `f()` returns 3
- [x] `g()` returns 2 the first time it is called, even after calls to `f`, because `g` is a copy made before `f` was ever called
- [ ] After calling `f()`, the local variable `x` is 2
- [x] Without `mutable`, `++x` inside the lambda doesn't compile
> The capture copies `x` into the closure, and `mutable` lets the closure modify its own copy, so `f` counts 2, 3, …; the outer `x` stays 1. Copying a closure copies its captured state at that moment: `g` was copied from a fresh `f`, so its own counter starts from 1 and its first call returns 2. A non-mutable lambda's `operator()` is `const`, so modifying a by-value capture is an error.
:::

## 17.3 Generic and template lambdas

A lambda with `auto` parameters is a **generic lambda**: its `operator()` is a template. C++20 also allows an explicit template parameter list, useful when you need the type's name or several parameters of the same type:

```cpp
#include <print>
#include <string>
#include <vector>

int main() {
    auto twice = [](const auto& x) { return x + x; };
    std::println("{} {} {}", twice(21), twice(1.25), twice(std::string("ab")));

    auto same_type_max = []<typename T>(const T& a, const T& b) { return a < b ? b : a; };
    std::println("{}", same_type_max(3, 7));
    // same_type_max(3, 7.5);                               // error: T can't be both int and double

    auto size_of_elements = []<typename T>(const std::vector<T>&) { return sizeof(T); };
    std::println("vector<double> elements are {} bytes", size_of_elements(std::vector<double>{}));

    auto print_all = [](const auto&... xs) { ((std::print("{} ", xs)), ...); std::println(""); };
    print_all(1, "two", 3.0);
}
```

## 17.4 Useful idioms

**Immediately invoked lambdas** initialise a `const` variable with logic that would otherwise need a mutable temporary:

```cpp
#include <print>
#include <string>

int main() {
    int verbosity = 2;
    const std::string level = [&] {
        switch (verbosity) {
            case 0: return "quiet";
            case 1: return "normal";
            default: return "verbose";
        }
    }();                                                   // note the () at the end: called right away
    std::println("level = {}", level);
}
```

**Recursive lambdas.** A lambda can't name itself, but C++23's **deducing this** lets its first parameter be the closure object:

```cpp
#include <print>

int main() {
    auto fib = [](this auto self, int n) -> long long {
        return n < 2 ? n : self(n - 1) + self(n - 2);
    };
    auto gcd = [](this auto self, long long a, long long b) -> long long {
        return b == 0 ? a : self(b, a % b);
    };
    std::println("fib(30) = {}, gcd(1071, 462) = {}", fib(30), gcd(1071, 462));
}
```

**Overload sets** from lambdas (the `overloaded` helper from Module 10) are the idiomatic way to visit variants.

**`constexpr` lambdas**: a lambda whose body qualifies is implicitly `constexpr`, so it can be used in constant expressions (`static_assert(square(4) == 16)`).

## 17.5 Storing callables: std::function and friends

Every lambda has its own type, so a variable or container that must hold *different* callables needs **type erasure**: `std::function<R(Args...)>` can hold any callable with a compatible signature, whether a lambda, a function pointer or a function object:

```cpp
#include <cmath>
#include <functional>
#include <map>
#include <memory>
#include <print>
#include <string>

double half(double x) { return x / 2; }

int main() {
    std::map<std::string, std::function<double(double)>> ops{
        {"sqrt", [](double x) { return std::sqrt(x); }},
        {"half", half},                                         // a plain function
        {"scale", [k = 3.0](double x) { return k * x; }},       // a lambda with state
    };
    for (const auto& [name, f] : ops) std::println("{}(16) = {}", name, f(16.0));

    std::function<void()> empty;
    std::println("empty is callable? {}", static_cast<bool>(empty));   // calling it throws bad_function_call

    // std::function requires a copyable callable; move_only_function (C++23) doesn't
    std::move_only_function<int()> owner = [p = std::make_unique<int>(42)] { return *p; };
    std::println("move-only function returns {}", owner());
}
```

The flexibility costs something: `std::function` may **heap-allocate** to store a large callable (small ones fit in an internal buffer), and every call goes through an indirect call that the compiler usually can't inline. So:

- to **accept** a callable in a function that calls it right away, use a template or a constrained `auto` parameter (`void apply(std::invocable<double> auto f)`): zero overhead;
- to **store** callables of varying types (callbacks, a table of operations, a task queue), use `std::function` or `std::move_only_function`;
- C++26 adds `std::function_ref`, a non-owning, cheap-to-pass reference to any callable.

### Calling things uniformly: std::invoke and pointers to members

`std::invoke(f, args...)` calls anything callable, including **pointers to member functions and data members**, which can't be called with plain `f(args)` syntax. The standard algorithms use it internally, which is why projections like `&Element::z` work (Module 15):

```cpp
#include <functional>
#include <print>
#include <string>

struct Particle {
    std::string name;
    double mass;
    double energy(double v) const { return 0.5 * mass * v * v; }
};

int main() {
    Particle p{"proton", 1.6726e-27};
    auto member_fn = &Particle::energy;                       // pointer to member function
    auto member_data = &Particle::name;                       // pointer to data member
    std::println("{}: {:.3e} J", std::invoke(member_data, p), std::invoke(member_fn, p, 1.0e6));
    std::println("{:.3e} J", (p.*member_fn)(2.0e6));          // the raw syntax: .* and ->*

    auto ten_minus = std::bind_front(std::minus<>{}, 10);      // fix the first argument(s)
    std::println("10 - 3 = {}", ten_minus(3));
}
```

`std::bind_front` (C++20) fixes leading arguments; a lambda (`[](int x) { return 10 - x; }`) usually reads better. The older `std::bind` with placeholders is best avoided.

## 17.6 Higher-order functions

A **higher-order function** takes or returns functions. With lambdas, this is natural in C++, and fully inlined when the types are known at compile time:

```cpp
#include <cmath>
#include <map>
#include <print>

auto compose(auto f, auto g) {                    // (f . g)(x) = f(g(x))
    return [=](auto x) { return f(g(x)); };
}

auto times(double k) {                            // returns a new function
    return [k](double x) { return k * x; };
}

auto memoize(auto f) {                            // caches results of a pure function of one int
    return [f, cache = std::map<int, long long>{}](int n) mutable {
        if (auto it = cache.find(n); it != cache.end()) return it->second;
        long long r = f(n);
        cache.emplace(n, r);
        return r;
    };
}

int main() {
    auto f = compose([](double x) { return std::sin(x); }, times(2.0));   // sin(2x)
    std::println("sin(2 * 0.5) = {:.6f}", f(0.5));

    auto slow_square = [](int n) { long long s = 0; for (int i = 0; i < n; ++i) s += n; return s; };
    auto fast = memoize(slow_square);
    std::println("{} {} {}", fast(30000), fast(30000), fast(5));      // the second call is a lookup
}
```

Functional style in C++ means: prefer **pure functions** (output depends only on input, no side effects), **immutable** values (`const` by default), and composition of small functions, while still using mutation where it is clearer or faster. Pure functions are easy to test, safe to call from several threads, and easy to memoise.

:::quiz single
`auto make() { int n = 5; return [n]() mutable { return ++n; }; }` and then `auto f = make(); f(); auto g = f; g(); std::println("{}", f());`. What is printed?
- [ ] `6`
- [x] `7`
- [ ] `8`
- [ ] Undefined behaviour, because `n` died when `make` returned
> `n` is captured by value, so the closure owns its own copy (no dangling). The first `f()` makes it 6. `g` is a copy of `f` taken at that point, so `g()` increments *g's* copy to 7, leaving `f`'s at 6. The final `f()` returns 7.
:::

:::exercise Function combinators
Write these higher-order functions (as function templates or functions with `auto` parameters):

- `compose(f, g)`: returns a function computing `f(g(x))`.
- `repeat(f, n)`: returns a function computing `f` applied `n` times (`n = 0` is the identity).
- `curry2(f)`: for a two-argument `f`, returns a function taking `a` that returns a function taking `b` and computes `f(a, b)`.
- `counted(f, int& counter)`: returns a function that behaves like `f` but increments `counter` on every call.

```cpp starter
auto compose(auto f, auto g) { return f; }
auto repeat(auto f, int n) { return f; }
auto curry2(auto f) { return f; }
auto counted(auto f, int& counter) { return f; }
```

```cpp solution
auto compose(auto f, auto g) {
    return [=](auto&& x) { return f(g(x)); };
}

auto repeat(auto f, int n) {
    return [=](auto x) {
        for (int i = 0; i < n; ++i) x = f(x);
        return x;
    };
}

auto curry2(auto f) {
    return [=](auto a) {
        return [=](auto b) { return f(a, b); };
    };
}

auto counted(auto f, int& counter) {
    return [f, &counter](auto&&... args) {
        ++counter;
        return f(args...);
    };
}
```

```cpp tests
#include <cmath>
#include <string>
int main() {
    auto inc = [](int x) { return x + 1; };
    auto dbl = [](int x) { return 2 * x; };
    check_eq("compose: dbl(inc(5))", compose(dbl, inc)(5), 12);
    check_eq("compose: inc(dbl(5))", compose(inc, dbl)(5), 11);
    check_eq("repeat inc 10 times", repeat(inc, 10)(0), 10);
    check_eq("repeat 0 times is identity", repeat(dbl, 0)(7), 7);
    check_eq("repeat dbl 10 times", repeat(dbl, 10)(1), 1024);
    auto halve = [](double x) { return x / 2; };
    check_close("repeat on doubles", repeat(halve, 3)(1.0), 0.125, 0.0);
    auto pow_c = curry2([](double b, double e) { return std::pow(b, e); });
    auto two_to = pow_c(2.0);
    check_close("curry2", two_to(10.0), 1024.0, 0.0);
    auto concat = curry2([](std::string a, std::string b) { return a + b; });
    check_eq("curry2 strings", concat("ab")("cd"), std::string("abcd"));
    int calls = 0;
    auto counted_inc = counted(inc, calls);
    counted_inc(1); counted_inc(2);
    auto add = counted([](int a, int b) { return a + b; }, calls);
    check_eq("counted with two args", add(3, 4), 7);
    check_eq("calls counted", calls, 3);
    return check_done();
}
```

**Line by line.** Every combinator returns a new lambda that captures the functions it was given **by value** (`[=]`), because the returned lambda outlives the call that created it; capturing `f` by reference would dangle. `repeat` takes its argument by value and updates its own copy, so the type of `x` is deduced at each call. `curry2` returns a lambda that returns a lambda: the inner one captures both `f` and `a`. `counted` is the exception that *must* capture by reference: the whole point is to update the caller's `counter`, so it is the caller's job to keep `counter` alive as long as the returned function is used. Its parameter pack `auto&&... args` accepts any number of arguments.
:::

:::exercise An event dispatcher with callbacks
Write a class `EventBus` that lets code subscribe callbacks to named events and publish events with a `double` payload:

- `int subscribe(const std::string& event, std::function<void(double)> callback)`: register a callback and return a unique subscription id;
- `bool unsubscribe(int id)`: remove that subscription (false if unknown);
- `int publish(const std::string& event, double value)`: call every callback subscribed to `event`, in subscription order, and return how many were called;
- callbacks may **unsubscribe themselves** (or others) while being called, which must not crash or skip anything unexpectedly: snapshot the list before calling.

```cpp starter
#include <functional>
#include <string>

class EventBus {
public:
    int subscribe(const std::string& event, std::function<void(double)> callback) { return 0; }
    bool unsubscribe(int id) { return false; }
    int publish(const std::string& event, double value) { return 0; }
};
```

```cpp solution
#include <algorithm>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

class EventBus {
public:
    int subscribe(const std::string& event, std::function<void(double)> callback) {
        int id = next_id_++;
        subs_[event].push_back({id, std::make_shared<std::function<void(double)>>(std::move(callback))});
        return id;
    }

    bool unsubscribe(int id) {
        for (auto& [event, list] : subs_) {
            auto it = std::ranges::find(list, id, &Sub::id);
            if (it != list.end()) { list.erase(it); return true; }
        }
        return false;
    }

    int publish(const std::string& event, double value) {
        auto found = subs_.find(event);
        if (found == subs_.end()) return 0;
        std::vector<Sub> snapshot = found->second;        // copies the shared_ptrs: callbacks stay alive
        int called = 0;
        for (const Sub& s : snapshot) {
            if (!still_subscribed(event, s.id)) continue; // removed by an earlier callback in this round
            (*s.fn)(value);
            ++called;
        }
        return called;
    }

private:
    struct Sub {
        int id;
        std::shared_ptr<std::function<void(double)>> fn;
    };
    bool still_subscribed(const std::string& event, int id) const {
        const auto& list = subs_.at(event);
        return std::ranges::find(list, id, &Sub::id) != list.end();
    }
    std::map<std::string, std::vector<Sub>> subs_;
    int next_id_ = 1;
};
```

```cpp tests
#include <string>
#include <vector>
int main() {
    EventBus bus;
    std::vector<std::string> log;
    int a = bus.subscribe("temp", [&](double v) { log.push_back("a" + std::to_string(static_cast<int>(v))); });
    int b = bus.subscribe("temp", [&](double v) { log.push_back("b" + std::to_string(static_cast<int>(v))); });
    bus.subscribe("pressure", [&](double) { log.push_back("p"); });
    check_eq("two temp callbacks", bus.publish("temp", 20), 2);
    check_eq("unknown event", bus.publish("wind", 5), 0);
    check("unsubscribe a", bus.unsubscribe(a));
    check("unsubscribe a twice fails", !bus.unsubscribe(a));
    check_eq("one left", bus.publish("temp", 21), 1);
    check_eq("order and payloads", log, std::vector<std::string>{"a20", "b20", "b21"});

    int self_id = 0;
    int self_calls = 0;
    self_id = bus.subscribe("tick", [&](double) { ++self_calls; bus.unsubscribe(self_id); });   // one-shot
    int victim = 0;
    bus.subscribe("tick", [&](double) { bus.unsubscribe(victim); });                              // removes a later one
    victim = bus.subscribe("tick", [&](double) { log.push_back("victim"); });
    check_eq("first tick: 2 callbacks run (victim removed before its turn)", bus.publish("tick", 0), 2);
    check_eq("second tick: only the remover is left", bus.publish("tick", 0), 1);
    check_eq("one-shot ran once", self_calls, 1);
    check("victim never ran", log.back() != "victim");
    (void)b;
    return check_done();
}
```

**Line by line.** Callbacks are stored as `std::function<void(double)>` because each subscriber passes a lambda of a different type. Each is held through a `std::shared_ptr`, so taking a snapshot of the list copies only pointers, and a callback that unsubscribes *itself* is not destroyed while it is still running (the snapshot keeps it alive). Iterating over the snapshot rather than the live vector avoids iterator invalidation when callbacks modify the subscriptions; checking `still_subscribed` before each call means a callback removed earlier in the same round isn't called. The tests' lambdas capture `log`, `bus` and the ids **by reference**, which is safe here because they all live in `main`, longer than the bus's use of them.
:::

## Challenge questions

**1.** Why is `std::sort(v.begin(), v.end(), [](int a, int b) { return a < b; })` typically faster than C's `qsort(v.data(), n, sizeof(int), compare)` with a function pointer?

:::answer Answer
`std::sort` is a template instantiated for the lambda's unique closure type, so the comparator is known at compile time and its body (`a < b`) is inlined into the sorting loops, which can then be optimised as a whole. `qsort` is compiled once, takes a function pointer and `void*` elements, so every comparison is an indirect function call that can't be inlined, plus pointer casts. The difference is commonly 2–5× for simple element types. The same reasoning is why a function template taking `auto f` beats a function taking `std::function`.
:::

**2.** A GUI framework stores `std::function<void()>` callbacks that capture `[this]`. The window object is destroyed while a callback is still registered, and the program crashes later. How should the code be structured?

:::answer Answer
The callback holds a raw `this` that dangles after the window is destroyed. Options: (1) unsubscribe in the destructor (an RAII subscription token whose destructor calls `unsubscribe` makes this automatic); (2) if windows are managed by `shared_ptr`, capture a `std::weak_ptr` (`[weak = weak_from_this()] { if (auto self = weak.lock()) self->on_click(); }`), so the callback does nothing once the window is gone; (3) give the callback only the data it needs, captured by value, instead of the whole object. Never let a reference capture outlive its object.
:::

**3.** Each lambda expression has a unique type, even two identical ones. What consequences does that have?

:::answer Answer
Two textually identical lambdas can't be assigned to each other, and a container can't directly hold lambdas of different types (you need `std::function` or similar type erasure). Every template taking a lambda is instantiated separately for each distinct lambda, which gives maximum optimisation but more code. Since C++20, capture-less lambdas are default-constructible and assignable, and a lambda can appear in unevaluated contexts (`decltype([]{})`), so its type can be used, e.g. as a comparator type of a `std::set`. Capture-less lambdas also convert implicitly to plain function pointers, which is how they are passed to C APIs.
:::

## Module project: a functional numerical toolkit

**Goal.** Build numerical methods as **higher-order functions** that take and return callables:

- `derivative(f, h)` returns a new function approximating `f′` (central difference), so `derivative(derivative(f))` approximates `f″`;
- `integral(f, a, b, n)` (composite Simpson's rule) and `antiderivative(f, a)` returning the function `x ↦ ∫ₐˣ f`;
- `newton(f, x0)` using `derivative(f)`, and `fixed_point(g, x0)`;
- `compose`, `sum_of(f, g)`, `product_of(f, g)`, `scale(k, f)` to build functions algebraically;
- a `Polynomial`-free demonstration: build `f(x) = e^{-x²} · cos(3x)` from smaller functions, compute its derivative and second derivative at several points (compared with the exact formulas), integrate it, and find its first positive root, then solve Kepler's equation `E − e sin E = M` for a satellite orbit both by Newton's method and by fixed-point iteration.

:::answer Full solution with line-by-line explanation
```cpp
#include <cmath>
#include <functional>
#include <numbers>
#include <print>
#include <stdexcept>

// ---- building functions --------------------------------------------------------------------------
auto compose(auto f, auto g) { return [=](double x) { return f(g(x)); }; }
auto sum_of(auto f, auto g) { return [=](double x) { return f(x) + g(x); }; }
auto product_of(auto f, auto g) { return [=](double x) { return f(x) * g(x); }; }
auto scale(double k, auto f) { return [=](double x) { return k * f(x); }; }

// ---- calculus as higher-order functions -------------------------------------------------------------
auto derivative(auto f, double h = 1e-4) {
    return [=](double x) { return (f(x + h) - f(x - h)) / (2 * h); };   // O(h^2) central difference
}

double integral(auto f, double a, double b, int n = 1000) {          // composite Simpson's rule
    if (n % 2) ++n;
    double h = (b - a) / n, s = f(a) + f(b);
    for (int i = 1; i < n; ++i) s += f(a + i * h) * (i % 2 ? 4 : 2);
    return s * h / 3;
}

auto antiderivative(auto f, double a) {
    return [=](double x) { return integral(f, a, x); };
}

double newton(auto f, double x0, double tol = 1e-13, int max_iter = 50) {
    auto df = derivative(f, 1e-6);
    double x = x0;
    for (int i = 0; i < max_iter; ++i) {
        double step = f(x) / df(x);
        x -= step;
        if (std::abs(step) < tol * (1 + std::abs(x))) return x;
    }
    throw std::runtime_error("newton: no convergence");
}

std::pair<double, int> fixed_point(auto g, double x0, double tol = 1e-13, int max_iter = 10'000) {
    double x = x0;
    for (int i = 1; i <= max_iter; ++i) {
        double next = g(x);
        if (std::abs(next - x) < tol) return {next, i};
        x = next;
    }
    throw std::runtime_error("fixed_point: no convergence");
}

int main() {
    // f(x) = exp(-x^2) * cos(3x), assembled from small functions
    auto square = [](double x) { return x * x; };
    auto neg = [](double x) { return -x; };
    auto gauss = compose([](double u) { return std::exp(u); }, compose(neg, square));
    auto cos3 = compose([](double u) { return std::cos(u); }, scale(3.0, [](double x) { return x; }));
    auto f = product_of(gauss, cos3);

    auto df = derivative(f);
    auto d2f = derivative(df);
    auto df_exact = [](double x) { return std::exp(-x * x) * (-2 * x * std::cos(3 * x) - 3 * std::sin(3 * x)); };
    auto d2f_exact = [](double x) {
        return std::exp(-x * x) * ((4 * x * x - 11) * std::cos(3 * x) + 12 * x * std::sin(3 * x));
    };
    std::println("   x        f(x)       f'(x) error   f''(x) error");
    for (double x : {0.0, 0.4, 1.0, 1.7}) {
        std::println("{:4.1f} {:+.8f}    {:9.1e}     {:9.1e}", x, f(x),
                     std::abs(df(x) - df_exact(x)), std::abs(d2f(x) - d2f_exact(x)));
    }

    double I = integral(f, -10, 10);
    double exact = std::sqrt(std::numbers::pi) * std::exp(-9.0 / 4.0);   // integral of exp(-x^2) cos(3x)
    std::println("\nintegral over the real line: {:.12f} (exact {:.12f})", I, exact);
    auto F = antiderivative(f, 0.0);
    std::println("F(x) = integral from 0 to x: F(0.5) = {:.10f}, F'(0.5) = {:.10f} = f(0.5) = {:.10f}",
                 F(0.5), derivative(F)(0.5), f(0.5));

    double root = newton(f, 0.5);
    std::println("first positive root of f: {:.15f} (exact pi/6 = {:.15f})", root, std::numbers::pi / 6);

    // Kepler's equation for an orbit with eccentricity e = 0.6 at mean anomaly M = 1.2 rad
    const double e = 0.6, M = 1.2;
    double E_newton = newton([=](double E) { return E - e * std::sin(E) - M; }, M);
    auto [E_fixed, iters] = fixed_point([=](double E) { return M + e * std::sin(E); }, M);
    std::println("\nKepler: Newton E = {:.15f}; fixed point E = {:.15f} after {} iterations", E_newton, E_fixed, iters);
    double true_anomaly = 2 * std::atan(std::sqrt((1 + e) / (1 - e)) * std::tan(E_newton / 2));
    std::println("true anomaly {:.6f} rad, distance r/a = {:.6f}", true_anomaly, 1 - e * std::cos(E_newton));
}
```

**Functions from functions.** Every combinator returns a lambda capturing its inputs **by value**, so the result is a self-contained object that can be stored and passed around. `f` is a closure containing closures (exp ∘ (−·) ∘ square, times cos ∘ 3x); its type is a deeply nested lambda type, but since all types are known at compile time, evaluating `f(x)` inlines to straight-line code, as fast as writing `std::exp(-x*x) * std::cos(3*x)` by hand.

**Derivatives of derivatives.** `derivative` returns a new function, so `derivative(derivative(f))` gives a second derivative with no extra code. The central difference has error O(h²) ≈ 10⁻⁸ in principle, but rounding error ε·|f|/h also matters: with h = 10⁻⁴ the first derivative is accurate to better than 10⁻⁷, and the nested second derivative (rounding error amplified by about 1/h²) only to about 10⁻⁶ at worst. Module 9's dual numbers give exact derivatives instead; here the point is the functional structure.

**Integrals.** Simpson's rule on [−10, 10] with 1000 intervals reproduces the Fourier transform of a Gaussian, √π·e^{−9/4} ≈ 0.18680, to about 10 digits. `antiderivative` returns a function that integrates on demand; differentiating it gives back `f` (the fundamental theorem of calculus, checked numerically).

**Roots.** The first positive zero of `cos(3x)` is π/6, found by Newton's method from 0.5 in a few iterations. Kepler's equation `E − e sin E = M` is solved both by Newton's method (quadratic convergence, about 5 iterations) and by the fixed-point iteration `E ← M + e sin E`, which converges because |e cos E| < 1, but only linearly: 15 iterations here for 13 digits, and very slowly as e → 1, where Newton's method is the only practical choice.

**Extensions.** Make `derivative` choose `h` adaptively (Richardson extrapolation); write `taylor(f, x0, n)` returning the Taylor polynomial as a function; a `memoize` wrapper keyed on `double` for expensive functions; vector-valued versions (gradients, Jacobians) with `std::array`; replace `auto` parameters with `std::invocable<double> auto` and see the error messages improve when passing a wrong callable.
:::
