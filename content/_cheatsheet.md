# Cheat sheet

The essentials of the whole course on one page. Each section links back to its module.

## Compiling ([Module 1](modules/01-how-cpp-works.html), [Module 20](modules/20-memory-model-and-undefined-behaviour.html), [Module 21](modules/21-build-systems-modules-tooling.html), [Module 22](modules/22-performance.html))

| Purpose | Command |
|---|---|
| development (use always while learning) | `g++ -std=c++23 -Wall -Wextra -Wpedantic -g -fsanitize=address,undefined main.cpp -o main` |
| data races | `-fsanitize=thread` (not together with `address`) |
| extra warnings | `-Wconversion -Wshadow -Werror` |
| hardened standard library | `-D_GLIBCXX_ASSERTIONS` (GCC) |
| optimised build | `g++ -std=c++23 -O2 -DNDEBUG main.cpp` (add `-march=native`, `-flto`) |
| parallel algorithms with GCC | link with `-ltbb` |
| threads | `-pthread` |
| separate compilation | `g++ -c a.cpp && g++ -c b.cpp && g++ a.o b.o -o app` |
| CMake | `cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build build && ctest --test-dir build` |

## Program skeleton ([Module 1](modules/01-how-cpp-works.html), [Module 3](modules/03-control-flow-and-functions.html))

```cpp norun
#include <print>
#include <string>
#include <vector>

namespace app {
    struct Result { double mean; double max; };                 // return several values as a struct

    Result analyse(const std::vector<double>& v);              // declaration (in a header)
}

int main() {
    std::vector<double> data{1.5, 2.5, 4.0};
    auto [mean, max] = app::analyse(data);                      // structured bindings
    std::println("mean {:.3f}, max {}", mean, max);
}
```

## Types and initialisation ([Module 2](modules/02-types-values-initialisation.html))

| Type | Notes |
|---|---|
| `int`, `long long`, `std::int64_t`, `std::size_t` | signed overflow is UB; unsigned wraps; avoid mixing signed and unsigned |
| `double` (≈16 digits), `float` (≈7) | never compare with `==`; `std::numeric_limits<double>::epsilon()` |
| `bool`, `char`, `std::byte` | `unsigned char`/`std::byte` for raw bytes |
| `auto x = expr;` | type deduced from the initialiser |
| `T x{};` / `T x{v};` | brace init: zero-initialises, forbids narrowing |
| `const` / `constexpr` / `consteval` / `constinit` | read-only / compile-time value / compile-time-only function / static init |
| `enum class E : std::uint8_t { a, b };` | scoped, no implicit conversion |
| `static_cast<T>(x)` | explicit conversion (avoid C casts) |

## Strings, vectors and views ([Module 4](modules/04-strings-vectors-standard-library.html), [Module 5](modules/05-references-pointers-memory.html))

| Operation | Code |
|---|---|
| build text | `std::format("{:>8.3f}", x)`, `s += "…"`, `std::to_string(n)` |
| search and slice | `s.find("x")` (check `npos`), `s.substr(pos, len)`, `s.starts_with("…")`, `s.contains('x')` |
| parse numbers | `std::from_chars(p, end, value)` (fast, no exceptions), `std::stod(s)` |
| read-only text parameter | `std::string_view` |
| read-only array parameter | `std::span<const T>` |
| grow a vector | `v.reserve(n); v.push_back(x); v.emplace_back(args…);` |
| checked access | `v.at(i)` (throws) vs `v[i]` (unchecked) |
| remove elements | `std::erase_if(v, pred);` |
| fixed size, no heap | `std::array<T, N>` |

## Functions and parameters ([Module 3](modules/03-control-flow-and-functions.html), [Module 8](modules/08-copy-and-move-semantics.html))

| You want to… | Parameter |
|---|---|
| read a cheap value | `T` |
| read a large object | `const T&` (or `std::string_view` / `std::span<const T>`) |
| modify the caller's object | `T&` |
| store your own copy (sink) | `T` by value, then `std::move` into the member |
| accept any callable, no overhead | `std::invocable<Args…> auto f` or a template |
| store callables of different types | `std::function<R(Args…)>` / `std::move_only_function` |

Return by value (copy elision makes it free); `[[nodiscard]]` for results that must be used; `std::optional<T>` for "maybe nothing", `std::expected<T, E>` for "value or error".

## Classes ([Module 6](modules/06-classes-and-encapsulation.html), [Module 9](modules/09-operator-overloading-value-types.html), [Module 10](modules/10-inheritance-and-polymorphism.html))

