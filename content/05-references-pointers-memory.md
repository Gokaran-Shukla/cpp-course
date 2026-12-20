---
title: References, Pointers and Memory
part: Part I · Foundations
focus: ★★★ Core
time: 9 h
summary: How a running program uses memory (stack, heap, static storage); object lifetime and storage duration; addresses and the address-of operator; references as aliases, const references and binding to temporaries; pointers, dereferencing, nullptr and when to use a pointer instead of a reference; pointer arithmetic over arrays (with a widget) and array-to-pointer decay; const with pointers; std::span as the safe pointer-plus-length; dynamic allocation with new and delete, and the four classic bugs (leak, double free, use after free, dangling pointer), each caught by AddressSanitizer; a preview of smart pointers. Project: a memory inspector that prints where objects live and dumps their bytes.
---

Modern C++ code rarely manages memory by hand, but every C++ programmer must understand what memory *is*, where objects live, how long they live, and how references and pointers refer to them. Without that model, bugs like dangling references and iterator invalidation (Module 4) are mysterious. With it, they are obvious. This module builds the model and then shows why the standard library and smart pointers (Module 7) make manual memory management unnecessary.

## 5.1 Where objects live

:::memmap The memory of a running C++ program (simplified)
stack | local variables and parameters, one frame per active call (grows ↓); a few MB
gap | unused address space: touching it is a segmentation fault
heap | the free store: new / delete, and the buffers of vector, string, … (grows ↑)
bss | static and global variables without an initialiser (zero-filled)
data | static and global variables with an initialiser
rodata | constants and string literals (read-only)
text | the machine code of your functions (read-only, executable)
:::

Every object has a **storage duration** that decides when it is created and destroyed:

| Storage duration | Examples | Lifetime |
|---|---|---|
| **automatic** | local variables, parameters | from the declaration to the end of the enclosing block |
| **static** | globals, `static` locals, `static` class members | the whole run of the program |
| **dynamic** | objects created with `new` (and inside `vector`, `string`, …) | until explicitly destroyed (`delete`, or by their owner) |
| **thread** | `thread_local` variables | the life of the thread |

The stack is extremely fast (allocation is one pointer adjustment) but small and tied to the call structure; the heap is large and flexible but each allocation costs tens to hundreds of nanoseconds. The rule that makes C++ safe and efficient: **objects on the stack own objects on the heap, and free them when they themselves are destroyed.** A `std::vector` local variable is a small object on the stack that owns a buffer on the heap.

## 5.2 Addresses

Every object occupies one or more bytes, and each byte has an **address**. The unary `&` operator gives the address of an object:

```cpp
#include <print>

int global_counter = 0;

int main() {
    int x = 42;
    double y = 3.14;
    static int calls = 0;
    std::println("x  at {}  ({} bytes)", static_cast<void*>(&x), sizeof x);
    std::println("y  at {}  ({} bytes)", static_cast<void*>(&y), sizeof y);
    std::println("global_counter at {}", static_cast<void*>(&global_counter));
    std::println("static calls   at {}", static_cast<void*>(&calls));
}
```

The locals are near each other (on the stack, at high addresses); the global and the `static` are together somewhere else (in the data segment, at low addresses). Addresses change from run to run because of **address-space layout randomisation**, a security feature. Casting to `void*` makes `std::println` format the value as a hexadecimal address.

## 5.3 References

A **reference** is another name, an *alias*, for an existing object. It must be initialised when declared and can never be made to refer to a different object.

```cpp
#include <print>

int main() {
    int a = 1;
    int& r = a;          // r is another name for a
    r = 5;               // assigns to a
    std::println("a = {}, r = {}", a, r);
    std::println("same address? {}", &a == &r);

    int b = 99;
    r = b;               // NOT rebinding: assigns b's value to a
    std::println("a = {}, b = {}", a, b);
}
```

References are how C++ passes objects to functions without copying (Module 3). A **`const T&`** promises not to modify the object, and it can also bind to a **temporary**, which then lives as long as the reference:

