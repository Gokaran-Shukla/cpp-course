---
title: Copy and Move Semantics
part: Part II · Core Modern C++
focus: ★★★ Core
time: 9 h
summary: Value semantics and what copying an object really means; the copy constructor and copy assignment; why a class that owns a raw resource breaks when copied (with a memory diagram of the double free); deep copies and the copy-and-swap idiom; lvalues, rvalues and rvalue references; move constructors and move assignment, and the moved-from state; std::move is only a cast; noexcept moves and why std::vector needs them; the rule of three, five and zero; copy elision and return value optimisation; sink parameters; move-only types. Project: your own dynamic array class with growth, the rule of five, the strong exception guarantee and instrumentation that counts copies and moves.
---

C++ has **value semantics**: assigning or passing an object makes an independent copy, just as for `int`. `std::vector<double> b = a;` gives `b` its own elements, and changing `b` never affects `a`. This makes programs easy to reason about, but copying a large object is expensive, and many copies are of objects that are about to disappear anyway. C++11 added **move semantics**: when the source is a temporary or no longer needed, its resources can be *stolen* instead of copied. Understanding both is essential for writing classes that own resources, and for writing fast code with the standard library.

## 8.1 The special member functions

A class has six special member functions that the compiler can generate for you:

| Function | Signature | Called when |
|---|---|---|
| default constructor | `T()` | `T x;` |
| destructor | `~T()` | the object's lifetime ends |
| copy constructor | `T(const T&)` | `T b = a;`, `T b(a);`, passing or returning by value from an lvalue |
| copy assignment | `T& operator=(const T&)` | `b = a;` for an existing `b` |
| move constructor | `T(T&&)` | `T b = std::move(a);`, initialising from a temporary |
| move assignment | `T& operator=(T&&)` | `b = std::move(a);`, `b = make_t();` |

The generated versions work **member by member**: the generated copy constructor copies each member, the generated move constructor moves each member, and so on. For a class whose members are all well-behaved types (numbers, `std::string`, `std::vector`, smart pointers), that is exactly right: the rule of zero from Module 7.

```cpp
#include <print>
#include <string>
#include <utility>

struct Noisy {
    std::string name;
    explicit Noisy(std::string n) : name(std::move(n)) { std::println("construct {}", name); }
    Noisy(const Noisy& o) : name(o.name) { std::println("copy-construct from {}", o.name); }
    Noisy(Noisy&& o) noexcept : name(std::move(o.name)) { std::println("move-construct"); }
    Noisy& operator=(const Noisy& o) { name = o.name; std::println("copy-assign {}", name); return *this; }
    Noisy& operator=(Noisy&& o) noexcept { name = std::move(o.name); std::println("move-assign"); return *this; }
    ~Noisy() { std::println("destroy '{}'", name); }
};

int main() {
    Noisy a("a");
    Noisy b = a;               // copy constructor
    Noisy c = std::move(a);    // move constructor: a's string is stolen
    b = c;                     // copy assignment
    b = Noisy("temp");         // construct a temporary, then move-assign from it
    std::println("a.name is now '{}' (moved from)", a.name);
}
```

## 8.2 When member-wise copying is wrong

Suppose a class manages a heap array with a raw pointer. The generated copy constructor copies the *pointer*, not the array, so two objects own the same memory, and both delete it:

```cpp error
#include <cstddef>
#include <print>

class Buffer {
public:
    explicit Buffer(std::size_t n) : size_(n), data_(new double[n]{}) {}
    ~Buffer() { delete[] data_; }
    double& operator[](std::size_t i) { return data_[i]; }
private:
    std::size_t size_;
    double* data_;
};

int main() {
    Buffer a(3);
    Buffer b = a;          // generated copy: b.data_ == a.data_ (a shallow copy)
    b[0] = 42.0;           // also changes a[0]!
    std::println("a[0] = {}", a[0]);
}                          // b's destructor frees the array, then a's frees it again: double free
```

:::mem The generated copy of a raw-pointer owner: two owners, one array
```cpp
Buffer a(3);
Buffer b = a;
b[0] = 42.0;
// end of scope: ~b, then ~a
```
@ 1 | a owns a heap array of three doubles
stack main
  a : Buffer = size=3 | data->#h1 *
heap
  #h1 : double[3] = 0 | 0 | 0 *
@ 2 | The generated copy constructor copies the pointer value: b points to the same array
stack main
  a : Buffer = size=3 | data->#h1
  b : Buffer = size=3 | data->#h1 *
heap
  #h1 : double[3] = 0 | 0 | 0
@ 3 | Writing through b changes what a sees
stack main
  a : Buffer = size=3 | data->#h1
  b : Buffer = size=3 | data->#h1
