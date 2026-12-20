---
title: Interfacing with C, Fortran and Python
part: Part V · Concurrency and Systems
focus: ★★ Important
time: 7 h
summary: C++ rarely lives alone. Name mangling and extern "C"; calling C libraries safely (ownership of pointers and strings, wrapping C handles in RAII types, C callbacks with void* user data); designing a C API for a C++ library (opaque handles, error codes, no exceptions or C++ types across the boundary); ABI stability; calling Fortran through bind(C); exposing C++ to Python with pybind11 and nanobind, passing NumPy arrays without copying, releasing the GIL, and building with scikit-build-core; ctypes as the zero-dependency route. Project: a statistics library with a C++ core, a stable C API with error codes, and Python bindings, plus a test client that drives the C API.
---

Most real C++ code talks to other languages: it calls operating-system and C libraries (POSIX, BLAS, LAPACK, HDF5, CUDA, SQLite), it is called from C, Fortran or Rust, and very often it is the fast engine behind a Python package (NumPy, PyTorch, SciPy, pandas all have C or C++ cores). The common language of all of them is the **C ABI**: plain functions, plain structs, pointers and integers. This module shows how to cross that boundary safely in both directions.

## 25.1 Name mangling and extern "C"

C++ allows overloading and namespaces, so the compiler encodes parameter types and namespaces into each function's **symbol name** (*name mangling*): `double physics::energy(double, double)` becomes something like `_ZN7physics6energyEdd`. C has no mangling: the symbol is just `energy`. To call C functions from C++, or to make C++ functions callable from C, declare them **`extern "C"`**:

```cpp
#include <cstdio>
#include <cstdlib>
#include <print>

extern "C" {                                         // C linkage: no mangling, C calling convention
    double scaled_sum(const double* data, std::size_t n, double factor) {
        double s = 0.0;
        for (std::size_t i = 0; i < n; ++i) s += data[i];
        return s * factor;
    }
}

extern "C" int compare_doubles(const void* a, const void* b) {   // a C-style callback for qsort
    double x = *static_cast<const double*>(a), y = *static_cast<const double*>(b);
    return (x > y) - (x < y);
}

int main() {
    double v[] = {3.5, -1.0, 2.25, 0.5};
    std::qsort(v, 4, sizeof(double), compare_doubles);           // the C library's sort, with our callback
    std::println("sorted: {} {} {} {}", v[0], v[1], v[2], v[3]);
    std::println("scaled sum: {}", scaled_sum(v, 4, 2.0));
}
```

C headers designed for both languages wrap their declarations in `#ifdef __cplusplus extern "C" { … } #endif`. The C++ standard library's `<cstdio>`, `<cmath>` etc. already do this. Inside an `extern "C"` function you can use all of C++; only the **interface** must be C-compatible: no overloading, no templates, no references, no exceptions escaping, and only C-compatible types in the signature.

## 25.2 Calling C libraries safely

C APIs typically hand out **raw pointers and handles** with ownership rules written in the documentation: "the caller must free the returned string", "call `xyz_close` when done". In C++, wrap each such resource in an RAII type immediately, so the rules are enforced by the compiler (Module 7):

```cpp
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <print>
#include <string>

// ---- a "C library" (in a real project this comes from a C header and a .so file) ------------
extern "C" {
    struct c_buffer { char* data; std::size_t size; };
    c_buffer* c_buffer_create(std::size_t size) {
        auto* b = static_cast<c_buffer*>(std::malloc(sizeof(c_buffer)));
        if (!b) return nullptr;
        b->data = static_cast<char*>(std::calloc(size, 1));
        b->size = size;
        return b;
    }
    void c_buffer_destroy(c_buffer* b) { if (b) { std::free(b->data); std::free(b); } }
    char* c_describe(const c_buffer* b) {                 // "the caller must free() the result"
        char* s = static_cast<char*>(std::malloc(64));
        std::snprintf(s, 64, "buffer of %zu bytes", b->size);
        return s;
    }
}

// ---- C++ side: RAII wrappers ---------------------------------------------------------------------
struct BufferDeleter { void operator()(c_buffer* b) const { c_buffer_destroy(b); } };
using Buffer = std::unique_ptr<c_buffer, BufferDeleter>;

struct FreeDeleter { void operator()(void* p) const { std::free(p); } };

std::string describe(const c_buffer* b) {
    std::unique_ptr<char, FreeDeleter> s(c_describe(b));  // owned the moment we receive it
    return std::string(s.get());                          // copied into a std::string; freed automatically
}

int main() {
    Buffer buf(c_buffer_create(1024));
    if (!buf) return 1;
    std::strcpy(buf->data, "hello from C");
    std::println("{}: '{}'", describe(buf.get()), buf->data);
}                                                         // c_buffer_destroy called here, on every path
```

