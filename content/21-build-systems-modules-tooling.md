---
title: Build Systems, Modules and Tooling
part: Part IV · Advanced Language
focus: ★★ Important
time: 8 h
summary: Turning code into maintainable projects. Namespaces (nested, anonymous, inline) and argument-dependent lookup; linkage, the one-definition rule across files, inline functions and variables; static and shared libraries, symbol visibility; modern target-based CMake (executables, libraries, usage requirements, options, sanitizer builds, presets, FetchContent, find_package, CTest); C++20 modules and import std; package managers (vcpkg, Conan); testing frameworks; clang-format, clang-tidy, compiler warnings as policy; debuggers; continuous integration with sanitizer builds. Project: a self-registering unit-test framework (in the style of doctest and Catch2), plus the complete CMake layout of a library, an application and its tests.
---

A single file compiled with one command is fine for learning. Real software has hundreds of files, external libraries, tests, several build configurations and several platforms, and is worked on by many people. This module covers the language features that organise code across files (namespaces, linkage, modules) and the tools of a professional C++ project: CMake, package managers, test frameworks, formatters, static analysers, debuggers and CI. The code that can run in the browser does; the rest is shown as files to use on your machine.

## 21.1 Namespaces

A **namespace** groups names and prevents clashes between libraries:

```cpp
#include <print>
#include <string>

namespace physics {
    constexpr double c = 299'792'458.0;                    // m/s
    namespace units {                                       // nested
        constexpr double eV = 1.602176634e-19;              // J
    }
    double rest_energy(double mass) { return mass * c * c; }
}

namespace physics::detail {                                 // C++17 nested namespace definition
    std::string version() { return "1.0"; }
}

namespace {                                                 // anonymous: names visible only in this file
    double helper(double x) { return 2 * x; }
}

namespace lib {
    inline namespace v2 {                                   // the current version, used by default
        int api() { return 2; }
    }
    namespace v1 {
        int api() { return 1; }
    }
}

int main() {
    double e = physics::rest_energy(9.1093837e-31);
    std::println("electron rest energy = {:.4e} J = {:.1f} keV", e, e / physics::units::eV / 1e3);
    namespace pu = physics::units;                          // a namespace alias
    std::println("1 eV = {} J, helper {}, version {}", pu::eV, helper(1.5), physics::detail::version());
    std::println("lib::api() = {} (inline v2), lib::v1::api() = {}", lib::api(), lib::v1::api());
}
```

- Put all of a library's names in its own namespace; never add your own names to `std` (except the specialisations it explicitly allows, like `std::hash` and `std::formatter`).
- An **anonymous namespace** gives its contents *internal linkage*: they're private to the translation unit, like `static` functions in C, so they can't collide with names in other files.
- **Inline namespaces** let a library version its ABI: `lib::api` refers to the current version, while `lib::v1::api` remains available.
- `using namespace std;` is acceptable inside a function body in small programs, never in a header (it would leak into every file that includes it). `using std::vector;` or a namespace alias is more precise.

### Argument-dependent lookup

When an unqualified function is called, the compiler also looks in the namespaces of the **argument types**. That's why `println(std::cout, …)`-style calls, operators and `swap` work without qualification:

```cpp
#include <print>

namespace geom {
    struct Point { double x, y; };
    double norm2(const Point& p) { return p.x * p.x + p.y * p.y; }
    Point operator+(Point a, Point b) { return {a.x + b.x, a.y + b.y}; }
}

int main() {
    geom::Point p{3, 4};
    std::println("{}", norm2(p + p));        // norm2 and operator+ are found via the argument's namespace
}
```

ADL is how operators and customisation points (`swap`, `begin`, `hash_value`) work for user types. The idiom for calling a customisable `swap` is `using std::swap; swap(a, b);`: ADL finds a type's own `swap` if it has one, otherwise `std::swap` is used.

## 21.2 Linkage and the one-definition rule

Each name with external **linkage** refers to the same entity in every translation unit; names with internal linkage (anonymous namespaces, `static` at namespace scope, `const` and `constexpr` variables at namespace scope) are separate in each file. The **one-definition rule (ODR)**: a non-inline function or variable may be defined only once in the whole program; inline functions, inline variables, classes and templates may be defined in several translation units, provided every definition is **identical**.

