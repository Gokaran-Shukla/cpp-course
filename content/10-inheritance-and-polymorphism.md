---
title: Inheritance and Polymorphism
part: Part II · Core Modern C++
focus: ★★ Important
time: 9 h
summary: Deriving classes; public, protected and private access; constructing and destroying derived objects; virtual functions, override and final; abstract classes and interfaces; how dynamic dispatch works (the vtable, with a memory diagram); why a polymorphic base needs a virtual destructor; object slicing; owning polymorphic objects with unique_ptr; dynamic_cast; the non-virtual interface idiom; the cost of virtual calls; closed hierarchies with std::variant and std::visit as an alternative; composition over inheritance. Project: a symbolic expression tree with evaluation, printing, symbolic differentiation and simplification.
---

**Inheritance** lets a class build on another: a `Circle` *is a* `Shape`, so it can be used wherever a `Shape` is expected. Combined with **virtual functions**, this gives **run-time polymorphism**: code written against the base class calls the right derived-class behaviour, decided while the program runs. It is the classic object-oriented tool for plug-in architectures, GUI widgets, simulation components and syntax trees.

Modern C++ uses inheritance more sparingly than older object-oriented code did: value types, templates (Module 11) and `std::variant` often solve the same problems more simply and faster. This module teaches inheritance properly, including its pitfalls, and when to choose something else.

## 10.1 Deriving a class

```cpp
#include <print>
#include <string>
#include <utility>

class Animal {
public:
    explicit Animal(std::string name) : name_(std::move(name)) { std::println("Animal({})", name_); }
    const std::string& name() const { return name_; }
    void sleep() const { std::println("{} sleeps", name_); }
protected:
    int energy_ = 10;                     // accessible in derived classes, not outside
private:
    std::string name_;                    // accessible only in Animal
};

class Dog : public Animal {               // public inheritance: a Dog is an Animal
public:
    explicit Dog(std::string name) : Animal(std::move(name)) { std::println("Dog()"); }   // base first
    void fetch() {
        energy_ -= 2;                     // protected member: allowed
        std::println("{} fetches (energy {})", name(), energy_);   // name_ itself is private
    }
};

int main() {
    Dog rex("Rex");
    rex.fetch();
    rex.sleep();                          // inherited member function
    const Animal& a = rex;                // a Dog can be used as an Animal
    std::println("as an animal: {}", a.name());
}
```

- `class Dog : public Animal` makes every public member of `Animal` a public member of `Dog`. (*Private* and *protected* inheritance exist but mean "implemented in terms of", and are rarely the right tool; prefer a member.)
- **Construction** runs from the base down: the base-class constructor first (called in the initialiser list, or the default one), then the derived members, then the derived constructor body. **Destruction** runs in exactly the reverse order.
- `protected` members are visible to derived classes. Use them sparingly: every derived class can then break the base's invariant. Prefer private data with protected *functions*.

## 10.2 Virtual functions

A **virtual** function can be overridden in a derived class, and a call through a base-class reference or pointer runs the version of the object's **actual** (dynamic) type:

```cpp
#include <memory>
#include <numbers>
#include <print>
#include <vector>

class Shape {
public:
    virtual ~Shape() = default;                       // essential: see section 10.4
    virtual double area() const = 0;                  // pure virtual: no implementation here
    virtual const char* name() const { return "shape"; }
    void describe() const { std::println("{} with area {:.3f}", name(), area()); }
};

class Circle : public Shape {
public:
    explicit Circle(double r) : r_(r) {}
    double area() const override { return std::numbers::pi * r_ * r_; }
    const char* name() const override { return "circle"; }
private:
    double r_;
};

class Rectangle : public Shape {
public:
    Rectangle(double w, double h) : w_(w), h_(h) {}
    double area() const override { return w_ * h_; }
    const char* name() const override { return "rectangle"; }
private:
    double w_, h_;
};

class Square final : public Rectangle {               // final: no further derivation
public:
    explicit Square(double s) : Rectangle(s, s) {}
    const char* name() const override { return "square"; }
};

int main() {
    std::vector<std::unique_ptr<Shape>> shapes;
    shapes.push_back(std::make_unique<Circle>(1.0));
    shapes.push_back(std::make_unique<Rectangle>(2.0, 3.0));
    shapes.push_back(std::make_unique<Square>(1.5));

    double total = 0.0;
    for (const auto& s : shapes) {
        s->describe();                                // the right area() and name() for each object
        total += s->area();
    }
    std::println("total area {:.3f}", total);
}
```

Points to remember:

- **`override`** tells the compiler that the function is meant to override a base-class virtual function. If the signature doesn't match exactly (a missing `const`, a different parameter type), it's a compile-time error instead of a silent new function. Always write it.
- A **pure virtual** function (`= 0`) has no implementation in the base; a class with one is **abstract** and can't be instantiated. A class with only pure virtual functions (and a virtual destructor) is an **interface**.
- **`final`** on a class prevents derivation; on a function, further overriding. It also lets the compiler *devirtualise* calls.
- Dynamic dispatch only happens through **references and pointers**. Calling a virtual function on an object by value, or from within a constructor or destructor, calls the version of the class being constructed or destroyed, never a more derived one.

