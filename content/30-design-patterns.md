---
title: "Design Patterns in Modern C++"
part: Part VII · Going Further
focus: ★★ Useful
time: 8 h
summary: The classic patterns as they are written today — strategy and visitor with lambdas and variants, type erasure, factories and the hidden implementation, and CRTP, decorator, observer and singleton — with the reasons for and against each. Project — a small type-erased drawing library.
---

A **design pattern** is a name for a solution that keeps coming back. The names are worth learning because they shorten conversations. The code in the old books, often a hierarchy of classes with virtual functions, has mostly been replaced by something shorter. This module shows both the idea and today's form.

## 30.1 Strategy and visitor

**Strategy**: one step of an algorithm should be exchangeable. The 1994 form is an abstract base class with one subclass per variant. Today you pass a callable. A template parameter costs nothing at run time; `std::function` costs an indirect call but can be stored and changed later.

**Visitor**: you have a *fixed* set of types and want to add new *operations* without touching them. With `std::variant` and an overload set of lambdas, that's a few lines:

```cpp
#include <functional>
#include <print>
#include <string>
#include <variant>
#include <vector>

template <class... F> struct overloaded : F... { using F::operator()...; };

struct Circle { double r; };
struct Rect { double w, h; };
using Shape = std::variant<Circle, Rect>;

double area(const Shape& s) {
    return std::visit(overloaded{[](const Circle& c) { return 3.14159265 * c.r * c.r; },
                                 [](const Rect& r) { return r.w * r.h; }}, s);
}

struct Report {                                             // strategy: the format is a member you can exchange
    std::function<std::string(double)> format = [](double x) { return std::format("{:.2f}", x); };
    void print(const std::vector<Shape>& v) const { for (const auto& s : v) std::print("{} ", format(area(s))); std::println(""); }
};

int main() {
    std::vector<Shape> v{Circle{1}, Rect{2, 3}};
    Report r;
    r.print(v);
    r.format = [](double x) { return std::format("[{:.0f}]", x); };
    r.print(v);
}
```

Virtual functions and visitors open opposite doors:

| | Easy to add a new type | Easy to add a new operation |
|---|---|---|
| virtual functions | yes: one new class | no: every class changes |
| variant + visit | no: every visit changes, and the compiler lists the places | yes: one new function |

:::quiz single
A compiler has about 30 kinds of syntax-tree nodes that rarely change, but you add a new analysis every month. Which design fits?
- [ ] A base class with one virtual function per analysis
- [x] A variant of node types and one visiting function per analysis
- [ ] One class with 30 flags
- [ ] A singleton
> The set of types is stable and the set of operations grows. That's the case for the visitor.
:::

## 30.2 Type erasure

`std::function<int(int)>` holds a function pointer, a lambda or any object you can call, and none of these types derive from a common base. The technique is called **type erasure**. It has three parts: an abstract *concept* (what we need), a *model* template that adapts any type to it, and an outer class with value semantics that owns the model.

```cpp
#include <memory>
#include <print>
#include <string>
#include <vector>

class Printable {
    struct Concept {
        virtual ~Concept() = default;
        virtual std::string text() const = 0;
        virtual std::unique_ptr<Concept> clone() const = 0;
    };
    template <class T> struct Model final : Concept {
        T value;
        explicit Model(T v) : value(std::move(v)) {}
        std::string text() const override { return describe(value); }       // a free function, found by its argument
        std::unique_ptr<Concept> clone() const override { return std::make_unique<Model>(*this); }
    };
    std::unique_ptr<Concept> self_;
public:
    template <class T> Printable(T v) : self_(std::make_unique<Model<T>>(std::move(v))) {}
    Printable(const Printable& o) : self_(o.self_->clone()) {}
    Printable(Printable&&) noexcept = default;
    Printable& operator=(Printable o) noexcept { self_ = std::move(o.self_); return *this; }
    std::string text() const { return self_->text(); }
};

struct Atom { std::string symbol; };                        // knows nothing about Printable
std::string describe(const Atom& a) { return "atom " + a.symbol; }
struct Photon { double ev; };
std::string describe(const Photon& p) { return std::format("photon {} eV", p.ev); }

int main() {
    std::vector<Printable> v{Atom{"Fe"}, Photon{2.5}};
    auto copy = v;                                          // a real, deep copy
    v[0] = Photon{1.0};
    std::println("{}; {}", copy[0].text(), v[0].text());
}
```

`Atom` needs no base class and no virtual functions. You can put types from somebody else's library into the vector. The virtual call is still there, but it is a detail inside `Printable`.

:::quiz multi
What does type erasure give you that a plain base class doesn't?
- [x] Types take part without deriving from anything
- [x] The objects behave like values: they can be copied and stored in a vector
- [ ] Calls without any indirection
- [x] Users don't see pointers
> There is still one virtual call per operation, and usually one allocation per object. `std::function` avoids the allocation for small objects.
:::