```cpp norun
class Account {
public:
    explicit Account(std::string owner, double balance = 0.0)        // explicit: no implicit conversions
        : owner_(std::move(owner)), balance_(balance) {                // member initialiser list
        if (balance_ < 0) throw std::invalid_argument("negative balance");   // establish the invariant
    }
    double balance() const { return balance_; }                       // const member function
    Account& operator+=(double x) { balance_ += x; return *this; }
    friend auto operator<=>(const Account&, const Account&) = default;
private:
    std::string owner_;
    double balance_ = 0.0;
};

class Shape {                                                          // polymorphic interface
public:
    virtual ~Shape() = default;                                         // always virtual in a polymorphic base
    virtual double area() const = 0;
};
class Circle final : public Shape {
public:
    explicit Circle(double r) : r_(r) {}
    double area() const override { return 3.14159265 * r_ * r_; }      // always write override
private:
    double r_;
};
```

## Ownership and RAII ([Module 7](modules/07-raii-and-smart-pointers.html), [Module 8](modules/08-copy-and-move-semantics.html))

| Situation | Use |
|---|---|
| a single owned object on the heap | `auto p = std::make_unique<T>(args…);` (move-only) |
| shared ownership | `auto p = std::make_shared<T>(args…);`, back-references with `std::weak_ptr` |
| observe without owning | `T&` (never null) or `T*` (nullable) |
| C handle | `std::unique_ptr<FILE, Closer>` with a custom deleter |
| class with only well-behaved members | rule of zero: no destructor, no copy/move |
| class managing a raw resource | rule of five; moves `noexcept` |
| transfer ownership | `std::move(p)` (a cast; the source is left valid but unspecified) |

## Templates and concepts ([Module 11](modules/11-templates.html), [Module 12](modules/12-concepts.html), [Module 19](modules/19-compile-time-programming.html))

```cpp norun
template <typename T, std::size_t N>                         // type and value parameters
class RingBuffer { std::array<T, N> data_{}; /* … */ };

template <std::floating_point T>                             // constrained template
T average(const T& a, const T& b) { return (a + b) / 2; }

template <typename T>
concept Shape = requires(const T& s) { { s.area() } -> std::convertible_to<double>; };

double total(const std::vector<Circle>& v) requires Shape<Circle>;   // requires clause

template <typename... Ts> auto sum(const Ts&... xs) { return (xs + ... + 0); }   // fold expression

template <typename T, typename... Args>                      // perfect forwarding
std::unique_ptr<T> make(Args&&... args) { return std::make_unique<T>(std::forward<Args>(args)...); }

if constexpr (std::is_integral_v<T>) { /* compiled only for integers */ }
static_assert(sizeof(int) == 4);
```

## Containers ([Module 14](modules/14-containers.html))

| Need | Container | Key operations |
|---|---|---|
| default sequence | `std::vector` | `push_back`, `[]`, `reserve`, contiguous |
| both ends | `std::deque` | `push_front`, `push_back` |
| sorted keys | `std::map` / `std::set` | `find`, `contains`, `lower_bound`, `try_emplace`; `[]` inserts! |
| fast lookup | `std::unordered_map` / `unordered_set` | average O(1); specialise `std::hash<T>` |
| largest first | `std::priority_queue` | `push`, `top`, `pop`; `std::greater<>` for smallest first |
| stable iterators, splicing | `std::list` | `splice`, `insert` at an iterator |

## Algorithms and ranges ([Module 15](modules/15-iterators-and-algorithms.html), [Module 16](modules/16-ranges-and-views.html))

```cpp norun
std::ranges::sort(v);                                  std::ranges::sort(people, {}, &Person::age);   // projection
auto it = std::ranges::find(v, x);                     auto n = std::ranges::count_if(v, pred);
std::ranges::nth_element(v, v.begin() + k);            std::ranges::partial_sort(v, v.begin() + k);
auto lo = std::ranges::lower_bound(sorted, x);         // binary search on sorted data
double s = std::accumulate(v.begin(), v.end(), 0.0);   // note 0.0, not 0
double d = std::transform_reduce(a.begin(), a.end(), b.begin(), 0.0);   // dot product
v.erase(std::unique(v.begin(), v.end()), v.end());     // after sorting: remove duplicates

auto evens_squared = v | std::views::filter([](int x) { return x % 2 == 0; })
                       | std::views::transform([](int x) { return x * x; })
                       | std::views::take(10);         // lazy
auto stored = evens_squared | std::ranges::to<std::vector>();
for (auto [i, x] : v | std::views::enumerate) {}       // also zip, slide, chunk, chunk_by, pairwise, join, split
```