heap
  #h1 : double[3] = 42 | 0 | 0 *
@ 4 | b is destroyed first and deletes the array; a now holds a dangling pointer, and ~a deletes it again
stack main
  a : Buffer = size=3 | data->!#h1 *
heap
  #h1 (freed) : double[3] = 42 | 0 | 0
:::

AddressSanitizer reports `attempting double-free`. A class that owns a resource through a raw handle must define what copying means: either **forbid** it (`= delete`, as for `File` in Module 7, or by holding a `unique_ptr`), or implement a **deep copy**.

## 8.3 Deep copy and the rule of three

A deep copy gives the new object its own copy of the resource:

```cpp
#include <algorithm>
#include <cstddef>
#include <print>
#include <utility>

class Buffer {
public:
    explicit Buffer(std::size_t n) : size_(n), data_(new double[n]{}) {}
    ~Buffer() { delete[] data_; }

    Buffer(const Buffer& o) : size_(o.size_), data_(new double[o.size_]) {   // copy constructor
        std::copy(o.data_, o.data_ + size_, data_);
    }

    Buffer& operator=(const Buffer& o) {                                     // copy assignment
        if (this != &o) {
            double* fresh = new double[o.size_];          // allocate first: if this throws, *this is unchanged
            std::copy(o.data_, o.data_ + o.size_, fresh);
            delete[] data_;
            data_ = fresh;
            size_ = o.size_;
        }
        return *this;
    }

    double& operator[](std::size_t i) { return data_[i]; }
    std::size_t size() const { return size_; }

private:
    std::size_t size_;
    double* data_;
};

int main() {
    Buffer a(3);
    Buffer b = a;
    b[0] = 42.0;
    std::println("a[0] = {}, b[0] = {}", a[0], b[0]);
    Buffer c(10);
    c = a;                                // copy assignment: c's old array is freed
    c = c;                                // self-assignment must be safe
    std::println("c.size() = {}", c.size());
}
```

The copy assignment operator has to do three things carefully: handle **self-assignment** (`c = c` must not free its own data before copying it), **release** the old resource, and stay **exception-safe** (if the allocation throws, the object must be left unchanged, so allocate before deleting). Operator functions return `*this` by reference so that `a = b = c` works.

The **rule of three** (C++98): if a class needs a user-defined destructor, copy constructor *or* copy assignment, it almost certainly needs all three, because the need comes from owning a resource.

### The copy-and-swap idiom

A neat way to write a correct, exception-safe assignment is to take the parameter **by value** (making the copy with the copy constructor) and swap with it:

```cpp norun
friend void swap(Buffer& a, Buffer& b) noexcept {
    std::swap(a.size_, b.size_);
    std::swap(a.data_, b.data_);
}
Buffer& operator=(Buffer other) {      // other is a copy (or a moved-in temporary)
    swap(*this, other);                 // take its contents
    return *this;                       // other, holding our old data, is destroyed here
}
```

It is automatically self-assignment safe and strongly exception safe, and the same operator also serves as the move assignment (the by-value parameter is move-constructed from an rvalue). The cost is that it always allocates, even when the existing buffer could have been reused.

## 8.4 rvalue references and moving

A copy is wasteful when the source is about to die. In `Buffer c = make_buffer();` or `v.push_back(Buffer(1000));` the source is a **temporary**, an rvalue. C++11 added **rvalue references**, written `T&&`, which bind *only* to rvalues. Overloading on them lets a class provide a cheap **move** for exactly those cases:

```cpp
#include <cstddef>
#include <print>
#include <utility>

class Buffer {
public:
    explicit Buffer(std::size_t n) : size_(n), data_(new double[n]{}) {}
    ~Buffer() { delete[] data_; }
    Buffer(const Buffer& o) : size_(o.size_), data_(new double[o.size_]) {
        std::copy(o.data_, o.data_ + size_, data_);
        std::println("deep copy of {} doubles", size_);
    }
    Buffer(Buffer&& o) noexcept                         // move constructor: steal the array
        : size_(std::exchange(o.size_, 0)), data_(std::exchange(o.data_, nullptr)) {
        std::println("move (no allocation)");
    }
    Buffer& operator=(Buffer o) noexcept {               // copy-and-swap: handles copy AND move
        std::swap(size_, o.size_);
        std::swap(data_, o.data_);
        return *this;
    }
    std::size_t size() const { return size_; }
private:
    std::size_t size_;
    double* data_;
};

Buffer make_buffer(std::size_t n) {
    Buffer b(n);
    return b;                               // no copy: elided or moved
}

int main() {
    Buffer a(1'000'000);
    Buffer b = a;                           // lvalue source: deep copy
    Buffer c = std::move(a);                // explicitly moved: steals a's array
    std::println("a.size() = {} after being moved from", a.size());
    Buffer d = make_buffer(10);             // temporary: no copy at all
    b = make_buffer(5);                     // assignment from a temporary: move, no deep copy
    std::println("sizes: b {}, c {}, d {}", b.size(), c.size(), d.size());
}
```

