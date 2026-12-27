## Study plan and how the course is weighted

The course runs to about **285 hours** and is deliberately **unequal**. Modern C++ is a large language, and what separates competent C++ from dangerous C++ is a handful of ideas used everywhere: **value semantics, object lifetime and RAII, move semantics, templates and the standard library, and correct concurrency**. Parts II, III and V carry the most weight; the capstones put all of it to work.

| Part | Modules | Level | Hours |
|---|---|---|---|
| I · Foundations | 01–06 | Beginner | 51 h |
| II · Core Modern C++ ★ | 07–13 | Intermediate | 60 h |
| III · The Standard Library ★ | 14–18 | Intermediate | 39 h |
| IV · Advanced Language | 19–22 | Advanced | 34 h |
| V · Concurrency and Systems ★ | 23–25 | Expert | 25 h |
| VI · Capstones and Practice | 26–29 | Expert | 42 h |
| VII · Going Further | 30–34 | Advanced | 34 h |

**Choose a pace**

| Pace | Daily time | Finishes in | Suggested rhythm |
|---|---|---|---|
| Steady | 1 h/day | about 8 months | one section a day, the module project at the weekend |
| Focused | 2 h/day | about 4 months | one module per 4 days |
| Intensive | 5 h/day | about 7 weeks | one module per 2 days, project included |

**The method that works**

1. **Predict, then run.** Before pressing ▶ Run, write down what you expect the program to print. Wrong predictions are where learning happens.
2. **Break things on purpose.** Read past the end of a vector, use an object after it's destroyed, overflow a signed integer, forget a `return`, and read what the compiler or the sanitizer says. Tick **🛡 Sanitizers** on any example to compile it with AddressSanitizer and UndefinedBehaviorSanitizer, which turn silent undefined behaviour into a precise report.
3. **Step through every 🧠 memory diagram** until the stack, the heap, object lifetimes, ownership and moves are second nature.
4. **Solve every auto-graded exercise** (one per concept): press ▶ Run tests until all pass (with the sanitizers on), then read the line-by-line walkthrough even if you passed.
5. **Quizzes are not optional.** Retry until you are correct *and* can explain why each wrong option is wrong.
6. **Build each module project yourself first.** Open the solution only to compare, then type it in and run it.
7. **Install a compiler too.** GCC and Clang are free on every platform (MSVC on Windows); from Module 21 on, build multi-file projects with CMake and run them under the sanitizers and a debugger.
8. **Spaced repetition:** once a week, do 20 questions in the [Practice Arena](arena.html), drawn from your review deck.

**Prerequisites:** none for Part I, though some programming experience helps. Parts IV–VI assume Parts I–III.

**About the code in this course.** Examples are **modern, standard C++23** (with C++26 features marked where they appear). They are compiled with `g++ -std=c++23 -Wall -Wextra -Wpedantic`, and every runnable example and exercise solution is also tested under AddressSanitizer and UndefinedBehaviorSanitizer. Every example is a single file.