## Lambdas ([Module 17](modules/17-lambdas-and-functional-programming.html))

| Capture | Meaning |
|---|---|
| `[x]`, `[=]` | copy (safe when the lambda outlives the scope) |
| `[&x]`, `[&]` | reference (only for lambdas used immediately) |
| `[v = std::move(v)]` | init-capture: move in, rename |
| `[this]` / `[*this]` | the object pointer / a copy of the object |
| `mutable` | allows modifying by-value captures |
| `[](auto x)`, `[]<typename T>(T x)` | generic / template lambda |
| `[](this auto self, int n) { … self(n - 1) … }` | recursive lambda (C++23) |

## Errors ([Module 13](modules/13-error-handling.html))

```cpp norun
throw std::invalid_argument("bad input");                     // rare failures, or in constructors
try { f(); } catch (const std::exception& e) { std::println("{}", e.what()); }   // catch by const&

std::expected<double, Error> parse(std::string_view s);        // expected failures, close to the caller
if (auto r = parse(s)) use(*r); else report(r.error());
auto r2 = parse(s).and_then(validate).transform(scale);         // monadic chaining

std::optional<std::size_t> find_index(…);                       // "maybe nothing"
assert(i < n && "precondition");                               // programming errors (debug builds)
```

Guarantees: no-throw (`noexcept`: destructors, moves, swap), strong (commit or roll back), basic (no leaks, invariants hold).

## Concurrency ([Module 23](modules/23-concurrency.html), [Module 24](modules/24-parallel-algorithms-and-coroutines.html))

```cpp norun
std::jthread t([](std::stop_token st) { while (!st.stop_requested()) work(); });   // joins automatically
std::mutex m;  { std::lock_guard lock(m); shared += 1; }                            // RAII lock
std::scoped_lock lock(a.m, b.m);                                                    // several mutexes, no deadlock
std::condition_variable cv;  cv.wait(lock, [&] { return ready; });                  // always with a predicate
std::atomic<long> counter{0};  counter.fetch_add(1, std::memory_order_relaxed);
auto fut = std::async(std::launch::async, compute, x);  double r = fut.get();
auto sum = std::reduce(std::execution::par, v.begin(), v.end(), 0.0);              // parallel algorithm
std::generator<int> naturals() { for (int i = 0;; ++i) co_yield i; }                // coroutine generator
```

Rules: no data races (share nothing, or lock, or use atomics); per-thread accumulators merged at the end; `alignas(64)` against false sharing; test with ThreadSanitizer.

## Text, files and time ([Module 18](modules/18-text-formatting-io-chrono.html))

| Task | Code |
|---|---|
| format spec | `{:<10}` left, `{:>8.3f}` right, 3 decimals, `{:+e}`, `{:#x}`, `{:08d}`, `{:{}.{}f}` dynamic |
| write a file | `std::ofstream out("f.txt"); std::println(out, "{}", x);` |
| read lines | `while (std::getline(in, line)) { … }` |
| filesystem | `std::filesystem::path p = dir / "f.txt"; fs::exists(p); fs::file_size(p);` |
| timing | `auto t0 = std::chrono::steady_clock::now(); … duration<double, std::milli>(now() - t0).count()` |
| dates | `using namespace std::chrono; auto d = 2026y / March / 14; sys_days{d} - sys_days{other}` |

## Undefined behaviour checklist ([Module 20](modules/20-memory-model-and-undefined-behaviour.html))

Out-of-bounds access · use after free / after return / after scope · dangling references, views and iterators · uninitialised reads · signed overflow · shifts ≥ width · integer division by zero · null dereference · data races · strict-aliasing violations (use `std::bit_cast` or `memcpy`) · misaligned access · modifying a `const` object · exceptions escaping `noexcept` or destructors.

## Performance ([Module 22](modules/22-performance.html))

Measure optimised builds, use the results (or `DoNotOptimize`), repeat and take the minimum · choose the right algorithm first · access memory sequentially; struct of arrays for hot loops · `reserve` and reuse buffers · several accumulators for floating-point sums · `__restrict` / no aliasing helps vectorisation · avoid virtual calls and `std::function` in inner loops · profile with `perf`.