```cpp error
#include <print>

struct Base {
    virtual ~Base() = default;
    virtual void draw(int scale) const { std::println("Base::draw {}", scale); }
};

struct Derived : Base {
    void draw(double scale) const override {          // error: doesn't override (int vs double)
        std::println("Derived::draw {}", scale);
    }
};

int main() {
    Derived d;
    const Base& b = d;
    b.draw(2);
}
```

Without `override`, this would compile and `b.draw(2)` would silently call `Base::draw`, a bug that `override` turns into a compile error.

## 10.3 How dynamic dispatch works

Every object of a class with virtual functions contains a hidden pointer, the **vptr**, to a per-class table of function pointers, the **vtable**. A virtual call loads the vptr, loads the function pointer from the table at a fixed index, and calls it indirectly:

:::mem A virtual call goes through the object's vptr to its class's vtable
```cpp
std::unique_ptr<Shape> s = std::make_unique<Circle>(1.0);
double a = s->area();
```
@ 1 | The Circle on the heap starts with a vptr to Circle's vtable, then its data
stack main
  s : unique_ptr<Shape> -> #o1 *
heap
  #o1 : Circle = vptr->vtable_Circle | r_=1.0 *
static
  vtable_Circle : void*[3] = ~Circle | Circle::area | Circle::name
  vtable_Rectangle : void*[3] = ~Rectangle | Rectangle::area | Rectangle::name
@ 2 | s->area(): load the vptr, take entry 1 of the table, call Circle::area with this = the object
stack main
  s : unique_ptr<Shape> -> #o1
  a : double = 3.14159 *
heap
  #o1 : Circle = vptr->vtable_Circle | r_=1.0
static
  vtable_Circle : void*[3] = ~Circle | Circle::area | Circle::name
  vtable_Rectangle : void*[3] = ~Rectangle | Rectangle::area | Rectangle::name
:::

Consequences: a polymorphic object is 8 bytes larger (the vptr); a virtual call costs two dependent loads and an indirect branch, and usually **can't be inlined**, which blocks vectorisation and other optimisations. For a function called a few times that's irrelevant; for a tiny function called billions of times in a numerical inner loop, it can make code several times slower. Section 10.8 shows the alternatives.

```cpp
#include <print>

struct Plain { double x; };
struct Poly { virtual ~Poly() = default; double x; };

int main() {
    std::println("sizeof(Plain) = {}, sizeof(Poly) = {}", sizeof(Plain), sizeof(Poly));
}
```

## 10.4 The virtual destructor

Deleting a derived object through a base-class pointer calls the base destructor only, unless the destructor is **virtual**. That is undefined behaviour: the derived members are never destroyed (leaks), and the wrong size is passed to the allocator. AddressSanitizer catches it:

```cpp error
#include <memory>
#include <string>
#include <vector>

struct Base {
    ~Base() {}                          // NOT virtual
    int id = 0;
};

struct Derived : Base {
    std::vector<double> data = std::vector<double>(1000);   // owns heap memory
    std::string label = "a long label that lives on the heap";
};

int main() {
    std::unique_ptr<Base> p = std::make_unique<Derived>();
    // when p is destroyed: delete (Base*) -> only ~Base runs -> undefined behaviour
}
```

**Rule:** a class meant to be used polymorphically (it has any virtual function, or objects will be deleted through base pointers) must have a **public virtual destructor** (`virtual ~Base() = default;`) or, if it must never be deleted through a base pointer, a protected non-virtual one. `std::shared_ptr` happens to remember the right deleter from `make_shared<Derived>`, but don't rely on that.

## 10.5 Object slicing

Copying a derived object into a base-class **value** copies only the base part, and the copy is a genuine `Base`: the derived data and overrides are "sliced off":

```cpp
#include <print>

struct Shape {
    virtual ~Shape() = default;
    virtual const char* name() const { return "shape"; }
};
struct Circle : Shape {
    double r = 1.0;
    const char* name() const override { return "circle"; }
};

void by_value(Shape s) { std::println("by value: {}", s.name()); }        // slices
void by_reference(const Shape& s) { std::println("by reference: {}", s.name()); }

int main() {
    Circle c;
    by_value(c);
    by_reference(c);
    Shape copy = c;                       // sliced copy
    std::println("copy: {}", copy.name());
}
```

Polymorphic objects must be handled through references or pointers (usually `std::unique_ptr<Base>` for ownership). To prevent slicing by accident, many base classes **delete their copy operations**, or make them protected; if copying is needed, provide a virtual `clone()` that returns `std::unique_ptr<Base>`.

:::quiz multi
Which of these call `Circle::name()` when `c` is a `Circle` and `name` is virtual? (Select all that apply.)
- [x] `const Shape& r = c; r.name();`
- [ ] `Shape s = c; s.name();`
- [x] `Shape* p = &c; p->name();`
- [x] `std::unique_ptr<Shape> u = std::make_unique<Circle>(); u->name();`
- [ ] Calling `name()` inside `Shape`'s constructor while a `Circle` is being constructed
> Calls through references, raw pointers and smart pointers dispatch on the dynamic type. `Shape s = c;` makes a sliced `Shape` object, whose dynamic type really is `Shape`. During the base constructor the `Circle` part doesn't exist yet, so the object behaves as a `Shape`.
:::

