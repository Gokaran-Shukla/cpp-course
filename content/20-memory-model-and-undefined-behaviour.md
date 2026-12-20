---
title: Object Lifetime, Undefined Behaviour and Sanitizers
part: Part IV · Advanced Language
focus: ★★★ Core
time: 9 h
summary: The rules underneath everything. Storage versus objects; object lifetime precisely, placement new, explicit destructor calls, std::construct_at and implicit-lifetime types; alignment, alignas and over-aligned allocation; strict aliasing, and type punning done legally with memcpy, bit_cast and byte views; the four casts and what each may do; a catalogue of undefined behaviour with a live demonstration of each and the tool that catches it (ASan, UBSan, LeakSanitizer, compiler warnings, -fanalyzer, library hardening); how optimisers exploit UB; floating-point exceptions. Project: an arena allocator with correct alignment, placement construction, reverse-order destruction and AddressSanitizer poisoning that catches overflows into unused memory.
---

Earlier modules warned about undefined behaviour in passing. This module goes underneath: what an *object* is, when it starts and stops existing, what the compiler is allowed to assume, and how to write low-level code (custom allocators, serialisation, type punning, memory pools) without breaking the rules. You won't need this every day, but it is what separates code that happens to work from code that is correct, and it explains why sanitizers are such valuable tools.

## 20.1 Storage and objects

**Storage** is raw memory: bytes with an address. An **object** is a region of storage with a type, a lifetime and a value. Creating storage (by `malloc`, an `std::byte` buffer, an allocator) does not by itself create objects in it, and an object's lifetime can end while its storage remains (after its destructor runs, or when the storage is reused).

The language rule that matters: **you may only access an object within its lifetime, through a type that's allowed to access it.** Everything else is undefined.

### Placement new and explicit destruction

`new (address) T(args)` (**placement new**) constructs an object in storage you already have; it allocates nothing. The matching operation is calling the destructor explicitly, `p->~T()`, or `std::destroy_at(p)`. This is how `std::vector`, `std::optional` and every container separate allocation from construction:

```cpp
#include <cstddef>
#include <memory>
#include <new>
#include <print>
#include <string>

int main() {
    alignas(std::string) std::byte storage[sizeof(std::string)];   // raw, suitably aligned storage

    std::string* s = new (storage) std::string("constructed in place"); // lifetime begins
    std::println("{} ({} chars)", *s, s->size());
    std::destroy_at(s);                                              // lifetime ends; storage remains

    s = std::construct_at(reinterpret_cast<std::string*>(storage), "a second object, same storage");
    std::println("{}", *s);
    std::destroy_at(s);                                              // must destroy, or its heap buffer leaks
}
```

`std::construct_at` (C++20) is the constexpr-friendly spelling of placement new. Rules: the storage must be large enough and suitably **aligned**; every constructed object must be destroyed exactly once (unless its destructor is trivial and nothing depends on it running); and after reusing storage, use the pointer *returned* by placement new, not an old pointer to the previous object (or launder it with `std::launder`).

### Implicit-lifetime types

For simple types (scalars, arrays, and aggregates and trivially copyable classes with trivial destructors), C++20 says certain operations **implicitly create** objects as needed: `std::malloc`, `operator new`, `std::memcpy`, and starting the lifetime of a byte array. That's why `int* p = static_cast<int*>(std::malloc(4 * sizeof(int))); p[0] = 1;` is valid C++ (it wasn't, technically, before C++20). C++23's `std::start_lifetime_as<T>(p)` makes it explicit for data that arrived in a buffer (from a file or the network).

## 20.2 Alignment

Every type has an **alignment** (a power of two): its objects must be placed at addresses divisible by it. `alignof(T)` queries it, `alignas(N)` raises it:

```cpp
#include <cstddef>
#include <cstdint>
#include <memory>
#include <new>
#include <print>

struct alignas(64) CacheLine {             // one per cache line: avoids false sharing (Module 23)
    long long counter = 0;
};

int main() {
    std::println("alignof: char {}, int {}, double {}, long double {}, max_align_t {}",
                 alignof(char), alignof(int), alignof(double), alignof(long double), alignof(std::max_align_t));
    std::println("CacheLine: sizeof {}, alignof {}", sizeof(CacheLine), alignof(CacheLine));

    auto* lines = new CacheLine[4];         // C++17: operator new honours over-alignment
    std::println("heap array aligned to 64? {}", reinterpret_cast<std::uintptr_t>(lines) % 64 == 0);
    delete[] lines;

    alignas(32) float simd_buffer[8]{};     // e.g. for 256-bit AVX loads
    std::println("simd buffer aligned to 32? {}", reinterpret_cast<std::uintptr_t>(simd_buffer) % 32 == 0);

    std::byte raw[100];
    void* p = raw + 3;
    std::size_t space = sizeof raw - 3;
    if (std::align(alignof(double), sizeof(double), p, space))   // finds the next suitably aligned address
        std::println("aligned slot for a double {} bytes into the buffer", static_cast<std::byte*>(p) - raw);
}
```