:::exercise A small function wrapper
Write `class Action`: it can hold anything callable without arguments (result ignored) and is move-only. `Action a{f}; a();` calls it. A default-constructed `Action` does nothing when called, and `explicit operator bool` says whether there is something to call.

```cpp starter
#include <functional>
class Action {
public:
    Action() = default;
    template <class F> Action(F) {}
    void operator()() {}
    explicit operator bool() const { return true; }
};
```

```cpp solution
#include <memory>
#include <utility>
class Action {
    struct Concept { virtual ~Concept() = default; virtual void call() = 0; };
    template <class F> struct Model final : Concept {
        F f;
        explicit Model(F g) : f(std::move(g)) {}
        void call() override { f(); }
    };
    std::unique_ptr<Concept> self_;
public:
    Action() = default;
    template <class F> Action(F f) : self_(std::make_unique<Model<F>>(std::move(f))) {}
    void operator()() { if (self_) self_->call(); }
    explicit operator bool() const { return self_ != nullptr; }
};
```

```cpp tests
#include <memory>
#include <utility>
int main() {
    int n = 0;
    Action a{[&n] { n += 5; }};
    a(); a();
    check_eq("called twice", n, 10);
    auto p = std::make_unique<int>(7);
    Action b{[q = std::move(p), &n] { n = *q; }};            // move-only capture
    Action c = std::move(b);
    c();
    check_eq("moved action", n, 7);
    Action empty;
    empty();
    check("empty is false", !empty);
    check("full is true", static_cast<bool>(c));
    return check_done();
}
```

**Line by line.** `Concept` says what we need: one `call`. `Model<F>` stores the callable itself and forwards. The `unique_ptr` makes `Action` move-only, so callables with move-only captures work. `operator()` checks for an empty action first.
:::

## 30.3 Making objects, and hiding them

A **factory** makes an object whose exact type is decided at run time, for example by a name in a file. Keep a map from the name to a function that builds the object. New types register themselves, and the factory never changes.

The **pimpl** idiom (pointer to implementation, a form of the *bridge* pattern) moves all data members into a hidden struct. The header then contains only a pointer. Changing the hidden part doesn't recompile the users, and the size of the class stays the same for ever, which matters for shared libraries.

```cpp
#include <functional>
#include <map>
#include <memory>
#include <print>
#include <stdexcept>
#include <string>

struct Potential { virtual ~Potential() = default; virtual double energy(double r) const = 0; };
using Maker = std::function<std::unique_ptr<Potential>()>;
std::map<std::string, Maker>& registry() { static std::map<std::string, Maker> m; return m; }
std::unique_ptr<Potential> make(const std::string& name) {
    if (auto it = registry().find(name); it != registry().end()) return it->second();
    throw std::invalid_argument("unknown potential: " + name);
}
struct Harmonic : Potential { double energy(double r) const override { return 0.5 * r * r; } };
struct Coulomb : Potential { double energy(double r) const override { return 1.0 / r; } };
const bool registered = (registry()["harmonic"] = [] { return std::make_unique<Harmonic>(); },
                         registry()["coulomb"] = [] { return std::make_unique<Coulomb>(); }, true);

// ---- widget.h: all a user sees ----
class Widget {
    struct Impl;
    std::unique_ptr<Impl> p_;
public:
    Widget();
    ~Widget();                                              // must be defined where Impl is complete
    int next();
};
// ---- widget.cpp ----
struct Widget::Impl { int counter = 41; };
Widget::Widget() : p_(std::make_unique<Impl>()) {}
Widget::~Widget() = default;
int Widget::next() { return ++p_->counter; }

int main() {
    for (const char* name : {"harmonic", "coulomb"}) std::println("{}: {}", name, make(name)->energy(2.0));
    std::println("{}", Widget{}.next());
    std::println("registered: {}", registered);
}
```

:::quiz single
Why must the destructor of a pimpl class be defined in the `.cpp` file?
- [ ] Destructors can't be inline
- [x] `unique_ptr` needs the complete type of `Impl` to delete it, and only the `.cpp` file knows it
- [ ] Otherwise the memory leaks silently
- [ ] It makes the class trivially copyable
> A destructor written by the compiler inside the header would be compiled where `Impl` is only declared, and the compiler rejects that.
:::

## 30.4 CRTP, decorator, observer, singleton

**CRTP**: a class passes itself to its base template, `struct X : Base<X>`. The base can then call functions of `X` without virtual dispatch and add features to it. Since C++23 an explicit object parameter (`this auto& self`) does the same with less noise.

**Decorator**: an object with the same interface wraps another one and adds something: buffering, logging, a discount. **Observer**: interested parties register a callback and are told about changes. Its classic bug is a callback into an object that has already died, so give back a handle that unregisters in its destructor.

**Singleton**: a class with exactly one object. A function with a `static` local makes one, safely even with threads. Think twice: it is a global variable with a nicer name. It hides dependencies and makes testing hard. Most of the time you should create one object in `main` and pass it on.