## 10.6 dynamic_cast and type queries

`dynamic_cast<Derived*>(base_ptr)` checks at run time whether the object really is a `Derived` (or derived from it): it returns the converted pointer, or `nullptr` if not. With references it throws `std::bad_cast` instead.

```cpp
#include <memory>
#include <print>
#include <vector>

struct Particle { virtual ~Particle() = default; };
struct Charged : Particle { double q = -1.0; };
struct Neutral : Particle {};

int main() {
    std::vector<std::unique_ptr<Particle>> ps;
    ps.push_back(std::make_unique<Charged>());
    ps.push_back(std::make_unique<Neutral>());
    ps.push_back(std::make_unique<Charged>());
    double total_charge = 0.0;
    for (const auto& p : ps) {
        if (auto* c = dynamic_cast<const Charged*>(p.get())) total_charge += c->q;
    }
    std::println("total charge {}", total_charge);
}
```

A design that needs many `dynamic_cast`s is usually missing a virtual function: "if it's a Charged, do X" should be a virtual member `contribute_charge()` that `Neutral` implements as zero. `dynamic_cast` is useful at system boundaries (plug-ins, querying optional capabilities of an interface).

## 10.7 Designing hierarchies

- **Non-virtual interface (NVI).** Make the public functions non-virtual and have them call private or protected virtual functions. The base class then controls the invariant (checks, logging, locking) around every customisation point:

```cpp
#include <print>
#include <stdexcept>

class Integrator {
public:
    virtual ~Integrator() = default;
    double integrate(double a, double b, int n) const {         // non-virtual: enforces the contract
        if (n < 1) throw std::invalid_argument("n must be positive");
        if (a == b) return 0.0;
        return do_integrate(a, b, n);
    }
private:
    virtual double do_integrate(double a, double b, int n) const = 0;   // the customisation point
};

class Midpoint : public Integrator {
    double do_integrate(double a, double b, int n) const override {
        double h = (b - a) / n, s = 0.0;
        for (int i = 0; i < n; ++i) { double x = a + (i + 0.5) * h; s += x * x; }
        return s * h;
    }
};

int main() {
    Midpoint m;
    const Integrator& integ = m;
    std::println("integral of x^2 on [0, 3] = {:.6f}", integ.integrate(0.0, 3.0, 1000));
}
```

- **Liskov substitution.** A derived class must honour everything the base promises: it may accept more and guarantee more, never less. The classic violation: `Square : Rectangle` with a `set_width` that also changes the height breaks code that set the width and expected the height to stay. (Our `Square` above is fine because it is immutable.)
- **Composition over inheritance.** Use inheritance for "is a, substitutably"; use a member for "has a" or "is implemented using". A `Simulation` *has* an `Integrator`, it isn't one. Deep hierarchies are rigid; prefer shallow ones: an abstract interface and concrete leaf classes.

## 10.8 Closed sets of types: std::variant

When the set of alternatives is **fixed** and known in one place (the kinds of tokens in a parser, the shapes your program supports, the states of a state machine), **`std::variant<A, B, C>`** is often a better tool than inheritance. A variant holds exactly one of its alternatives, by value, with no heap allocation and no vptr; **`std::visit`** calls a function with the active alternative:

```cpp
#include <cmath>
#include <numbers>
#include <print>
#include <variant>
#include <vector>

struct Circle { double r; };
struct Rect { double w, h; };
struct Triangle { double a, b, c; };
using Shape = std::variant<Circle, Rect, Triangle>;

template <typename... Fs> struct overloaded : Fs... { using Fs::operator()...; };   // combine lambdas

double area(const Shape& s) {
    return std::visit(overloaded{
        [](const Circle& c) { return std::numbers::pi * c.r * c.r; },
        [](const Rect& r) { return r.w * r.h; },
        [](const Triangle& t) {                         // Heron's formula
            double p = (t.a + t.b + t.c) / 2;
            return std::sqrt(p * (p - t.a) * (p - t.b) * (p - t.c));
        },
    }, s);
}

int main() {
    std::vector<Shape> shapes{Circle{1.0}, Rect{2.0, 3.0}, Triangle{3.0, 4.0, 5.0}};
    double total = 0.0;
    for (const auto& s : shapes) total += area(s);
    std::println("total area {:.4f}, sizeof(Shape) = {}", total, sizeof(Shape));
    if (std::holds_alternative<Rect>(shapes[1])) std::println("shape 1 is a rectangle of width {}", std::get<Rect>(shapes[1]).w);
}
```

If you add a type to the variant and forget to handle it, `std::visit` fails to **compile**. The two designs are complementary (the *expression problem*):