### Callbacks with user data

C callbacks can't capture state, so C APIs pass a `void* user_data` through to the callback. A capture-less lambda converts to a function pointer, and the state is passed through the `void*`:

```cpp
#include <print>
#include <vector>

extern "C" {
    typedef void (*visit_fn)(int value, void* user_data);
    void c_for_each_prime(int limit, visit_fn fn, void* user_data) {   // a C library function
        for (int n = 2; n <= limit; ++n) {
            bool prime = true;
            for (int d = 2; d * d <= n; ++d) if (n % d == 0) { prime = false; break; }
            if (prime) fn(n, user_data);
        }
    }
}

template <typename F>
void for_each_prime(int limit, F&& f) {                       // C++-friendly wrapper: accepts any callable
    c_for_each_prime(limit, [](int v, void* ud) { (*static_cast<F*>(ud))(v); }, &f);
}

int main() {
    std::vector<int> primes;
    long long sum = 0;
    for_each_prime(50, [&](int p) { primes.push_back(p); sum += p; });   // a capturing lambda, through C
    std::println("{} primes up to 50, sum {}", primes.size(), sum);
}
```

The capture-less trampoline lambda has the exact C signature; it casts `user_data` back to the real callable and calls it. Exceptions must not propagate through C frames (undefined behaviour), so a callback that might throw should catch everything and report failure through the C API's conventions.

## 25.3 Designing a C API for a C++ library

To make a C++ library usable from C, Fortran, Python (ctypes, cffi), Rust, Julia, R or C#, give it a C interface:

- **Opaque handles**: declare `typedef struct stats_t stats_t;` without a definition; C code only ever holds pointers. The C++ side casts the handle to its real class.
- **Create/destroy pairs** for every object; the library allocates and frees its own memory.
- **Error codes**, not exceptions: every function returns a status (`0` = success), catches all exceptions at the boundary and converts them, and offers `const char* stats_last_error(void)` for a message.
- **Only C types** in signatures: integers, floating point, `const char*`, pointers to plain structs, function pointers. Sizes as `size_t`; fixed-width integers for data formats.
- **Versioning**: a function returning the library version, and never changing the layout of structs exposed in the API (add new functions instead).

```cpp norun
/* stats.h -- the public C header */
#ifdef __cplusplus
extern "C" {
#endif

typedef struct stats_t stats_t;                     /* opaque */

typedef enum { STATS_OK = 0, STATS_EMPTY = 1, STATS_NULL = 2, STATS_INTERNAL = 3 } stats_status;

stats_status stats_create(stats_t** out);
void         stats_destroy(stats_t* s);
stats_status stats_add(stats_t* s, const double* values, size_t n);
stats_status stats_mean(const stats_t* s, double* out);
const char*  stats_last_error(void);

#ifdef __cplusplus
}
#endif
```

The project at the end implements exactly this API.

### ABI stability

