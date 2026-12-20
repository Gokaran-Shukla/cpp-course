---
title: How C++ Works
part: Part I · Foundations
focus: ★★★ Core
time: 8 h
summary: What C++ is, where it is used and why it is fast; the zero-overhead principle; the journey from C with Classes (1979) to C++23 and C++26; your first program with std::println and iostream; how a C++ program is built (preprocessor, compiler, linker) and why headers exist; declarations, definitions and the one-definition rule; compile-time, link-time and run-time errors; undefined behaviour and the sanitizers that catch it; the warning flags every C++ programmer uses. Project: a unit-converter command interpreter that reads commands from standard input.
---

**C++** is a general-purpose programming language that gives you two things at once: **direct control over the machine** (memory layout, object lifetimes, how data moves) and **abstractions that cost nothing at run time** (classes, templates, generic algorithms). Bjarne Stroustrup started it at Bell Labs in 1979 as *C with Classes*, and it is still one of the most widely used languages for software where speed, memory or latency matter: game engines (Unreal), web browsers (Chrome, Firefox), databases (MySQL, MongoDB, ClickHouse), compilers (LLVM, GCC), machine-learning frameworks (the cores of PyTorch and TensorFlow), trading systems, embedded and automotive software, and scientific codes such as LAMMPS, GROMACS, ROOT and Kokkos.

Its guiding rule is the **zero-overhead principle**: *what you don't use, you don't pay for, and what you do use, you couldn't hand-code any better.* A `std::vector<double>` is as fast as a hand-managed array, `std::sort` is usually faster than a hand-written sort, and a class with no virtual functions costs nothing beyond its data.

The price is responsibility. C++ trusts the programmer: reading past the end of an array or using an object after it has been destroyed is **undefined behaviour**, and the compiler is allowed to assume it never happens. Modern C++ has largely solved this with **value semantics, RAII and the standard library**, which make the safe way also the easy way. This course teaches that modern language from the start, and uses sanitizers on every example so that mistakes are reported instead of silently corrupting your program.

## 1.1 A short history

| Standard | Year | What it added |
|---|---|---|
| C with Classes | 1979 | classes, constructors and destructors on top of C |
| C++98 | 1998 | the first ISO standard: templates, exceptions, namespaces, the **Standard Template Library** (containers, iterators, algorithms) |
| C++03 | 2003 | bug fixes |
| **C++11** | 2011 | "modern C++": **move semantics**, `auto`, lambdas, range-`for`, `unique_ptr`/`shared_ptr`, threads and the memory model, `constexpr`, variadic templates |
| C++14 | 2014 | generic lambdas, `make_unique`, relaxed `constexpr` |
| **C++17** | 2017 | `optional`, `variant`, `string_view`, structured bindings, `if constexpr`, parallel algorithms, `filesystem` |
| **C++20** | 2020 | **concepts**, **ranges**, **coroutines**, **modules**, `std::format`, `span`, three-way comparison `<=>` |
| **C++23** | 2023 | `std::print`/`println`, `std::expected`, `mdspan`, more ranges, `import std;`, deducing `this` |
| C++26 | 2026 | static reflection, contracts, `std::execution` (senders/receivers), linear algebra |

Each standard keeps almost all of the previous one, so 1998 code usually still compiles. That compatibility is why C++ powers so much existing software, and also why there are old, unsafe ways of doing most things. This course always teaches the modern way first and shows the old way only so that you can read and fix legacy code.

:::note
**C++ is not "C plus a bit".** Almost every C program is (nearly) valid C++, but good C++ looks very different from good C. A C programmer manages memory with `malloc`/`free` and raw pointers; a C++ programmer uses objects that manage themselves (`std::vector`, `std::string`, `std::unique_ptr`) and rarely writes `new` or `delete` at all.
:::

## 1.2 Your first program

```cpp
#include <print>

int main() {
    std::println("Hello, world!");
    std::println("Two plus two is {}", 2 + 2);
    std::println("The square root of two is {:.6f}", 1.4142135623730951);
}
```

Press **▶ Run**. Line by line:

- `#include <print>` makes the declarations from the standard header `<print>` available, including `std::println` (C++23). Headers are explained in section 1.4.
- `int main()` defines the function where every C++ program starts. It returns an `int` to the operating system: `0` means success. `main` is the one function where you may leave out `return 0;`, which is then implied.
- `{ … }` is the **body** of the function. Each statement inside ends with a semicolon.
- `std::println(format, args...)` prints a line. `{}` placeholders are replaced by the arguments in order, and `{:.6f}` means "fixed-point with 6 decimals". This is the same formatting language as Python's `str.format`.
- `std::` is the **namespace** of the standard library. Every standard name lives in it, so your own `println` can never clash with the standard one.

Change the program: print your name, compute `7 / 2` and `7.0 / 2` (the results differ; Module 2 explains why), and print `{:>10}|` with the argument `42` to see right-alignment.

### The older way: iostream

Before C++23, output used **streams**, and you will see this in almost all existing code:

```cpp
#include <iostream>

int main() {
    std::cout << "Hello, world!\n";
    std::cout << "Two plus two is " << 2 + 2 << '\n';
    double x = 1.0 / 3.0;
    std::cout << "x = " << x << '\n';     // default: 6 significant digits
}
```

`std::cout` is the standard output stream and `<<` sends a value into it; the expressions are chained left to right. `'\n'` is a newline character. (`std::endl` also ends the line but additionally *flushes* the buffer, which is slow in loops; prefer `'\n'`.) This course uses `std::println` for output because it is type-safe, concise and fast, and uses streams for input (section 1.6) and for files (Module 18).

## 1.3 From source code to a running program

A C++ program is translated to machine code **ahead of time** by a compiler. The main compilers are **GCC** (`g++`), **Clang** (`clang++`) and Microsoft **MSVC** (`cl`). This course compiles every example with GCC 14 in C++23 mode.

Building happens in three stages, and knowing them explains most build errors you will ever see:

:::flow How a C++ program is built
main.cpp -> [preprocessor: #include, #define] -> translation unit (pure C++ text)
translation unit -> [compiler: parse, type-check, optimise] -> main.o (object file)
main.o + geometry.o + standard library -> [linker: resolve names] -> main (executable)
:::

1. **Preprocessing.** Lines starting with `#` are handled by the preprocessor, which works on text. `#include <print>` is literally replaced by the contents of the header file. The result is a **translation unit**: one long stream of C++ with no `#` lines left.
2. **Compilation.** The compiler checks types and syntax, then turns the translation unit into machine code in an **object file** (`.o` on Linux and macOS, `.obj` on Windows). Each `.cpp` file is compiled **separately**, without seeing the others.
3. **Linking.** The linker combines the object files and libraries, connecting every use of a function to its single definition. The result is the executable.

On your own machine:

```bash
g++ -std=c++23 -Wall -Wextra -Wpedantic -g main.cpp -o main    # all three steps
./main

g++ -std=c++23 -c geometry.cpp        # compile only -> geometry.o
g++ -std=c++23 -c main.cpp            # compile only -> main.o
g++ geometry.o main.o -o main         # link
g++ -std=c++23 -E main.cpp | wc -l    # see the translation unit: tens of thousands of lines!
```

The flags you should always use while developing:

| Flag | Meaning |
|---|---|
| `-std=c++23` | which language standard (the default is older) |
| `-Wall -Wextra -Wpedantic` | warnings for suspicious code and non-standard extensions |
| `-Werror` | turn warnings into errors (common in CI) |
| `-g` | debugging information: file and line numbers in crash reports and the debugger |
| `-O0` / `-O2` / `-O3` | optimisation: none (for debugging) up to aggressive (Module 22) |
| `-fsanitize=address,undefined` | AddressSanitizer + UndefinedBehaviorSanitizer: catch memory errors and undefined behaviour at run time (section 1.8) |

:::quiz single
You change one line in `geometry.cpp` of a project with 200 source files. With separate compilation, what has to be redone?
- [ ] All 200 files must be recompiled, then linked
- [x] Only `geometry.cpp` is recompiled; then everything is relinked
- [ ] Nothing: the linker reads `.cpp` files directly
- [ ] Only the link step; the compiler is not needed
> Each `.cpp` file is compiled into its own object file without looking at the others, so only the changed file needs recompiling. The linker then rebuilds the executable from all the object files. (If you change a *header*, every file that includes it must be recompiled, which is why large projects keep headers small.)
:::

## 1.4 Declarations, definitions and headers

Because each `.cpp` file is compiled on its own, the compiler must be told about a function defined elsewhere before it can check a call to it. That is the job of a **declaration**:

```cpp
#include <print>

double circle_area(double radius);            // declaration: name, parameter and return types

int main() {
    std::println("area = {:.4f}", circle_area(2.0));   // the compiler can check this call
}

double circle_area(double radius) {           // definition: the actual body
    return 3.141592653589793 * radius * radius;
}
```

- A **declaration** introduces a name and its type. There may be many declarations of the same function.
- A **definition** also provides the body (or, for a variable, the storage). The **one-definition rule (ODR)** says a function or variable may be *defined* only once in the whole program.

In a real project the declaration goes into a **header file** that every user includes, and the definition into one `.cpp` file:

```cpp norun
// geometry.hpp ---------------------------------------------------------
#pragma once                       // include this file at most once per translation unit
double circle_area(double radius);

// geometry.cpp ---------------------------------------------------------
#include "geometry.hpp"
double circle_area(double radius) { return 3.141592653589793 * radius * radius; }

// main.cpp ---------------------------------------------------------------
#include <print>
#include "geometry.hpp"            // quotes: look in the project first
int main() { std::println("{}", circle_area(1.0)); }
```

`#include <…>` searches the system and library directories; `#include "…"` searches the project directory first. `#pragma once` (or the older *include guards*, `#ifndef GEOMETRY_HPP …`) stops a header from being pasted twice into one translation unit.

Since C++20 there is also a better mechanism, **modules** (`export module geometry;` and `import geometry;`), which are compiled once instead of re-parsed in every file. Compiler and build-system support is now good enough for new projects, and Module 21 covers them. Headers remain everywhere in existing code, so you need both.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] A function may be declared several times but defined only once in a program
- [x] `#include` copies the text of the header into the file before compilation
- [ ] The compiler reads all `.cpp` files of a project together, so declarations are optional
- [x] If two `.cpp` files each define `double area(double)`, the linker reports a "multiple definition" error
- [ ] `#pragma once` stops a header from being included in more than one `.cpp` file
> Separate compilation means each file needs a declaration of everything it uses. `#include` is pure text substitution. Two definitions break the one-definition rule, and the linker, which sees all object files, reports it. `#pragma once` works *per translation unit*: every `.cpp` file that needs the header still gets its own copy, which is exactly what you want.
:::

## 1.5 Variables, expressions and statements

```cpp
#include <print>

int main() {
    int count = 3;                 // an integer
    double mass = 1.5;             // a double-precision floating-point number
    const double g = 9.80665;      // const: may never change
    auto weight = mass * g;        // auto: the type (double) is deduced from the initialiser

    count = count + 1;             // assignment
    count += 2;                    // compound assignment: count = count + 2
    ++count;                       // increment

    std::println("count = {}, weight = {:.3f} N", count, weight);

    bool heavy = weight > 10.0;
    std::println("heavy? {}", heavy);
}
```

- Every variable has a **type** fixed at compile time. `int`, `double`, `bool`, `char` and `std::string` cover most beginner programs; Module 2 goes through all of them.
- **Always initialise** variables when you declare them. An uninitialised local `int x;` holds whatever bits happen to be in memory, and reading it is undefined behaviour.
- `const` means "this never changes". Make everything `const` that you can; the compiler will catch accidental changes.
- `auto` lets the compiler deduce the type from the initialiser. Use it when the type is obvious or long; spell it out when it documents intent.

```cpp error
#include <print>

int main() {
    const double g = 9.80665;
    g = 10.0;                          // error: assignment of read-only variable
    std::println("{}", g);
}
```

## 1.6 Reading input

```cpp
#include <iostream>
#include <print>
#include <string>

int main() {
    std::string name;
    int age = 0;
    std::cin >> name >> age;           // read a word, then an integer
    if (!std::cin) {                   // the stream is in a failed state if reading failed
        std::println("could not read a name and an age");
        return 1;
    }
    std::println("Hello, {}! Next year you will be {}.", name, age + 1);
}
```

