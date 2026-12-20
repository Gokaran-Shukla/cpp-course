---
title: Containers
part: Part III · The Standard Library
focus: ★★★ Core
time: 9 h
summary: The standard containers and how to choose between them. Sequence containers (vector, deque, list, forward_list, array) and what their memory layouts mean for speed (with a cache simulator); ordered associative containers (set, map, multiset, multimap) as balanced trees, and their API in depth (insert, emplace, try_emplace, insert_or_assign, the operator[] trap, find, contains, lower_bound, erase, node extraction); unordered containers as hash tables, hashing your own types, load factor and rehashing; container adaptors (stack, queue, priority_queue); views over contiguous data (span, mdspan); a decision guide and complexity table. Project: graph algorithms (BFS on a maze, Dijkstra with a priority queue, union-find for connected components).
---

The standard library offers a dozen containers. They differ in how they store elements, which operations are fast, and when pointers and iterators to elements stay valid. The default choice is almost always **`std::vector`**, and the most common performance mistake in C++ is choosing a linked list or a tree when a vector would do. This module explains what each container really is in memory, so that you can choose with confidence.

## 14.1 Sequence containers

| Container | Layout | Fast operations | Notes |
|---|---|---|---|
| `std::vector<T>` | one contiguous array, grows geometrically | index, push/pop at the back, iteration | the default |
| `std::array<T, N>` | contiguous, fixed size, inside the object | index, iteration | no heap at all |
| `std::deque<T>` | a sequence of fixed-size blocks plus an index of blocks | push/pop at **both** ends, index | elements never move on push at the ends |
| `std::list<T>` | doubly linked nodes, one heap allocation each | insert/erase anywhere *given an iterator*, splice | iterators stay valid; slow to traverse |
| `std::forward_list<T>` | singly linked nodes | insert/erase after a position | minimal per-node overhead |

```cpp
#include <deque>
#include <list>
#include <print>
#include <vector>

int main() {
    std::deque<int> d{3, 4};
    d.push_front(2);
    d.push_front(1);                       // cheap at the front, unlike vector
    d.push_back(5);
    for (int x : d) std::print("{} ", x);
    std::println("| d[2] = {}", d[2]);

    std::list<int> l{1, 2, 4, 5};
    auto it = l.begin();
    std::advance(it, 2);                   // walking to a position is O(n)
    l.insert(it, 3);                       // inserting there is O(1); 'it' still points to 4
    l.remove_if([](int x) { return x % 2 == 0; });
    for (int x : l) std::print("{} ", x);
    std::println("");

    std::list<int> other{100, 200};
    l.splice(l.end(), other);              // move nodes from another list: O(1), no copies
    std::println("l has {} elements, other has {}", l.size(), other.size());
}
```

### Memory layout is performance

Modern processors are fast at arithmetic and slow at fetching data from memory: a cache miss costs ~100 cycles. Data is fetched in **cache lines** of 64 bytes, and the hardware **prefetcher** streams sequential data ahead of use. Contiguous storage (vector, array) uses every byte of every line and lets the prefetcher work; node-based containers (list, map, set) scatter elements over the heap, so traversing them is a chain of cache misses. Watch the effect of access order in the simulator:

:::widget cachesim rows=8 cols=16
:::

```cpp fast
#include <chrono>
#include <list>
#include <numeric>
#include <print>
#include <random>
#include <vector>

template <typename C>
double time_sum(const C& c, long long& result) {
    auto t0 = std::chrono::steady_clock::now();
    result = std::accumulate(c.begin(), c.end(), 0LL);
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

int main() {
    constexpr int n = 2'000'000;
    std::vector<int> v(n);
    std::iota(v.begin(), v.end(), 0);
    std::list<int> l;
    std::mt19937 rng(42);
    std::vector<int> shuffled = v;
    std::shuffle(shuffled.begin(), shuffled.end(), rng);
    for (int x : shuffled) l.push_back(x);           // nodes allocated in a scattered way over time

    long long r1, r2;
    double tv = time_sum(v, r1), tl = time_sum(l, r2);
    std::println("sum vector: {:.2f} ms, sum list: {:.2f} ms ({}x slower), same sum: {}",
                 tv, tl, static_cast<int>(tl / tv), r1 == r2);
}
```