Accessing an object through a misaligned pointer is undefined behaviour. On x86 it usually "works" (slowly); on ARM and in SIMD code it can crash; and the compiler may generate instructions that assume alignment. UBSan reports misaligned accesses:

```cpp error
#include <cstdint>
#include <print>

int main() {
    alignas(8) unsigned char buffer[16]{1, 2, 3, 4, 5, 6, 7, 8, 9};
    auto* p = reinterpret_cast<std::uint32_t*>(buffer + 1);   // address not divisible by 4
    std::println("{}", *p);                                   // misaligned load (and an aliasing violation)
}
```

## 20.3 Strict aliasing and legal type punning

The **strict aliasing rule**: an object may only be accessed through a glvalue of its own type (or a related signed/unsigned or cv-qualified type), or through `char`, `unsigned char` or `std::byte`. Reading a `float`'s storage through an `int*` is undefined. The rule lets the compiler assume that a write through an `int*` can't change a `float`, which enables important optimisations, and code that breaks it can be miscompiled at `-O2`:

```cpp
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <print>

float fast_inverse_sqrt(float x) {                 // the famous Quake III trick, written legally
    auto i = std::bit_cast<std::uint32_t>(x);      // C++20: reinterpret the bits, by value
    i = 0x5f3759df - (i >> 1);
    float y = std::bit_cast<float>(i);
    return y * (1.5f - 0.5f * x * y * y);          // one Newton step
}

std::uint32_t float_bits_memcpy(float f) {         // the pre-C++20 legal way
    std::uint32_t u;
    static_assert(sizeof u == sizeof f);
    std::memcpy(&u, &f, sizeof u);                  // compilers turn this into a register move
    return u;
}

int main() {
    std::println("1/sqrt(2) approx {:.6f}, exact {:.6f}", fast_inverse_sqrt(2.0f), 1.0 / std::sqrt(2.0));
    std::println("bits of 1.0f: {:#010x} and {:#010x}", std::bit_cast<std::uint32_t>(1.0f), float_bits_memcpy(1.0f));
    // NOT allowed: *reinterpret_cast<std::uint32_t*>(&f)  (aliasing violation)
    // NOT allowed in C++: reading a union member other than the last one written
}
```

The legal tools: **`std::bit_cast`** for same-size trivially copyable types; **`std::memcpy`** into a correctly typed object; viewing any object's **bytes** through `unsigned char*` or `std::byte*`. Unions for type punning are allowed in C but undefined in C++ (GCC documents it as working, as an extension; don't rely on it).

## 20.4 The four casts

| Cast | Does | Typical use |
|---|---|---|
| `static_cast<T>(x)` | conversions the compiler can check: numeric, up/down a class hierarchy (unchecked downcast), `void*` to `T*`, enum ↔ int | most explicit conversions |
| `dynamic_cast<T>(x)` | checked downcast in a polymorphic hierarchy (run-time check) | Module 10 |
| `const_cast<T>(x)` | adds or removes `const`/`volatile` | calling legacy APIs that aren't const-correct; modifying an object that was *defined* `const` through it is UB |
| `reinterpret_cast<T>(x)` | reinterprets a pointer or reference as an unrelated type, or a pointer as an integer | low-level code: byte views, pointer ↔ `std::uintptr_t`; the result may only be used in limited ways |

A C-style cast `(T)x` tries `const_cast`, `static_cast`, `reinterpret_cast` and combinations until one compiles, so it can silently do something dangerous. The explicit casts say what you mean and are easy to search for.