```cpp
#include <print>
#include <string>

std::string make_name() { return "temporary"; }

int main() {
    const std::string& r = make_name();   // the temporary's lifetime is extended to r's
    std::println("{}", r);

    // std::string& bad = make_name();    // error: a non-const reference can't bind to a temporary
    const double& d = 1;                  // creates a temporary double 1.0
    std::println("{}", d);
}
```

### lvalues and rvalues

An **lvalue** is an expression that names an object with an identity, something you could take the address of: a variable, `v[3]`, `*p`. An **rvalue** is a temporary value: `2 + 3`, `make_name()`, a literal. A non-const lvalue reference `T&` binds only to lvalues; `const T&` binds to both. Module 8 introduces **rvalue references** `T&&`, which bind only to temporaries and make move semantics possible.

### Dangling references

A reference doesn't keep its object alive (except for the temporary-extension rule above). If the object dies first, the reference **dangles**:

```cpp error
#include <print>
#include <vector>

const int& largest(const std::vector<int>& v) {
    int best = v[0];
    for (int x : v) if (x > best) best = x;
    return best;                       // BUG: reference to a local variable
}

int main() {
    std::vector<int> v{3, 9, 4};
    const int& m = largest(v);
    std::println("{}", m);
}
```

GCC warns (`returning reference to local variable`). What happens at run time is unpredictable; GCC in fact replaces the dangling address with a null pointer, so UBSan reports *reference binding to null pointer* and reading it crashes. The fix: return `int` by value. Returning a reference is only correct when the object outlives the call, for example an element of a container that was passed in (`return v[i];` with `v` a reference parameter) or a member of `*this`.

## 5.4 Pointers

A **pointer** is an object that holds an address. `T*` is "pointer to `T`"; `*p` (dereference) is the object it points to; `nullptr` is the pointer that points to nothing.

```cpp
#include <print>

int main() {
    int x = 10;
    int* p = &x;                 // p holds the address of x
    std::println("p = {}, *p = {}", static_cast<void*>(p), *p);
    *p = 20;                     // modify x through p
    std::println("x = {}", x);

    int y = 7;
    p = &y;                      // unlike a reference, a pointer can be re-pointed
    std::println("*p = {}", *p);

    int* q = nullptr;            // points to nothing
    if (q == nullptr) std::println("q is null");
    if (!q) std::println("(same test)");
}
```

:::mem A pointer holds an address; dereferencing follows it
```cpp
int x = 10;
int* p = &x;
*p = 20;
int y = 7;
p = &y;
```
@ 1 | x is an int on the stack
stack main
  x : int = 10 *
@ 2 | p holds x's address
stack main
  x : int = 10
  p : int* -> main.x *
@ 3 | *p = 20 writes through the pointer: x changes
stack main
  x : int = 20 *
  p : int* -> main.x
@ 5 | p is re-pointed at y; x is unaffected
stack main
  x : int = 20
  p : int* -> main.y *
  y : int = 7 *
:::

Dereferencing a null pointer, an uninitialised pointer or a dangling pointer is undefined behaviour (on most systems a null dereference crashes with a *segmentation fault*). Always initialise pointers, to `nullptr` if nothing else.

**References or pointers?** Use a reference when there is always an object (a function parameter that must be given). Use a pointer when "no object" is a valid state (an optional argument, a link that may be empty, a "not found" result) or when you need to re-point it. In modern code, raw pointers are **non-owning**: they observe an object someone else owns. Ownership is expressed with values, containers and smart pointers.

```cpp
#include <print>
#include <string>
#include <vector>

struct Particle {
    std::string name;
    double mass;
};

// returns a pointer to the matching element, or nullptr if there is none
const Particle* find_by_name(const std::vector<Particle>& ps, const std::string& name) {
    for (const auto& p : ps) {
        if (p.name == name) return &p;
    }
    return nullptr;
}

int main() {
    std::vector<Particle> ps{{"electron", 0.511}, {"muon", 105.66}, {"tau", 1776.86}};
    if (const Particle* p = find_by_name(ps, "muon")) {
        std::println("{}: {} MeV", p->name, p->mass);   // p->m is (*p).m
    }
    if (!find_by_name(ps, "gluino")) std::println("gluino not found");
}
```