`std::exchange(obj, new_value)` sets `obj` to `new_value` and returns the old value, the perfect tool for stealing a member and leaving the source empty.

:::mem Moving steals the resource: no allocation, no element copies
```cpp
Buffer a(1000000);
Buffer c = std::move(a);
```
@ 1 | a owns a large heap array
stack main
  a : Buffer = size=1000000 | data->#h1 *
heap
  #h1 : double[1000000] = 0 | 0 | … *
@ 2 | The move constructor takes a's pointer and size, and sets a to empty
stack main
  a : Buffer = size=0 | data->NULL *
  c : Buffer = size=1000000 | data->#h1 *
heap
  #h1 : double[1000000] = 0 | 0 | …
:::

### What std::move really does

**`std::move` doesn't move anything.** It is a cast to an rvalue reference: `std::move(a)` says "treat `a` as an rvalue here; I won't need its value any more". The actual moving is done by the move constructor or move assignment that the overloaded call then selects. If the type has no move operations, the copy is used instead, and nothing is gained (and nothing breaks).

### The moved-from state

After a move, the source is in a **valid but unspecified** state: it can be destroyed, assigned to, and its member functions without preconditions can be called, but you shouldn't rely on its value. Standard library types are documented further: a moved-from `std::vector` or `std::string` is in practice empty, a moved-from `unique_ptr` is guaranteed null. For your own classes, leave the source as an empty, valid object, as `Buffer` does.

```cpp
#include <print>
#include <string>
#include <utility>
#include <vector>

int main() {
    std::string s = "a long string that does not fit in the small buffer";
    std::vector<std::string> names;
    names.push_back(s);              // copies s
    names.push_back(std::move(s));   // moves: steals s's heap buffer
    std::println("s after move: '{}' (size {})", s, s.size());
    s = "reused";                    // assigning a new value to a moved-from object is fine
    std::println("s = {}, names = {}", s, names.size());
}
```

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] `std::move(x)` is a cast; it doesn't move anything by itself
- [ ] After `auto y = std::move(x);`, using `x` in any way is undefined behaviour
- [x] If a type has no move constructor, `T y = std::move(x);` copies
- [x] A `T&&` parameter binds to temporaries but not to named lvalues (without `std::move`)
- [ ] Moving an `int` sets the source to zero
> `std::move` only changes the value category; overload resolution then picks a move operation if there is one, otherwise a copy. A moved-from object is valid but unspecified: you may destroy it, assign to it, or call functions without preconditions (`clear()`, `size()`). Moving a built-in type is just a copy, so the source keeps its value.
:::

### Moves should be noexcept

When a `std::vector` reallocates, it must transfer its elements to the new buffer. If it **moves** them and a move throws halfway, the old buffer is already partly gutted and the vector can't restore it. To keep its strong guarantee, `vector` therefore moves elements only if the move constructor is **`noexcept`** (or the type isn't copyable); otherwise it **copies** them:

```cpp
#include <print>
#include <vector>

struct Slow {
    Slow() = default;
    Slow(const Slow&) { ++copies; }
    Slow(Slow&&) { ++moves; }                 // not noexcept
    static inline int copies = 0, moves = 0;
};

struct Fast {
    Fast() = default;
    Fast(const Fast&) { ++copies; }
    Fast(Fast&&) noexcept { ++moves; }        // noexcept
    static inline int copies = 0, moves = 0;
};

int main() {
    std::vector<Slow> s;
    std::vector<Fast> f;
    for (int i = 0; i < 1000; ++i) { s.emplace_back(); f.emplace_back(); }
    std::println("Slow: {} copies, {} moves during growth", Slow::copies, Slow::moves);
    std::println("Fast: {} copies, {} moves during growth", Fast::copies, Fast::moves);
}
```

**Mark your move constructor and move assignment `noexcept`.** They usually just swap pointers, which can't throw. Generated move operations are `noexcept` automatically when every member's are.

## 8.5 The rule of five, and back to zero

Declaring a copy operation or a destructor **suppresses** the generated move operations (the copy is used instead), and declaring a move operation deletes the generated copy operations. So the **rule of five**: a class that manages a resource directly should consider all five: destructor, copy constructor, copy assignment, move constructor, move assignment. You can ask for the compiler's version with `= default` or forbid one with `= delete`.