```cpp norun
// config.hpp ---------------------------------------------------------------------------------
#pragma once
#include <string>

inline int verbosity = 1;                    // C++17 inline variable: one object shared by all files
inline const std::string app_name = "sim";   // same here
constexpr double pi = 3.141592653589793;     // constexpr: internal linkage, a copy per file (fine for constants)

inline double square(double x) { return x * x; }   // inline function: may be defined in every including file

extern int instance_count;                   // a declaration only: defined in exactly one .cpp
// config.cpp ---------------------------------------------------------------------------------
#include "config.hpp"
int instance_count = 0;                      // the single definition
```

Violating the ODR with *different* definitions of the same inline function or class in different files (e.g. a header compiled with different macros) is undefined behaviour that no compiler is required to diagnose; it typically shows up as one translation unit silently using the other's code. Link-time optimisation (`-flto`) and `-Wodr` catch some cases.

## 21.3 Libraries

A **static library** (`libphysics.a`, `.lib`) is an archive of object files, copied into each executable that uses it. A **shared library** (`libphysics.so`, `.dylib`, `.dll`) is loaded at run time and shared between programs: smaller executables and updatable without relinking, at the cost of deployment complexity and a stable-ABI requirement.

```bash
# static library
g++ -std=c++23 -O2 -c vec.cpp matrix.cpp
ar rcs libphysics.a vec.o matrix.o
g++ -std=c++23 main.cpp -L. -lphysics -o app

# shared library: position-independent code, hidden symbols by default
g++ -std=c++23 -O2 -fPIC -fvisibility=hidden -shared vec.cpp matrix.cpp -o libphysics.so
g++ -std=c++23 main.cpp -L. -lphysics -Wl,-rpath,'$ORIGIN' -o app
nm -C --defined-only libphysics.so | head    # list the exported symbols
```

With `-fvisibility=hidden`, only symbols explicitly marked `__attribute__((visibility("default")))` (usually through a macro such as `PHYSICS_API`) are exported. That keeps the library's interface small, speeds up loading and lets the compiler optimise internal functions.

## 21.4 CMake

**CMake** is the de facto standard build system generator for C++: it reads `CMakeLists.txt` files and generates Ninja files, Makefiles or IDE projects. Modern CMake is **target-based**: you declare targets (libraries, executables) and their *usage requirements* (include directories, compile features, dependencies), which propagate automatically to whatever links against them.

```cmake
# CMakeLists.txt (top level)
cmake_minimum_required(VERSION 3.28)
project(physics VERSION 1.0 LANGUAGES CXX)

option(PHYSICS_SANITIZE "Build with AddressSanitizer and UBSan" OFF)
option(PHYSICS_TESTS "Build the tests" ON)

add_library(physics
    src/vec.cpp
    src/matrix.cpp)
target_include_directories(physics PUBLIC include)          # users of 'physics' get these headers too
target_compile_features(physics PUBLIC cxx_std_23)          # and C++23
target_compile_options(physics PRIVATE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wconversion>)

if(PHYSICS_SANITIZE)
    target_compile_options(physics PUBLIC -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(physics PUBLIC -fsanitize=address,undefined)
endif()

add_executable(simulate app/main.cpp)
target_link_libraries(simulate PRIVATE physics)             # inherits physics's PUBLIC requirements

include(FetchContent)                                        # download a dependency at configure time
FetchContent_Declare(doctest
    GIT_REPOSITORY https://github.com/doctest/doctest.git
    GIT_TAG v2.4.11)
FetchContent_MakeAvailable(doctest)

if(PHYSICS_TESTS)
    enable_testing()
    add_executable(physics_tests tests/test_vec.cpp tests/test_matrix.cpp)
    target_link_libraries(physics_tests PRIVATE physics doctest::doctest)
    add_test(NAME physics_tests COMMAND physics_tests)
endif()
```

```bash
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release        # configure
cmake --build build -j                                          # build
ctest --test-dir build --output-on-failure                     # run the tests
cmake -S . -B build-asan -DCMAKE_BUILD_TYPE=Debug -DPHYSICS_SANITIZE=ON   # a second, sanitized build tree
```

Key ideas: **build out of source** (one build directory per configuration); `PUBLIC` requirements propagate to dependents, `PRIVATE` ones don't, `INTERFACE` ones apply only to dependents; prefer `target_*` commands over global variables like `CMAKE_CXX_FLAGS`; use `find_package(Eigen3 REQUIRED)` for installed libraries and `FetchContent` or a package manager for others; record common configurations in `CMakePresets.json` (`cmake --preset release`).