`p->member` is shorthand for `(*p).member`.

:::quiz multi
Which statements about references and pointers are true? (Select all that apply.)
- [x] A reference must be initialised and can't be re-bound to another object
- [ ] A reference can be null
- [x] A pointer can be null, and can be changed to point elsewhere
- [x] `const T&` can bind to a temporary and extends its lifetime
- [ ] Returning a reference to a local variable is safe if the caller copies it immediately
> References always alias an object (a "null reference" can only arise from undefined behaviour). Pointers can be null and re-pointed. Binding a temporary to `const T&` extends its lifetime to the reference's. A reference to a local dangles the moment the function returns, before the caller can copy anything; reading through it is undefined behaviour.
:::

## 5.5 Pointer arithmetic and arrays

The elements of an array (and of a `std::vector`, `std::array` or `std::string`) are contiguous. If `p` points to an element, `p + k` points `k` **elements** further, whatever the element size: the compiler multiplies by `sizeof(T)`. Explore it:

:::widget ptrarith type=int
:::

```cpp
#include <print>

int main() {
    int a[5] = {10, 20, 30, 40, 50};    // a built-in (C-style) array
    int* p = a;                         // the array name converts to a pointer to its first element
    std::println("*p = {}, *(p + 2) = {}, p[3] = {}", *p, *(p + 2), p[3]);  // p[k] means *(p + k)
    int* end = a + 5;                   // one past the last element: valid to form, not to dereference
    for (int* q = a; q != end; ++q) std::print("{} ", *q);
    std::println("");
    std::println("distance = {} elements", end - p);
    std::println("sizeof(a) = {}, sizeof(p) = {}", sizeof(a), sizeof(p));
}
```

Rules:

- `p + k` is valid only while it stays within the array or exactly **one past the end**; forming any other address is undefined behaviour, and dereferencing one-past-the-end is too.
- Subtracting two pointers into the same array gives the number of elements between them (a `std::ptrdiff_t`).
- A built-in array **decays** to a pointer to its first element in most expressions, including when passed to a function. The function then knows nothing about the size, which is why C APIs take `(T* data, size_t n)` pairs, and why `sizeof` inside such a function gives the pointer size, not the array size.

Prefer `std::array` and `std::vector` to built-in arrays: they don't decay and they know their size. When an API wants raw memory, pass `v.data()` and `v.size()`.

## 5.6 const and pointers

With pointers, there are two things that can be `const`: the object pointed to, and the pointer itself. Read declarations **right to left**:

```cpp error
int main() {
    int x = 1, y = 2;

    const int* p1 = &x;      // pointer to const int: can't modify *p1, can re-point p1
    p1 = &y;                 // ok
    // *p1 = 5;              // error

    int* const p2 = &x;      // const pointer to int: can modify *p2, can't re-point
    *p2 = 5;                 // ok
    // p2 = &y;              // error

    const int* const p3 = &x;   // neither
    *p3 = 7;                 // error: assignment of read-only location
    return *p1 + *p2 + *p3;
}
```

`const int*` and `int const*` mean the same thing. A pointer-to-const parameter (`const double* data`) promises that the function only reads the data, just like `const T&`.

## 5.7 std::span: pointer plus length, done right

**`std::span<T>`** (C++20) is a non-owning view of a contiguous sequence: a pointer and a size, like `string_view` for any element type. One function taking a `std::span` accepts a `std::vector`, a `std::array`, a built-in array or part of any of them, without copying:

```cpp
#include <array>
#include <print>
#include <span>
#include <vector>

double sum(std::span<const double> xs) {          // read-only view
    double s = 0.0;
    for (double x : xs) s += x;
    return s;
}

void scale(std::span<double> xs, double factor) { // mutable view
    for (double& x : xs) x *= factor;
}

int main() {
    std::vector<double> v{1, 2, 3, 4, 5};
    std::array<double, 3> a{10, 20, 30};
    double raw[] = {0.5, 0.25};

    std::println("{} {} {}", sum(v), sum(a), sum(raw));
    std::println("first three of v: {}", sum(std::span(v).first(3)));
    std::println("middle of v:      {}", sum(std::span(v).subspan(1, 3)));
    scale(v, 2.0);
    std::println("after scaling: {}", sum(v));
}
```