C++ itself has no standard ABI: class layouts, name mangling, exception handling and standard library types differ between compilers and even library versions (GCC's `std::string` layout changed in GCC 5). Passing `std::string` or `std::vector` across a shared-library boundary is safe only when both sides are built with the same compiler and standard library. A C API sidesteps all of this, which is why system libraries and plug-in interfaces use one.

## 25.4 Fortran

Modern Fortran (2003+) has `bind(C)`, which gives Fortran procedures C linkage and C-compatible argument passing, so C++ calls them through `extern "C"` declarations (and vice versa):

```fortran
! fdot.f90
function fdot(n, x, y) result(s) bind(C, name="fdot")
    use iso_c_binding, only: c_int, c_double
    integer(c_int), value :: n
    real(c_double), intent(in) :: x(n), y(n)
    real(c_double) :: s
    s = dot_product(x, y)
end function fdot
```

```cpp norun
extern "C" double fdot(int n, const double* x, const double* y);   // matches the bind(C) interface
// ...
std::vector<double> a(1000, 1.0), b(1000, 2.0);
double d = fdot(static_cast<int>(a.size()), a.data(), b.data());
// build: gfortran -c fdot.f90 && g++ -std=c++23 main.cpp fdot.o -lgfortran
```

Remember that Fortran arrays are **column-major** and 1-based: a C++ row-major matrix passed to a Fortran (or LAPACK) routine is seen as its transpose. Older Fortran code without `bind(C)` uses compiler-specific conventions (lower-case names with a trailing underscore, all arguments by reference, hidden string-length arguments); classic BLAS/LAPACK are called this way (`dgemm_`), or better through the C interfaces CBLAS and LAPACKE.

## 25.5 Python: pybind11 and nanobind

**pybind11** (and its faster, leaner successor **nanobind**, by the same author) generate Python extension modules from a short C++ description. They convert arguments and return values automatically (numbers, strings, `std::vector`, `std::map`, `std::optional`, `std::function`, your own classes) and translate C++ exceptions into Python exceptions:

```cpp norun
// fastmath.cpp -- a Python extension module
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace py = pybind11;

double norm(const std::vector<double>& v) {                       // list -> std::vector (copies)
    double s = 0;
    for (double x : v) s += x * x;
    return std::sqrt(s);
}

// a NumPy array, accessed in place: no copy
double sum_squares(py::array_t<double, py::array::c_style | py::array::forcecast> a) {
    auto r = a.unchecked<1>();                                    // a fast, bounds-unchecked 1-D view
    double s = 0;
    {
        py::gil_scoped_release release;                           // other Python threads may run meanwhile
        for (py::ssize_t i = 0; i < r.shape(0); ++i) s += r(i) * r(i);
    }
    return s;
}

class Counter {
public:
    explicit Counter(int start) : n_(start) {}
    int increment(int by = 1) { if (by < 0) throw std::invalid_argument("negative step"); return n_ += by; }
    int value() const { return n_; }
private:
    int n_;
};

PYBIND11_MODULE(fastmath, m) {
    m.doc() = "Fast numerical helpers written in C++";
    m.def("norm", &norm, "Euclidean norm of a list of numbers");
    m.def("sum_squares", &sum_squares, py::arg("a"));
    py::class_<Counter>(m, "Counter")
        .def(py::init<int>(), py::arg("start") = 0)
        .def("increment", &Counter::increment, py::arg("by") = 1)
        .def_property_readonly("value", &Counter::value)
        .def("__repr__", [](const Counter& c) { return "Counter(" + std::to_string(c.value()) + ")"; });
}
```

```python
# using it from Python
import numpy as np
import fastmath

print(fastmath.norm([3.0, 4.0]))                   # 5.0
a = np.random.rand(10_000_000)
print(fastmath.sum_squares(a))                     # works directly on the NumPy buffer
c = fastmath.Counter(10)
c.increment(by=5)
print(c, c.value)                                  # Counter(15) 15
try:
    c.increment(-1)
except ValueError as e:                            # std::invalid_argument -> ValueError
    print("error:", e)
```

**Building** is done with CMake through **scikit-build-core**, so `pip install .` compiles the extension:

```toml
# pyproject.toml
[build-system]
requires = ["scikit-build-core", "pybind11"]
build-backend = "scikit_build_core.build"

[project]
name = "fastmath"
version = "0.1.0"
```

```cmake
# CMakeLists.txt
cmake_minimum_required(VERSION 3.20)
project(fastmath LANGUAGES CXX)
find_package(pybind11 CONFIG REQUIRED)
pybind11_add_module(fastmath fastmath.cpp)
target_compile_features(fastmath PRIVATE cxx_std_20)
install(TARGETS fastmath DESTINATION .)
```

Things to know about Python bindings:

- **Copies versus views.** Converting a Python list to `std::vector` copies every element; for large numeric data, accept `py::array_t<T>` (pybind11) or `nb::ndarray` (nanobind) and work on the buffer directly. Returning a large `std::vector` copies it into a new list unless you return a NumPy array that takes ownership of the data.
- **The GIL.** Only one thread executes Python code at a time. Long-running C++ work should release the GIL (`py::gil_scoped_release`) so other Python threads can run, and must not touch Python objects while it's released. (Free-threaded Python 3.13+ is removing the GIL; extensions need to declare support.)
- **Performance of the boundary.** Each call from Python costs on the order of 100 ns of overhead: bind coarse-grained functions (process a whole array per call), not per-element ones.
- **ctypes** (in the standard library) can call any `extern "C"` function in a shared library without compiling an extension module, which is the zero-dependency option for simple C APIs:

```python
import ctypes, numpy as np
lib = ctypes.CDLL("./libstats.so")
lib.stats_mean_of.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.c_size_t, ctypes.POINTER(ctypes.c_double)]
lib.stats_mean_of.restype = ctypes.c_int
x = np.array([1.0, 2.0, 3.0])
out = ctypes.c_double()
status = lib.stats_mean_of(x.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), x.size, ctypes.byref(out))
print(status, out.value)
```

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] `extern "C"` disables name mangling, so C code (and ctypes) can find the function by its plain name
- [ ] An exception may safely propagate out of an `extern "C"` function into C code
- [x] An opaque handle lets a C API hide the C++ class layout from callers
- [x] Passing a NumPy array as `py::array_t<double>` can avoid copying the data
- [ ] Passing `std::string` across a shared-library boundary is always safe, because its layout is standardised
> `extern "C"` gives C linkage. Exceptions crossing C frames are undefined behaviour; catch them at the boundary and return an error code. Opaque handles keep the implementation private and the ABI stable. Array buffers can be shared without copying. The layout of `std::string` is implementation-specific (and has changed between versions), so it's only safe when both sides use the same compiler and standard library.
:::