## 21.5 C++20 modules

Headers are textually re-parsed by every translation unit that includes them, leak macros, and depend on include order. **Modules** are compiled once into a binary interface that importers load:

```cpp norun
// geometry.cppm -- a module interface unit
module;                              // global module fragment: old-style #includes go here
#include <cmath>
export module geometry;              // this file defines the module 'geometry'

export namespace geometry {
    struct Point { double x, y; };
    double distance(Point a, Point b);
}

namespace geometry {                 // not exported: invisible to importers
    double square(double v) { return v * v; }
    double distance(Point a, Point b) { return std::sqrt(square(a.x - b.x) + square(a.y - b.y)); }
}

// main.cpp
import std;                          // C++23: the whole standard library as one module
import geometry;

int main() {
    geometry::Point p{0, 0}, q{3, 4};
    std::println("{}", geometry::distance(p, q));
}
```

```cmake
# CMake 3.28+ with Ninja and GCC 14 / Clang 17 / MSVC
add_library(geometry)
target_sources(geometry PUBLIC FILE_SET CXX_MODULES FILES geometry.cppm)
add_executable(app main.cpp)
target_link_libraries(app PRIVATE geometry)
set(CMAKE_CXX_MODULE_STD ON)         # for 'import std;' (CMake 3.30+, experimental)
```

Benefits: names are visible only if `export`ed, macros don't leak in or out, import order doesn't matter, and builds can be much faster (`import std;` costs a fraction of including the equivalent headers). Modules need build-system support because importers must be compiled after the modules they import; CMake 3.28+ with Ninja handles that. Adoption is growing; most existing libraries are still header-based, and both coexist.

## 21.6 The professional toolbox

- **Package managers:** **vcpkg** (`vcpkg install fmt eigen3`, integrates with CMake via a toolchain file and a `vcpkg.json` manifest) and **Conan** (`conanfile.txt`, binary package caching). They solve "how do I get this library built consistently on every platform".
- **Testing frameworks:** **GoogleTest** (widely used, with mocking), **Catch2** and **doctest** (lightweight, test cases written as `TEST_CASE("name") { CHECK(…); }`). The project below implements the core of such a framework.
- **Formatting:** **clang-format** with a checked-in `.clang-format` file ends style debates; run it on save and in CI.
- **Static analysis:** **clang-tidy** (checks such as `bugprone-*`, `modernize-*`, `cppcoreguidelines-*`, `performance-*`, many with automatic fixes), GCC's `-fanalyzer`, cppcheck.
- **Warnings as policy:** build with `-Wall -Wextra -Wpedantic -Wconversion -Wshadow` and `-Werror` in CI, so that new warnings fail the build.
- **Debuggers:** **gdb** and **lldb** (`break file.cpp:42`, `run`, `bt` for a backtrace, `print expr`, `watch var`), or an IDE's front end; build with `-g -O0` (or `-Og`) for a good debugging experience. On a crash, a core dump plus `bt` shows where it happened.
- **Continuous integration:** run every commit on several compilers (GCC, Clang, MSVC), in Debug with sanitizers and in Release, plus clang-tidy and clang-format checks:

```yaml
# .github/workflows/ci.yml
name: ci
on: [push, pull_request]
jobs:
  build:
    strategy:
      matrix:
        compiler: [g++-14, clang++-18]
        config: [Release, Asan]
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - run: sudo apt-get install -y ninja-build
      - run: >
          cmake -S . -B build -G Ninja -DCMAKE_CXX_COMPILER=${{ matrix.compiler }}
          -DCMAKE_BUILD_TYPE=${{ matrix.config == 'Asan' && 'Debug' || 'Release' }}
          -DPHYSICS_SANITIZE=${{ matrix.config == 'Asan' && 'ON' || 'OFF' }}
      - run: cmake --build build
      - run: ctest --test-dir build --output-on-failure
```

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] In CMake, a `PUBLIC` include directory of a library is also used when compiling targets that link to it
- [ ] Putting `using namespace std;` at the top of a header is good practice because it saves typing
- [x] An `inline` variable defined in a header refers to the same object in every translation unit
- [x] Names in an anonymous namespace can't clash with names in other translation units
- [ ] A C++20 module interface makes all of its declarations visible to importers, whether exported or not
> PUBLIC usage requirements propagate to dependents. A using-directive in a header affects every file that includes it, causing ambiguities. `inline` variables (C++17) have one definition shared program-wide. Anonymous namespaces give internal linkage. Modules export only what is marked `export`; everything else stays private to the module.
:::