Like `string_view`, a span **doesn't own** its elements and dangles if they go away (for example after the vector reallocates). Use `std::span` as a parameter type for functions that work on "some contiguous doubles"; it replaces the old `(double* data, std::size_t n)` pair, and its size travels with it.

## 5.8 Dynamic memory: new and delete

`new T(args)` creates an object on the heap and returns a pointer to it; `delete p` destroys it and frees the memory. `new T[n]` and `delete[] p` do the same for arrays.

```cpp
#include <print>

int main() {
    int* p = new int(42);            // one int on the heap
    double* arr = new double[4]{};   // four doubles, zero-initialised
    arr[2] = 3.5;
    std::println("*p = {}, arr[2] = {}", *p, arr[2]);
    delete p;                        // must match new
    delete[] arr;                    // must match new[]
}
```

Raw `new`/`delete` are easy to get wrong, and there are four classic bugs. Each one below is caught by AddressSanitizer:

```cpp error
#include <print>

int main() {
    int* p = new int(1);
    delete p;
    std::println("{}", *p);          // 1. use after free
}
```

```cpp error
int main() {
    int* p = new int(1);
    delete p;
    delete p;                        // 2. double free
}
```

```cpp error
#include <print>

int main() {
    for (int i = 0; i < 3; ++i) {
        int* buffer = new int[1000];
        buffer[0] = i;
        std::println("allocated block {}", i);
    }                                // 3. leak: the pointer is gone, the memory is never freed
}
```

```cpp error
#include <print>

int main() {
    int* p = new int[10];
    p[10] = 1;                       // 4. heap buffer overflow: index 10 of a 10-element array
    delete[] p;
}
```

Other ways to go wrong: mismatching `new[]` with `delete` (undefined behaviour), forgetting `delete` when an early `return` or an exception skips it, and two pointers that both believe they own the object.

:::warn
**In modern C++, you almost never write `new` or `delete`.** Use `std::vector` / `std::string` for sequences, local variables and members for single objects, and when you really need a heap object, `std::make_unique<T>(args)` (Module 7), which deletes it automatically. A `new` without a matching owner object is a code-review red flag.
:::

```cpp
#include <memory>
#include <print>

struct Big {
    double data[1000]{};
};

int main() {
    auto p = std::make_unique<Big>();   // heap-allocated, owned by p
    p->data[0] = 1.5;
    std::println("{}", p->data[0]);
}                                       // p is destroyed here, and it deletes the Big automatically
```

:::quiz single
Which of these leaks memory?
- [ ] `std::vector<int> v(1000);` in a function that returns early
- [x] `int* p = new int[1000];` in a function that returns early before `delete[] p`
- [ ] `auto p = std::make_unique<int[]>(1000);` in a function that throws an exception
- [ ] `std::string s(1000, 'x');` in a loop body executed a million times
> Only the raw `new[]` depends on a `delete[]` being reached. The vector, the `unique_ptr` and the string are objects whose destructors free their memory automatically whenever they go out of scope, including on early returns and exceptions. That guarantee is RAII, the subject of Module 7.
:::

:::exercise Pointer algorithms
Practise pointer arithmetic on raw ranges `[first, last)` (a pointer to the first element and one past the last, like the standard algorithms use):