:::quiz single
A C library's header declares `int lib_init(void);` without `extern "C"` guards, and your C++ program fails to link with "undefined reference to `lib_init()`". What is the likely fix?
- [ ] Recompile the library with `g++`
- [x] Wrap the `#include` in `extern "C" { … }` so the C++ compiler looks for the unmangled C symbol
- [ ] Declare the function `static` in your code
- [ ] Add `-lstdc++` to the link line
> Without `extern "C"`, the C++ compiler mangles the name to something like `_Z8lib_initv`, while the C library exports plain `lib_init`. Declaring it with C linkage (wrapping the include, or fixing the header with `#ifdef __cplusplus` guards) makes the names match.
:::

:::exercise A C API around a C++ class
Write a C-compatible API for a C++ class `RingLog` that stores the last `capacity` messages (a `std::deque<std::string>`):

- `typedef struct ringlog ringlog;` (opaque; define it in C++ as a struct holding the deque and capacity),
- `int ringlog_create(size_t capacity, ringlog** out)`: returns 0 on success, 1 if `capacity == 0` or `out` is null;
- `void ringlog_destroy(ringlog* log)` (accepts null);
- `int ringlog_append(ringlog* log, const char* msg)`: 0 on success, 2 if `log` or `msg` is null;
- `size_t ringlog_size(const ringlog* log)` (0 for null);
- `int ringlog_get(const ringlog* log, size_t i, char* buffer, size_t buffer_size)`: copies message `i` (0 = oldest) into `buffer`, always null-terminating and truncating if needed; returns 0 on success, 3 if `i` is out of range, 2 for null pointers or a zero-sized buffer.

All functions must be `extern "C"` and must never let an exception escape (catch `std::bad_alloc` in `create` and `append` and return 4).

```cpp starter
#include <cstddef>

extern "C" {
typedef struct ringlog ringlog;
int ringlog_create(std::size_t capacity, ringlog** out) { return 1; }
void ringlog_destroy(ringlog* log) {}
int ringlog_append(ringlog* log, const char* msg) { return 2; }
std::size_t ringlog_size(const ringlog* log) { return 0; }
int ringlog_get(const ringlog* log, std::size_t i, char* buffer, std::size_t buffer_size) { return 3; }
}
```

```cpp solution
#include <cstddef>
#include <cstring>
#include <deque>
#include <new>
#include <string>

struct ringlog {                                     // the C++ definition of the opaque type
    std::size_t capacity;
    std::deque<std::string> messages;
};

extern "C" {

int ringlog_create(std::size_t capacity, ringlog** out) {
    if (capacity == 0 || !out) return 1;
    try {
        *out = new ringlog{capacity, {}};
        return 0;
    } catch (const std::bad_alloc&) {
        return 4;
    }
}

void ringlog_destroy(ringlog* log) { delete log; }  // deleting null is a no-op

int ringlog_append(ringlog* log, const char* msg) {
    if (!log || !msg) return 2;
    try {
        log->messages.emplace_back(msg);
        if (log->messages.size() > log->capacity) log->messages.pop_front();
        return 0;
    } catch (const std::bad_alloc&) {
        return 4;
    }
}

std::size_t ringlog_size(const ringlog* log) { return log ? log->messages.size() : 0; }

int ringlog_get(const ringlog* log, std::size_t i, char* buffer, std::size_t buffer_size) {
    if (!log || !buffer || buffer_size == 0) return 2;
    if (i >= log->messages.size()) return 3;
    const std::string& m = log->messages[i];
    std::size_t n = m.size() < buffer_size - 1 ? m.size() : buffer_size - 1;
    std::memcpy(buffer, m.data(), n);
    buffer[n] = '\0';                                 // always terminated, even when truncated
    return 0;
}

}  // extern "C"
```