:::quiz single
Two `.cpp` files each contain `int helper(int x) { return x * 2; }` at namespace scope (not `inline`, not `static`, not in an anonymous namespace). What happens when they are linked together?
- [ ] It works: identical definitions are merged
- [x] A "multiple definition of `helper(int)`" link error
- [ ] Each file silently uses its own copy
- [ ] A compile error in the second file
> Each translation unit compiles fine, but both produce an external-linkage definition of the same function, violating the one-definition rule, which the linker reports. Fixes: define it once and declare it in a header, mark it `inline` (one definition allowed per translation unit, merged by the linker), or give it internal linkage with an anonymous namespace.
:::

:::exercise Namespaces and argument-dependent lookup
Inside a namespace `stats`, define:

- a struct `Sample` holding a `std::vector<double> values`;
- free functions `double mean(const Sample&)` and `double variance(const Sample&)` (population variance; 0 for fewer than 1 value);
- `void swap(Sample& a, Sample& b) noexcept` that swaps the vectors and increments a counter `stats::swap_count` (an `inline` variable);
- an anonymous-namespace helper (inside `stats`) used by `variance`.

The tests call `mean(s)` and `variance(s)` **without** qualification (ADL must find them) and use the `using std::swap; swap(a, b);` idiom, which must pick your `swap`.

```cpp starter
#include <vector>

namespace stats {
    struct Sample { std::vector<double> values; };
}
```

```cpp solution
#include <utility>
#include <vector>

namespace stats {
    struct Sample { std::vector<double> values; };

    inline int swap_count = 0;

    namespace {
        double sum_of_squared_deviations(const std::vector<double>& v, double m) {
            double s = 0.0;
            for (double x : v) s += (x - m) * (x - m);
            return s;
        }
    }

    double mean(const Sample& s) {
        if (s.values.empty()) return 0.0;
        double t = 0.0;
        for (double x : s.values) t += x;
        return t / static_cast<double>(s.values.size());
    }

    double variance(const Sample& s) {
        if (s.values.empty()) return 0.0;
        return sum_of_squared_deviations(s.values, mean(s)) / static_cast<double>(s.values.size());
    }

    void swap(Sample& a, Sample& b) noexcept {
        a.values.swap(b.values);
        ++swap_count;
    }
}
```

```cpp tests
#include <utility>
#include <vector>
int main() {
    stats::Sample s{{2, 4, 4, 4, 5, 5, 7, 9}};
    check_close("mean via ADL", mean(s), 5.0, 1e-12);
    check_close("variance via ADL", variance(s), 4.0, 1e-12);
    stats::Sample empty;
    check_close("empty mean", mean(empty), 0.0, 0.0);
    stats::Sample a{{1, 2}}, b{{3, 4, 5}};
    using std::swap;
    swap(a, b);                                    // ADL prefers stats::swap over std::swap
    check_eq("custom swap used", stats::swap_count, 1);
    check_eq("contents swapped", a.values.size(), std::size_t{3});
    int x = 1, y = 2;
    swap(x, y);                                    // for ints, std::swap is used
    check("std::swap for ints", x == 2 && y == 1 && stats::swap_count == 1);
    return check_done();
}
```

**Line by line.** Because `mean`, `variance` and `swap` are declared in the same namespace as `Sample`, an unqualified call with a `Sample` argument finds them by argument-dependent lookup, which is how libraries extend generic code without modifying it. With `using std::swap;` in scope, the call `swap(a, b)` considers both `std::swap` and (by ADL) `stats::swap`; the non-template `stats::swap` is an exact match and wins. For `int`s there is no associated namespace, so `std::swap` is used. The helper in the anonymous namespace has internal linkage: other translation units can't call it or collide with it. `inline int swap_count` is a single variable shared by every file that includes the header it would live in.
:::

:::exercise A self-registering factory
Plugin systems often let each implementation **register itself** at program start-up, with no central list to edit. Write:

- `class Shape` (abstract, with `virtual double area() const = 0`);
- a registry `std::map<std::string, std::function<std::unique_ptr<Shape>(double)>>& registry()` returning a function-local `static` map (avoiding the static initialisation order fiasco);
- `bool register_shape(std::string name, factory)` that inserts into the registry and returns `true`;
- two shapes, `Square(side)` and `Circle(radius)`, each registered by an `inline const bool` variable initialised with `register_shape(...)`;
- `std::unique_ptr<Shape> make_shape(const std::string& name, double size)` returning `nullptr` for unknown names.

```cpp starter
#include <functional>
#include <map>
#include <memory>
#include <string>

class Shape {
public:
    virtual ~Shape() = default;
    virtual double area() const = 0;
};

std::unique_ptr<Shape> make_shape(const std::string& name, double size) { return nullptr; }
```

```cpp solution
#include <functional>
#include <map>
#include <memory>
#include <numbers>
#include <string>

class Shape {
public:
    virtual ~Shape() = default;
    virtual double area() const = 0;
};

using Factory = std::function<std::unique_ptr<Shape>(double)>;

std::map<std::string, Factory>& registry() {
    static std::map<std::string, Factory> r;        // constructed on first use: always ready in time
    return r;
}

bool register_shape(std::string name, Factory f) {
    registry().emplace(std::move(name), std::move(f));
    return true;
}

class Square final : public Shape {
public:
    explicit Square(double s) : s_(s) {}
    double area() const override { return s_ * s_; }
private:
    double s_;
};
inline const bool square_registered = register_shape("square", [](double s) { return std::make_unique<Square>(s); });

class Circle final : public Shape {
public:
    explicit Circle(double r) : r_(r) {}
    double area() const override { return std::numbers::pi * r_ * r_; }
private:
    double r_;
};
inline const bool circle_registered = register_shape("circle", [](double r) { return std::make_unique<Circle>(r); });

std::unique_ptr<Shape> make_shape(const std::string& name, double size) {
    auto it = registry().find(name);
    return it == registry().end() ? nullptr : it->second(size);
}
```

```cpp tests
#include <numbers>
int main() {
    auto sq = make_shape("square", 3.0);
    check("square created", sq != nullptr);
    check_close("square area", sq->area(), 9.0, 1e-12);
    auto c = make_shape("circle", 1.0);
    check_close("circle area", c->area(), std::numbers::pi, 1e-12);
    check("unknown shape", make_shape("hexagon", 1.0) == nullptr);
    check_eq("two registered", registry().size(), std::size_t{2});
    register_shape("unit-square", [](double) { return make_shape("square", 1.0); });
    check_close("registered at run time too", make_shape("unit-square", 99.0)->area(), 1.0, 1e-12);
    return check_done();
}
```

**Line by line.** Each `inline const bool …_registered = register_shape(…)` is a global whose *initialiser* runs before `main`, registering the shape as a side effect. In a real project each shape lives in its own `.cpp` file, and adding a shape means adding a file, with no central switch statement to edit. The registry is a **function-local static**, created the first time `registry()` is called, which is guaranteed to happen before any registration uses it, whatever order the translation units' globals are initialised in. A plain global map could be used before its own constructor ran: the *static initialisation order fiasco*. (One caveat in real builds: if a registration object lives in a static library and nothing references its translation unit, the linker may drop it, a well-known pitfall of self-registration.)
:::

## Challenge questions

**1.** What is the "static initialisation order fiasco", and list three ways to avoid it.

:::answer Answer
Globals with dynamic initialisers in *different* translation units are initialised in an unspecified order. If one global's initialiser uses another from a different file, it may read it before it was initialised (often zero-filled, or garbage for class types), producing subtle start-up bugs. Remedies: (1) make globals `constexpr` or `constinit`, so they're initialised at compile time with no ordering issue; (2) replace them with function-local statics (`Registry& registry() { static Registry r; return r; }`, "construct on first use"); (3) avoid global objects with dynamic initialisation, passing dependencies explicitly. C++20 modules also define a stricter initialisation order between imported modules.
:::

**2.** Why does changing a private data member of a widely used class force recompiling most of a project, and what is the "pimpl" idiom?

