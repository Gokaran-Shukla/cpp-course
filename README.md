# C++ Mastery: modern C++ from first principles to expert practice

An interactive course in modern C++ (C++23, with C++26 previews), from a first program to concurrency, performance engineering and large capstone projects. Every example compiles and runs in the browser with GCC 14, every concept has a quiz and an auto-graded coding exercise, and every module ends with a substantial project with a line-by-line solution.

**Website:** https://gokaran-shukla.github.io/cpp-course/

## Built on twenty books

Every module ends with **Twenty books, one chapter**: what the books agree on about its topic, what each adds, and where they differ. The site's Book Map lists 221 chapters and links each to the sections that teach its main topics. The text, programs and exercises are original; nothing is copied from the books.

1. *The C++ Programming Language*, Bjarne Stroustrup (4th ed., 2013)
2. *Programming: Principles and Practice Using C++*, Bjarne Stroustrup (3rd ed., 2024)
3. *A Tour of C++*, Bjarne Stroustrup (3rd ed., 2022)
4. *C++ Primer*, Stanley B. Lippman, Josée Lajoie and Barbara E. Moo (5th ed., 2012)
5. *Effective C++*, Scott Meyers (3rd ed., 2005)
6. *Effective Modern C++*, Scott Meyers (2014)
7. *Effective STL*, Scott Meyers (2001)
8. *The C++ Standard Library*, Nicolai M. Josuttis (2nd ed., 2012)
9. *C++ Templates: The Complete Guide*, David Vandevoorde, Nicolai M. Josuttis and Douglas Gregor (2nd ed., 2017)
10. *C++ Concurrency in Action*, Anthony Williams (2nd ed., 2019)
11. *Exceptional C++*, Herb Sutter (1999)
12. *C++ Coding Standards: 101 Rules, Guidelines, and Best Practices*, Herb Sutter and Andrei Alexandrescu (2004)
13. *Modern C++ Design*, Andrei Alexandrescu (2001)
14. *Design Patterns: Elements of Reusable Object-Oriented Software*, Erich Gamma, Richard Helm, Ralph Johnson and John Vlissides (1994)
15. *C++ Software Design*, Klaus Iglberger (2022)
16. *Elements of Programming*, Alexander Stepanov and Paul McJones (2009)
17. *Large-Scale C++, Volume I: Process and Architecture*, John Lakos (2019)
18. *Optimized C++*, Kurt Guntheroth (2016)
19. *C++ Core Guidelines*, Bjarne Stroustrup and Herb Sutter, editors (online, kept up to date)
20. *Numerical Recipes: The Art of Scientific Computing*, William H. Press, Saul A. Teukolsky, William T. Vetterling and Brian P. Flannery (3rd ed., 2007)

## What makes it different

- **34 modules, about 285 hours**, weighted towards what separates safe, fast C++ from dangerous C++: value semantics, object lifetime and RAII, move semantics, templates and concepts, the standard library, undefined behaviour, performance and concurrency.
- **Compile and run every example in the browser** (GCC 14 through Compiler Explorer) with `-std=c++23 -Wall -Wextra -Wpedantic`: break the code on purpose and read the compiler's diagnostics. A **🛡 Sanitizers** switch adds AddressSanitizer and UndefinedBehaviorSanitizer (ThreadSanitizer for the data-race examples), turning silent undefined behaviour into precise reports with line numbers.
- **58 auto-graded exercises**, graded with the sanitizers on: write the code in the page, press ▶ Run tests, see which checks pass; then read the line-by-line solution. Progress is saved in the browser.
- **60 quizzes** (single and multiple answer) with explanations, a **Practice Arena** with spaced repetition, and **challenge questions** with full answers in every module.
- **9 step-by-step memory diagrams** (the call stack, pointers, vector growth, the small-string optimisation, `unique_ptr` and `shared_ptr` ownership, moves, the vtable) and **interactive widgets**: integer and floating-point bits, pointer arithmetic, struct padding, sorting, binary search, cache behaviour, Amdahl's law.
- **34 projects** with complete, explained solutions, from a number-theory explorer and automatic differentiation with dual numbers to a thread pool, a discrete-event simulation with coroutines, a linear-algebra library, an interpreter and a molecular-dynamics code.
- **Everything is tested.** A checker compiles and runs every runnable example under AddressSanitizer and UBSan (expected warnings, errors and exit codes included), and every exercise solution against its tests, and verifies that no starter code already passes.

## Syllabus


**Part I · Foundations**