The list is typically 5–50× slower to traverse, depending on how scattered its nodes are, and each element also costs two pointers plus allocator overhead (about 24 extra bytes for an `int`). Even "insert in the middle", the textbook case for lists, is usually faster with a vector for up to many thousands of elements, because *finding* the position dominates and shifting contiguous memory is very fast. Use `std::list` when you really need its guarantees: stable iterators across insertions and erasures, or O(1) splicing of large ranges.

## 14.2 Ordered associative containers: set and map

**`std::set<K>`** keeps unique keys **sorted**; **`std::map<K, V>`** maps unique sorted keys to values. Both are **balanced binary search trees** (red-black trees in all major implementations): lookup, insertion and erasure take O(log n), iteration visits keys in order, and elements never move (pointers and iterators stay valid until the element is erased). `multiset` and `multimap` allow duplicate keys.

```cpp
#include <map>
#include <print>
#include <set>
#include <string>

int main() {
    std::map<std::string, double> mass;                    // element symbol -> atomic mass
    mass["H"] = 1.008;                                    // operator[]: insert or assign
    mass.insert({"He", 4.0026});                          // insert: does nothing if the key exists
    mass.emplace("Li", 6.94);
    mass.try_emplace("C", 12.011);                        // constructs the value only if the key is new
    mass.insert_or_assign("O", 15.999);

    for (const auto& [symbol, m] : mass) std::print("{}={} ", symbol, m);   // sorted by key
    std::println("");

    if (auto it = mass.find("C"); it != mass.end()) std::println("carbon: {}", it->second);
    std::println("contains N? {}", mass.contains("N"));    // C++20

    std::set<int> primes{2, 3, 5, 7, 11, 13, 17, 19, 23};
    auto lo = primes.lower_bound(10);                      // first element >= 10
    auto hi = primes.upper_bound(20);                      // first element > 20
    std::print("primes in [10, 20]:");
    for (auto it = lo; it != hi; ++it) std::print(" {}", *it);
    std::println("");
    auto [pos, inserted] = primes.insert(7);               // insert returns (iterator, bool)
    std::println("7 inserted again? {}", inserted);
}
```

### The operator[] trap

`m[key]` **inserts** a default-constructed value if the key is missing, then returns a reference to it. That's convenient for counting (`++count[word]`), but it means:

- it can't be used on a `const map` (it may modify);
- a mere lookup `if (m[k] == 0)` silently adds `k` to the map;
- it requires the value type to be default-constructible.

For lookups, use `find`, `contains` or `at` (which throws `std::out_of_range` if missing).

```cpp
#include <map>
#include <print>
#include <string>

int main() {
    std::map<std::string, int> stock{{"apples", 5}};
    if (stock["pears"] == 0) std::println("no pears");    // oops: inserts "pears" -> 0
    std::println("map now has {} entries", stock.size());

    const auto& cstock = stock;
    // cstock["apples"];                                  // error: operator[] isn't const
    std::println("apples: {}", cstock.at("apples"));
    if (auto it = cstock.find("kiwis"); it == cstock.end()) std::println("no kiwis (and nothing inserted)");
}
```

### Custom ordering and transparent lookup

The ordering is a template parameter (default `std::less<K>`). Supply your own comparator for other orders; use `std::less<>` (a *transparent* comparator) to look up a `std::map<std::string, …>` with a `std::string_view` or string literal without creating a temporary `std::string`:

```cpp
#include <functional>
#include <map>
#include <print>
#include <set>
#include <string>
#include <string_view>

struct ByLength {
    bool operator()(const std::string& a, const std::string& b) const {
        return a.size() != b.size() ? a.size() < b.size() : a < b;     // must be a strict weak ordering
    }
};

int main() {
    std::set<std::string, ByLength> words{"banana", "fig", "apple", "kiwi", "date"};
    for (const auto& w : words) std::print("{} ", w);
    std::println("");

    std::map<std::string, int, std::less<>> ids{{"alpha", 1}, {"beta", 2}};
    std::string_view key = "beta";
    std::println("beta -> {}", ids.find(key)->second);             // no std::string constructed
}
```

### Node handles

C++17 can move a node out of one map and into another, or change a key, without reallocating the element:

```cpp
#include <map>
#include <print>
#include <string>

int main() {
    std::map<int, std::string> queue{{1, "build"}, {2, "test"}, {3, "deploy"}};
    std::map<int, std::string> done;
    auto node = queue.extract(1);           // detach the node: no copy, no deallocation
    node.key() = 100;                       // keys are normally const; a detached node's key can change
    done.insert(std::move(node));
    std::println("queue {} items, done[100] = {}", queue.size(), done.at(100));
}
```

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] `std::map` iterates over its elements in increasing key order
- [ ] Looking up a missing key with `m[k]` leaves the map unchanged
- [x] Inserting into a `std::map` doesn't invalidate iterators to other elements
- [x] `std::set::lower_bound(x)` returns the first element not less than `x`, in O(log n)
- [ ] `std::list` is usually faster than `std::vector` for iterating over a million elements
> Trees keep keys sorted, and their nodes never move, so insertions don't invalidate other iterators. `operator[]` inserts a default value for a missing key. `lower_bound` searches the tree. Iterating a list chases scattered pointers, which is far slower than streaming through contiguous memory.
:::

## 14.3 Unordered containers: hash tables

**`std::unordered_map<K, V>`** and **`std::unordered_set<K>`** are **hash tables**: an array of buckets, each holding the elements whose key's hash falls into it. Lookup, insertion and erasure take **O(1) on average**, but iteration order is unspecified, and a bad hash function (or an adversary) can degrade them to O(n). The API mirrors `map`/`set`.

```cpp
#include <print>
#include <string>
#include <unordered_map>

int main() {
    std::unordered_map<std::string, int> freq;
    for (std::string w : {"the", "cat", "sat", "on", "the", "mat", "the", "end"}) ++freq[w];
    std::println("'the' appears {} times; {} distinct words", freq["the"], freq.size());
    std::println("buckets {}, load factor {:.2f}", freq.bucket_count(), freq.load_factor());
    freq.reserve(1000);                                 // pre-size the bucket array: no rehashing later
    std::println("after reserve: buckets {}", freq.bucket_count());
}
```

When the **load factor** (elements per bucket) exceeds `max_load_factor()` (1.0 by default), the table **rehashes** into more buckets, which invalidates iterators (but not references to elements). The standard's node-based design (each element in its own heap node, to keep references stable) makes `std::unordered_map` slower than open-addressing tables such as `absl::flat_hash_map` or `boost::unordered_flat_map`, which are worth knowing for hot paths.

### Hashing your own types

To use your type as a key, provide equality and a hash, typically by specialising `std::hash`:

```cpp
#include <cstddef>
#include <functional>
#include <print>
#include <unordered_map>
#include <unordered_set>

struct Cell {
    int i, j;
    bool operator==(const Cell&) const = default;
};

template <>
struct std::hash<Cell> {
    std::size_t operator()(const Cell& c) const noexcept {
        std::size_t h1 = std::hash<int>{}(c.i), h2 = std::hash<int>{}(c.j);
        return h1 ^ (h2 + 0x9e3779b97f4a7c15ULL + (h1 << 6) + (h1 >> 2));   // boost::hash_combine
    }
};

int main() {
    std::unordered_set<Cell> alive{{0, 1}, {1, 2}, {2, 0}, {2, 1}, {2, 2}};   // a glider
    std::unordered_map<Cell, int> neighbours;
    for (const Cell& c : alive)
        for (int di = -1; di <= 1; ++di)
            for (int dj = -1; dj <= 1; ++dj)
                if (di || dj) ++neighbours[{c.i + di, c.j + dj}];
    int born = 0;
    for (const auto& [cell, n] : neighbours) if (n == 3 && !alive.contains(cell)) ++born;
    std::println("{} cells are born in the next Game of Life generation", born);
}
```

Combining hashes with plain XOR (`h1 ^ h2`) is a classic mistake: it maps (1, 2) and (2, 1) to the same value and every (k, k) to 0. The mixing formula above (from Boost) avoids that.

### map or unordered_map?

Use `unordered_map` when you only need lookup by key and don't care about order; use `map` when you need sorted iteration, range queries (`lower_bound`), or guaranteed O(log n) worst case. For small maps (tens of elements), a sorted `std::vector<std::pair<K, V>>` with binary search often beats both; C++23's `std::flat_map` packages exactly that (available from GCC 15).

## 14.4 Container adaptors

`std::stack`, `std::queue` and `std::priority_queue` wrap another container (by default `deque`, `deque` and `vector`) to offer a restricted interface:

```cpp
#include <functional>
#include <print>
#include <queue>
#include <stack>
#include <string>
#include <vector>

int main() {
    std::stack<int> s;                      // LIFO
    for (int i = 1; i <= 3; ++i) s.push(i);
    std::print("stack pops:");
    while (!s.empty()) { std::print(" {}", s.top()); s.pop(); }
    std::println("");

    std::queue<std::string> q;              // FIFO
    q.push("first"); q.push("second");
    std::println("queue front: {}", q.front());

    // a binary heap: top() is always the largest element (by default)
    std::priority_queue<int> maxheap;
    for (int x : {5, 1, 8, 3, 9, 2}) maxheap.push(x);
    std::print("max-heap pops:");
    while (!maxheap.empty()) { std::print(" {}", maxheap.top()); maxheap.pop(); }
    std::println("");

    // smallest first: (time, event) pairs ordered by time
    using Event = std::pair<double, std::string>;
    std::priority_queue<Event, std::vector<Event>, std::greater<>> events;
    events.push({2.5, "collision"});
    events.push({0.7, "emission"});
    events.push({1.1, "decay"});
    while (!events.empty()) {
        auto [t, what] = events.top();
        std::println("t = {}: {}", t, what);
        events.pop();
    }
}
```

A `priority_queue` is a **binary heap** stored in a vector: `push` and `pop` are O(log n), `top` is O(1). It is the core of event-driven simulations, Dijkstra's algorithm and scheduling. (`pop()` returns nothing: read `top()` first.)

## 14.5 Views: span and mdspan

`std::span<T>` (Module 5) is a non-owning view of contiguous elements. Its multi-dimensional counterpart, **`std::mdspan`** (C++23, in GCC 15 and Clang 18 with libc++), views a flat buffer as a matrix or tensor with a chosen layout:

```cpp norun
#include <mdspan>
#include <vector>

std::vector<double> buf(3 * 4);
std::mdspan m(buf.data(), 3, 4);              // a 3x4 row-major view, no copy
for (std::size_t i = 0; i < m.extent(0); ++i)
    for (std::size_t j = 0; j < m.extent(1); ++j)
        m[i, j] = 10.0 * i + j;
std::mdspan<double, std::extents<std::size_t, 3, 4>, std::layout_left> col_major(buf.data());  // Fortran order
```

Until your compiler ships it, the reference implementation (github.com/kokkos/mdspan) works with C++17, and the flat-vector-plus-`i * cols + j` pattern from Module 4 does the same job.

## 14.6 Choosing a container

| Need | Choose |
|---|---|
| a sequence, mostly appended to and iterated | `std::vector` |
| a fixed small number of elements | `std::array` |
| push/pop at both ends (a queue) | `std::deque` (or a ring buffer) |
| lookup by key, order irrelevant | `std::unordered_map` / `unordered_set` |
| lookup by key with sorted iteration or range queries | `std::map` / `std::set` |
| the largest/smallest element repeatedly | `std::priority_queue` |
| stable addresses while inserting/erasing in the middle, splicing | `std::list` |
| a small, rarely modified dictionary | sorted `std::vector` (or `std::flat_map`) |

| Operation | vector | deque | list | set/map | unordered_* |
|---|---|---|---|---|---|
| access by index | O(1) | O(1) | — | — | — |
| find by value/key | O(n) (O(log n) if sorted) | O(n) | O(n) | O(log n) | O(1) average |
| insert/erase at the end | O(1) amortised | O(1) | O(1) | — | — |
| insert/erase at the front | O(n) | O(1) | O(1) | — | — |
| insert/erase in the middle | O(n) | O(n) | O(1) with iterator | O(log n) | O(1) average |
| iterators valid after insert | no (if reallocating) | no | yes | yes | no (if rehashing) |

:::quiz single
You need a container of a few hundred items that is mostly iterated, occasionally searched by key, and rarely modified. Which choice is usually fastest?
- [ ] `std::list` of pairs
- [ ] `std::map`
- [x] A sorted `std::vector` of pairs searched with `std::lower_bound`
- [ ] `std::deque` searched linearly
> For small, rarely modified data, a sorted vector is contiguous (fast to iterate, cache-friendly) and binary search is O(log n) with excellent constants. A `std::map` has the same complexity but chases pointers between scattered nodes. This is exactly the design of C++23's `std::flat_map`.
:::

:::exercise Word frequencies
Write `std::vector<std::pair<std::string, int>> top_words(std::string_view text, std::size_t k)`:

- split `text` into words (maximal runs of letters), converted to lower case;
- count them with an `std::unordered_map<std::string, int>`;
- return the `k` most frequent words (fewer if there aren't `k` distinct words), sorted by decreasing count and, for equal counts, alphabetically.

Use `std::partial_sort` (or sort everything; but `partial_sort` is the right tool when k is small).

```cpp starter
#include <string>
#include <string_view>
#include <utility>
#include <vector>

std::vector<std::pair<std::string, int>> top_words(std::string_view text, std::size_t k) {
    return {};
}
```

```cpp solution
#include <algorithm>
#include <cctype>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

std::vector<std::pair<std::string, int>> top_words(std::string_view text, std::size_t k) {
    std::unordered_map<std::string, int> counts;
    std::string word;
    auto flush = [&] {
        if (!word.empty()) { ++counts[word]; word.clear(); }
    };
    for (char c : text) {
        unsigned char u = static_cast<unsigned char>(c);
        if (std::isalpha(u)) word += static_cast<char>(std::tolower(u));
        else flush();
    }
    flush();

    std::vector<std::pair<std::string, int>> items(counts.begin(), counts.end());
    auto better = [](const auto& a, const auto& b) {
        return a.second != b.second ? a.second > b.second : a.first < b.first;
    };
    std::size_t n = std::min(k, items.size());
    std::partial_sort(items.begin(), items.begin() + static_cast<std::ptrdiff_t>(n), items.end(), better);
    items.resize(n);
    return items;
}
```

```cpp tests
#include <string>
#include <utility>
#include <vector>
int main() {
    auto r = top_words("The cat and the hat. THE CAT sat!", 3);
    check_eq("three results", r.size(), std::size_t{3});
    check("most frequent: the x3", r[0] == std::pair<std::string, int>{"the", 3});
    check("second: cat x2", r[1] == std::pair<std::string, int>{"cat", 2});
    check("tie broken alphabetically: and", r[2] == std::pair<std::string, int>{"and", 1});
    check_eq("k larger than distinct words", top_words("a b a", 10).size(), std::size_t{2});
    check_eq("empty text", top_words("  ...  ", 5).size(), std::size_t{0});
    auto x = top_words("x-ray x x", 1);
    check("hyphen splits words", x.size() == 1 && x[0].first == "x" && x[0].second == 3);
    return check_done();
}
```

**Line by line.** Characters are passed to `std::isalpha`/`std::tolower` as `unsigned char`, because calling them with a negative `char` (any non-ASCII byte on platforms where `char` is signed) is undefined behaviour. `counts[word]` default-initialises a new word's count to 0 before incrementing: here the insert-on-access behaviour is exactly what we want. Copying the map into a vector of pairs is needed because a hash table can't be sorted. `std::partial_sort` arranges only the first `n` positions (O(N log n) instead of O(N log N)), using a comparator that orders by count descending, then by word ascending, so the result is deterministic even though the hash map's iteration order isn't.
:::

:::exercise An LRU cache
A **least-recently-used cache** holds at most `capacity` key–value pairs; when full, inserting a new key evicts the entry that was used least recently. Implement `class LruCache` (keys `int`, values `std::string`) with O(1) `get` and `put`:

- `std::optional<std::string> get(int key)`: the value, and mark the key as most recently used;
- `void put(int key, std::string value)`: insert or update (an update also makes it most recent), evicting the least recently used entry if needed;
- `std::size_t size() const`.

Use a `std::list<std::pair<int, std::string>>` ordered from most to least recent, and an `std::unordered_map<int, std::list<…>::iterator>` pointing into it. `list::splice` moves a node to the front in O(1) without invalidating iterators.

```cpp starter
#include <cstddef>
#include <list>
#include <optional>
#include <string>
#include <unordered_map>
#include <utility>

class LruCache {
public:
    explicit LruCache(std::size_t capacity) : capacity_(capacity) {}
    std::optional<std::string> get(int key) { return std::nullopt; }
    void put(int key, std::string value) {}
    std::size_t size() const { return 0; }
private:
    std::size_t capacity_;
};
```

```cpp solution
#include <cstddef>
#include <list>
#include <optional>
#include <string>
#include <unordered_map>
#include <utility>

class LruCache {
public:
    explicit LruCache(std::size_t capacity) : capacity_(capacity) {}

    std::optional<std::string> get(int key) {
        auto it = index_.find(key);
        if (it == index_.end()) return std::nullopt;
        items_.splice(items_.begin(), items_, it->second);    // move the node to the front
        return it->second->second;
    }

    void put(int key, std::string value) {
        if (auto it = index_.find(key); it != index_.end()) {
            it->second->second = std::move(value);
            items_.splice(items_.begin(), items_, it->second);
            return;
        }
        if (capacity_ == 0) return;
        if (items_.size() == capacity_) {
            index_.erase(items_.back().first);                 // evict the least recently used
            items_.pop_back();
        }
        items_.emplace_front(key, std::move(value));
        index_[key] = items_.begin();
    }

    std::size_t size() const { return items_.size(); }

private:
    std::size_t capacity_;
    std::list<std::pair<int, std::string>> items_;             // front = most recently used
    std::unordered_map<int, std::list<std::pair<int, std::string>>::iterator> index_;
};
```

```cpp tests
#include <string>
int main() {
    LruCache c(2);
    c.put(1, "one");
    c.put(2, "two");
    check_eq("get 1", c.get(1).value(), std::string("one"));     // 1 is now most recent
    c.put(3, "three");                                            // evicts 2
    check("2 was evicted", !c.get(2).has_value());
    check_eq("1 survived", c.get(1).value(), std::string("one"));
    check_eq("3 present", c.get(3).value(), std::string("three"));
    c.put(1, "uno");                                              // update makes 1 most recent
    c.put(4, "four");                                             // evicts 3
    check("3 was evicted", !c.get(3).has_value());
    check_eq("updated value", c.get(1).value(), std::string("uno"));
    check_eq("size stays at capacity", c.size(), std::size_t{2});
    LruCache zero(0);
    zero.put(1, "x");
    check("capacity 0 stores nothing", zero.size() == 0 && !zero.get(1));
    return check_done();
}
```

**Line by line.** The list keeps recency order; the hash map finds a key's list node in O(1). This combination works only because `std::list` iterators stay valid when *other* nodes are inserted, erased or spliced, which is exactly the guarantee a vector can't give. `splice(items_.begin(), items_, it)` relinks a single node to the front without copying or reallocating it, so the iterator stored in the map remains correct. Eviction removes the back node and its map entry (the key is read from the node *before* `pop_back` destroys it). This is the textbook LRU design used in database buffer pools and web caches.
:::

## Challenge questions

**1.** Why does `std::unordered_map` keep each element in a separate node, even though open addressing (all elements in one array) is faster, and what does it buy?

:::answer Answer
The standard requires that references and pointers to elements stay valid across rehashing, and exposes a bucket interface (`bucket()`, `begin(n)`) and node handles (`extract`). With separate chaining in nodes, a rehash only relinks nodes into a new bucket array, so elements never move; with open addressing, rehashing moves every element. The price is one allocation per element and pointer chasing on lookup. Libraries without that guarantee (Abseil's `flat_hash_map`, Boost's `unordered_flat_map`, `ankerl::unordered_dense`) store elements inline and are typically 2–5× faster; they are the right choice when you don't need stable references.
:::

**2.** A program erases elements from a `std::vector` inside a loop with `for (auto it = v.begin(); it != v.end(); ++it) if (bad(*it)) v.erase(it);`. Describe the bug and two correct alternatives.

:::answer Answer
`erase(it)` invalidates `it` and every iterator after it; incrementing the invalidated iterator is undefined behaviour, and even if it "works", the element following each erased one is skipped. Correct alternatives: `it = v.erase(it);` in the bad case and `++it` only otherwise (erase returns the next valid iterator), which is O(n²) for many erasures; or, much better, `std::erase_if(v, bad);` (C++20), or the erase–remove idiom `v.erase(std::remove_if(v.begin(), v.end(), bad), v.end());`, which compacts the survivors in a single O(n) pass.
:::

**3.** Why does `std::priority_queue` use a binary heap in a `vector` rather than a balanced tree like `std::set`, which could also give the minimum in O(log n)?

:::answer Answer
A binary heap stored in an array needs no pointers and no per-element allocations, has excellent cache locality, and its operations are simple index arithmetic (`parent = (i-1)/2`), so push and pop are several times faster than tree operations with the same O(log n) complexity; building a heap from n elements is O(n). The trade-off: a heap supports only the top element. It can't iterate in order, find an arbitrary element, or erase one in the middle; when you need those (e.g. decrease-key in Dijkstra), you either use a `std::set` or push duplicate entries and skip stale ones when they come out, as the project below does.
:::

## Module project: graph algorithms

**Goal.** Implement three classic graph algorithms, each built on the right container:

1. **Breadth-first search** on a maze given as text (`#` walls, `.` open, `S` start, `E` end): find the shortest path with a `std::queue`, record predecessors in a `std::vector`, and draw the path into the maze.
2. **Dijkstra's shortest paths** on a weighted road network read from text lines `from to distance`: city names mapped to indices with `std::unordered_map<std::string, int>`, adjacency lists in `std::vector<std::vector<Edge>>`, and a min-`std::priority_queue` with lazy deletion. Print the route and distance.
3. **Union–find** (disjoint sets) with path compression and union by size, to count connected components of a random graph as edges are added, showing the emergence of a giant component.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <cstdint>
#include <format>
#include <functional>
#include <limits>
#include <numeric>
#include <print>
#include <queue>
#include <sstream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

// ---- 1. BFS on a maze ------------------------------------------------------------------------
void solve_maze(std::vector<std::string> maze) {
    const int rows = static_cast<int>(maze.size()), cols = static_cast<int>(maze[0].size());
    auto id = [cols](int r, int c) { return r * cols + c; };
    int start = -1, goal = -1;
    for (int r = 0; r < rows; ++r)
        for (int c = 0; c < cols; ++c) {
            if (maze[r][c] == 'S') start = id(r, c);
            if (maze[r][c] == 'E') goal = id(r, c);
        }
    std::vector<int> prev(rows * cols, -1);
    std::vector<bool> seen(rows * cols, false);
    std::queue<int> frontier;
    frontier.push(start);
    seen[start] = true;
    const int dr[] = {1, -1, 0, 0}, dc[] = {0, 0, 1, -1};
    while (!frontier.empty()) {
        int cur = frontier.front();
        frontier.pop();
        if (cur == goal) break;
        int r = cur / cols, c = cur % cols;
        for (int k = 0; k < 4; ++k) {
            int nr = r + dr[k], nc = c + dc[k];
            if (nr < 0 || nr >= rows || nc < 0 || nc >= cols || maze[nr][nc] == '#') continue;
            int nid = id(nr, nc);
            if (seen[nid]) continue;
            seen[nid] = true;
            prev[nid] = cur;
            frontier.push(nid);
        }
    }
    if (!seen[goal]) { std::println("no path"); return; }
    int steps = 0;
    for (int p = prev[goal]; p != start; p = prev[p], ++steps) maze[p / cols][p % cols] = '*';
    std::println("shortest path: {} steps", steps + 1);
    for (const auto& row : maze) std::println("  {}", row);
}

// ---- 2. Dijkstra -----------------------------------------------------------------------------------
struct Edge { int to; double w; };

class RoadNetwork {
public:
    explicit RoadNetwork(const std::string& text) {
        std::istringstream in(text);
        std::string a, b;
        double d;
        while (in >> a >> b >> d) {
            int u = index_of(a), v = index_of(b);
            adj_[u].push_back({v, d});
            adj_[v].push_back({u, d});                     // roads go both ways
        }
    }

    void shortest_path(const std::string& from, const std::string& to) const {
        const int n = static_cast<int>(names_.size());
        const double inf = std::numeric_limits<double>::infinity();
        std::vector<double> dist(n, inf);
        std::vector<int> prev(n, -1);
        using Item = std::pair<double, int>;               // (distance, node): smallest distance first
        std::priority_queue<Item, std::vector<Item>, std::greater<>> pq;
        int s = ids_.at(from), t = ids_.at(to);
        dist[s] = 0.0;
        pq.push({0.0, s});
        int pops = 0;
        while (!pq.empty()) {
            auto [d, u] = pq.top();
            pq.pop();
            ++pops;
            if (d > dist[u]) continue;                     // stale entry: a shorter path was found later
            if (u == t) break;
            for (const Edge& e : adj_[u]) {
                if (dist[u] + e.w < dist[e.to]) {
                    dist[e.to] = dist[u] + e.w;
                    prev[e.to] = u;
                    pq.push({dist[e.to], e.to});            // lazy deletion: the old entry stays in the heap
                }
            }
        }
        std::vector<std::string> route;
        for (int v = t; v != -1; v = prev[v]) route.push_back(names_[v]);
        std::ranges::reverse(route);
        std::string joined;
        for (const auto& c : route) joined += (joined.empty() ? "" : " -> ") + c;
        std::println("{} to {}: {} km via {} ({} heap pops)", from, to, dist[t], joined, pops);
    }

private:
    int index_of(const std::string& name) {
        auto [it, inserted] = ids_.try_emplace(name, static_cast<int>(names_.size()));
        if (inserted) { names_.push_back(name); adj_.emplace_back(); }
        return it->second;
    }
    std::unordered_map<std::string, int> ids_;
    std::vector<std::string> names_;
    std::vector<std::vector<Edge>> adj_;
};

// ---- 3. Union-find -----------------------------------------------------------------------------------
class DisjointSets {
public:
    explicit DisjointSets(int n) : parent_(n), size_(n, 1), components_(n) {
        std::iota(parent_.begin(), parent_.end(), 0);
    }
    int find(int x) {
        while (parent_[x] != x) {
            parent_[x] = parent_[parent_[x]];               // path halving: shortcut as we go
            x = parent_[x];
        }
        return x;
    }
    bool unite(int a, int b) {
        a = find(a); b = find(b);
        if (a == b) return false;
        if (size_[a] < size_[b]) std::swap(a, b);           // union by size: attach the smaller tree
        parent_[b] = a;
        size_[a] += size_[b];
        --components_;
        return true;
    }
    int components() const { return components_; }
    int largest() const { return *std::ranges::max_element(size_); }   // size_ is exact at roots
private:
    std::vector<int> parent_, size_;
    int components_;
};

int main() {
    std::println("== BFS maze ==");
    solve_maze({
        "##########",
        "#S...#...#",
        "#.##.#.#.#",
        "#.#..#.#.#",
        "#.#.##.#.#",
        "#...#..#E#",
        "###...##.#",
        "#...#....#",
        "##########",
    });

    std::println("\n== Dijkstra ==");
    RoadNetwork net(R"(Amsterdam Utrecht 45   Amsterdam Haarlem 20   Haarlem Leiden 32
                      Leiden TheHague 17      Utrecht Arnhem 64      Utrecht Rotterdam 61
                      TheHague Rotterdam 26   Rotterdam Breda 50     Leiden Utrecht 55
                      Breda Eindhoven 58      Arnhem Eindhoven 77    Utrecht Eindhoven 92)");
    net.shortest_path("Amsterdam", "Rotterdam");
    net.shortest_path("Haarlem", "Eindhoven");

    std::println("\n== Union-find: random graph with n = 10000 vertices ==");
    const int n = 10'000;
    DisjointSets ds(n);
    std::uint64_t state = 88172645463325252ULL;
    auto rnd = [&state, n] { state ^= state << 13; state ^= state >> 7; state ^= state << 17; return static_cast<int>(state % n); };
    int edges = 0;
    for (double ratio : {0.25, 0.45, 0.5, 0.55, 0.75, 1.0, 2.0}) {
        while (edges < ratio * n) { ds.unite(rnd(), rnd()); ++edges; }
        std::println("  edges/n = {:4.2f}: {:5} components, largest {:5} vertices", ratio, ds.components(), ds.largest());
    }
}
```

**BFS.** The maze cells are numbered `r * cols + c`, so `prev` and `seen` are flat vectors. A FIFO `std::queue` processes cells in order of distance from the start, so the first time the goal is reached, the path is shortest. Following `prev` back from the goal reconstructs the path, drawn with `*`.

**Dijkstra.** City names are mapped to dense integer indices once with `try_emplace` (which inserts only if the name is new and reports whether it did), so the algorithm itself works on vectors indexed by integers, much faster than maps keyed by strings. The `priority_queue` with `std::greater<>` pops the smallest tentative distance. A binary heap can't decrease a key, so the code pushes a new entry whenever a distance improves and skips **stale** entries when they're popped (`d > dist[u]`). Complexity O(E log E). Amsterdam→Rotterdam is 95 km via Haarlem, Leiden and The Hague (shorter than 106 km via Utrecht).

**Union–find** keeps a forest in which each component is a tree; `find` returns the root, compressing the path as it goes, and `unite` hangs the smaller tree under the larger one. Together these make each operation effectively O(1) (inverse Ackermann). The random-graph experiment shows the **Erdős–Rényi phase transition**: as the number of random edges passes n/2 (average degree 1), a giant component suddenly appears, the largest component holds about 1 % of the vertices at edges/n = 0.45, 12 % at 0.55, 57 % at 0.75 and about 80 % at edges/n = 1.

**Extensions.** A* search on the maze with the Manhattan distance as heuristic; Kruskal's minimum spanning tree using `DisjointSets` (sort edges by weight, unite if not already connected); read a real road network from a file; percolation on a grid with union–find, estimating the critical probability ≈ 0.5927.
:::