| | Inheritance + virtual functions | `std::variant` + `std::visit` |
|---|---|---|
| Adding a new **type** | easy: write a new derived class | edit the variant and every visitor |
| Adding a new **operation** | edit the base and every class | easy: write a new visitor |
| Storage | heap, through pointers | in place, by value, contiguous |
| Open to types defined elsewhere (plug-ins) | yes | no |

:::quiz single
A base class `Sensor` has a virtual function `read()` and a non-virtual destructor. `std::unique_ptr<Sensor> p = std::make_unique<Thermometer>();` goes out of scope. What happens?
- [ ] `~Thermometer` and then `~Sensor` run, because `read()` is virtual
- [x] Undefined behaviour: only `~Sensor` is called through the base pointer
- [ ] A compile error, because `unique_ptr` requires a virtual destructor
- [ ] Nothing is destroyed until the program ends
> Deleting a derived object through a base pointer requires a virtual destructor; having other virtual functions doesn't make the destructor virtual. `unique_ptr<Sensor>`'s default deleter calls `delete` on a `Sensor*`, which is undefined behaviour here (in practice the derived members are never destroyed). Declare `virtual ~Sensor() = default;`.
:::

:::exercise A polymorphic shape hierarchy
Complete the hierarchy. `Shape` is an abstract base with a virtual destructor and pure virtual `area()`, `perimeter()` and `clone()` (returning `std::unique_ptr<Shape>`). Implement `Circle(r)`, `Rect(w, h)` and `Triangle(a, b, c)` (area by Heron's formula; throw `std::invalid_argument` if the sides violate the triangle inequality). Then write:

- `double total_area(const std::vector<std::unique_ptr<Shape>>& shapes)`;
- `std::vector<std::unique_ptr<Shape>> deep_copy(const std::vector<std::unique_ptr<Shape>>& shapes)` using `clone()`;
- `const Shape* largest(const std::vector<std::unique_ptr<Shape>>& shapes)` (by area; `nullptr` if empty).

```cpp starter
#include <memory>
#include <stdexcept>
#include <vector>

class Shape {
public:
    double area() const { return 0.0; }
};

double total_area(const std::vector<std::unique_ptr<Shape>>& shapes) { return 0.0; }
```

```cpp solution
#include <cmath>
#include <memory>
#include <numbers>
#include <stdexcept>
#include <vector>

class Shape {
public:
    virtual ~Shape() = default;
    virtual double area() const = 0;
    virtual double perimeter() const = 0;
    virtual std::unique_ptr<Shape> clone() const = 0;
protected:
    Shape() = default;
    Shape(const Shape&) = default;              // usable by clone() in derived classes, not for slicing
    Shape& operator=(const Shape&) = default;
};

class Circle final : public Shape {
public:
    explicit Circle(double r) : r_(r) {}
    double area() const override { return std::numbers::pi * r_ * r_; }
    double perimeter() const override { return 2.0 * std::numbers::pi * r_; }
    std::unique_ptr<Shape> clone() const override { return std::make_unique<Circle>(*this); }
private:
    double r_;
};

class Rect final : public Shape {
public:
    Rect(double w, double h) : w_(w), h_(h) {}
    double area() const override { return w_ * h_; }
    double perimeter() const override { return 2.0 * (w_ + h_); }
    std::unique_ptr<Shape> clone() const override { return std::make_unique<Rect>(*this); }
private:
    double w_, h_;
};

class Triangle final : public Shape {
public:
    Triangle(double a, double b, double c) : a_(a), b_(b), c_(c) {
        if (a + b <= c || a + c <= b || b + c <= a) throw std::invalid_argument("not a triangle");
    }
    double area() const override {
        double p = perimeter() / 2.0;
        return std::sqrt(p * (p - a_) * (p - b_) * (p - c_));
    }
    double perimeter() const override { return a_ + b_ + c_; }
    std::unique_ptr<Shape> clone() const override { return std::make_unique<Triangle>(*this); }
private:
    double a_, b_, c_;
};

double total_area(const std::vector<std::unique_ptr<Shape>>& shapes) {
    double t = 0.0;
    for (const auto& s : shapes) t += s->area();
    return t;
}

std::vector<std::unique_ptr<Shape>> deep_copy(const std::vector<std::unique_ptr<Shape>>& shapes) {
    std::vector<std::unique_ptr<Shape>> out;
    out.reserve(shapes.size());
    for (const auto& s : shapes) out.push_back(s->clone());
    return out;
}

const Shape* largest(const std::vector<std::unique_ptr<Shape>>& shapes) {
    const Shape* best = nullptr;
    for (const auto& s : shapes) {
        if (!best || s->area() > best->area()) best = s.get();
    }
    return best;
}
```

```cpp tests
#include <numbers>
#include <stdexcept>
#include <type_traits>
int main() {
    std::vector<std::unique_ptr<Shape>> v;
    v.push_back(std::make_unique<Circle>(1.0));
    v.push_back(std::make_unique<Rect>(2.0, 3.0));
    v.push_back(std::make_unique<Triangle>(3.0, 4.0, 5.0));
    check_close("circle area", v[0]->area(), std::numbers::pi, 1e-12);
    check_close("rect perimeter", v[1]->perimeter(), 10.0, 1e-12);
    check_close("triangle area (Heron)", v[2]->area(), 6.0, 1e-12);
    check_close("total area", total_area(v), std::numbers::pi + 12.0, 1e-12);
    check("largest is the rectangle", largest(v) == v[1].get());
    check("largest of empty", largest({}) == nullptr);
    auto copy = deep_copy(v);
    check("deep copy has new objects", copy.size() == 3 && copy[0].get() != v[0].get());
    check_close("deep copy keeps the dynamic type", copy[2]->area(), 6.0, 1e-12);
    v.clear();
    check_close("copy survives the originals", total_area(copy), std::numbers::pi + 12.0, 1e-12);
    bool threw = false;
    try { Triangle bad(1.0, 2.0, 5.0); } catch (const std::invalid_argument&) { threw = true; }
    check("invalid triangle rejected", threw);
    check("Shape is abstract", std::is_abstract_v<Shape>);
    check("Shape has a virtual destructor", std::has_virtual_destructor_v<Shape>);
    return check_done();
}
```

**Line by line.** The starter's `area` isn't virtual and the classes don't exist, so the tests don't compile. In the solution, the base has a virtual destructor (so destroying the `unique_ptr<Shape>`s runs each derived destructor) and *protected* copy operations: derived classes can copy themselves in `clone()`, but outside code can't accidentally slice a `Shape` by value. `clone()` is the *virtual constructor* idiom: each class knows how to copy itself, so `deep_copy` duplicates objects without knowing their types. The derived classes are `final`, which documents that they are leaves and lets the compiler devirtualise calls on them. `largest` returns a non-owning `const Shape*` into the vector, valid as long as the vector and its elements live.
:::

:::exercise A state machine with std::variant
Model a vending machine whose state is a `std::variant<Idle, Collecting, Dispensing>`:

- `struct Idle {};`, `struct Collecting { int cents; };`, `struct Dispensing { int change; };`
- events: `struct Coin { int cents; };`, `struct Select { int price; };`, `struct Take {};`

Write `State on_event(const State& s, const Event& e)` where `using Event = std::variant<Coin, Select, Take>;`, with the rules:

- Idle + Coin(c) → Collecting(c); Collecting(n) + Coin(c) → Collecting(n + c);
- Collecting(n) + Select(p): if n ≥ p → Dispensing(n − p), else stay Collecting(n);
- Dispensing(_) + Take → Idle;
- any other combination leaves the state unchanged.

Use `std::visit` with two variants at once (`std::visit(f, s, e)` calls `f(state_alternative, event_alternative)`).

```cpp starter
#include <variant>

struct Idle {};
struct Collecting { int cents; };
struct Dispensing { int change; };
using State = std::variant<Idle, Collecting, Dispensing>;

struct Coin { int cents; };
struct Select { int price; };
struct Take {};
using Event = std::variant<Coin, Select, Take>;

State on_event(const State& s, const Event& e) {
    return s;
}
```

```cpp solution
#include <variant>

struct Idle {};
struct Collecting { int cents; };
struct Dispensing { int change; };
using State = std::variant<Idle, Collecting, Dispensing>;

struct Coin { int cents; };
struct Select { int price; };
struct Take {};
using Event = std::variant<Coin, Select, Take>;

template <typename... Fs> struct overloaded : Fs... { using Fs::operator()...; };

State on_event(const State& s, const Event& e) {
    return std::visit(overloaded{
        [](const Idle&, const Coin& c) -> State { return Collecting{c.cents}; },
        [](const Collecting& st, const Coin& c) -> State { return Collecting{st.cents + c.cents}; },
        [](const Collecting& st, const Select& sel) -> State {
            if (st.cents >= sel.price) return Dispensing{st.cents - sel.price};
            return st;
        },
        [](const Dispensing&, const Take&) -> State { return Idle{}; },
        [&s](const auto&, const auto&) -> State { return s; },      // every other combination
    }, s, e);
}
```

```cpp tests
#include <variant>
int main() {
    State s = Idle{};
    s = on_event(s, Select{100});
    check("select while idle does nothing", std::holds_alternative<Idle>(s));
    s = on_event(s, Coin{50});
    check("first coin starts collecting", std::holds_alternative<Collecting>(s) && std::get<Collecting>(s).cents == 50);
    s = on_event(s, Coin{25});
    s = on_event(s, Select{100});
    check("not enough money: still collecting 75", std::holds_alternative<Collecting>(s) && std::get<Collecting>(s).cents == 75);
    s = on_event(s, Coin{50});
    s = on_event(s, Select{100});
    check("dispensing with change 25", std::holds_alternative<Dispensing>(s) && std::get<Dispensing>(s).change == 25);
    s = on_event(s, Coin{10});
    check("coins ignored while dispensing", std::holds_alternative<Dispensing>(s));
    s = on_event(s, Take{});
    check("take returns to idle", std::holds_alternative<Idle>(s));
    s = on_event(s, Take{});
    check("take while idle does nothing", std::holds_alternative<Idle>(s));
    return check_done();
}
```

**Line by line.** `overloaded` is a tiny class template that inherits from all the lambdas passed to it and brings all their call operators into one overload set (the deduction of its template arguments from the braced list is automatic since C++20). `std::visit` with two variants dispatches on the *pair* of active alternatives, picking the best overload for each of the 3 × 3 combinations. The specific lambdas are better matches than the generic `(const auto&, const auto&)` fallback, which handles the remaining combinations by returning the unchanged state (captured by reference). The explicit `-> State` return types make every lambda return the same type, which `std::visit` requires. Compared with a class hierarchy of states, all transitions are in one place and the compiler checks that every combination is covered.
:::

## Challenge questions

**1.** Why is calling a virtual function from a constructor or destructor not dispatched to the derived class? What would go wrong if it were?

:::answer Answer
While the base constructor runs, the derived part of the object hasn't been constructed yet (its members are uninitialised); during the base destructor it has already been destroyed. If the call went to the derived override, it would read uninitialised or destroyed members, undefined behaviour. So C++ sets the vptr to the class currently being constructed or destroyed, and calls resolve to that class's version (calling a *pure* virtual function this way is undefined and usually aborts with "pure virtual method called"). Initialisation that needs derived behaviour should happen after construction, e.g. in a factory function, or by passing the needed values to the base constructor.
:::

**2.** A physics code stores `std::vector<std::unique_ptr<Particle>>` and calls `p->update(dt)` (virtual) on millions of particles of three types every step. Profiling shows it is slow. Why, and what are two better designs?

:::answer Answer
Each particle is a separate heap allocation, scattered in memory, so iterating causes cache misses; each call is an indirect, unpredictable branch (the types are mixed) that can't be inlined or vectorised. Better designs: (1) one container per type (`std::vector<Electron>`, `std::vector<Proton>`, …) processed by non-virtual code, contiguous and vectorisable, or better still a structure of arrays (positions in one array, velocities in another); (2) `std::vector<std::variant<Electron, Proton, Neutron>>` with `std::visit`, which keeps objects contiguous and replaces the virtual call with a switch on a small index (still a branch, but often cheaper and inlinable). Sorting particles by type also makes branches predictable.
:::

**3.** Why does `std::shared_ptr<Base> p = std::make_shared<Derived>();` destroy the `Derived` correctly even when `Base` has no virtual destructor, while `std::unique_ptr<Base>` does not?

:::answer Answer
`make_shared<Derived>` creates a control block that records how to destroy the object it created: it calls `~Derived` on the object it constructed, regardless of the pointer type the `shared_ptr` is later converted to. That deleter is *type-erased* in the control block. `std::unique_ptr<Base>` has no control block; its default deleter is `std::default_delete<Base>`, which calls `delete` on a `Base*`, so without a virtual destructor only `~Base` runs. Relying on the `shared_ptr` behaviour is fragile (a raw `delete` or a `unique_ptr` elsewhere breaks it); give polymorphic bases a virtual destructor.
:::

## Module project: a symbolic expression tree

**Goal.** Build a small computer-algebra system for expressions in one or more variables:

- an abstract `Expr` node with `eval(env)`, `str()`, `diff(var)` (symbolic derivative, returning a new tree) and `clone()`;
- node types `Number`, `Variable`, `Add`, `Mul`, `Pow` (with a constant exponent), `Sin`, `Cos`, `Exp`, `Log`;
- factory functions and operators (`x * x + 3 * sin(x)`) that build trees with `std::unique_ptr` ownership;
- a `simplify` pass (constant folding, `0 + e = e`, `1 * e = e`, `0 * e = 0`, `e^1 = e`) applied by the constructors;
- verification: compare the symbolic derivative with a central finite difference at several points.

:::answer Full solution with line-by-line explanation
```cpp
#include <cmath>
#include <format>
#include <map>
#include <memory>
#include <print>
#include <string>
#include <utility>

using Env = std::map<std::string, double>;

class Expr;
using ExprPtr = std::unique_ptr<Expr>;

class Expr {
public:
    virtual ~Expr() = default;
    virtual double eval(const Env& env) const = 0;
    virtual std::string str() const = 0;
    virtual ExprPtr diff(const std::string& var) const = 0;
    virtual ExprPtr clone() const = 0;
    virtual bool is_number(double* value = nullptr) const { (void)value; return false; }
protected:
    Expr() = default;
    Expr(const Expr&) = default;
    Expr& operator=(const Expr&) = default;
};

// ---- leaves ------------------------------------------------------------------------------
class Number final : public Expr {
public:
    explicit Number(double v) : v_(v) {}
    double eval(const Env&) const override { return v_; }
    std::string str() const override { return std::format("{}", v_); }
    ExprPtr diff(const std::string&) const override { return std::make_unique<Number>(0.0); }
    ExprPtr clone() const override { return std::make_unique<Number>(*this); }
    bool is_number(double* value) const override { if (value) *value = v_; return true; }
private:
    double v_;
};

class Variable final : public Expr {
public:
    explicit Variable(std::string name) : name_(std::move(name)) {}
    double eval(const Env& env) const override { return env.at(name_); }
    std::string str() const override { return name_; }
    ExprPtr diff(const std::string& var) const override { return std::make_unique<Number>(var == name_ ? 1.0 : 0.0); }
    ExprPtr clone() const override { return std::make_unique<Variable>(*this); }
private:
    std::string name_;
};

// ---- simplifying constructors (declared here, defined after the node classes) ------------------
ExprPtr num(double v) { return std::make_unique<Number>(v); }
ExprPtr var(std::string n) { return std::make_unique<Variable>(std::move(n)); }
ExprPtr add(ExprPtr a, ExprPtr b);
ExprPtr mul(ExprPtr a, ExprPtr b);
ExprPtr pow(ExprPtr a, double p);
ExprPtr sin(ExprPtr a);
ExprPtr cos(ExprPtr a);
ExprPtr exp(ExprPtr a);
ExprPtr log(ExprPtr a);

// ---- binary nodes ------------------------------------------------------------------------------
class Add final : public Expr {
public:
    Add(ExprPtr a, ExprPtr b) : a_(std::move(a)), b_(std::move(b)) {}
    double eval(const Env& env) const override { return a_->eval(env) + b_->eval(env); }
    std::string str() const override { return "(" + a_->str() + " + " + b_->str() + ")"; }
    ExprPtr diff(const std::string& v) const override { return add(a_->diff(v), b_->diff(v)); }
    ExprPtr clone() const override { return std::make_unique<Add>(a_->clone(), b_->clone()); }
private:
    ExprPtr a_, b_;                                   // children are owned: the tree frees itself
};

class Mul final : public Expr {
public:
    Mul(ExprPtr a, ExprPtr b) : a_(std::move(a)), b_(std::move(b)) {}
    double eval(const Env& env) const override { return a_->eval(env) * b_->eval(env); }
    std::string str() const override { return a_->str() + "*" + b_->str(); }
    ExprPtr diff(const std::string& v) const override {        // product rule
        return add(mul(a_->diff(v), b_->clone()), mul(a_->clone(), b_->diff(v)));
    }
    ExprPtr clone() const override { return std::make_unique<Mul>(a_->clone(), b_->clone()); }
private:
    ExprPtr a_, b_;
};

class Pow final : public Expr {
public:
    Pow(ExprPtr a, double p) : a_(std::move(a)), p_(p) {}
    double eval(const Env& env) const override { return std::pow(a_->eval(env), p_); }
    std::string str() const override { return a_->str() + std::format("^{}", p_); }
    ExprPtr diff(const std::string& v) const override {        // d(a^p) = p a^(p-1) a'
        return mul(mul(num(p_), pow(a_->clone(), p_ - 1.0)), a_->diff(v));
    }
    ExprPtr clone() const override { return std::make_unique<Pow>(a_->clone(), p_); }
private:
    ExprPtr a_;
    double p_;
};

// ---- unary functions: one class, parameterised by which function it is -------------------------
enum class Fn { sin, cos, exp, log };

class Call final : public Expr {
public:
    Call(Fn f, ExprPtr a) : f_(f), a_(std::move(a)) {}
    double eval(const Env& env) const override {
        double x = a_->eval(env);
        switch (f_) {
            case Fn::sin: return std::sin(x);
            case Fn::cos: return std::cos(x);
            case Fn::exp: return std::exp(x);
            case Fn::log: return std::log(x);
        }
        return 0.0;
    }
    std::string str() const override {
        static constexpr const char* names[] = {"sin", "cos", "exp", "log"};
        return std::format("{}({})", names[static_cast<int>(f_)], a_->str());
    }
    ExprPtr diff(const std::string& v) const override {        // chain rule: f'(a) * a'
        ExprPtr outer;
        switch (f_) {
            case Fn::sin: outer = cos(a_->clone()); break;
            case Fn::cos: outer = mul(num(-1.0), sin(a_->clone())); break;
            case Fn::exp: outer = exp(a_->clone()); break;
            case Fn::log: outer = pow(a_->clone(), -1.0); break;
        }
        return mul(std::move(outer), a_->diff(v));
    }
    ExprPtr clone() const override { return std::make_unique<Call>(f_, a_->clone()); }
private:
    Fn f_;
    ExprPtr a_;
};

// ---- the simplifying constructors ---------------------------------------------------------------
ExprPtr add(ExprPtr a, ExprPtr b) {
    double x, y;
    bool ca = a->is_number(&x), cb = b->is_number(&y);
    if (ca && cb) return num(x + y);                   // constant folding
    if (ca && x == 0.0) return b;                      // 0 + e = e
    if (cb && y == 0.0) return a;
    return std::make_unique<Add>(std::move(a), std::move(b));
}
ExprPtr mul(ExprPtr a, ExprPtr b) {
    double x, y;
    bool ca = a->is_number(&x), cb = b->is_number(&y);
    if (ca && cb) return num(x * y);
    if ((ca && x == 0.0) || (cb && y == 0.0)) return num(0.0);   // 0 * e = 0
    if (ca && x == 1.0) return b;                      // 1 * e = e
    if (cb && y == 1.0) return a;
    if (cb) return std::make_unique<Mul>(std::move(b), std::move(a));   // constants first: 3*x, not x*3
    return std::make_unique<Mul>(std::move(a), std::move(b));
}
ExprPtr pow(ExprPtr a, double p) {
    double x;
    if (a->is_number(&x)) return num(std::pow(x, p));
    if (p == 0.0) return num(1.0);
    if (p == 1.0) return a;
    return std::make_unique<Pow>(std::move(a), p);
}
ExprPtr sin(ExprPtr a) { return std::make_unique<Call>(Fn::sin, std::move(a)); }
ExprPtr cos(ExprPtr a) { return std::make_unique<Call>(Fn::cos, std::move(a)); }
ExprPtr exp(ExprPtr a) { return std::make_unique<Call>(Fn::exp, std::move(a)); }
ExprPtr log(ExprPtr a) { return std::make_unique<Call>(Fn::log, std::move(a)); }

// operators for readable construction
ExprPtr operator+(ExprPtr a, ExprPtr b) { return add(std::move(a), std::move(b)); }
ExprPtr operator*(ExprPtr a, ExprPtr b) { return mul(std::move(a), std::move(b)); }
ExprPtr operator*(double c, ExprPtr b) { return mul(num(c), std::move(b)); }

void check_derivative(const Expr& f, const std::string& v, Env env) {
    ExprPtr df = f.diff(v);
    double x0 = env[v], h = 1e-6;
    double exact = df->eval(env);
    env[v] = x0 + h; double fp = f.eval(env);
    env[v] = x0 - h; double fm = f.eval(env);
    std::println("  at {} = {:4}: symbolic {:+.10f}, finite difference {:+.10f}", v, x0, exact, (fp - fm) / (2 * h));
}

int main() {
    // f(x) = x^3 + 3 sin(x^2) * exp(-x) + log(x)
    ExprPtr f = pow(var("x"), 3) + 3.0 * (sin(pow(var("x"), 2)) * exp(-1.0 * var("x"))) + log(var("x"));
    std::println("f(x)  = {}", f->str());
    ExprPtr df = f->diff("x");
    std::println("f'(x) = {}", df->str());
    std::println("f(1.5) = {:.10f}", f->eval({{"x", 1.5}}));
    for (double x : {0.5, 1.5, 3.0}) check_derivative(*f, "x", {{"x", x}});

    // two variables: g(x, y) = x*y + sin(x*y)
    ExprPtr g = var("x") * var("y") + sin(var("x") * var("y"));
    std::println("\ng(x, y) = {}", g->str());
    std::println("dg/dx = {}", g->diff("x")->str());
    std::println("dg/dy = {}", g->diff("y")->str());
    check_derivative(*g, "y", {{"x", 2.0}, {"y", 0.5}});

    // simplification at work: d/dx (5) = 0, d/dx (x) = 1, and the second derivative of x^2 is 2
    std::println("\nd/dx 5 = {},  d/dx x = {},  d2/dx2 x^2 = {}",
                 num(5)->diff("x")->str(), var("x")->diff("x")->str(), pow(var("x"), 2)->diff("x")->diff("x")->str());
    ExprPtr copy = f->clone();
    f.reset();                                          // the clone is independent
    std::println("clone still evaluates: {:.10f}", copy->eval({{"x", 1.5}}));
}
```

**The class design.** `Expr` is an abstract interface with a virtual destructor, protected copy operations (so nodes can be cloned but not sliced) and four operations. Each node owns its children through `std::unique_ptr`, so a whole tree is freed automatically when its root is destroyed, with no explicit destructor anywhere. `clone()` deep-copies a subtree; differentiation needs it because a rule like the product rule uses each operand twice (`a′·b + a·b′`), and a `unique_ptr` can't be shared. (A design with `std::shared_ptr<const Expr>` could share immutable subtrees instead of copying them.)

**Symbolic differentiation** is a recursive application of the rules: sums, the product rule, the power rule and the chain rule for the elementary functions; each `diff` builds a new tree from the derivatives of its children.

**Simplification in the constructors.** Without it, derivative trees fill up with `0 + …`, `1 * …` and `0 * …` terms and grow exponentially. The factory functions `add`, `mul` and `pow` fold constants and apply identities before creating a node; `is_number` is a small virtual query that lets them inspect children without `dynamic_cast`. The unary functions share one node class `Call`, parameterised by an `enum`, showing that not every variation needs its own derived class.

**Verification** compares the symbolic derivative with a central difference (h = 10⁻⁶) at several points: they agree to about 9–10 digits, which is the accuracy of the finite difference, not of the symbolic result. The second derivative of x² simplifies all the way to `2`.

**Extensions.** Add division and subtraction nodes; parse expressions from text with a recursive-descent parser (Module 27 builds one); simplify `x*x` to `x^2` and collect like terms; replace the class hierarchy with `std::variant<Number, Variable, Add, …>` holding `std::unique_ptr`s to children and compare the code; generate C++ source for a derivative (code generation, as done by Ceres and SymPy).
:::