| What the class contains | What to write |
|---|---|
| only well-behaved members (values, `std::` containers, smart pointers) | **nothing** (rule of zero) |
| a raw resource handle that may be copied | destructor + deep copy + `noexcept` move (rule of five) |
| a resource that must not be copied | destructor + `noexcept` move; copy `= delete` (move-only) |
| a polymorphic base class | `virtual ~Base() = default;` and usually delete copying (Module 10) |

The best design remains the rule of zero: wrap each raw resource once, in a small dedicated class (or a `unique_ptr` with a deleter), and build everything else from such members.

## 8.6 Copy elision and returning by value

Returning a local object by value doesn't copy it. Since C++17, **copy elision is guaranteed** when you return a prvalue (`return Buffer(n);`): the object is constructed directly in the caller's storage. For a named local (`Buffer b(n); … return b;`), compilers almost always apply **NRVO** (named return value optimisation), and if they can't, the return is a *move*, not a copy. So:

- Return objects by value; don't return pointers or references to avoid "the copy", and don't use output parameters for that reason.
- **Don't write `return std::move(local);`**: it prevents NRVO and is never faster (GCC warns with `-Wpessimizing-move`).

```cpp
#include <print>

struct Tracker {
    Tracker() { std::println("construct"); }
    Tracker(const Tracker&) { std::println("COPY"); }
    Tracker(Tracker&&) noexcept { std::println("MOVE"); }
};

Tracker prvalue() { return Tracker{}; }                  // guaranteed elision
Tracker named() { Tracker t; return t; }                 // NRVO in practice
Tracker either(bool b) { Tracker x, y; return b ? x : y; }   // a conditional: no NRVO, and it COPIES!

int main() {
    std::println("-- prvalue"); [[maybe_unused]] Tracker a = prvalue();
    std::println("-- named");   [[maybe_unused]] Tracker b = named();
    std::println("-- either");  [[maybe_unused]] Tracker c = either(true);
}
```

The last case shows a subtlety: `b ? x : y` is an lvalue expression, not the name of a local, so neither NRVO nor the automatic move applies. Write `if (b) return x; return y;` instead, and each `return` of a local name moves.

## 8.7 Passing arguments: sink parameters

When a function stores its argument (a constructor storing a string, a setter, `push_back`), there are two efficient designs:

- two overloads, `void set(const std::string& s)` (copy) and `void set(std::string&& s)` (move), or
- one **by-value sink parameter** `void set(std::string s) { name_ = std::move(s); }`: an lvalue argument is copied into `s`, an rvalue is moved into it, and then `s` is moved into the member. That costs one extra (cheap) move and halves the code.

```cpp
#include <print>
#include <string>
#include <utility>

class Person {
public:
    explicit Person(std::string name) : name_(std::move(name)) {}    // sink parameter
    const std::string& name() const { return name_; }
private:
    std::string name_;
};

int main() {
    std::string n = "Emmy Noether";
    Person a(n);                         // copies n into the parameter, then moves it into name_
    Person b(std::move(n));              // moves twice: no character is copied
    Person c("Lise Meitner");            // a temporary string, moved
    std::println("{}, {}, {}", a.name(), b.name(), c.name());
}
```

For parameters that are only read, `const T&` (or `std::string_view`, `std::span`) remains the right choice: a sink parameter would make a pointless copy.

`emplace_back(args…)` constructs the element directly inside the vector from constructor arguments, avoiding even the temporary that `push_back(T(args…))` would create and then move.

:::quiz single
`class Widget { std::vector<int> data_; std::string name_; public: ~Widget() { log("bye"); } };` Moving a `Widget` with `std::move` will…
- [ ] move both members, because they are movable
- [x] copy both members, because the user-declared destructor suppresses the implicit move operations
- [ ] fail to compile
- [ ] move `data_` and copy `name_`
> Declaring a destructor (or any copy operation) means the compiler doesn't generate move operations. The copy constructor is still generated (a deprecated but legal fallback), so `std::move(w)` silently selects it and copies everything. Fix: add `Widget(Widget&&) noexcept = default;` and `Widget& operator=(Widget&&) noexcept = default;` (and then default the copies too, since declaring moves deletes them), or better, drop the destructor if possible.
:::

:::exercise A deep-copying string class
Implement a minimal `Str` class that owns a heap array of `char` (`data_`, with a terminating `'\0'`) and its length `size_`, with the full rule of five:

- `Str(const char* s)` copies the C string; `size()`, `c_str()`, `operator[](i)` (non-const);
- the copy constructor and copy assignment make **independent** deep copies (self-assignment safe);
- the move constructor and move assignment are `noexcept`, steal the buffer, and leave the source as an **empty string** (`size() == 0`, `c_str()` returns `""`, never null);
- the destructor frees the buffer.