```stdin
Ada 36
```

`std::cin >> x` skips whitespace, reads a value of `x`'s type and stores it. If the input can't be converted (letters where a number is expected, or end of input), the stream enters a **failed state**, `x` is left unchanged or set to zero, and every later read does nothing until the state is cleared. **Always check** the stream after reading: `if (!std::cin)` or, more commonly, put the read in the condition of a loop:

```cpp
#include <iostream>
#include <print>

int main() {
    double x = 0, sum = 0;
    int n = 0;
    while (std::cin >> x) {            // stops at end of input or at the first non-number
        sum += x;
        ++n;
    }
    std::println("read {} numbers, mean = {:.3f}", n, n > 0 ? sum / n : 0.0);
}
```

```stdin
3.5 4.0
2.5
10
```

To read a whole line including spaces, use `std::getline(std::cin, line)`. Module 18 covers parsing text properly.

## 1.7 Three kinds of errors

**Compile-time errors** are found by the compiler: syntax mistakes, type mismatches, unknown names. They are the cheapest errors to have. Read the **first** message carefully; later ones are often consequences of it.

```cpp error
#include <print>

int main() {
    int n = 10
    std::println("{}", n);
}
```

**Link-time errors** appear when every file compiles but a used function is never defined (or defined twice). The message says *undefined reference to …*:

```cpp error
#include <print>

double kinetic_energy(double m, double v);    // declared ...

int main() {
    std::println("{}", kinetic_energy(2.0, 3.0));
}
// ... but never defined anywhere: the linker can't find it
```

**Run-time errors** happen while the program runs. Some are well defined, such as an uncaught exception, which ends the program with a message:

```cpp exit
#include <print>
#include <vector>

int main() {
    std::vector<int> v{1, 2, 3};
    std::println("v.at(1) = {}", v.at(1));
    std::println("v.at(5) = {}", v.at(5));   // at() checks the index and throws std::out_of_range
}
```

## 1.8 Undefined behaviour and the sanitizers

Many mistakes in C++ are not errors at all as far as the language is concerned: they are **undefined behaviour (UB)**. The standard places no requirement on what happens. The program may crash, print garbage, appear to work today and fail after an innocent change, or be "optimised" in surprising ways, because the compiler assumes UB never happens. Common sources:

- reading or writing outside an array or vector (`v[5]` on a vector of size 3; `operator[]` does *not* check),
- using an object after its lifetime has ended (a *dangling* pointer or reference),
- reading an uninitialised variable,
- signed integer overflow (`INT_MAX + 1`),
- dividing an integer by zero, and data races between threads (Module 23).

The defence is to catch UB as early as possible. **Sanitizers** are compiler options that add run-time checks: **AddressSanitizer** (ASan) catches out-of-bounds accesses, use-after-free and leaks; **UndefinedBehaviorSanitizer** (UBSan) catches overflow, bad shifts, misaligned pointers and more. The program below is broken. Run it, then tick **🛡 Sanitizers** (already ticked here) and run it again:

```cpp error
#include <print>
#include <vector>

int main() {
    std::vector<int> v{10, 20, 30};
    int total = 0;
    for (int i = 0; i <= 3; ++i) {     // bug: <= reads v[3], one past the end
        total += v[i];
    }
    std::println("total = {}", total);
}
```

Without the sanitizer the program usually prints a plausible-looking but wrong total. With it, ASan stops at the bad read and reports `heap-buffer-overflow`, the line number and where the memory was allocated. And signed overflow:

```cpp error
#include <climits>
#include <print>

int main() {
    int big = INT_MAX;
    int bigger = big + 1;              // signed overflow: undefined behaviour
    std::println("{}", bigger);
}
```

:::warn
**Develop with sanitizers on.** Every example in this course can be run with them, and every exercise is graded with them. On your own machine, compile tests and debug builds with `-fsanitize=address,undefined -g`, and release builds without. They slow a program down about 2×, which is a small price for finding the bug on the day you write it.
:::