```cpp tests
#include <cstring>
#include <string>
int main() {
    ringlog* log = nullptr;
    check_eq("zero capacity rejected", ringlog_create(0, &log), 1);
    check_eq("create", ringlog_create(2, &log), 0);
    check("handle set", log != nullptr);
    check_eq("append 1", ringlog_append(log, "first"), 0);
    check_eq("append 2", ringlog_append(log, "second"), 0);
    check_eq("append 3 (evicts first)", ringlog_append(log, "third message"), 0);
    check_eq("size stays 2", ringlog_size(log), std::size_t{2});
    char buf[32];
    check_eq("get 0", ringlog_get(log, 0, buf, sizeof buf), 0);
    check_eq("oldest is second", std::string(buf), std::string("second"));
    char tiny[6];
    check_eq("get with tiny buffer", ringlog_get(log, 1, tiny, sizeof tiny), 0);
    check_eq("truncated and terminated", std::string(tiny), std::string("third"));
    check_eq("out of range", ringlog_get(log, 2, buf, sizeof buf), 3);
    check_eq("null message", ringlog_append(log, nullptr), 2);
    check_eq("null log size", ringlog_size(nullptr), std::size_t{0});
    check_eq("zero-sized buffer", ringlog_get(log, 0, buf, 0), 2);
    ringlog_destroy(log);
    ringlog_destroy(nullptr);
    return check_done();
}
```

**Line by line.** The opaque `struct ringlog` is declared in the C header without a body; only the C++ file defines it, so C callers can't depend on its layout and the implementation can change freely. Every entry point validates its pointers, since a C caller has no type system to stop it passing null. Allocation failures are caught at the boundary and turned into status codes, because an exception propagating into C frames is undefined behaviour. `ringlog_get` follows the safe C string convention (like `snprintf`): the caller provides the buffer and its size, and the function copies at most `size − 1` characters and always terminates the string. Ownership is symmetric: whoever creates with `ringlog_create` destroys with `ringlog_destroy`, and the library uses `new`/`delete` internally without exposing them.
:::

:::exercise Trampolines for C callbacks
A C numerical library provides `double c_integrate(double (*f)(double, void*), void* user, double a, double b, int n)` (composite midpoint rule; given in the starter). Write a C++ wrapper

`template <typename F> double integrate(F&& f, double a, double b, int n)`

that accepts **any** callable (including capturing lambdas and function objects with state), passing it through the `void*` with a capture-less trampoline. Then write `double integrate_counted(F&& f, double a, double b, int n, int& calls)` that also counts how many times `f` was called.

```cpp starter
extern "C" double c_integrate(double (*f)(double, void*), void* user, double a, double b, int n) {
    double h = (b - a) / n, s = 0.0;
    for (int i = 0; i < n; ++i) s += f(a + (i + 0.5) * h, user);
    return s * h;
}

template <typename F>
double integrate(F&& f, double a, double b, int n) {
    return 0.0;
}

template <typename F>
double integrate_counted(F&& f, double a, double b, int n, int& calls) {
    return 0.0;
}
```

```cpp solution
#include <memory>
#include <type_traits>

extern "C" double c_integrate(double (*f)(double, void*), void* user, double a, double b, int n) {
    double h = (b - a) / n, s = 0.0;
    for (int i = 0; i < n; ++i) s += f(a + (i + 0.5) * h, user);
    return s * h;
}

template <typename F>
double integrate(F&& f, double a, double b, int n) {
    using Fn = std::remove_reference_t<F>;
    auto trampoline = [](double x, void* user) -> double {
        return (*static_cast<Fn*>(user))(x);                     // recover the callable and call it
    };
    return c_integrate(trampoline, const_cast<void*>(static_cast<const void*>(std::addressof(f))), a, b, n);
}

template <typename F>
double integrate_counted(F&& f, double a, double b, int n, int& calls) {
    return integrate([&](double x) { ++calls; return f(x); }, a, b, n);
}
```