- `void reverse_range(int* first, int* last)`: reverse the elements in place using two pointers moving towards each other.
- `const int* find_max(const int* first, const int* last)`: a pointer to the largest element (the first one if tied), or `last` if the range is empty.
- `int* partition_even(int* first, int* last)`: rearrange so that all even numbers come before all odd numbers, and return a pointer to the first odd one (the order within each group doesn't matter). Use two pointers.

```cpp starter
void reverse_range(int* first, int* last) {
}

const int* find_max(const int* first, const int* last) {
    return first;
}

int* partition_even(int* first, int* last) {
    return first;
}
```

```cpp solution
#include <utility>

void reverse_range(int* first, int* last) {
    while (first < last) {
        --last;                       // last now points at a real element
        if (first == last) break;
        std::swap(*first, *last);
        ++first;
    }
}

const int* find_max(const int* first, const int* last) {
    if (first == last) return last;
    const int* best = first;
    for (const int* p = first + 1; p != last; ++p) {
        if (*p > *best) best = p;
    }
    return best;
}

int* partition_even(int* first, int* last) {
    while (true) {
        while (first != last && *first % 2 == 0) ++first;      // skip evens at the front
        while (first != last && *(last - 1) % 2 != 0) --last;  // skip odds at the back
        if (first == last) return first;
        std::swap(*first, *(last - 1));                         // an odd at the front, an even at the back
        ++first;
        --last;
    }
}
```

```cpp tests
#include <algorithm>
#include <vector>
int main() {
    std::vector<int> a{1, 2, 3, 4, 5};
    reverse_range(a.data(), a.data() + a.size());
    check_eq("reverse odd length", a, std::vector<int>{5, 4, 3, 2, 1});
    std::vector<int> b{1, 2, 3, 4};
    reverse_range(b.data(), b.data() + b.size());
    check_eq("reverse even length", b, std::vector<int>{4, 3, 2, 1});
    std::vector<int> e;
    reverse_range(e.data(), e.data());
    check("reverse empty", e.empty());

    std::vector<int> m{3, 9, 2, 9, 1};
    const int* pm = find_max(m.data(), m.data() + m.size());
    check_eq("max value", *pm, 9);
    check_eq("first of tied maxima", pm - m.data(), std::ptrdiff_t{1});
    check("max of empty range is last", find_max(m.data(), m.data()) == m.data());

    std::vector<int> p{1, 2, 3, 4, 5, 6, 7};
    int* split = partition_even(p.data(), p.data() + p.size());
    check_eq("three evens", split - p.data(), std::ptrdiff_t{3});
    check("evens first", std::all_of(p.data(), split, [](int x) { return x % 2 == 0; }));
    check("odds after", std::all_of(split, p.data() + p.size(), [](int x) { return x % 2 != 0; }));
    std::vector<int> odd{1, 3, 5};
    check("all odd -> split at start", partition_even(odd.data(), odd.data() + 3) == odd.data());
    std::vector<int> even{2, 4};
    check("all even -> split at end", partition_even(even.data(), even.data() + 2) == even.data() + 2);
    return check_done();
}
```

**Line by line.** In `reverse_range`, `last` points one past the end, so it is decremented *before* use; the loop stops when the pointers meet or cross, so each pair is swapped once. Comparing pointers with `<` is fine within one array. `find_max` keeps a pointer to the best element so far; returning `last` for an empty range is the standard "nothing found" convention, which the caller can test without a special null value. `partition_even` is the two-pointer scheme at the heart of quicksort's partition step: advance `first` past elements already in the right place, retreat `last` past odds already at the back, then swap the misplaced pair. Each element is examined a bounded number of times, so it runs in O(n). In real code these are `std::ranges::reverse`, `std::ranges::max_element` and `std::ranges::partition`.
:::

:::exercise Spans for numerical kernels
Write numerical functions on `std::span`:

- `double dot(std::span<const double> a, std::span<const double> b)`: the dot product; if the sizes differ, use the common length (the shorter).
- `void axpy(double alpha, std::span<const double> x, std::span<double> y)`: `y[i] += alpha * x[i]` for every `i` (sizes are equal).
- `std::size_t argmax_abs(std::span<const double> x)`: the index of the element with the largest absolute value (the first if tied); `0` for an empty span.

```cpp starter
#include <span>

double dot(std::span<const double> a, std::span<const double> b) {
    double s = 0.0;
    for (std::size_t i = 0; i < a.size(); ++i) s += a[i] * b[i];
    return s;
}

void axpy(double alpha, std::span<const double> x, std::span<double> y) {
}

std::size_t argmax_abs(std::span<const double> x) {
    return 0;
}
```

```cpp solution
#include <algorithm>
#include <cmath>
#include <span>

double dot(std::span<const double> a, std::span<const double> b) {
    std::size_t n = std::min(a.size(), b.size());
    double s = 0.0;
    for (std::size_t i = 0; i < n; ++i) s += a[i] * b[i];
    return s;
}

void axpy(double alpha, std::span<const double> x, std::span<double> y) {
    for (std::size_t i = 0; i < y.size(); ++i) y[i] += alpha * x[i];
}

std::size_t argmax_abs(std::span<const double> x) {
    std::size_t best = 0;
    for (std::size_t i = 1; i < x.size(); ++i) {
        if (std::abs(x[i]) > std::abs(x[best])) best = i;
    }
    return best;
}
```

```cpp tests
#include <array>
#include <span>
#include <vector>
int main() {
    std::vector<double> a{1, 2, 3};
    std::array<double, 3> b{4, 5, 6};
    check_close("dot vector . array", dot(a, b), 32.0, 0.0);
    std::vector<double> longer{1, 1, 1, 1, 1};
    check_close("dot with different lengths", dot(a, longer), 6.0, 0.0);
    check_close("dot of a subspan", dot(std::span(longer).subspan(1, 2), b), 9.0, 0.0);
    std::vector<double> y{1, 1, 1};
    axpy(2.0, a, y);
    check_close("axpy", y, std::vector<double>{3, 5, 7}, 0.0);
    double raw[] = {0.5, -0.5};
    axpy(-1.0, raw, std::span(y).last(2));
    check_close("axpy on the last two", y, std::vector<double>{3, 4.5, 7.5}, 0.0);
    check_eq("argmax_abs", argmax_abs(std::vector<double>{1, -7, 3, 7}), std::size_t{1});
    check_eq("argmax_abs of empty", argmax_abs({}), std::size_t{0});
    return check_done();
}
```

**Line by line.** A `std::span<const double>` parameter accepts a vector, a `std::array`, a C array or a subspan, all without copying, and the `const` element type guarantees read-only access. The starter's `dot` reads `b[i]` past the end of a shorter `b`, a heap overflow that the sanitizer reports; taking the minimum length fixes it. `axpy` ("a times x plus y", the classic BLAS level-1 routine) writes through a `std::span<double>`, so the caller's data changes, including when the span is just the last two elements of `y`. `argmax_abs` (BLAS `idamax`) starts from index 0 and only moves on a *strictly* larger value, which keeps the first of tied elements, and returns 0 for an empty span without reading anything.
:::

## Challenge questions

**1.** `std::vector<int> v{1, 2, 3}; int* p = &v[0]; v.reserve(100); *p = 5;` What is wrong, and would changing `int*` to `int&` help?

:::answer Answer
`reserve(100)` exceeds the capacity, so the vector allocates a new buffer, moves the elements and frees the old one: `p` dangles and `*p = 5` writes to freed memory (heap-use-after-free; undefined behaviour). A reference would dangle in exactly the same way: references and pointers into a container are both invalidated by reallocation. Fixes: take the pointer *after* the reserve, or store an index (`std::size_t i = 0; … v[i] = 5;`), which stays valid as long as the element exists.
:::

**2.** Why does `void f(int a[10]) { std::println("{}", sizeof(a)); }` print 8, not 40? How do you write `f` so that the size is known?

:::answer Answer
A function parameter declared as an array is adjusted to a pointer: `int a[10]` *is* `int* a`, and the 10 is ignored. `sizeof(a)` is therefore the size of a pointer. Ways to keep the size: take `std::span<int> a` (any length, size carried at run time); take `std::array<int, 10>& a` (fixed length, part of the type); take a reference to an array, `int (&a)[10]`, or a template `template <std::size_t N> void f(int (&a)[N])` that deduces N. Better still, avoid built-in arrays altogether.
:::

**3.** A colleague argues that `delete p; p = nullptr;` makes code safe. What does it fix, and what does it not fix?

:::answer Answer
It turns a later accidental `delete p` into a harmless no-op (deleting `nullptr` does nothing) and makes an accidental dereference a reliable crash rather than silent corruption. But it only resets *that one* pointer: any other pointers or references to the same object (copies stored elsewhere, iterators, `this` captured somewhere) still dangle. The real fix is single, clear ownership: an owning `std::unique_ptr` (or a container) that frees the object exactly once, with all other access through non-owning pointers or references whose lifetimes are shorter than the owner's.
:::

## Module project: a memory inspector

**Goal.** Write a program that makes memory visible:

1. Print the addresses of a global, a `static` local, two locals in `main`, a local in a nested call, a string literal, a function, and two heap allocations. Sort them by address and label each with its region (stack, heap, static data, read-only data, code).
2. Show that the stack grows downward: compare the address of a local in `main` with one in a function called from `main`, and one in a recursive call two levels deeper.
3. A `hexdump(const void* p, std::size_t n)` function that prints bytes as hexadecimal, used to show: the **endianness** of the machine (the bytes of `0x11223344`), the bytes of the `double` 1.0, a short and a long `std::string` object (to see the small-string optimisation), and a `struct` with padding.

:::answer Full solution with line-by-line explanation
```cpp fast
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <print>
#include <string>
#include <vector>

int global_value = 7;                       // static storage (.data)

struct Sample {                             // a struct with padding
    char tag;                               // 1 byte, then 7 bytes of padding
    double value;                           // 8 bytes, 8-byte aligned
    int count;                              // 4 bytes, then 4 bytes of padding
};

struct Location {
    std::string label;
    std::uintptr_t address;
};

std::uintptr_t addr(const void* p) { return reinterpret_cast<std::uintptr_t>(p); }

void hexdump(const void* p, std::size_t n) {
    const auto* bytes = static_cast<const unsigned char*>(p);   // inspecting bytes is always allowed
    for (std::size_t i = 0; i < n; ++i) {
        std::print("{:02x}{}", bytes[i], (i % 16 == 15 || i + 1 == n) ? "\n" : " ");
    }
}

[[gnu::noinline]] std::uintptr_t frame_address(int depth) {   // address of a local, 'depth' calls deeper
    volatile int local = depth;             // volatile: keep it in memory, with a real address
    if (depth == 0) return addr(const_cast<int*>(&local));
    std::uintptr_t deeper = frame_address(depth - 1);
    local = local + 1;                      // use the frame after the call: no tail-call optimisation
    return deeper;
}

void collect(std::vector<Location>& where) {
    int callee_local = 1;
    where.push_back({"stack: local in a called function", addr(&callee_local)});
}

int main() {
    // ---- 1. where things live --------------------------------------------------------
    static int static_local = 3;
    int local_a = 1, local_b = 2;
    auto heap_small = std::make_unique<int>(5);
    auto heap_big = std::make_unique<double[]>(1'000);
    const char* literal = "a string literal";

    std::vector<Location> where{
        {"static data: global", addr(&global_value)},
        {"static data: static local", addr(&static_local)},
        {"stack: local_a in main", addr(&local_a)},
        {"stack: local_b in main", addr(&local_b)},
        {"heap: make_unique<int>", addr(heap_small.get())},
        {"heap: make_unique<double[]>(1000)", addr(heap_big.get())},
        {"read-only data: string literal", addr(literal)},
        {"code: function hexdump", reinterpret_cast<std::uintptr_t>(&hexdump)},
    };
    collect(where);
    std::ranges::sort(where, {}, &Location::address);       // sort by the address member
    std::println("Objects sorted by address (low to high):");
    for (const auto& [label, address] : where) std::println("  {:#018x}  {}", address, label);

    // ---- 2. the stack grows downward -----------------------------------------------
    auto here = frame_address(0), deeper = frame_address(2);
    std::println("\nlocal at depth 0: {:#x}, at depth 2: {:#x} -> stack grows {}",
                 here, deeper, deeper < here ? "downward" : "upward");

    // ---- 3. bytes ----------------------------------------------------------------------
    std::uint32_t word = 0x11223344;
    std::println("\n0x11223344 in memory: ");
    hexdump(&word, sizeof word);
    auto first = *reinterpret_cast<unsigned char*>(&word);
    std::println("-> {}-endian", first == 0x44 ? "little" : "big");

    double one = 1.0;
    std::println("\nthe double 1.0:");
    hexdump(&one, sizeof one);

    std::string short_s = "hi", long_s = "this string is far too long for SSO";
    std::println("\nstd::string \"hi\" (sizeof {}): object at {:#x}, characters at {:#x} (inside the object)",
                 sizeof short_s, addr(&short_s), addr(short_s.data()));
    hexdump(&short_s, sizeof short_s);
    std::println("std::string of {} chars: object at {:#x}, characters at {:#x} (on the heap)",
                 long_s.size(), addr(&long_s), addr(long_s.data()));
    hexdump(&long_s, sizeof long_s);

    Sample s{'A', 2.5, 42};
    std::println("\nSample: sizeof {} (1 + 8 + 4 = 13 bytes of data); offsets tag {}, value {}, count {}",
                 sizeof s, offsetof(Sample, tag), offsetof(Sample, value), offsetof(Sample, count));
    hexdump(&s, sizeof s);
}
```

**Addresses as numbers.** `reinterpret_cast<std::uintptr_t>(p)` converts a pointer to an integer large enough to hold it, so addresses can be sorted and printed with `{:#018x}`. Sorting uses a **projection**: `std::ranges::sort(where, {}, &Location::address)` sorts by the `address` member with the default comparison `{}`. The typical order on Linux x86-64, from low to high: the code, the read-only literal, the static data, the heap allocations, and finally the stack near the top of the address space. A large heap block (8000 bytes here is still small, but blocks above 128 kB) may come from `mmap`, far from the small ones.

**Stack direction.** Each recursive call gets a new frame below the previous one, so a local two calls deeper has a lower address. `volatile` stops the optimiser from keeping `local` in a register, so it really has a stack address; `[[gnu::noinline]]` and the write after the recursive call stop GCC from inlining the calls or turning the recursion into a loop (tail-call optimisation), which would reuse a single frame.

**No sanitizers here.** This program is compiled with `-O2` and without sanitizers, because AddressSanitizer moves locals to a separate "fake stack" and uses its own heap allocator, which would distort the very addresses we want to see.

**Reading bytes.** Converting a pointer to any object into `const unsigned char*` (or `std::byte*`) and reading its bytes is one of the few type-punning operations the language explicitly permits. On x86 and ARM the least significant byte `44` comes first: **little-endian**. The double 1.0 is `00 00 00 00 00 00 f0 3f`: read backwards it is `3ff0000000000000`, a zero sign bit, the biased exponent 1023 and a zero fraction (Module 2).

**Strings.** The 32-byte `std::string` object for `"hi"` contains a pointer to *its own internal buffer* (the address of the characters lies inside the object), then the size 2, then the characters `68 69 00`. The long string's pointer leads to the heap, and its capacity is stored where the short string kept its characters. Those layout details belong to GCC's library and differ in Clang's and Microsoft's.

**Padding.** `Sample` holds 13 bytes of data but `sizeof` is 24: the `double` must start at a multiple of 8, so 7 padding bytes follow `tag`, and the whole struct's size is rounded up to a multiple of 8 so that arrays of `Sample` keep every element aligned. Reordering the members by decreasing size (`double`, `int`, `char`) shrinks it to 16 bytes. Module 6 explores layout with an interactive widget.

**Extensions.** Print the address range of a `std::vector` buffer before and after a reallocation; show that `std::array<int, 4>` lives entirely inside its object while `std::vector<int>` doesn't; measure the size of a stack frame from the addresses at each recursion depth; dump a `float` and a negative `int`.
:::