:::quiz single
A program reads `v[10]` from a `std::vector<int>` of size 5 and prints `0`. Which statement is correct?
- [ ] It is fine: out-of-range elements of a vector are zero
- [ ] The compiler would have rejected it if it were wrong
- [x] It is undefined behaviour; printing `0` is one possible outcome, and AddressSanitizer would report it
- [ ] It always crashes, so the program can't have printed anything
> `operator[]` performs no bounds check. Reading outside the vector is undefined behaviour: anything may happen, including printing a harmless-looking value. The compiler usually can't see it (the index may come from input). `v.at(10)` would throw `std::out_of_range`; AddressSanitizer would catch the bad read in either case.
:::

## 1.9 Functions

A function packages a computation under a name. Parameters are passed **by value** by default: the function gets its own copy.

```cpp
#include <cmath>
#include <print>

double hypotenuse(double a, double b) {
    return std::sqrt(a * a + b * b);
}

bool is_even(int n) {
    return n % 2 == 0;                 // % is the remainder
}

void print_header(const char* title) { // void: returns nothing
    std::println("== {} ==", title);
}

int main() {
    print_header("Right triangles");
    std::println("3-4-? : {}", hypotenuse(3, 4));
    std::println("is 10 even? {}", is_even(10));
}
```

`<cmath>` provides the mathematical functions (`std::sqrt`, `std::sin`, `std::exp`, `std::pow`, …). The arguments `3` and `4` are `int`s, converted to `double` because that is what `hypotenuse` takes. Module 3 covers functions in depth: references, overloading, default arguments and recursion.

:::exercise Temperature conversion
Write two functions: `double celsius_to_fahrenheit(double c)` returning `c × 9/5 + 32`, and `double fahrenheit_to_kelvin(double f)` returning `(f − 32) × 5/9 + 273.15`. Watch out for integer division.

```cpp starter
double celsius_to_fahrenheit(double c) {
    return 0.0;
}

double fahrenheit_to_kelvin(double f) {
    return 0.0;
}
```

```cpp solution
double celsius_to_fahrenheit(double c) {
    return c * 9.0 / 5.0 + 32.0;
}

double fahrenheit_to_kelvin(double f) {
    return (f - 32.0) * 5.0 / 9.0 + 273.15;
}
```

```cpp tests
int main() {
    check_close("water freezes: 0 C = 32 F", celsius_to_fahrenheit(0.0), 32.0, 1e-9);
    check_close("water boils: 100 C = 212 F", celsius_to_fahrenheit(100.0), 212.0, 1e-9);
    check_close("-40 C = -40 F", celsius_to_fahrenheit(-40.0), -40.0, 1e-9);
    check_close("body temperature 37 C", celsius_to_fahrenheit(37.0), 98.6, 1e-9);
    check_close("32 F = 273.15 K", fahrenheit_to_kelvin(32.0), 273.15, 1e-9);
    check_close("absolute zero: -459.67 F = 0 K", fahrenheit_to_kelvin(-459.67), 0.0, 1e-9);
    return check_done();
}
```

**Line by line.** Writing the constants as `9.0`, `5.0` and `32.0` keeps every operation in floating point. The classic mistake is `c * (9 / 5)`: `9 / 5` divides two `int`s, which truncates to `1`, so the result would be `c + 32`. (Written `c * 9 / 5` it happens to work, because `c * 9` is already a `double`; relying on evaluation order like that is fragile.) The tests compare `double`s with a tolerance because most decimal fractions, such as `98.6`, can't be represented exactly in binary (Module 2).
:::

:::exercise Leap years and day counts
Write `bool is_leap(int year)`: a year is a leap year if it is divisible by 4, except century years, which must be divisible by 400. Then write `int days_in_year(int year)` returning 365 or 366, and `int days_between_years(int from, int to)` returning the total number of days in the years `from`, `from+1`, …, `to-1` (zero if `to <= from`).

```cpp starter
bool is_leap(int year) {
    return false;
}

int days_in_year(int year) {
    return 365;
}

int days_between_years(int from, int to) {
    return 0;
}
```