Every `Str` must always own a valid buffer of at least one byte, so an empty `Str` has `size_ == 0` and `data_` pointing to a one-element array holding `'\0'`. (Hint: in the move constructor, give the source a fresh one-byte buffer, or allocate it lazily; the simplest correct design is for the move to *swap* with a newly constructed empty `Str`.)

```cpp starter
#include <cstddef>
#include <cstring>

class Str {
public:
    Str(const char* s) : size_(std::strlen(s)), data_(new char[size_ + 1]) {
        std::memcpy(data_, s, size_ + 1);
    }
    ~Str() { delete[] data_; }
    std::size_t size() const { return size_; }
    const char* c_str() const { return data_; }
    char& operator[](std::size_t i) { return data_[i]; }
private:
    std::size_t size_;
    char* data_;
};
```

```cpp solution
#include <cstddef>
#include <cstring>
#include <utility>

class Str {
public:
    Str(const char* s = "") : size_(std::strlen(s)), data_(new char[size_ + 1]) {
        std::memcpy(data_, s, size_ + 1);
    }
    ~Str() { delete[] data_; }

    Str(const Str& o) : size_(o.size_), data_(new char[o.size_ + 1]) {
        std::memcpy(data_, o.data_, size_ + 1);
    }
    Str& operator=(const Str& o) {
        if (this != &o) {
            Str tmp(o);              // copy first: if new throws, *this is untouched
            swap(tmp);
        }
        return *this;
    }

    Str(Str&& o) noexcept : Str() {  // start empty (this allocates one byte), then swap
        swap(o);
    }
    Str& operator=(Str&& o) noexcept {
        if (this != &o) {
            Str empty;               // the source becomes a valid empty string
            o.swap(empty);           // o is now empty; empty holds o's old buffer
            swap(empty);             // we take that buffer; our old one dies with 'empty'
        }
        return *this;
    }

    void swap(Str& o) noexcept {
        std::swap(size_, o.size_);
        std::swap(data_, o.data_);
    }

    std::size_t size() const { return size_; }
    const char* c_str() const { return data_; }
    char& operator[](std::size_t i) { return data_[i]; }

private:
    std::size_t size_;
    char* data_;                     // invariant: points to size_ + 1 chars ending in '\0'
};
```

```cpp tests
#include <cstring>
#include <type_traits>
#include <utility>
int main() {
    Str a("hello");
    Str b = a;
    b[0] = 'J';
    check("deep copy: original unchanged", std::strcmp(a.c_str(), "hello") == 0);
    check("deep copy: copy changed", std::strcmp(b.c_str(), "Jello") == 0);
    Str c("something longer");
    c = a;
    check("copy assignment", std::strcmp(c.c_str(), "hello") == 0 && c.size() == 5);
    c = c;
    check("self copy-assignment", std::strcmp(c.c_str(), "hello") == 0);
    const char* buf = a.c_str();
    Str d = std::move(a);
    check("move steals the buffer", d.c_str() == buf);
    check("moved-from is empty", a.size() == 0 && a.c_str() != nullptr && a.c_str()[0] == '\0');
    Str e("x");
    const char* dbuf = d.c_str();
    e = std::move(d);
    check("move assignment steals", e.c_str() == dbuf && e.size() == 5);
    check("move-assigned-from is empty", d.size() == 0 && d.c_str()[0] == '\0');
    a = Str("reused");
    check("moved-from object can be reassigned", std::strcmp(a.c_str(), "reused") == 0);
    check("move constructor is noexcept", std::is_nothrow_move_constructible_v<Str>);
    check("move assignment is noexcept", std::is_nothrow_move_assignable_v<Str>);
    return check_done();
}
```

**Line by line.** The starter has only the generated copy operations, so `Str b = a;` shares the buffer: modifying `b` changes `a`, and the destructors free it twice (AddressSanitizer stops at the double free). The copy constructor allocates and copies the characters plus the terminator. Copy assignment uses *copy-then-swap*: the copy is made into a temporary first, so if allocation throws, `*this` is unchanged (the strong guarantee); after the swap, the temporary carries our old buffer away and frees it. The move constructor delegates to the default constructor, which creates a valid empty string, and swaps with the source, so the source ends up empty, never null. That allocation could in principle throw (a `new` failure inside a `noexcept` function terminates the program); production string classes avoid it with a small internal buffer, which is exactly why `std::string`'s moves never allocate. `swap` is `noexcept`, and the `type_traits` checks at the end confirm that `std::vector<Str>` would move, not copy, when it grows.
:::

:::exercise Zero copies
The type `Tracked` (given in the tests) counts how often it is copied and moved. Write three functions so that the tests see **no copies at all**:

- `std::vector<Tracked> make_many(int n)`: return a vector of `n` default-constructed elements (each `Tracked` holds an id).
- `void append_all(std::vector<Tracked>& dst, std::vector<Tracked>&& src)`: move every element of `src` to the end of `dst`.
- `Tracked pick_largest(std::vector<Tracked> v)`: given a vector *by value*, return (by value) its element with the largest `id`.

```cpp starter
#include <vector>

struct Tracked {
    int id = 0;
    Tracked() = default;
    explicit Tracked(int i) : id(i) {}
    Tracked(const Tracked& o) : id(o.id) { ++copies; }
    Tracked(Tracked&& o) noexcept : id(o.id) { ++moves; }
    Tracked& operator=(const Tracked& o) { id = o.id; ++copies; return *this; }
    Tracked& operator=(Tracked&& o) noexcept { id = o.id; ++moves; return *this; }
    static inline int copies = 0, moves = 0;
};

std::vector<Tracked> make_many(int n) {
    std::vector<Tracked> v;
    for (int i = 0; i < n; ++i) {
        Tracked t(i);
        v.push_back(t);
    }
    return v;
}

void append_all(std::vector<Tracked>& dst, std::vector<Tracked>&& src) {
    for (const Tracked& t : src) dst.push_back(t);
}

Tracked pick_largest(std::vector<Tracked> v) {
    Tracked best = v[0];
    for (const Tracked& t : v) if (t.id > best.id) best = t;
    return best;
}
```

```cpp solution
#include <cstddef>
#include <utility>
#include <vector>

struct Tracked {
    int id = 0;
    Tracked() = default;
    explicit Tracked(int i) : id(i) {}
    Tracked(const Tracked& o) : id(o.id) { ++copies; }
    Tracked(Tracked&& o) noexcept : id(o.id) { ++moves; }
    Tracked& operator=(const Tracked& o) { id = o.id; ++copies; return *this; }
    Tracked& operator=(Tracked&& o) noexcept { id = o.id; ++moves; return *this; }
    static inline int copies = 0, moves = 0;
};

std::vector<Tracked> make_many(int n) {
    std::vector<Tracked> v;
    v.reserve(n);
    for (int i = 0; i < n; ++i) v.emplace_back(i);     // constructed in place
    return v;                                           // NRVO or a move of the whole vector
}

void append_all(std::vector<Tracked>& dst, std::vector<Tracked>&& src) {
    dst.reserve(dst.size() + src.size());
    for (Tracked& t : src) dst.push_back(std::move(t));
    src.clear();
}

Tracked pick_largest(std::vector<Tracked> v) {
    std::size_t best = 0;
    for (std::size_t i = 1; i < v.size(); ++i) if (v[i].id > v[best].id) best = i;
    return std::move(v[best]);                          // an element, not a local: must move explicitly
}
```

```cpp tests
#include <vector>
int main() {
    auto v = make_many(100);
    check_eq("100 elements", v.size(), std::size_t{100});
    check_eq("ids in order", v[42].id, 42);
    check_eq("make_many: no copies", Tracked::copies, 0);

    auto w = make_many(50);
    Tracked::copies = 0;
    append_all(v, std::move(w));
    check_eq("150 elements after append", v.size(), std::size_t{150});
    check_eq("last id", v.back().id, 49);
    check_eq("append_all: no copies", Tracked::copies, 0);

    Tracked::copies = 0;
    Tracked big = pick_largest(std::move(v));
    check_eq("largest id", big.id, 99);
    check_eq("pick_largest: no copies", Tracked::copies, 0);
    return check_done();
}
```

**Line by line.** In `make_many`, `push_back(t)` with a named `t` copies; `emplace_back(i)` constructs each element directly inside the vector, and `reserve` prevents the reallocations that would otherwise move elements around (harmless here, since the moves are `noexcept`, but wasted work). Returning the local vector costs nothing. In `append_all`, the parameter `src` is an rvalue reference, but **inside the function it is a named variable, hence an lvalue**: iterating with `const Tracked&` and pushing copies. Iterating by non-const reference and calling `std::move(t)` moves each element; `src.clear()` then leaves it in a tidy empty state. In `pick_largest`, `Tracked best = v[0];` and `best = t;` copy; tracking the *index* of the best element and moving it out at the end does no copies. The automatic move on `return` applies only to a returned *local variable or parameter name*, not to an element `v[best]`, so an explicit `std::move` is needed there (and is correct).
:::

## Challenge questions

**1.** A colleague "optimises" `std::vector<double> build() { std::vector<double> v(1000); … return std::move(v); }`. Is it faster? Explain.