| # | Module | Project | Time |
|---|---|---|---|
| 01 | [How C++ Works](https://gokaran-shukla.github.io/cpp-course/modules/01-how-cpp-works.html) | a unit-converter command interpreter that reads commands from standard input | 8 h |
| 02 | [Types, Values and Initialisation](https://gokaran-shukla.github.io/cpp-course/modules/02-types-values-initialisation.html) | a numeric-type explorer that prints the limits and bit patterns of every type and demonstrates where precision runs out | 9 h |
| 03 | [Control Flow and Functions](https://gokaran-shukla.github.io/cpp-course/modules/03-control-flow-and-functions.html) | a number-theory explorer (sieve of Eratosthenes, twin primes, Goldbach's conjecture and the longest Collatz chain) | 8 h |
| 04 | [Strings, Vectors and the Standard Library Basics](https://gokaran-shukla.github.io/cpp-course/modules/04-strings-vectors-standard-library.html) | a text-statistics tool (word counts, word lengths, letter histogram) | 8 h |
| 05 | [References, Pointers and Memory](https://gokaran-shukla.github.io/cpp-course/modules/05-references-pointers-memory.html) | a memory inspector that prints where objects live and dumps their bytes | 9 h |
| 06 | [Classes and Encapsulation](https://gokaran-shukla.github.io/cpp-course/modules/06-classes-and-encapsulation.html) | a Polynomial class (Horner evaluation, arithmetic, derivative, integral, Newton root finding) | 9 h |

**Part II · Core Modern C++**

| # | Module | Project | Time |
|---|---|---|---|
| 07 | [RAII and Resource Management](https://gokaran-shukla.github.io/cpp-course/modules/07-raii-and-smart-pointers.html) | a binary search tree built on unique_ptr, leak-free by construction | 9 h |
| 08 | [Copy and Move Semantics](https://gokaran-shukla.github.io/cpp-course/modules/08-copy-and-move-semantics.html) | your own dynamic array class with growth, the rule of five, the strong exception guarantee and instrumentation that counts copies and moves | 9 h |
| 09 | [Operator Overloading and Value Types](https://gokaran-shukla.github.io/cpp-course/modules/09-operator-overloading-value-types.html) | forward-mode automatic differentiation with dual numbers, used for derivatives, Newton's method and gradients | 8 h |
| 10 | [Inheritance and Polymorphism](https://gokaran-shukla.github.io/cpp-course/modules/10-inheritance-and-polymorphism.html) | a symbolic expression tree with evaluation, printing, symbolic differentiation and simplification | 9 h |
| 11 | [Templates](https://gokaran-shukla.github.io/cpp-course/modules/11-templates.html) | a compile-time-dimensioned matrix library whose sizes are checked by the type system, generic over the scalar type | 10 h |
| 12 | [Concepts](https://gokaran-shukla.github.io/cpp-course/modules/12-concepts.html) | a generic ODE solver library (RK4 and adaptive RK45) constrained by a VectorSpace concept, used with double, std::array states, a Vec3 type and dual numbers | 7 h |
| 13 | [Error Handling](https://gokaran-shukla.github.io/cpp-course/modules/13-error-handling.html) | a robust CSV data loader that reports every bad line with its line number and summarises the good data | 8 h |

**Part III · The Standard Library**

| # | Module | Project | Time |
|---|---|---|---|
| 14 | [Containers](https://gokaran-shukla.github.io/cpp-course/modules/14-containers.html) | graph algorithms (BFS on a maze, Dijkstra with a priority queue, union-find for connected components) | 9 h |
| 15 | [Iterators and Algorithms](https://gokaran-shukla.github.io/cpp-course/modules/15-iterators-and-algorithms.html) | a generic sorting library (insertion sort, merge sort, introsort, heapsort) on random-access iterators, benchmarked against std::sort by counting comparisons | 9 h |
| 16 | [Ranges and Views](https://gokaran-shukla.github.io/cpp-course/modules/16-ranges-and-views.html) | a sensor-data analysis pipeline written almost entirely with views | 7 h |
| 17 | [Lambdas and Functional Programming](https://gokaran-shukla.github.io/cpp-course/modules/17-lambdas-and-functional-programming.html) | a functional numerical toolkit where derivatives, integrals, root finders and function composition are all higher-order functions | 7 h |
| 18 | [Text, Formatting, Files and Time](https://gokaran-shukla.github.io/cpp-course/modules/18-text-formatting-io-chrono.html) | a data-file toolkit that writes measurements to CSV and to a binary checkpoint with a checksum, reads both back, verifies them, and writes a formatted report | 7 h |

**Part IV · Advanced Language**

| # | Module | Project | Time |
|---|---|---|---|
| 19 | [Compile-Time Programming](https://gokaran-shukla.github.io/cpp-course/modules/19-compile-time-programming.html) | a compile-time dimensional-analysis library in which adding metres to seconds doesn't compile and physics formulas are checked by the type system | 8 h |
| 20 | [Object Lifetime, Undefined Behaviour and Sanitizers](https://gokaran-shukla.github.io/cpp-course/modules/20-memory-model-and-undefined-behaviour.html) | an arena allocator with correct alignment, placement construction, reverse-order destruction and AddressSanitizer poisoning that catches overflows into unused memory | 9 h |
| 21 | [Build Systems, Modules and Tooling](https://gokaran-shukla.github.io/cpp-course/modules/21-build-systems-modules-tooling.html) | a self-registering unit-test framework (in the style of doctest and Catch2), plus the complete CMake layout of a library, an application and its tests | 8 h |
| 22 | [Performance](https://gokaran-shukla.github.io/cpp-course/modules/22-performance.html) | optimising dense matrix multiplication step by step, from a naive triple loop to a cache-blocked, register-blocked kernel several times faster | 9 h |

**Part V · Concurrency and Systems**

| # | Module | Project | Time |
|---|---|---|---|
| 23 | [Concurrency](https://gokaran-shukla.github.io/cpp-course/modules/23-concurrency.html) | a thread pool with futures, used for a parallel Monte Carlo simulation and a parallel reduction | 10 h |
| 24 | [Parallel Algorithms and Coroutines](https://gokaran-shukla.github.io/cpp-course/modules/24-parallel-algorithms-and-coroutines.html) | a discrete-event simulation engine in which each simulated process is a coroutine that waits for simulated time to pass, in the style of SimPy | 8 h |
| 25 | [Interfacing with C, Fortran and Python](https://gokaran-shukla.github.io/cpp-course/modules/25-interfacing-with-c-and-python.html) | a statistics library with a C++ core, a stable C API with error codes, and Python bindings, plus a test client that drives the C API | 7 h |

**Part VI · Capstones and Practice**

| # | Module | Project | Time |
|---|---|---|---|
| 26 | [Capstone: A Numerical Linear Algebra Library](https://gokaran-shukla.github.io/cpp-course/modules/26-capstone-numerics-library.html) | the library itself, applied to polynomial fitting, a 2-D Poisson equation solved with sparse conjugate gradients, and the normal modes of a vibrating chain | 12 h |
| 27 | [Capstone: An Interpreter for a Small Language](https://gokaran-shukla.github.io/cpp-course/modules/27-capstone-interpreter.html) | an interpreter for a small expression language with variables, arithmetic, comparisons, conditionals, functions and recursion, with friendly error messages | 10 h |
| 28 | [Capstone: A Molecular Dynamics Simulation](https://gokaran-shukla.github.io/cpp-course/modules/28-capstone-physics-simulation.html) | a Lennard-Jones liquid simulator with cell lists, energy diagnostics and g(r), compared against the O(N²) reference | 11 h |
| 29 | [C++ in Practice](https://gokaran-shukla.github.io/cpp-course/modules/29-cpp-in-practice.html) | modernising a legacy C-style program into idiomatic, tested C++23 | 9 h |
| 30 | [Design Patterns in Modern C++](https://gokaran-shukla.github.io/cpp-course/modules/30-design-patterns.html) | a type-erased scene of drawings | 8 h |
| 31 | [Template Techniques in Depth](https://gokaran-shukla.github.io/cpp-course/modules/31-advanced-template-techniques.html) | formulas in one loop with expression templates | 7 h |
| 32 | [Library Corners: Regex, Bitset, Allocators and Random Numbers](https://gokaran-shukla.github.io/cpp-course/modules/32-library-corners.html) | a log analyser | 6 h |
| 33 | [The Algebra of Algorithms](https://gokaran-shukla.github.io/cpp-course/modules/33-algebra-of-algorithms.html) | linear recurrences a billion steps ahead | 6 h |
| 34 | [Concurrent Data Structures](https://gokaran-shukla.github.io/cpp-course/modules/34-concurrent-data-structures.html) | a bounded queue with orderly shutdown | 7 h |

## How to use it

1. Open the website and start with [Module 1](https://gokaran-shukla.github.io/cpp-course/modules/01-how-cpp-works.html), or jump to any module: each lists its prerequisites in the study plan.
2. Run every example, predict its output first, and modify it. Tick **🛡 Sanitizers** whenever something behaves strangely.
3. Solve each exercise until all its tests pass, then read the solution.
4. Build each module's project yourself before opening the solution.
5. Install GCC 14+ or Clang 18+ locally, and from Module 21 on, build multi-file projects with CMake.

## Repository layout

| Path | Contents |
|---|---|
| `content/` | the course source: one Markdown file per module, the study plan and the cheat sheet |
| `tools/build.py` | generates the static website in `docs/` |
| `tools/check.py` | compiles and runs every example and exercise locally with `g++-14` and the sanitizers |
| `assets/` | the in-browser runner, widgets, memory-diagram player, test harness and styles |
| `docs/` | the generated website served by GitHub Pages |

Rebuild and check everything with:

```bash
python3 tools/build.py
python3 tools/check.py            # or a subset: python3 tools/check.py "07-*"
```

## Author

**Gokaran Shukla** · https://gokaran-shukla.github.io

## Licence

See [LICENSE](LICENSE).