```cpp
#include <functional>
#include <map>
#include <print>

struct Counted {                                            // a mixin for any class, C++23 style
    template <class Self> auto& twice(this Self&& self) { self.step(); self.step(); return self; }
};
struct Walker : Counted { int pos = 0; void step() { pos += 3; } };

class Signal {
    std::map<int, std::function<void(int)>> slots_;
    int next_ = 0;
public:
    class Handle {                                          // RAII: unregisters when it dies
        Signal* s_; int id_;
    public:
        Handle(Signal* s, int id) : s_(s), id_(id) {}
        Handle(const Handle&) = delete;
        Handle& operator=(const Handle&) = delete;
        ~Handle() { s_->slots_.erase(id_); }
    };
    [[nodiscard]] Handle connect(std::function<void(int)> f) { slots_[next_] = std::move(f); return Handle{this, next_++}; }
    void emit(int x) const { for (const auto& [id, f] : slots_) f(x); }
};

int main() {
    Walker w;
    std::println("pos {}", w.twice().pos);
    Signal temperature;
    auto a = temperature.connect([](int t) { std::println("log {}", t); });
    {
        auto b = temperature.connect([](int t) { std::println("alarm {}", t); });
        temperature.emit(90);
    }                                                       // b is gone, and so is its callback
    temperature.emit(20);
}
```

:::quiz multi
Which are good reasons to avoid a singleton?
- [x] Functions that use it don't show it in their parameters
- [x] Tests influence each other through it
- [ ] A static local variable isn't safe with threads
- [x] Some day you may need two
> Since C++11 the initialisation of a static local is thread-safe. *Using* the object from several threads still needs a lock.
:::

## Module project: drawings without a base class

:::exercise A type-erased scene
Write `class Drawable` (copyable, type-erased) and `struct Scene`. A type `T` can be drawn if there is a free function `std::string draw(const T&)`. `Scene` offers `add(Drawable)`, `std::string render() const` (all drawings joined by single spaces), and `undo()`, which removes the last addition (no effect if empty). A `Scene` itself must be drawable: `draw(scene)` gives its rendering in brackets, so scenes can be nested.

```cpp starter
#include <string>
#include <vector>
struct Drawable { template <class T> Drawable(const T&) {} };
struct Scene {
    void add(Drawable) {}
    void undo() {}
    std::string render() const { return ""; }
};
std::string draw(const Scene&) { return "[]"; }
```

```cpp solution
#include <memory>
#include <string>
#include <utility>
#include <vector>
class Drawable {
    struct Concept {
        virtual ~Concept() = default;
        virtual std::string do_draw() const = 0;
        virtual std::unique_ptr<Concept> clone() const = 0;
    };
    template <class T> struct Model final : Concept {
        T v;
        explicit Model(T x) : v(std::move(x)) {}
        std::string do_draw() const override { return draw(v); }
        std::unique_ptr<Concept> clone() const override { return std::make_unique<Model>(*this); }
    };
    std::unique_ptr<Concept> self_;
public:
    template <class T> Drawable(T x) : self_(std::make_unique<Model<T>>(std::move(x))) {}
    Drawable(const Drawable& o) : self_(o.self_->clone()) {}
    Drawable(Drawable&&) noexcept = default;
    Drawable& operator=(Drawable o) noexcept { self_ = std::move(o.self_); return *this; }
    friend std::string draw(const Drawable& d) { return d.self_->do_draw(); }
};
struct Scene {
    std::vector<Drawable> items;
    void add(Drawable d) { items.push_back(std::move(d)); }
    void undo() { if (!items.empty()) items.pop_back(); }
    std::string render() const {
        std::string s;
        for (const auto& d : items) { if (!s.empty()) s += ' '; s += draw(d); }
        return s;
    }
};
std::string draw(const Scene& s) { return "[" + s.render() + "]"; }
```

```cpp tests
struct Dot {}; std::string draw(const Dot&) { return "."; }
struct Line { int n; }; std::string draw(const Line& l) { return std::string(static_cast<std::size_t>(l.n), '-'); }
int main() {
    Scene s;
    s.add(Dot{}); s.add(Line{3});
    check_eq("two items", s.render(), std::string(". ---"));
    Scene t = s;
    t.undo();
    check_eq("the copy changed", t.render(), std::string("."));
    check_eq("the original didn't", s.render(), std::string(". ---"));
    t.add(s);
    check_eq("nested scene", t.render(), std::string(". [. ---]"));
    s.undo(); s.undo(); s.undo();
    check_eq("empty", s.render(), std::string(""));
    check_eq("nested copy is independent", t.render(), std::string(". [. ---]"));
    return check_done();
}
```

**Line by line.** The erased interface has two operations: draw and copy. `do_draw` has a different name so that the call `draw(v)` finds the free function for `T` by its argument type, even one declared after this class. The copy constructor clones, so copies are independent; assignment takes its parameter by value and moves, which handles self-assignment and exceptions. `Scene` holds values. Undo is just removing the last one. Because a scene has its own `draw`, it fits into a `Drawable` like any other type.
:::