:::quiz multi
Which of these are undefined behaviour? (Select all that apply.)
- [x] Reading a `float` through `*reinterpret_cast<int*>(&f)`
- [ ] `std::bit_cast<std::uint32_t>(f)` for a `float f`
- [x] Modifying `const int n = 5;` through `*const_cast<int*>(&n) = 6;`
- [ ] Reading the bytes of any object through an `unsigned char*`
- [x] Using the old pointer to an object after placement-new'ing a different type into its storage, without `std::launder`
> The aliasing rule forbids accessing a `float` through an `int` glvalue; `bit_cast` copies the bits into a new object, which is fine. Modifying an object defined as `const` is undefined no matter how you got a non-const path to it. Byte access through `unsigned char`, `char` and `std::byte` is explicitly allowed. After storage reuse, old pointers refer to the dead object; use the new pointer.
:::

## 20.5 A catalogue of undefined behaviour

Each example below is broken on purpose; the **🛡 Sanitizers** checkbox is ticked, so the right tool reports it. Try unticking it to see what the program does without the check, which is often worse: plausible garbage.

**Out-of-bounds access (ASan: `stack-buffer-overflow` / `heap-buffer-overflow`):**

```cpp error
#include <array>
#include <print>

int main() {
    std::array<int, 4> a{1, 2, 3, 4};
    int i = 4;
    std::println("{}", a[i]);              // operator[] doesn't check
}
```

**Use after scope (ASan: `stack-use-after-scope`):**

```cpp error
#include <print>

int main() {
    int* p = nullptr;
    {
        int x = 42;
        p = &x;
    }                                      // x's lifetime has ended
    std::println("{}", *p);
}
```

**Signed overflow, oversized shifts, division by zero (UBSan):**

```cpp error
#include <climits>
#include <print>

int main(int argc, char**) {
    int shift = 31 + argc;                 // 32 at run time
    std::println("{}", 1 << shift);        // shift exponent too large
}
```

**Null pointer dereference and invalid values (UBSan):**

```cpp error
#include <print>

enum class Colour : unsigned char { red, green, blue };

bool is_primary(bool b) { return b; }

int main(int argc, char**) {
    unsigned char raw = static_cast<unsigned char>(argc + 1);   // 2, not a valid bool
    bool b;
    static_assert(sizeof b == 1);
    __builtin_memcpy(&b, &raw, 1);
    std::println("{}", is_primary(b));     // load of value 2, which is not a valid value for type 'bool'
}
```

**Leaks (LeakSanitizer, part of ASan):**

```cpp error
#include <vector>

struct Node { std::vector<int> data = std::vector<int>(100); Node* next = nullptr; };

int main() {
    Node* head = new Node;
    head->next = new Node;
    delete head;                           // the second node (and its vector's buffer) leaks
}
```