```cpp tests
#include <cmath>
#include <numbers>
struct Gaussian {
    double sigma;
    double operator()(double x) const { return std::exp(-x * x / (2 * sigma * sigma)) / (sigma * std::sqrt(2 * std::numbers::pi)); }
};
int main() {
    check_close("x^2 on [0, 3]", integrate([](double x) { return x * x; }, 0, 3, 1000), 9.0, 1e-4);
    double k = 2.5;
    check_close("capturing lambda", integrate([k](double x) { return k * x; }, 0, 2, 100), 5.0, 1e-12);
    const Gaussian g{0.5};
    check_close("const function object", integrate(g, -5, 5, 2000), 1.0, 1e-6);
    check_close("function pointer", integrate(static_cast<double (*)(double)>(std::sin), 0, std::numbers::pi, 1000), 2.0, 1e-5);
    int calls = 0;
    double r = integrate_counted([](double x) { return std::cos(x); }, 0, 1, 250, calls);
    check_close("counted result", r, std::sin(1.0), 1e-6);
    check_eq("calls counted", calls, 250);
    return check_done();
}
```

**Line by line.** The C library only accepts a plain function pointer plus a `void*`, so the wrapper passes the callable's **address** as the `void*` and a capture-less lambda (which converts to a function pointer with exactly the required signature) as the callback. Inside, the trampoline casts the `void*` back to the callable's type and invokes it; because the trampoline is generated per `F`, the cast is always to the right type. `std::remove_reference_t<F>` handles both lvalue and rvalue arguments, and `std::addressof` is robust even for types that overload `operator&`. A `const` callable (the `Gaussian` object) needs the `const_cast` to fit into `void*`, but it is only ever called through `Fn*` where `Fn` is `const Gaussian`, so constness is preserved. `integrate_counted` simply wraps `f` in a counting lambda and reuses `integrate`, which shows how state passes through C code unchanged.
:::

## Challenge questions

**1.** A C++ library function exported with `extern "C"` throws an exception that is caught by a C++ caller several frames up, with only C++ frames in between. It works with GCC. Is it correct?

:::answer Answer
`extern "C"` changes linkage (naming), not exception handling, so if every frame in between is compiled as C++ (with unwind information), unwinding works with GCC and Clang, and the standard permits a function with C linkage to throw. It becomes undefined when the exception crosses **frames compiled as C** (or another language) without unwind tables, or with compilers or options that assume C-linkage functions don't throw (MSVC's `/EHsc` assumes `extern "C"` functions never throw). A C API is meant for non-C++ callers, so the robust rule is: never let exceptions escape an `extern "C"` function; convert them to error codes.
:::

**2.** A Python extension accepts `const std::vector<double>&` and is called with a 100-million-element NumPy array. It is unexpectedly slow and memory-hungry. Why, and what's the fix?