:::answer Answer
Every translation unit that uses the class needs its complete definition to know its size and member offsets (for stack allocation, member access and inlined functions), so the class definition (including private members) lives in the header, and any change there invalidates every file that includes it. The **pimpl** ("pointer to implementation") idiom moves the private data into a separate struct, defined only in the `.cpp` file, and keeps only a `std::unique_ptr<Impl>` in the class. The header no longer changes when the implementation does, which cuts rebuild times and keeps a library's ABI stable, at the cost of a heap allocation and an extra indirection. (The class must declare its destructor in the header and define it in the `.cpp`, where `Impl` is complete.)
:::

**3.** Why do C++20 modules need build-system support, while headers don't?

:::answer Answer
With headers, every `.cpp` file can be compiled independently in any order: `#include` is textual and the compiler finds header files on disk. A module must be **compiled before** any file that imports it, because importers read the module's compiled binary interface (a BMI/CMI file), not its source. The build system must therefore scan sources for `export module`/`import` declarations to discover the dependency graph and order the compilations, and must pass the right BMI paths to the compiler. CMake 3.28+ does this with Ninja using the P1689 dependency-scanning format supported by GCC, Clang and MSVC.
:::

## Module project: a self-registering unit-test framework

**Goal.** Implement the core of a test framework like doctest or Catch2 in a single header-style file:

- a `TEST_CASE("name")` macro that defines a test function and **registers** it automatically (no list to maintain);
- `CHECK(expr)` (records a failure and continues) and `REQUIRE(expr)` (stops the current test), reporting file, line and the expression text;
- `CHECK_EQ(a, b)` printing both values on failure, and `CHECK_THROWS_AS(expr, Type)`;
- a runner that executes every test (catching unexpected exceptions), supports a name filter, prints a summary and returns a non-zero exit code on failure;
- a few test cases (some deliberately failing) showing the output.

Then write the CMake layout that would use it in a real project.

:::answer Full solution with line-by-line explanation
```cpp exit
#include <exception>
#include <format>
#include <functional>
#include <print>
#include <source_location>
#include <string>
#include <string_view>
#include <vector>

namespace minitest {

struct TestCase {
    std::string name;
    std::function<void()> body;
    std::source_location where;
};

inline std::vector<TestCase>& registry() {           // construct on first use
    static std::vector<TestCase> tests;
    return tests;
}

struct Registrar {
    Registrar(std::string name, std::function<void()> body, std::source_location where = std::source_location::current()) {
        registry().push_back({std::move(name), std::move(body), where});
    }
};

struct RequireFailed {};                              // thrown by REQUIRE to abort a test

inline int current_failures = 0;

inline void report(bool ok, std::string_view expr, std::string_view detail, bool fatal,
                   std::source_location loc = std::source_location::current()) {
    if (ok) return;
    ++current_failures;
    std::println("    {}:{}: {} failed: {}{}", loc.file_name(), loc.line(), fatal ? "REQUIRE" : "CHECK", expr,
                 detail.empty() ? "" : std::format("  ({})", detail));
    if (fatal) throw RequireFailed{};
}

inline int run_all(std::string_view filter = "") {
    int passed = 0, failed = 0;
    for (const auto& t : registry()) {
        if (!filter.empty() && t.name.find(filter) == std::string::npos) continue;
        current_failures = 0;
        try {
            t.body();
        } catch (const RequireFailed&) {
            // already reported
        } catch (const std::exception& e) {
            ++current_failures;
            std::println("    unexpected exception: {}", e.what());
        } catch (...) {
            ++current_failures;
            std::println("    unexpected non-standard exception");
        }
        if (current_failures == 0) { ++passed; std::println("[ PASS ] {}", t.name); }
        else { ++failed; std::println("[ FAIL ] {} ({} failure(s), defined at line {})", t.name, current_failures, t.where.line()); }
    }
    std::println("\n{} test case(s): {} passed, {} failed", passed + failed, passed, failed);
    return failed == 0 ? 0 : 1;
}

}  // namespace minitest

// ---- the macros: unique names via __LINE__, stringised expressions via # ---------------------------
#define MT_CONCAT2(a, b) a##b
#define MT_CONCAT(a, b) MT_CONCAT2(a, b)
#define TEST_CASE(name)                                                                           \
    static void MT_CONCAT(mt_test_, __LINE__)();                                                  \
    static const minitest::Registrar MT_CONCAT(mt_reg_, __LINE__)(name, &MT_CONCAT(mt_test_, __LINE__)); \
    static void MT_CONCAT(mt_test_, __LINE__)()

#define CHECK(expr) minitest::report(static_cast<bool>(expr), #expr, "", false)
#define REQUIRE(expr) minitest::report(static_cast<bool>(expr), #expr, "", true)
#define CHECK_EQ(a, b)                                                                            \
    do {                                                                                          \
        const auto& mt_a = (a); const auto& mt_b = (b);                                           \
        minitest::report(mt_a == mt_b, #a " == " #b, std::format("{} vs {}", mt_a, mt_b), false); \
    } while (false)
#define CHECK_THROWS_AS(expr, Type)                                                               \
    do {                                                                                          \
        bool mt_ok = false;                                                                       \
        try { (void)(expr); } catch (const Type&) { mt_ok = true; } catch (...) {}                \
        minitest::report(mt_ok, #expr " throws " #Type, "", false);                               \
    } while (false)

// ================================ the code under test ===========================================
#include <stdexcept>
#include <vector>

int factorial(int n) {
    if (n < 0) throw std::domain_error("negative factorial");
    return n <= 1 ? 1 : n * factorial(n - 1);
}

std::vector<int> primes_up_to(int n) {
    std::vector<int> out;
    for (int k = 2; k <= n; ++k) {
        bool prime = true;
        for (int d = 2; d * d <= k; ++d) if (k % d == 0) { prime = false; break; }
        if (prime) out.push_back(k);
    }
    return out;
}

// ================================ the tests ======================================================
TEST_CASE("factorial: small values") {
    CHECK_EQ(factorial(0), 1);
    CHECK_EQ(factorial(5), 120);
    CHECK_EQ(factorial(10), 3628800);
}

TEST_CASE("factorial: negative input throws") {
    CHECK_THROWS_AS(factorial(-1), std::domain_error);
}

TEST_CASE("primes: count below 100") {
    auto p = primes_up_to(100);
    REQUIRE(!p.empty());
    CHECK_EQ(p.size(), std::size_t{25});
    CHECK_EQ(p.back(), 97);
}

TEST_CASE("deliberately failing: wrong expectations") {
    CHECK_EQ(factorial(4), 25);                      // fails, continues
    CHECK(primes_up_to(10).size() == 5);             // fails, continues
    REQUIRE(factorial(3) == 7);                      // fails and stops this test
    CHECK(false);                                    // never reached
}

TEST_CASE("deliberately failing: unexpected exception") {
    CHECK_EQ(factorial(-3), 0);                      // throws domain_error outside a CHECK_THROWS
}

int main() {
    return minitest::run_all();
}
```