:::answer Answer
No, it is at best equal and usually slower. Without `std::move`, the compiler applies NRVO: `v` is constructed directly in the caller's storage, and nothing is moved or copied. `return std::move(v);` returns an rvalue reference expression, not the name of a local, which disables NRVO and forces a move construction (cheap for a vector, but not free, and it can be a copy for types without moves). GCC warns with `-Wpessimizing-move`. The rule: return local variables by name.
:::

**2.** Why must a move-assignment operator be careful about self-move (`a = std::move(a);`), and what do standard library types guarantee?

:::answer Answer
A naive move assignment that first frees its own resource and then steals the source's would, when source and target are the same object, free the resource and then "steal" the dangling pointer. Self-move is rare (it typically happens through aliasing, e.g. `v[i] = std::move(v[j])` with `i == j` inside an algorithm), so implementations should at least leave the object valid. The standard requires only that self-move-assignment of library types leave the object in a valid but unspecified state; a self-check `if (this != &o)` or a swap-based implementation handles it.
:::

**3.** Explain why `std::vector<std::unique_ptr<T>>` works even though `unique_ptr` can't be copied, but copying the vector does not compile.

:::answer Answer
A vector only needs its element type to be move-constructible for operations such as `push_back(std::move(p))`, `emplace_back`, reallocation (it moves elements since `unique_ptr`'s move is `noexcept`), `erase` and sorting. Copying the vector requires copying every element, and `unique_ptr`'s copy constructor is deleted, so the vector's copy constructor fails to compile when it is instantiated. This is how move-only ownership composes: the container becomes move-only too, and moving the whole vector just transfers its buffer.
:::

## Module project: your own dynamic array

**Goal.** Implement `DVector`, a dynamic array of `double` comparable to `std::vector<double>`, managing its memory with raw `new[]`/`delete[]` (so that you write every special member function yourself):

- `size()`, `capacity()`, `operator[]` (const and non-const), `at()` (throws), `push_back`, `pop_back`, `reserve`, `clear`, `begin()`/`end()` as raw pointers (so range-`for` works), `data()`;
- capacity doubling on growth, starting from 1;
- the full rule of five with the strong exception guarantee for copy assignment and `noexcept` moves;
- global counters of allocations, deep copies and moves, and a demonstration: fill a `std::vector<DVector>` by value and observe that growth moves rather than copies, then repeat with the move constructor's `noexcept` removed (described in the text) to see the difference.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <cstddef>
#include <print>
#include <stdexcept>
#include <utility>
#include <vector>

struct Stats {
    static inline long allocations = 0, deep_copies = 0, moves = 0;
};

class DVector {
public:
    DVector() = default;
    explicit DVector(std::size_t n, double value = 0.0) : data_(allocate(n)), size_(n), cap_(n) {
        std::fill(data_, data_ + n, value);
    }
    DVector(std::initializer_list<double> init) : DVector(init.size()) {
        std::copy(init.begin(), init.end(), data_);
    }

    // ---- the rule of five ----------------------------------------------------------
    ~DVector() { delete[] data_; }

    DVector(const DVector& o) : data_(allocate(o.size_)), size_(o.size_), cap_(o.size_) {
        std::copy(o.data_, o.data_ + o.size_, data_);
        ++Stats::deep_copies;
    }

    DVector& operator=(const DVector& o) {
        if (this == &o) return *this;
        if (o.size_ <= cap_) {                          // reuse our buffer: no allocation can fail
            std::copy(o.data_, o.data_ + o.size_, data_);
            size_ = o.size_;
            ++Stats::deep_copies;
        } else {
            DVector tmp(o);                             // may throw: *this is still untouched (counts the copy)
            swap(tmp);
        }
        return *this;
    }

    DVector(DVector&& o) noexcept
        : data_(std::exchange(o.data_, nullptr)), size_(std::exchange(o.size_, 0)), cap_(std::exchange(o.cap_, 0)) {
        ++Stats::moves;
    }

    DVector& operator=(DVector&& o) noexcept {
        if (this != &o) {
            delete[] data_;
            data_ = std::exchange(o.data_, nullptr);
            size_ = std::exchange(o.size_, 0);
            cap_ = std::exchange(o.cap_, 0);
            ++Stats::moves;
        }
        return *this;
    }

    void swap(DVector& o) noexcept {
        std::swap(data_, o.data_);
        std::swap(size_, o.size_);
        std::swap(cap_, o.cap_);
    }

    // ---- access -------------------------------------------------------------------------
    std::size_t size() const { return size_; }
    std::size_t capacity() const { return cap_; }
    bool empty() const { return size_ == 0; }
    double& operator[](std::size_t i) { return data_[i]; }
    const double& operator[](std::size_t i) const { return data_[i]; }
    double& at(std::size_t i) {
        if (i >= size_) throw std::out_of_range("DVector::at");
        return data_[i];
    }
    double* data() { return data_; }
    double* begin() { return data_; }
    double* end() { return data_ + size_; }
    const double* begin() const { return data_; }
    const double* end() const { return data_ + size_; }

    // ---- modification ---------------------------------------------------------------
    void reserve(std::size_t new_cap) {
        if (new_cap <= cap_) return;
        double* fresh = allocate(new_cap);              // if this throws, nothing has changed
        std::copy(data_, data_ + size_, fresh);
        delete[] data_;
        data_ = fresh;
        cap_ = new_cap;
    }
    void push_back(double x) {
        if (size_ == cap_) reserve(cap_ == 0 ? 1 : 2 * cap_);
        data_[size_++] = x;
    }
    void pop_back() { if (size_ > 0) --size_; }
    void clear() { size_ = 0; }

private:
    static double* allocate(std::size_t n) {
        if (n == 0) return nullptr;
        ++Stats::allocations;
        return new double[n];
    }

    double* data_ = nullptr;
    std::size_t size_ = 0;
    std::size_t cap_ = 0;                               // invariant: size_ <= cap_, data_ holds cap_ doubles
};

void report(const char* what) {
    std::println("{:<46} allocations {:>3}, deep copies {:>3}, moves {:>3}",
                 what, Stats::allocations, Stats::deep_copies, Stats::moves);
    Stats::allocations = Stats::deep_copies = Stats::moves = 0;
}

int main() {
    DVector v;
    for (int i = 0; i < 1000; ++i) v.push_back(i * 0.5);
    std::println("size {}, capacity {}, v[999] = {}", v.size(), v.capacity(), v[999]);
    report("1000 push_backs (doubling growth)");

    DVector w = v;
    w[0] = -1.0;
    std::println("independent copies: v[0] = {}, w[0] = {}", v[0], w[0]);
    report("copy construction");

    DVector small{1, 2, 3};
    small = v;                                          // larger: must allocate
    w = small;                                          // fits in w's buffer: no allocation
    report("two copy assignments (one reuses its buffer)");

    DVector m = std::move(v);
    std::println("after move: v.size() = {}, m.size() = {}", v.size(), m.size());
    report("move construction");

    double sum = 0.0;
    for (double x : m) sum += x;                        // begin()/end() make range-for work
    std::println("sum via range-for = {}", sum);

    std::vector<DVector> many;
    for (int i = 0; i < 100; ++i) many.push_back(DVector(10, i));
    report("std::vector<DVector> grown to 100 elements");

    try {
        m.at(5000);
    } catch (const std::out_of_range& e) {
        std::println("caught: {}", e.what());
    }
}
```

**Representation and invariant.** Three members: a pointer to the buffer, the number of elements in use and the capacity. Every operation keeps `size_ <= cap_` and `data_` pointing to `cap_` doubles (or null when `cap_ == 0`).

**Growth.** `push_back` doubles the capacity when full, so 1000 appends cause only 11 allocations (capacities 1, 2, 4, …, 1024) and each append is amortised O(1). `reserve` allocates the new buffer *before* touching anything, so if `new` throws (`std::bad_alloc`) the vector is unchanged: the strong guarantee.

**Copying.** The copy constructor allocates exactly `size_` elements (a copy doesn't inherit spare capacity, just like `std::vector`). Copy assignment first tries to reuse the existing buffer, which can't fail; otherwise it copies into a temporary and swaps, so a failed allocation leaves `*this` untouched. This "reuse if possible" step is why `std::vector`'s copy assignment doesn't use plain copy-and-swap.

**Moving.** The move operations transfer the three members with `std::exchange` and leave the source empty, without any allocation, and are `noexcept`. The demonstration with `std::vector<DVector>` reports 227 moves and **no deep copies**: 100 moves to bring each temporary `DVector(10, i)` into the vector, and 127 during the vector's 8 reallocations (1 + 2 + 4 + … + 64 elements moved). Remove `noexcept` from the move constructor and run again: `std::vector` then uses the copy constructor during reallocation to preserve its strong guarantee, and the report shows 127 deep copies and 127 extra allocations.

**Iteration.** Returning raw pointers from `begin()` and `end()` is enough for range-`for` and for every standard algorithm (`std::sort(v.begin(), v.end())`), because pointers *are* random-access iterators (Module 15).

**Extensions.** Turn it into a template `Vec<T>` (Module 11) using uninitialised storage and placement-new so that elements are constructed only when added (`std::allocator`/`std::construct_at`); add `insert`, `erase` and `shrink_to_fit`; add a small-buffer optimisation for up to 4 elements; compare the speed of `DVector` and `std::vector<double>` (Module 22).
:::