:::answer Answer
pybind11 must convert the NumPy array to a `std::vector<double>`: it allocates 800 MB and copies every element (going through the generic sequence protocol unless the array is contiguous), on every call. Accept `py::array_t<double, py::array::c_style | py::array::forcecast>` (or nanobind's `nb::ndarray`, or a `std::span` via a buffer) and read the data in place through `unchecked<1>()` or the raw pointer. The same applies to returning results: wrap existing memory in a NumPy array (with a capsule that owns it) instead of returning a vector that gets copied into a Python list.
:::

**3.** Why do LAPACK routines called from C++ often seem to return the transpose of the expected answer, and how do you deal with it?

:::answer Answer
LAPACK (Fortran) stores matrices **column-major**: element (i, j) at `a[i + j*lda]`. A C++ matrix stored row-major, when passed as a raw pointer, is interpreted as its transpose. Remedies: store matrices column-major in C++ when talking to LAPACK (Eigen's default, `std::layout_left` for `mdspan`); use the LAPACKE C interface, which takes a `LAPACK_ROW_MAJOR` flag and transposes for you; or use the transpose mathematically (solving Aᵀx = b with the transposed-system option `'T'`). Also remember the leading dimension (`lda`) and that Fortran indices start at 1 in error messages such as `info = i`.
:::

## Module project: a statistics library with C and Python front ends

**Goal.** Package a small statistics engine the way real libraries are packaged:

1. **C++ core**: a `Stats` class that accumulates values with Welford's algorithm (Module 6) and keeps a fixed-bin histogram; throws `std::invalid_argument` on bad input.
2. **C API** (`stats.h` as in section 25.3): opaque `stats_t`, create/destroy, `stats_add` (array input), `stats_mean`, `stats_stddev`, `stats_histogram` (fills a caller-provided array), `stats_mean_of` (one-shot convenience), status codes and a thread-local last-error message; no exception escapes.
3. **A C-style test client** that uses only the C API (as a C program or ctypes would), including error paths.
4. The **pybind11 module** that wraps the C++ core directly for Python users (shown, not run here).

:::answer Full solution with line-by-line explanation
```cpp
// =============================== C++ core =====================================================
#include <cmath>
#include <cstddef>
#include <cstring>
#include <new>
#include <print>
#include <stdexcept>
#include <string>
#include <vector>

namespace statslib {

class Stats {
public:
    Stats(double lo, double hi, std::size_t bins) : lo_(lo), hi_(hi), counts_(bins, 0) {
        if (!(lo < hi) || bins == 0) throw std::invalid_argument("invalid histogram range or bin count");
    }
    void add(double x) {
        if (!std::isfinite(x)) throw std::invalid_argument("non-finite value");
        ++n_;
        double d = x - mean_;
        mean_ += d / static_cast<double>(n_);
        m2_ += d * (x - mean_);
        if (x >= lo_ && x < hi_)
            ++counts_[static_cast<std::size_t>((x - lo_) / (hi_ - lo_) * static_cast<double>(counts_.size()))];
    }
    std::size_t count() const { return n_; }
    double mean() const { if (n_ == 0) throw std::domain_error("no data"); return mean_; }
    double stddev() const { if (n_ < 2) throw std::domain_error("need at least two values"); return std::sqrt(m2_ / static_cast<double>(n_ - 1)); }
    const std::vector<std::size_t>& histogram() const { return counts_; }
private:
    double lo_, hi_;
    std::vector<std::size_t> counts_;
    std::size_t n_ = 0;
    double mean_ = 0.0, m2_ = 0.0;
};

}  // namespace statslib

// =============================== C API ========================================================
extern "C" {

typedef struct stats_t stats_t;
typedef enum { STATS_OK = 0, STATS_EMPTY = 1, STATS_NULL = 2, STATS_INVALID = 3, STATS_INTERNAL = 4 } stats_status;

}

struct stats_t { statslib::Stats impl; };             // the opaque type wraps the C++ object

namespace {
thread_local std::string last_error;                   // per-thread message, readable after a failure

template <typename F>
stats_status guarded(F&& f) {                          // the single place where C++ errors become C codes
    try {
        last_error.clear();
        return f();
    } catch (const std::invalid_argument& e) {
        last_error = e.what();
        return STATS_INVALID;
    } catch (const std::domain_error& e) {
        last_error = e.what();
        return STATS_EMPTY;
    } catch (const std::exception& e) {
        last_error = e.what();
        return STATS_INTERNAL;
    } catch (...) {
        last_error = "unknown error";
        return STATS_INTERNAL;
    }
}
}  // namespace

extern "C" {

stats_status stats_create(double lo, double hi, size_t bins, stats_t** out) {
    if (!out) return STATS_NULL;
    return guarded([&] { *out = new stats_t{statslib::Stats(lo, hi, bins)}; return STATS_OK; });
}

void stats_destroy(stats_t* s) { delete s; }

stats_status stats_add(stats_t* s, const double* values, size_t n) {
    if (!s || (!values && n > 0)) return STATS_NULL;
    return guarded([&] { for (size_t i = 0; i < n; ++i) s->impl.add(values[i]); return STATS_OK; });
}

stats_status stats_mean(const stats_t* s, double* out) {
    if (!s || !out) return STATS_NULL;
    return guarded([&] { *out = s->impl.mean(); return STATS_OK; });
}

stats_status stats_stddev(const stats_t* s, double* out) {
    if (!s || !out) return STATS_NULL;
    return guarded([&] { *out = s->impl.stddev(); return STATS_OK; });
}

stats_status stats_histogram(const stats_t* s, size_t* counts, size_t capacity, size_t* bins_out) {
    if (!s || !counts || !bins_out) return STATS_NULL;
    return guarded([&] {
        const auto& h = s->impl.histogram();
        *bins_out = h.size();
        if (capacity < h.size()) throw std::invalid_argument("output array too small");
        std::memcpy(counts, h.data(), h.size() * sizeof(size_t));
        return STATS_OK;
    });
}

stats_status stats_mean_of(const double* values, size_t n, double* out) {   // one-shot convenience for ctypes
    stats_t* s = nullptr;
    stats_status st = stats_create(-1e300, 1e300, 1, &s);
    if (st == STATS_OK) st = stats_add(s, values, n);
    if (st == STATS_OK) st = stats_mean(s, out);
    stats_destroy(s);
    return st;
}

const char* stats_last_error(void) { return last_error.c_str(); }

}  // extern "C"

// =============================== a client using only the C API =================================
static const char* name(stats_status s) {
    static const char* names[] = {"OK", "EMPTY", "NULL", "INVALID", "INTERNAL"};
    return names[s];
}

int main() {
    stats_t* s = nullptr;
    stats_status st = stats_create(0.0, 10.0, 5, &s);
    std::println("create: {}", name(st));

    double mean = 0;
    st = stats_mean(s, &mean);
    std::println("mean of nothing: {} ({})", name(st), stats_last_error());

    double data[] = {1.5, 2.0, 2.5, 4.0, 6.5, 7.0, 9.5, 3.0};
    st = stats_add(s, data, sizeof data / sizeof data[0]);
    double sd = 0;
    stats_mean(s, &mean);
    stats_stddev(s, &sd);
    std::println("add: {}; mean {:.4f}, stddev {:.4f}", name(st), mean, sd);

    size_t counts[5], bins = 0;
    st = stats_histogram(s, counts, 5, &bins);
    std::print("histogram ({}):", name(st));
    for (size_t i = 0; i < bins; ++i) std::print(" {}", counts[i]);
    std::println("");
    st = stats_histogram(s, counts, 3, &bins);
    std::println("histogram into a 3-slot array: {} ({})", name(st), stats_last_error());

    double bad[] = {1.0, std::nan("")};
    st = stats_add(s, bad, 2);
    std::println("adding NaN: {} ({})", name(st), stats_last_error());
    std::println("NULL handle: {}", name(stats_add(nullptr, data, 1)));
    stats_t* invalid = nullptr;
    st = stats_create(5.0, 1.0, 3, &invalid);          // call first, *then* read the message (see below)
    std::println("create with lo >= hi: {} ({})", name(st), stats_last_error());

    double m = 0;
    st = stats_mean_of(data, 8, &m);
    std::println("one-shot mean: {} {:.4f}", name(st), m);
    stats_destroy(s);
}
```

**The pybind11 front end** wraps the C++ core directly (Python users get C++ exceptions as Python exceptions, and NumPy arrays without copies):

```cpp norun
#include <pybind11/pybind11.h>
#include <pybind11/numpy.h>
#include <pybind11/stl.h>
#include "statslib.hpp"
namespace py = pybind11;

PYBIND11_MODULE(statslib, m) {
    py::class_<statslib::Stats>(m, "Stats")
        .def(py::init<double, double, std::size_t>(), py::arg("lo"), py::arg("hi"), py::arg("bins"))
        .def("add", [](statslib::Stats& s, py::array_t<double, py::array::c_style | py::array::forcecast> a) {
            auto r = a.unchecked<1>();
            for (py::ssize_t i = 0; i < r.shape(0); ++i) s.add(r(i));
        })
        .def_property_readonly("count", &statslib::Stats::count)
        .def_property_readonly("mean", &statslib::Stats::mean)       // std::domain_error -> ValueError
        .def_property_readonly("stddev", &statslib::Stats::stddev)
        .def_property_readonly("histogram", &statslib::Stats::histogram);
}
```

**Layers.** The C++ core knows nothing about C or Python: it uses exceptions and standard types. The C API is a thin layer whose only jobs are validation, translation of errors and memory ownership. All exception handling goes through one helper, `guarded`, which maps exception types to status codes and stores the message in a `thread_local` string, so concurrent callers on different threads don't overwrite each other's messages (the same design as `errno`). The opaque `stats_t` simply contains the C++ object.

**The client** behaves exactly like C code or a ctypes script would: it checks status codes, reads error messages on failure, provides output buffers with their capacities, and pairs every create with a destroy. Error paths are exercised deliberately: asking for the mean of nothing, a too-small output array, a NaN in the data, a null handle, and an invalid range. Note the line that calls `stats_create` *before* the print: the pointer returned by `stats_last_error()` stays valid only until the next API call on that thread, and the order in which function arguments are evaluated is unspecified, so `std::println("…", name(stats_create(…)), stats_last_error())` could read the message first and then have the call free its buffer, a use-after-free that AddressSanitizer catches. This is the same rule as for `strerror` and `errno`: copy or use the message immediately.

**Python** users would rather call the pybind11 module (natural classes and exceptions, NumPy input without copies); programs in other languages use the C API through their FFI (ctypes, cffi, Julia's `ccall`, Rust's `extern "C"`, R's `.Call`). Shipping both, built from the same core, is the pattern used by many scientific libraries.

**Extensions.** Make `stats_t` thread-safe with an internal mutex; add a version function and a semantic-versioning policy; generate the Python bindings with nanobind and compare build time and binary size; write the matching `stats.h` header and compile a genuine C client with `gcc`; add a Fortran interface module using `bind(C)`.
:::