**Self-registration.** `TEST_CASE("name")` expands to three things: a declaration of a uniquely named function (`mt_test_123`, using `__LINE__` and token pasting `##` through two macro levels so that `__LINE__` is expanded first), a static `Registrar` object whose constructor adds that function to the registry before `main` runs, and the function's definition header, so the braces written after the macro become its body. The registry is a function-local static, immune to initialisation order problems.

**Assertions.** Macros are needed for two things functions can't do: capturing the **text** of the expression (`#expr` stringises it) and evaluating it in the caller's context. Everything else is ordinary code: `report` uses `std::source_location::current()` as a default argument, which records the **caller's** file and line (C++20's replacement for `__FILE__`/`__LINE__`). `REQUIRE` throws a private exception type that the runner catches, ending only the current test. `CHECK_EQ` evaluates each operand once into a reference (`mt_a`, `mt_b`) before formatting both values, and the `do { … } while (false)` wrapper makes the multi-statement macro behave like one statement (safe after an `if` without braces).

**The runner** isolates tests from each other: any exception escaping a test is reported as a failure of that test, and the next one runs. It returns 1 if anything failed, so the program's exit status (shown as non-zero here, because two tests fail on purpose) tells `ctest` or CI whether the build is good.

**In a real project** the framework would live in `tests/minitest.hpp`, each component's tests in their own files, and CMake would build and register them:

```cmake
add_executable(unit_tests tests/main.cpp tests/test_factorial.cpp tests/test_primes.cpp)
target_link_libraries(unit_tests PRIVATE mylib)
add_test(NAME unit_tests COMMAND unit_tests)
```

Because tests register themselves, adding a test file to the target is all it takes. (Production frameworks add sections, parametrised and property-based tests, fixtures, timing, colour output, and parallel execution; this core is what makes them feel effortless.)
:::