**Uninitialised reads** are *not* caught by ASan or UBSan (Clang's MemorySanitizer and Valgrind catch them). GCC's warnings catch many, and `-ftrivial-auto-var-init=zero` (GCC 12+, Clang) makes uninitialised locals deterministic zero as a hardening measure:

```cpp warn fast
#include <print>

int main(int argc, char**) {
    int total;                             // uninitialised: the sum starts from garbage
    for (int i = 0; i < argc; ++i) total += i;
    std::println("{}", total);             // -Wmaybe-uninitialized (with optimisation enabled)
}
```

**Float-to-int overflow** (`static_cast<int>(1e20)`) is undefined too, but GCC's `-fsanitize=undefined` does not include the check by default: add `-fsanitize=float-cast-overflow`.

### Other tools

| Tool | Catches | Cost |
|---|---|---|
| `-Wall -Wextra -Wpedantic`, `-Wconversion`, `-Wshadow` | many likely bugs at compile time | none |
| `-D_GLIBCXX_ASSERTIONS` (libstdc++) / `-D_LIBCPP_HARDENING_MODE=...` (libc++) | out-of-range `operator[]`, `front()` on empty containers, and other precondition violations in the standard library | small; usable in production |
| AddressSanitizer + LeakSanitizer | bounds, use-after-free/return/scope, double free, leaks | ~2× time, ~3× memory |
| UndefinedBehaviorSanitizer | overflow, shifts, null, alignment, invalid values, bad casts | small |
| ThreadSanitizer | data races (Module 23) | 5–15× time |
| MemorySanitizer (Clang), Valgrind | uninitialised reads | large |
| `-fanalyzer` (GCC), clang-tidy, the Clang static analyser | path-sensitive bugs without running the code | compile time only |
| fuzzers (libFuzzer, AFL++) with sanitizers | finds inputs that trigger the above | CPU time |

## 20.6 How optimisers exploit UB

Because the compiler may assume UB never happens, it reasons from that assumption, and the consequences can be surprising:

```cpp fast
#include <climits>
#include <print>

bool will_overflow(int x) {
    return x + 1 < x;                       // "can't be true" for a valid program: folded to false
}

int find_index(const int* data, int n, int value) {
    for (int i = 0; i <= n; ++i)            // off-by-one: reads data[n]
        if (data[i] == value) return i;
    return -1;
}

int main() {
    std::println("will_overflow(INT_MAX) = {}", will_overflow(INT_MAX));   // false, at -O2
    int arr[4] = {1, 2, 3, 4};
    std::println("index of 9: {}", find_index(arr, 4, 9));                  // may be anything
}
```

At `-O2`, `will_overflow` compiles to `return false`: signed overflow can't happen, so `x + 1 < x` can't be true. Real-world consequences have included security checks deleted by the compiler (an overflow check written as `if (p + len < p)`) and infinite loops. The lesson isn't "turn off optimisation"; it is: write checks that are themselves free of UB (compare `x > INT_MAX - 1` before adding, Module 2), and test with sanitizers.

## 20.7 Floating-point exceptions

IEEE floating point doesn't trap by default: invalid operations produce NaN, overflow gives ±∞, and computation continues. To find where the first NaN appears in a long simulation, you can enable traps (a glibc extension) so that the program stops with `SIGFPE` at the offending instruction, which a debugger then shows:

```cpp error
#include <cfenv>
#include <cmath>
#include <print>

int main(int argc, char**) {
    feenableexcept(FE_INVALID | FE_DIVBYZERO | FE_OVERFLOW);   // glibc: trap on these exceptions
    double x = -1.0 * argc;
    std::println("about to take sqrt({})", x);
    double y = std::sqrt(x);                                  // invalid operation: SIGFPE here
    std::println("never printed: {}", y);
}
```

Portable code can instead test the flags after a computation with `std::fetestexcept(FE_INVALID)` and clear them with `std::feclearexcept`.

:::quiz single
Which tool would report a data race between two threads incrementing a shared `int`?
- [ ] AddressSanitizer
- [ ] UndefinedBehaviorSanitizer
- [x] ThreadSanitizer
- [ ] `-Wall -Wextra`
> Data races are found by ThreadSanitizer (`-fsanitize=thread`), which tracks the happens-before relation between memory accesses at run time. ASan finds memory errors (bounds, use-after-free), UBSan finds arithmetic and type-related UB, and compiler warnings can't see interleavings of threads. TSan can't be combined with ASan in the same build.
:::

:::exercise Removing undefined behaviour
Each starter function has undefined behaviour for some inputs. Write UB-free versions with the same intended results:

- `int midpoint(int a, int b)`: the midpoint rounded towards `a` (`(a + b) / 2` overflows for large values). (`std::midpoint` exists; implement it yourself.)
- `std::uint32_t rotate_left(std::uint32_t x, int k)`: rotate by `k` bits for any `k` (including 0, 32 and negative values; `x << 32` is UB).
- `std::optional<int> to_int(double d)`: `d` truncated towards zero if it fits in an `int`, `std::nullopt` if it doesn't or is NaN (converting an out-of-range double to `int` is UB).
- `std::uint32_t read_u32(const unsigned char* p)`: read 4 bytes from a possibly misaligned address as a native-endian `std::uint32_t`.

```cpp starter
#include <cstdint>
#include <optional>

int midpoint(int a, int b) { return (a + b) / 2; }
std::uint32_t rotate_left(std::uint32_t x, int k) { return (x << k) | (x >> (32 - k)); }
std::optional<int> to_int(double d) { return static_cast<int>(d); }
std::uint32_t read_u32(const unsigned char* p) { return *reinterpret_cast<const std::uint32_t*>(p); }
```

```cpp solution
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <optional>

int midpoint(int a, int b) {
    // do the arithmetic in unsigned (wraps, no UB), then convert back
    using U = unsigned int;
    U ua = static_cast<U>(a), ub = static_cast<U>(b);
    if (a <= b) return static_cast<int>(ua + (ub - ua) / 2);
    return static_cast<int>(ua - (ua - ub) / 2);
}

std::uint32_t rotate_left(std::uint32_t x, int k) {
    unsigned r = static_cast<unsigned>(((k % 32) + 32) % 32);     // normalise to 0..31
    if (r == 0) return x;
    return (x << r) | (x >> (32 - r));
}

std::optional<int> to_int(double d) {
    if (std::isnan(d)) return std::nullopt;
    double t = std::trunc(d);
    if (t < static_cast<double>(INT_MIN) || t > static_cast<double>(INT_MAX)) return std::nullopt;
    return static_cast<int>(t);
}

std::uint32_t read_u32(const unsigned char* p) {
    std::uint32_t v;
    std::memcpy(&v, p, sizeof v);                                 // no alignment or aliasing issue
    return v;
}
```

```cpp tests
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
int main() {
    check_eq("midpoint small", midpoint(2, 8), 5);
    check_eq("midpoint rounds towards a (up)", midpoint(3, 8), 5);
    check_eq("midpoint rounds towards a (down)", midpoint(8, 3), 6);
    check_eq("midpoint of extremes", midpoint(INT_MAX - 1, INT_MAX), INT_MAX - 1);
    check_eq("midpoint of INT_MIN and INT_MAX", midpoint(INT_MIN, INT_MAX), -1);
    check_eq("midpoint negative", midpoint(-7, -2), -5);
    check_eq("rotate 4", rotate_left(0x12345678u, 4), 0x23456781u);
    check_eq("rotate 0", rotate_left(0xDEADBEEFu, 0), 0xDEADBEEFu);
    check_eq("rotate 32", rotate_left(0xDEADBEEFu, 32), 0xDEADBEEFu);
    check_eq("rotate -4", rotate_left(0x12345678u, -4), 0x81234567u);
    check_eq("to_int normal", to_int(-3.9).value(), -3);
    check("to_int too big", !to_int(1e10).has_value());
    check("to_int NaN", !to_int(std::nan("")).has_value());
    check_eq("to_int INT_MAX", to_int(2147483647.5).value(), INT_MAX);
    alignas(4) unsigned char buf[8] = {0, 0x78, 0x56, 0x34, 0x12, 0, 0, 0};
    std::uint32_t expected;
    std::memcpy(&expected, buf + 1, 4);
    check_eq("misaligned read", read_u32(buf + 1), expected);
    return check_done();
}
```

**Line by line.** `midpoint` uses unsigned arithmetic, which is defined to wrap; the difference `ub - ua` of the two's-complement representations is the exact distance when `a <= b`, and halving it before adding can't overflow. Rounding towards `a` matches `std::midpoint`. For `rotate_left`, shifting a 32-bit value by 32 is UB, so the amount is normalised to 0–31 and the 0 case returns early (otherwise `x >> 32` would occur). In `to_int`, the comparisons happen in `double`, where all `int` limits are exactly representable, and NaN is excluded first (comparisons with NaN are always false, which would let it through). `read_u32` uses `memcpy`, which is defined for any alignment and doesn't violate aliasing; compilers turn it into a single unaligned load on x86.
:::

:::exercise A fixed-capacity inline vector
Implement `InlineVec<T, N>`: up to `N` elements stored **inside the object** in raw, aligned storage (`alignas(T) std::byte storage_[N * sizeof(T)]`), constructed only when pushed. Provide `push_back(T)` (returns `false` if full), `pop_back()`, `size()`, `operator[]`, and a destructor that destroys exactly the live elements in reverse order. Copying and moving may be deleted. The tests use a type that counts constructions and destructions.

```cpp starter
#include <cstddef>

template <typename T, std::size_t N>
class InlineVec {
public:
    bool push_back(T x) { return false; }
    void pop_back() {}
    std::size_t size() const { return 0; }
    T& operator[](std::size_t i) { return *reinterpret_cast<T*>(storage_); }
private:
    alignas(T) std::byte storage_[N * sizeof(T)];
};
```

```cpp solution
#include <cstddef>
#include <memory>
#include <new>
#include <utility>

template <typename T, std::size_t N>
class InlineVec {
public:
    InlineVec() = default;
    InlineVec(const InlineVec&) = delete;
    InlineVec& operator=(const InlineVec&) = delete;
    ~InlineVec() { while (size_ > 0) pop_back(); }

    bool push_back(T x) {
        if (size_ == N) return false;
        std::construct_at(slot(size_), std::move(x));          // the element's lifetime begins
        ++size_;
        return true;
    }
    void pop_back() {
        if (size_ == 0) return;
        --size_;
        std::destroy_at(element(size_));                        // and ends
    }
    std::size_t size() const { return size_; }
    T& operator[](std::size_t i) { return *element(i); }

private:
    T* slot(std::size_t i) { return reinterpret_cast<T*>(storage_ + i * sizeof(T)); }
    T* element(std::size_t i) { return std::launder(slot(i)); } // an object really lives there
    alignas(T) std::byte storage_[N * sizeof(T)];
    std::size_t size_ = 0;
};
```

```cpp tests
#include <string>
struct Counted {
    std::string name;
    static inline int alive = 0;
    explicit Counted(std::string n) : name(std::move(n)) { ++alive; }
    Counted(Counted&& o) noexcept : name(std::move(o.name)) { ++alive; }
    ~Counted() { --alive; }
};
int main() {
    {
        InlineVec<Counted, 3> v;
        check_eq("nothing constructed up front", Counted::alive, 0);
        check("push 1", v.push_back(Counted("a")));
        check("push 2", v.push_back(Counted("b")));
        check_eq("two alive (temporaries destroyed)", Counted::alive, 2);
        check_eq("element 1", v[1].name, std::string("b"));
        v.pop_back();
        check_eq("one alive after pop", Counted::alive, 1);
        check("push again", v.push_back(Counted("c")) && v.push_back(Counted("d")));
        check("full", !v.push_back(Counted("e")));
        check_eq("size 3", v.size(), std::size_t{3});
        check_eq("strings intact", v[0].name + v[1].name + v[2].name, std::string("acd"));
    }
    check_eq("destructor destroyed everything", Counted::alive, 0);
    InlineVec<double, 4> d;
    d.push_back(1.5);
    check_close("works for doubles", d[0], 1.5, 0.0);
    return check_done();
}
```

**Line by line.** The storage is an array of `std::byte` aligned for `T`, so no `T` is constructed until `push_back`, which uses `std::construct_at` (placement new) at the next slot. `pop_back` and the destructor end each element's lifetime with `std::destroy_at`, in reverse order, exactly once; the `Counted` tests verify the bookkeeping, and AddressSanitizer would report the leaked `std::string` buffers if any destructor were skipped. Accessing elements through `std::launder(slot(i))` tells the compiler that a `T` object now lives at an address obtained by casting byte storage, which is the formally correct way to get a usable pointer to it. Copying is deleted because the implicitly generated copy would copy raw bytes, not objects. This is the design of `boost::container::static_vector` and of the C++26 `std::inplace_vector`.
:::

## Challenge questions

**1.** Why can't sanitizers prove a program free of undefined behaviour, and what does a clean sanitizer run actually tell you?

:::answer Answer
Sanitizers instrument the code and check the operations that actually execute, with the inputs actually used: they find UB on the paths that were exercised, not on all possible paths, and some UB (strict-aliasing violations, many lifetime subtleties, data races outside TSan, uninitialised reads without MSan) isn't checked at all. A clean run means "no detected UB on these executions": strong evidence, especially combined with good test coverage and fuzzing, but not a proof. Static analysis, constant-evaluation tests (`static_assert` on constexpr code) and careful design complement them.
:::

**2.** A network library reads packets with `auto* hdr = reinterpret_cast<const Header*>(buffer.data());`. It works on x86 at `-O0`. Name the potential problems and the correct approach.

:::answer Answer
Problems: (1) **alignment**: the buffer offset may not satisfy `alignof(Header)`, which is UB and crashes on strict-alignment platforms; (2) **lifetime/aliasing**: no `Header` object exists in that storage, so accessing one is formally UB (`std::start_lifetime_as` addresses this for implicit-lifetime types in C++23); (3) **layout and endianness**: the struct's padding and the host byte order may not match the wire format; (4) **bounds**: the buffer may be shorter than `sizeof(Header)`. The correct approach: check the length, `std::memcpy` the bytes into a local `Header` (or parse field by field), and convert byte order explicitly (`std::byteswap`, or by assembling bytes with shifts). Compilers optimise the `memcpy` into plain loads.
:::

**3.** Why is `-ftrivial-auto-var-init=zero` called a *hardening* option rather than a bug fix, and why do some projects still enable it in production?

:::answer Answer
Reading an uninitialised variable is still a bug: zero may not be the right value, and the option doesn't make the program correct. It makes the behaviour **deterministic** (no garbage from the stack, no leaking of previous data such as secrets into uninitialised buffers), turning exploitable, irreproducible bugs into reproducible ones. Large projects (the Linux kernel, Chrome, Windows) enable it because the cost is small and it removes a whole class of information-leak vulnerabilities. Some use `=pattern` in testing instead, which fills with a recognisable value so that the bug shows up rather than being hidden by zero. C++26 makes such reads *erroneous behaviour* rather than undefined.
:::

## Module project: an arena allocator

**Goal.** An **arena** (also called a bump or region allocator) carves objects out of one big block: allocation just advances a pointer (with alignment), and everything is freed at once when the arena is destroyed or reset. It is much faster than general-purpose allocation for many small objects that die together (a parser's nodes, a per-frame game allocation, a per-request server buffer).

Write `class Arena` that:

- owns a block of `capacity` bytes (from `std::make_unique<std::byte[]>`);
- `void* allocate(std::size_t size, std::size_t align)` with correct alignment, returning `nullptr` when full;
- `template <typename T, typename... Args> T* create(Args&&...)` constructs a `T` in place and, if `T` has a non-trivial destructor, **registers** it so that the arena's destructor or `reset()` destroys all such objects **in reverse order of creation**;
- `reset()` destroys everything and reuses the block;
- under AddressSanitizer, **poisons** the unused part of the block, so that writing past an object into unallocated arena memory is reported (with `<sanitizer/asan_interface.h>`; compiled away otherwise).

Demonstrate it with mixed types (doubles, strings, a struct), show the alignment of each allocation, compare its speed with `new`/`delete` for a million small allocations, and compare with the standard library's `std::pmr::monotonic_buffer_resource`, which is the same idea.

:::answer Full solution with line-by-line explanation
```cpp error
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <memory_resource>
#include <new>
#include <print>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#if defined(__SANITIZE_ADDRESS__)
#include <sanitizer/asan_interface.h>
#define ARENA_POISON(p, n) __asan_poison_memory_region((p), (n))
#define ARENA_UNPOISON(p, n) __asan_unpoison_memory_region((p), (n))
#else
#define ARENA_POISON(p, n) ((void)(p), (void)(n))
#define ARENA_UNPOISON(p, n) ((void)(p), (void)(n))
#endif

class Arena {
public:
    explicit Arena(std::size_t capacity)
        : block_(std::make_unique<std::byte[]>(capacity)), capacity_(capacity) {
        ARENA_POISON(block_.get(), capacity_);                 // nothing allocated yet
    }
    ~Arena() { reset(); ARENA_UNPOISON(block_.get(), capacity_); }
    Arena(const Arena&) = delete;
    Arena& operator=(const Arena&) = delete;

    void* allocate(std::size_t size, std::size_t align) {
        void* p = block_.get() + used_;
        std::size_t space = capacity_ - used_;
        if (!std::align(align, size, p, space)) return nullptr;  // adjusts p to the alignment, checks room
        used_ = static_cast<std::size_t>(static_cast<std::byte*>(p) - block_.get()) + size;
        ARENA_UNPOISON(p, size);                                  // only the object's bytes become usable
        ++allocations_;
        return p;
    }

    template <typename T, typename... Args>
    T* create(Args&&... args) {
        void* p = allocate(sizeof(T), alignof(T));
        if (!p) throw std::bad_alloc();
        T* obj = std::construct_at(static_cast<T*>(p), std::forward<Args>(args)...);
        if constexpr (!std::is_trivially_destructible_v<T>)
            destructors_.push_back({obj, [](void* q) { std::destroy_at(static_cast<T*>(q)); }});
        return obj;
    }

    void reset() {
        for (auto it = destructors_.rbegin(); it != destructors_.rend(); ++it) it->destroy(it->object);
        destructors_.clear();
        used_ = 0;
        allocations_ = 0;
        ARENA_POISON(block_.get(), capacity_);
    }

    std::size_t used() const { return used_; }
    std::size_t allocations() const { return allocations_; }
    const std::byte* base() const { return block_.get(); }

private:
    struct Destructor { void* object; void (*destroy)(void*); };   // type-erased destructor call
    std::unique_ptr<std::byte[]> block_;
    std::size_t capacity_;
    std::size_t used_ = 0;
    std::size_t allocations_ = 0;
    std::vector<Destructor> destructors_;
};

struct Particle {
    double x, y, z;
    std::string name;
    Particle(double x_, double y_, double z_, std::string n) : x(x_), y(y_), z(z_), name(std::move(n)) {}
    ~Particle() { std::println("  ~Particle({})", name); }
};

int main() {
    Arena arena(4096);
    char* c = arena.create<char>('A');
    double* d = arena.create<double>(3.14);
    auto* s = arena.create<std::string>("a string long enough to need its own heap buffer");
    auto* p1 = arena.create<Particle>(1.0, 2.0, 3.0, "electron");
    struct alignas(32) Vec4 { float v[8]; };
    auto* v4 = arena.create<Vec4>();
    auto* p2 = arena.create<Particle>(0.0, 0.0, 1.0, "muon");
    auto off = [&](const void* p) { return static_cast<const std::byte*>(p) - arena.base(); };
    std::println("offsets: char {}, double {}, string {}, Particle {}, Vec4 {} (align 32), Particle {}",
                 off(c), off(d), off(s), off(p1), off(v4), off(p2));
    std::println("{} allocations, {} bytes used; *d = {}, s = '{:.10}...', p2 = {}", arena.allocations(), arena.used(),
                 *d, *s, p2->name);
    std::println("reset (destroys in reverse order):");
    arena.reset();

    // speed: one million 32-byte objects
    constexpr int n = 1'000'000;
    auto t0 = std::chrono::steady_clock::now();
    {
        std::vector<std::array<double, 4>*> ptrs;
        ptrs.reserve(n);
        for (int i = 0; i < n; ++i) ptrs.push_back(new std::array<double, 4>{});
        for (auto* p : ptrs) delete p;
    }
    auto t1 = std::chrono::steady_clock::now();
    {
        Arena big(n * sizeof(std::array<double, 4>) + 64);
        for (int i = 0; i < n; ++i) big.create<std::array<double, 4>>();
    }                                                              // freed all at once
    auto t2 = std::chrono::steady_clock::now();
    {
        std::pmr::monotonic_buffer_resource pool;                  // the standard library's arena
        std::pmr::vector<std::pmr::string> words(&pool);
        for (int i = 0; i < 1000; ++i) words.emplace_back("strings allocated from the pool, not the heap");
        std::println("\npmr: {} strings in a monotonic buffer resource", words.size());
    }
    auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
    std::println("1e6 allocations: new/delete {:.1f} ms, arena {:.1f} ms", ms(t0, t1), ms(t1, t2));

#if defined(__SANITIZE_ADDRESS__)
    std::println("\nwriting past the end of the last object into poisoned arena memory:");
    Arena small(256);
    int* ints = static_cast<int*>(small.allocate(4 * sizeof(int), alignof(int)));
    ints[4] = 99;                                                  // one past the 4 allocated ints: ASan reports it
#endif
}
```

**Bump allocation with alignment.** `std::align(align, size, p, space)` moves `p` forward to the next address that is a multiple of `align` and checks that `size` bytes still fit; the arena then just advances `used_`. Allocation is a few instructions, with no per-object header and no free list. The offsets show the alignment at work: the `double` lands at offset 8 after the 1-byte `char`, and the `Vec4` (declared `alignas(32)`) at a multiple of 32.

**Lifetimes.** `create` constructs with `std::construct_at` and perfect forwarding. For types with non-trivial destructors (strings, `Particle`) it records a pair (object pointer, function pointer) whose function is a capture-less lambda converted to a plain function pointer: a minimal form of type erasure. `reset()` calls them in **reverse** order of creation, the same order as for local variables, so an object created later may safely refer to an earlier one. Trivially destructible types (`char`, `double`, `std::array<double, 4>`) need no bookkeeping at all.

**Poisoning.** With AddressSanitizer enabled (`__SANITIZE_ADDRESS__` is defined), the whole block starts *poisoned*, and each allocation unpoisons exactly its object's bytes. Writing `ints[4]`, just past a 16-byte allocation but still inside the arena's own block, would be invisible to ASan's normal checks (the block itself is valid heap memory); with manual poisoning it is reported as `use-after-poison`. That is how production allocators integrate with sanitizers. This block has **🛡 Sanitizers** ticked, so the last line triggers the report on purpose; untick it to see realistic timings (without ASan's overhead, and with the poisoning demonstration compiled out).

**Speed and pmr.** A million `new`/`delete` pairs take tens of milliseconds; the arena takes a few, because each allocation is a pointer bump and the whole block is freed at once. The standard library provides the same idea as `std::pmr::monotonic_buffer_resource`, and **polymorphic allocators** (`std::pmr::vector`, `std::pmr::string`, …) let ordinary containers allocate from it without changing their types' interfaces.

**Extensions.** Grow by chaining additional blocks when full instead of failing; add a `Marker` that records `used_` and rolls back to it (a stack allocator); make `Arena` a `std::pmr::memory_resource` so that pmr containers can use it; measure fragmentation and cache behaviour against `malloc`.
:::