```cpp solution
bool is_leap(int year) {
    return (year % 4 == 0 && year % 100 != 0) || year % 400 == 0;
}

int days_in_year(int year) {
    return is_leap(year) ? 366 : 365;
}

int days_between_years(int from, int to) {
    int total = 0;
    for (int y = from; y < to; ++y) {
        total += days_in_year(y);
    }
    return total;
}
```

```cpp tests
int main() {
    check("2024 is a leap year", is_leap(2024));
    check("2023 is not", !is_leap(2023));
    check("1900 is not (century)", !is_leap(1900));
    check("2000 is (divisible by 400)", is_leap(2000));
    check_eq("days in 2024", days_in_year(2024), 366);
    check_eq("days in 2100", days_in_year(2100), 365);
    check_eq("2000..2001", days_between_years(2000, 2001), 366);
    check_eq("2001..2005", days_between_years(2001, 2005), 1461);
    check_eq("400 years = 146097 days", days_between_years(1600, 2000), 146097);
    check_eq("empty range", days_between_years(2010, 2010), 0);
    check_eq("reversed range", days_between_years(2010, 2000), 0);
    return check_done();
}
```

**Line by line.** `&&` is logical *and*, `||` logical *or*, `!=` *not equal*; `&&` binds tighter than `||`, but the parentheses make the intent obvious to a reader. The conditional operator `cond ? a : b` picks one of two values. The loop `for (int y = from; y < to; ++y)` runs for `y = from, …, to − 1` and not at all when `to <= from`, which handles the empty and reversed ranges with no special case. The last test checks the famous fact that the Gregorian calendar repeats every 400 years = 146 097 days = exactly 20 871 weeks.
:::

## Challenge questions

**1.** A program works perfectly when compiled with `-O0`, but prints a different answer with `-O2`. The compiler is not buggy. What is the most likely explanation, and how would you find the cause?

:::answer Answer
The program almost certainly has **undefined behaviour**: an out-of-bounds access, an uninitialised variable, signed overflow or a dangling reference. With UB the standard allows any outcome, and the optimiser, which assumes UB never happens, transforms the code in ways that expose it (for example removing an overflow check that "can't" be true). To find it: compile with `-fsanitize=address,undefined -g` and run the failing case; also turn on `-Wall -Wextra` and read every warning, and try a second compiler (Clang often warns about different things).
:::

**2.** Why does C++ need declarations in header files, when languages like Java or Python don't?

:::answer Answer
Because of **separate compilation**: each `.cpp` file is compiled on its own, without reading the other source files, so the compiler needs a declaration to check each call and generate the right machine code (argument types, return type, calling convention). The header supplies those declarations by textual inclusion. Java and Python compile or load whole packages with knowledge of other classes' compiled interfaces. C++20 **modules** move C++ in that direction: a module's interface is compiled once and imported, rather than re-parsed as text in every file.
:::

**3.** Why do you think C++ leaves out-of-bounds `operator[]` as undefined behaviour rather than always checking the index, and what are the safer alternatives?

:::answer Answer
Zero overhead: a bounds check costs a comparison and a branch on every access and can stop the compiler from vectorising tight loops, and in a correct program it never fires. C++ therefore offers the unchecked `operator[]` plus checked alternatives: `.at(i)`, which throws `std::out_of_range`; range-`for` loops and standard algorithms, which can't go out of range at all; and library "hardening" modes (`-D_GLIBCXX_ASSERTIONS` for GCC's library, standardised as *hardened implementations* in C++26) that turn `operator[]` into a checked access in debug or even production builds. Sanitizers catch the remaining cases during testing.
:::

## Module project: a unit-converter command interpreter

**Goal.** Write a program that reads commands from standard input, one per line, and answers each one. This is the shape of countless real tools: read, parse, act, report.

```
c2f 100        -> 100 C = 212.000 F
f2c 98.6       -> 98.6 F = 37.000 C
km2mi 42.195   -> 42.195 km = 26.219 mi
mi2km 1        -> 1 mi = 1.609 km
help           -> lists the commands
quit           -> stops (end of input also stops)
```

Requirements:

- one small function per conversion, with named constants (no "magic numbers" inside the formulas);
- unknown commands and missing or invalid numbers produce a helpful message, not a crash or an infinite loop;
- at the end, print how many commands were processed and how many were errors;
- the program returns `0` if there were no errors and `1` otherwise.

:::answer Full solution with line-by-line explanation
```cpp exit
#include <iostream>
#include <print>
#include <sstream>
#include <string>

// ---- conversions ---------------------------------------------------------
constexpr double km_per_mile = 1.609344;          // exact, by definition
constexpr double kelvin_offset = 273.15;

double c_to_f(double c) { return c * 9.0 / 5.0 + 32.0; }
double f_to_c(double f) { return (f - 32.0) * 5.0 / 9.0; }
double c_to_k(double c) { return c + kelvin_offset; }
double km_to_mi(double km) { return km / km_per_mile; }
double mi_to_km(double mi) { return mi * km_per_mile; }

void print_help() {
    std::println("commands: c2f c2k f2c km2mi mi2km <value>, help, quit");
}

// Returns true if the command was handled successfully.
bool run_command(const std::string& cmd, std::istringstream& args) {
    if (cmd == "help") {
        print_help();
        return true;
    }
    double x = 0.0;
    if (!(args >> x)) {
        std::println("error: '{}' needs a number", cmd);
        return false;
    }
    if (cmd == "c2f") {
        std::println("{} C = {:.3f} F", x, c_to_f(x));
    } else if (cmd == "c2k") {
        if (c_to_k(x) < 0.0) {
            std::println("error: {} C is below absolute zero", x);
            return false;
        }
        std::println("{} C = {:.3f} K", x, c_to_k(x));
    } else if (cmd == "f2c") {
        std::println("{} F = {:.3f} C", x, f_to_c(x));
    } else if (cmd == "km2mi") {
        std::println("{} km = {:.3f} mi", x, km_to_mi(x));
    } else if (cmd == "mi2km") {
        std::println("{} mi = {:.3f} km", x, mi_to_km(x));
    } else {
        std::println("error: unknown command '{}' (try 'help')", cmd);
        return false;
    }
    return true;
}

int main() {
    int processed = 0, errors = 0;
    std::string line;
    while (std::getline(std::cin, line)) {        // one command per line
        std::istringstream words(line);
        std::string cmd;
        if (!(words >> cmd)) continue;            // skip blank lines
        if (cmd == "quit") break;
        ++processed;
        if (!run_command(cmd, words)) ++errors;
    }
    std::println("{} commands, {} errors", processed, errors);
    return errors == 0 ? 0 : 1;
}
```

```stdin
help
c2f 100
f2c 98.6
c2k -300
km2mi 42.195
mi2km
foo 3

mi2km 1
quit
c2f 0
```

**Named constants.** `constexpr double km_per_mile = 1.609344;` gives the number a name and guarantees it is computed at compile time and never changes. A reader sees immediately what `1.609344` means, and it is defined once.

**Reading lines, then words.** Reading the input with `std::getline` one line at a time, and then splitting each line with a `std::istringstream` (a stream that reads from a string), is the robust pattern for command input. If a line is bad, only that line fails: a failed `args >> x` affects the little per-line stream, not `std::cin`, so there is no failed state to clear and no risk of an infinite loop. Blank lines are skipped by `continue`, and `quit` leaves the loop with `break`.

**One job per function.** Each conversion is a one-line function, easy to test on its own (exactly as the exercises did). `run_command` takes the command and the rest of the line, and returns whether it succeeded, so `main` can count errors without knowing anything about the commands. Passing `const std::string&` avoids copying the string (Module 5 explains references).

**Exit status.** `return errors == 0 ? 0 : 1;` follows the Unix convention, so a script can test whether the run was clean (`./convert < cmds.txt && echo ok`). With the sample input the program reports 3 errors and so ends with status 1, shown by ▶ Run. Notice that `c2f 0` after `quit` is never processed.

**Extensions.** Add more units (pressure, energy: eV, J, kcal/mol); accept the unit pair as two words (`convert 100 C F`) and look the conversion up in a table instead of an `if` chain (Module 14 shows `std::map`); print results with a configurable number of digits (`digits 6`); and write tests for every conversion in the style of the exercises.
:::
