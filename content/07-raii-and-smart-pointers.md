---
title: RAII and Resource Management
part: Part II · Core Modern C++
focus: ★★★ Core
time: 9 h
summary: The single most important idea in C++. Destructors and the exact order in which objects are created and destroyed; Resource Acquisition Is Initialisation, so every resource (memory, files, locks, sockets) is released automatically and exception-safely; writing your own RAII wrapper; scope guards; std::unique_ptr for exclusive ownership (make_unique, transferring ownership, custom deleters, arrays); std::shared_ptr and reference counting, make_shared and the control block, std::weak_ptr and breaking cycles; raw pointers and references as non-owning observers; the rule of zero. Project: a binary search tree built on unique_ptr, leak-free by construction.
---

A program uses **resources**: heap memory, open files, network sockets, mutex locks, GPU buffers, database connections. Each must be released exactly once, after its last use, and on *every* path out of the code that uses it, including early returns and exceptions. Doing this by hand is the main source of bugs in C programs. C++ solves it with one idea, named by Bjarne Stroustrup **RAII: Resource Acquisition Is Initialisation**. *Tie each resource to the lifetime of an object: acquire it in the constructor, release it in the destructor.* Because the language guarantees that destructors run when objects go out of scope, the resource is always released, automatically.

You have already been relying on it: `std::vector` and `std::string` free their memory in their destructors. This module shows how it works, how to write RAII types, and how the standard smart pointers express **ownership**.

## 7.1 Destructors and object lifetime

A **destructor** is a member function named `~ClassName()`, with no parameters and no return type. It runs automatically when the object's lifetime ends:

- for a local variable, at the closing brace of its block (in **reverse order** of construction);
- for a member, when the containing object is destroyed (after the containing object's destructor body runs, in reverse declaration order);
- for an element of a container, when it is erased or the container is destroyed;
- for a temporary, at the end of the full expression;
- for a `static` or global object, after `main` returns.

```cpp
#include <print>
#include <string>

class Tracer {
public:
    explicit Tracer(std::string name) : name_(std::move(name)) { std::println("  construct {}", name_); }
    ~Tracer() { std::println("  destroy   {}", name_); }
private:
    std::string name_;
};

class Pair {
public:
    Pair() : first_("pair.first"), second_("pair.second") { std::println("  Pair body"); }
    ~Pair() { std::println("  ~Pair body"); }
private:
    Tracer first_, second_;              // members: constructed in this order, destroyed in reverse
};

Tracer global("global");

int main() {
    std::println("main starts");
    Tracer a("a");
    {
        Tracer b("b");
        Tracer c("c");
        std::println("end of inner block");
    }                                    // c, then b
    Pair p;
    Tracer("temporary");                 // destroyed at the end of this statement
    std::println("main ends");
}                                        // p (body, second, first), then a; global after main
```

Run it and follow the order. The rule "last constructed, first destroyed" means that an object can safely use, in its destructor, anything that was created before it.

## 7.2 RAII: tie the resource to an object

Here is a C-style function that uses a file. It has a leak on every early return:

```cpp norun
bool process(const char* path) {
    std::FILE* f = std::fopen(path, "r");
    if (!f) return false;
    char header[16];
    if (std::fread(header, 1, 16, f) != 16) return false;      // leak: f is never closed
    if (header[0] != 'P') return false;                         // leak
    // ... more work that might throw: leak ...
    std::fclose(f);
    return true;
}
```

The RAII version wraps the `FILE*` in a class whose destructor closes it:

```cpp
#include <cstdio>
#include <print>
#include <stdexcept>
#include <string>

class File {
public:
    File(const std::string& path, const char* mode) : f_(std::fopen(path.c_str(), mode)) {
        if (!f_) throw std::runtime_error("cannot open " + path);
        std::println("opened {}", path);
    }
    ~File() {
        std::fclose(f_);
        std::println("closed");
    }
    File(const File&) = delete;              // a File can't be copied (two owners would close twice)
    File& operator=(const File&) = delete;

    std::FILE* get() const { return f_; }

private:
    std::FILE* f_;
};

bool process(const std::string& path) {
    File out(path, "w");
    std::fputs("PX demo\n", out.get());
    if (path.ends_with(".tmp")) return false;   // early return: the file is still closed
    std::fputs("more data\n", out.get());
    return true;
}

int main() {
    std::println("result {}", process("demo.tmp"));
    std::println("result {}", process("demo.txt"));
    try {
        File f("/no/such/dir/file", "r");
    } catch (const std::exception& e) {
        std::println("error: {}", e.what());   // nothing was opened, so nothing to close
    }
}
```

Three points make this work:

1. **The constructor acquires or throws.** If acquisition fails, the constructor throws and no object exists, so there is nothing to release. An object that exists always holds a valid resource (its invariant).
2. **The destructor releases**, on every path: normal end of scope, `return`, `break`, or an exception passing through (*stack unwinding* destroys every fully constructed local object on the way out).
3. **Copying is forbidden** with `= delete`: if a `File` could be copied, two objects would close the same handle. Module 8 shows how to allow *moving* ownership instead.

In practice you rarely write a class like `File`: use `std::ifstream`/`std::ofstream` for files (Module 18), `std::unique_ptr` with a custom deleter for C handles (section 7.4), and `std::lock_guard` for locks (Module 23). But every one of them works exactly like this.

:::quiz single
An exception is thrown inside a function that has three local RAII objects `a`, `b`, `c` (constructed in that order), from a line after `c` was constructed. What happens?
- [ ] Nothing is destroyed; the objects leak because the function didn't return normally
- [ ] `a`, `b`, `c` are destroyed in construction order
- [x] `c`, `b`, `a` are destroyed in reverse order as the exception propagates
- [ ] Only `c` is destroyed, because it was constructed last
> Stack unwinding destroys every fully constructed automatic object in the scopes being left, in reverse order of construction, exactly as at a normal end of scope. That is why RAII is exception-safe. (An object whose constructor was still running when the exception was thrown is not fully constructed, so its destructor doesn't run, but its already-constructed members are destroyed.)
:::

### Destructors must not throw

If a destructor throws while another exception is already propagating, the program calls `std::terminate`. Destructors are therefore implicitly `noexcept`: a release operation that can fail should report the failure some other way (log it, or offer an explicit `close()` that can throw, with the destructor as a silent fallback).

## 7.3 Scope guards

Sometimes you need to undo something on exit that isn't owned by an object: restore a setting, remove a temporary file, roll back a half-finished change. A **scope guard** is a small RAII object that runs a function in its destructor:

```cpp
#include <functional>
#include <print>
#include <utility>

class ScopeGuard {
public:
    explicit ScopeGuard(std::function<void()> f) : f_(std::move(f)) {}
    ~ScopeGuard() { if (active_) f_(); }
    void dismiss() { active_ = false; }
    ScopeGuard(const ScopeGuard&) = delete;
    ScopeGuard& operator=(const ScopeGuard&) = delete;
private:
    std::function<void()> f_;
    bool active_ = true;
};

int precision = 6;

void print_report() {
    int saved = precision;
    precision = 12;
    ScopeGuard restore([saved] { precision = saved; std::println("precision restored to {}", saved); });
    std::println("printing with precision {}", precision);
}   // restored here, however we leave

int main() {
    print_report();
    std::println("precision is {}", precision);
}
```

`std::function<void()>` can hold any callable taking no arguments, such as the lambda here (Module 17); `[saved]` copies `saved` into the lambda. A scope guard with `dismiss()` implements "roll back unless we reach the commit point", the core of the *strong exception-safety guarantee* (Module 13).

## 7.4 std::unique_ptr: exclusive ownership

**`std::unique_ptr<T>`** owns a heap object and deletes it in its destructor. There is exactly one owner at any time: a `unique_ptr` can't be copied, only **moved** (ownership is transferred and the source becomes null). It is exactly as small and fast as a raw pointer.

```cpp
#include <memory>
#include <print>
#include <string>
#include <utility>
#include <vector>

struct Sensor {
    std::string name;
    explicit Sensor(std::string n) : name(std::move(n)) { std::println("+ {}", name); }
    ~Sensor() { std::println("- {}", name); }
};

std::unique_ptr<Sensor> make_sensor(const std::string& name) {
    return std::make_unique<Sensor>(name);          // ownership is returned to the caller
}

void consume(std::unique_ptr<Sensor> s) {           // takes ownership
    std::println("consuming {}", s->name);
}                                                   // ... and destroys it here

int main() {
    auto a = make_sensor("thermometer");
    std::println("a points to {}", a->name);

    // auto b = a;                                  // error: unique_ptr can't be copied
    auto b = std::move(a);                          // transfer ownership: a becomes null
    std::println("a is {}, b is {}", a ? "set" : "null", b ? b->name : "null");

    consume(std::move(b));                          // ownership passes into the function
    std::println("after consume, b is {}", b ? "set" : "null");

    std::vector<std::unique_ptr<Sensor>> rack;      // containers of unique_ptr work
    rack.push_back(std::make_unique<Sensor>("barometer"));
    rack.push_back(std::make_unique<Sensor>("hygrometer"));
    std::println("rack holds {} sensors", rack.size());
    rack.erase(rack.begin());                       // destroys the barometer
    std::println("end of main");
}                                                   // the hygrometer is destroyed with the rack
```

:::mem Moving a unique_ptr transfers ownership; nothing is copied
```cpp
auto a = std::make_unique<Sensor>("thermometer");
auto b = std::move(a);
b.reset();
```
@ 1 | make_unique creates the Sensor on the heap; a owns it
stack main
  a : unique_ptr<Sensor> -> #s1 *
heap
  #s1 : Sensor = name='thermometer' *
@ 2 | std::move(a): b takes the pointer, a is set to null. The Sensor doesn't move
stack main
  a : unique_ptr<Sensor> -> NULL *
  b : unique_ptr<Sensor> -> #s1 *
heap
  #s1 : Sensor = name='thermometer'
@ 3 | b.reset() deletes the Sensor (the same happens automatically when b goes out of scope)
stack main
  a : unique_ptr<Sensor> -> NULL
  b : unique_ptr<Sensor> -> NULL *
heap
  #s1 (freed) : Sensor = name='thermometer'
:::

Useful operations: `p.get()` returns the raw pointer without giving up ownership (for passing to functions that just *use* the object); `p.reset()` / `p.reset(new_ptr)` deletes the current object; `p.release()` gives up ownership and returns the raw pointer (rarely needed: someone else must then delete it); `std::make_unique<T[]>(n)` creates an array of n value-initialised elements, indexed with `p[i]`.

**Always create with `std::make_unique`** rather than `std::unique_ptr<T>(new T(…))`: it is shorter, never leaks, and keeps `new` out of your code.

### Custom deleters

A `unique_ptr` can release any resource, not just memory, by giving it a **deleter**: a callable that is invoked instead of `delete`. This turns any C API handle into an RAII type in one line:

```cpp
#include <cstdio>
#include <memory>
#include <print>

struct FileCloser {
    void operator()(std::FILE* f) const {
        std::println("fclose");
        std::fclose(f);
    }
};
using FilePtr = std::unique_ptr<std::FILE, FileCloser>;

int main() {
    FilePtr f(std::fopen("numbers.txt", "w"));
    if (!f) return 1;
    for (int i = 1; i <= 3; ++i) std::fprintf(f.get(), "%d\n", i * i);
    std::println("written");
}   // FileCloser closes the file here
```

The deleter type is part of the `unique_ptr` type; a stateless deleter like `FileCloser` adds no size.

## 7.5 Observers: raw pointers and references

Ownership answers the question *who deletes this?* Most code that uses an object doesn't own it. Express that with plain references and raw pointers:

| Parameter or member type | Meaning |
|---|---|
| `T` (value), `std::vector<T>`, … | owns the value itself |
| `std::unique_ptr<T>` | owns a heap object exclusively; passing one by value transfers ownership |
| `std::shared_ptr<T>` | shares ownership (section 7.6) |
| `T&`, `const T&` | uses an object that certainly exists; doesn't own it |
| `T*`, `const T*` | uses an object that may be absent (null); doesn't own it |

So a function that only reads a `Sensor` takes `const Sensor&` (or `const Sensor*` if it may get none), **not** `const std::unique_ptr<Sensor>&`: that would force callers to keep their sensors in `unique_ptr`s for no reason. Call it with `*p` or `p.get()`. A non-owning pointer or reference must never outlive the owner of the object it refers to.

## 7.6 std::shared_ptr and std::weak_ptr

Sometimes there is no single natural owner: a texture used by several meshes, a cached result handed to many clients, a node shared by several graphs. **`std::shared_ptr<T>`** implements **shared ownership** with **reference counting**: copies of a `shared_ptr` share one *control block* holding a count of owners; each copy increments it, each destruction decrements it, and the last owner deletes the object.

```cpp
#include <memory>
#include <print>
#include <string>
#include <vector>

struct Texture {
    std::string file;
    explicit Texture(std::string f) : file(std::move(f)) { std::println("load {}", file); }
    ~Texture() { std::println("unload {}", file); }
};

struct Mesh {
    std::string name;
    std::shared_ptr<Texture> texture;
};

int main() {
    auto brick = std::make_shared<Texture>("brick.png");
    std::println("owners: {}", brick.use_count());
    std::vector<Mesh> scene;
    scene.push_back({"wall", brick});
    scene.push_back({"chimney", brick});
    std::println("owners: {}", brick.use_count());
    brick.reset();                                    // main gives up its share
    std::println("owners now: {}", scene[0].texture.use_count());
    scene.pop_back();
    std::println("removed chimney");
    scene.clear();                                    // the last owner: the texture is unloaded
    std::println("scene cleared");
}
```

:::mem Copies of a shared_ptr share one object and one reference count
```cpp
auto t = std::make_shared<Texture>("brick.png");
auto u = t;
t.reset();
u.reset();
```
@ 1 | make_shared allocates the object and its control block together; the count is 1
stack main
  t : shared_ptr<Texture> -> #c1 *
heap
  #c1 : control+Texture = uses=1 | file='brick.png' *
@ 2 | Copying increments the count; both point to the same Texture
stack main
  t : shared_ptr<Texture> -> #c1
  u : shared_ptr<Texture> -> #c1 *
heap
  #c1 : control+Texture = uses=2 | file='brick.png' *
@ 3 | t.reset(): one owner fewer, the object stays
stack main
  t : shared_ptr<Texture> -> NULL *
  u : shared_ptr<Texture> -> #c1
heap
  #c1 : control+Texture = uses=1 | file='brick.png' *
@ 4 | The last owner lets go: the Texture is destroyed and the memory freed
stack main
  t : shared_ptr<Texture> -> NULL
  u : shared_ptr<Texture> -> NULL *
heap
  #c1 (freed) : control+Texture = uses=0 | file='brick.png'
:::

Shared ownership has costs: a `shared_ptr` is two pointers wide, copying it updates the count **atomically** (so it is safe across threads, but slower), and the object's lifetime becomes hard to predict. **Prefer `unique_ptr`**, and use `shared_ptr` only when ownership is genuinely shared. Use `std::make_shared`, which allocates the object and the control block in one go.

### Cycles and weak_ptr

Reference counting can't free a **cycle**: if A owns B and B owns A, both counts stay at least 1 forever, and both leak:

```cpp error
#include <memory>
#include <print>

struct Person {
    std::shared_ptr<Person> partner;
    ~Person() { std::println("~Person"); }
};

int main() {
    auto a = std::make_shared<Person>();
    auto b = std::make_shared<Person>();
    a->partner = b;
    b->partner = a;                       // a cycle: neither destructor ever runs
    std::println("end of main");
}
```

LeakSanitizer reports both objects. The fix is **`std::weak_ptr`**: a non-owning reference to an object managed by `shared_ptr`. It doesn't keep the object alive, but it knows whether the object still exists; `lock()` returns a `shared_ptr` that is null if the object is gone.

```cpp
#include <memory>
#include <print>
#include <string>
#include <vector>

struct Node {
    std::string name;
    std::vector<std::shared_ptr<Node>> children;   // parent owns children
    std::weak_ptr<Node> parent;                    // child only observes its parent
    explicit Node(std::string n) : name(std::move(n)) {}
    ~Node() { std::println("~{}", name); }
};

int main() {
    auto root = std::make_shared<Node>("root");
    auto child = std::make_shared<Node>("child");
    child->parent = root;
    root->children.push_back(child);

    if (auto p = child->parent.lock()) std::println("{}'s parent is {}", child->name, p->name);
    std::weak_ptr<Node> watcher = root;
    root.reset();                                  // root is destroyed: only weak references remained
    std::println("root expired? {}", watcher.expired());
    std::println("child's parent available? {}", child->parent.lock() != nullptr);
}
```

The rule: **ownership must form a tree (or a DAG); back-references and observers are `weak_ptr` or raw pointers.**

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] A `std::unique_ptr` can be moved but not copied
- [x] Destroying the last `shared_ptr` to an object destroys the object, even if `weak_ptr`s to it remain
- [ ] A `weak_ptr` keeps its object alive until it is destroyed
- [x] Two objects that hold `shared_ptr`s to each other are never freed by reference counting alone
- [ ] Functions that only read an object should take `const std::shared_ptr<T>&` to be safe
> `unique_ptr` is move-only. `weak_ptr` doesn't contribute to the owner count; it only lets you check whether the object still exists and get temporary ownership with `lock()`. A `shared_ptr` cycle keeps both counts above zero forever. A function that only uses an object should take `const T&` or `const T*`: requiring a `shared_ptr` imposes an ownership model on callers and costs an atomic increment if passed by value.
:::

## 7.7 The rule of zero

Classes that manage a resource directly need a destructor and must decide what copying and moving mean (Module 8: the rule of five). But almost no class should manage a resource directly. If every member is already an RAII type (`std::vector`, `std::string`, `std::unique_ptr`, `std::shared_ptr`, a file wrapper), the class needs **no destructor, no copy and no move operations** at all: the compiler-generated ones do the right thing, member by member. This is the **rule of zero**, and it is the goal for nearly all of your classes.

```cpp
#include <memory>
#include <print>
#include <string>
#include <vector>

class Simulation {                         // rule of zero: no destructor, no special members
public:
    explicit Simulation(std::string name) : name_(std::move(name)), log_(std::make_unique<std::vector<std::string>>()) {}
    void step(int i) { positions_.push_back(0.1 * i); log_->push_back("step " + std::to_string(i)); }
    std::size_t log_size() const { return log_->size(); }
private:
    std::string name_;                      // manages its characters
    std::vector<double> positions_;         // manages its buffer
    std::unique_ptr<std::vector<std::string>> log_;   // manages the heap vector
};

int main() {
    Simulation sim("md-run");
    for (int i = 0; i < 5; ++i) sim.step(i);
    auto moved = std::move(sim);            // the generated move constructor moves every member
    std::println("log entries: {}", moved.log_size());
}   // the generated destructor destroys every member: nothing leaks
```

Because one member is a `unique_ptr`, `Simulation` is automatically move-only, exactly right for a class owning a unique resource.

:::exercise A tree of unique_ptr nodes
A general tree where each node **owns** its children:

```cpp norun
struct TreeNode {
    int value = 0;
    std::vector<std::unique_ptr<TreeNode>> children;
};
```

Write (it's included in the starter):

- `TreeNode* add_child(TreeNode& parent, int value)`: create a child with `std::make_unique`, append it, and return a non-owning pointer to it.
- `int count(const TreeNode& n)`: the number of nodes in the subtree rooted at `n`.
- `long long sum(const TreeNode& n)` and `int height(const TreeNode& n)` (a single node has height 0).
- `std::unique_ptr<TreeNode> detach(TreeNode& parent, std::size_t i)`: remove child `i` from `parent` and **return ownership** of it (or `nullptr` if `i` is out of range).

```cpp starter
#include <memory>
#include <vector>

struct TreeNode {
    int value = 0;
    std::vector<std::unique_ptr<TreeNode>> children;
};

TreeNode* add_child(TreeNode& parent, int value) {
    TreeNode* n = new TreeNode{value, {}};
    return n;
}

int count(const TreeNode& n) { return 1; }
long long sum(const TreeNode& n) { return n.value; }
int height(const TreeNode& n) { return 0; }

std::unique_ptr<TreeNode> detach(TreeNode& parent, std::size_t i) {
    return nullptr;
}
```

```cpp solution
#include <algorithm>
#include <memory>
#include <utility>
#include <vector>

struct TreeNode {
    int value = 0;
    std::vector<std::unique_ptr<TreeNode>> children;
};

TreeNode* add_child(TreeNode& parent, int value) {
    parent.children.push_back(std::make_unique<TreeNode>(TreeNode{value, {}}));
    return parent.children.back().get();
}

int count(const TreeNode& n) {
    int c = 1;
    for (const auto& child : n.children) c += count(*child);
    return c;
}

long long sum(const TreeNode& n) {
    long long s = n.value;
    for (const auto& child : n.children) s += sum(*child);
    return s;
}

int height(const TreeNode& n) {
    int h = 0;
    for (const auto& child : n.children) h = std::max(h, 1 + height(*child));
    return h;
}

std::unique_ptr<TreeNode> detach(TreeNode& parent, std::size_t i) {
    if (i >= parent.children.size()) return nullptr;
    std::unique_ptr<TreeNode> out = std::move(parent.children[i]);
    parent.children.erase(parent.children.begin() + static_cast<std::ptrdiff_t>(i));
    return out;
}
```

```cpp tests
int main() {
    TreeNode root{1, {}};
    TreeNode* a = add_child(root, 2);
    TreeNode* b = add_child(root, 3);
    add_child(*a, 4);
    TreeNode* d = add_child(*a, 5);
    add_child(*d, 6);
    check_eq("children of root", root.children.size(), std::size_t{2});
    check("add_child returns the stored node", root.children[1].get() == b);
    check_eq("count", count(root), 6);
    check_eq("sum", sum(root), 21LL);
    check_eq("height", height(root), 3);
    check_eq("height of a leaf", height(*b), 0);

    std::unique_ptr<TreeNode> sub = detach(root, 0);       // take the subtree rooted at a (2, 4, 5, 6)
    check("detached node is a", sub.get() == a);
    check_eq("root count after detach", count(root), 2);
    check_eq("detached subtree count", count(*sub), 4);
    check_eq("detached subtree sum", sum(*sub), 17LL);
    check("out-of-range detach gives null", detach(root, 7) == nullptr);
    return check_done();     // sub and root are destroyed here: LeakSanitizer checks nothing leaks
}
```

**Line by line.** The starter's `new TreeNode` is never stored anywhere that owns it, so it leaks, and the sanitizer's leak checker reports it at exit. The solution creates the child with `make_unique` and hands ownership to the parent's vector; it then returns a **non-owning** raw pointer with `.get()`, which stays valid because moving `unique_ptr`s around inside a growing vector doesn't move the nodes themselves. The recursive functions take `const TreeNode&` and dereference each child: they use the nodes but have nothing to do with ownership. `detach` moves the `unique_ptr` out of the vector (leaving a null slot), erases the slot, and returns the owner: the caller now decides the subtree's fate. Destroying `root` destroys its children recursively, because each `unique_ptr` destroys its node, whose vector destroys its `unique_ptr`s, and so on. (For trees deeper than tens of thousands of levels that recursion could overflow the stack; very deep linked structures use an iterative destructor.)
:::

:::exercise A cache with weak references
Expensive objects should be shared while anyone uses them, and freed when nobody does, yet a second request for the same key should reuse the live object. Implement `class MeshCache` that keeps `std::map<std::string, std::weak_ptr<Mesh>>`:

- `std::shared_ptr<Mesh> get(const std::string& name)`: if the cache holds a live mesh for `name`, return it; otherwise create one with `std::make_shared<Mesh>(name)`, remember a `weak_ptr` to it, increment a `loads()` counter, and return it.
- `int loads() const`, and `std::size_t live() const`: the number of cached entries whose object still exists.

The cache must **not** keep meshes alive by itself.

```cpp starter
#include <map>
#include <memory>
#include <string>

struct Mesh {
    std::string name;
    explicit Mesh(std::string n) : name(std::move(n)) {}
};

class MeshCache {
public:
    std::shared_ptr<Mesh> get(const std::string& name) {
        ++loads_;
        return std::make_shared<Mesh>(name);
    }
    int loads() const { return loads_; }
    std::size_t live() const { return 0; }
private:
    std::map<std::string, std::weak_ptr<Mesh>> cache_;
    int loads_ = 0;
};
```

```cpp solution
#include <map>
#include <memory>
#include <string>

struct Mesh {
    std::string name;
    explicit Mesh(std::string n) : name(std::move(n)) {}
};

class MeshCache {
public:
    std::shared_ptr<Mesh> get(const std::string& name) {
        if (auto it = cache_.find(name); it != cache_.end()) {
            if (auto mesh = it->second.lock()) return mesh;   // still alive: share it
        }
        auto mesh = std::make_shared<Mesh>(name);
        cache_[name] = mesh;                                  // stores a weak reference only
        ++loads_;
        return mesh;
    }
    int loads() const { return loads_; }
    std::size_t live() const {
        std::size_t n = 0;
        for (const auto& [name, weak] : cache_) {
            if (!weak.expired()) ++n;
        }
        return n;
    }
private:
    std::map<std::string, std::weak_ptr<Mesh>> cache_;
    int loads_ = 0;
};
```

```cpp tests
int main() {
    MeshCache cache;
    auto a1 = cache.get("teapot");
    auto a2 = cache.get("teapot");
    check("same object is shared", a1 == a2);
    check_eq("loaded once", cache.loads(), 1);
    check_eq("two users", a1.use_count(), 2L);
    auto b = cache.get("bunny");
    check_eq("two live meshes", cache.live(), std::size_t{2});
    a1.reset();
    a2.reset();                                   // nobody uses the teapot any more
    check_eq("teapot freed: one live", cache.live(), std::size_t{1});
    auto a3 = cache.get("teapot");
    check_eq("teapot reloaded", cache.loads(), 3);
    check_eq("cache doesn't own: use_count 1", a3.use_count(), 1L);
    check_eq("bunny still shared", cache.get("bunny").get(), b.get());
    return check_done();
}
```

**Line by line.** `it->second.lock()` atomically checks whether the mesh still exists and, if so, returns a `shared_ptr` that keeps it alive; checking `expired()` and then locking would be a race in multithreaded code. Assigning a `shared_ptr` to a `weak_ptr` (`cache_[name] = mesh;`) records the object without owning it, so `use_count()` counts only real users. When the last user lets go, the mesh is destroyed and the entry becomes expired; the next `get` reloads. The starter loads every time and never shares. A production cache would also remove expired entries now and then, since each one still holds the small control block.
:::

## Challenge questions

**1.** Why does C++ use RAII instead of a `finally` block (Java, Python) or garbage collection?

:::answer Answer
RAII puts the cleanup code *in the type*, once, instead of at every use site: a `finally` must be written (correctly) wherever the resource is used, and forgetting it is a bug. Destruction is **deterministic**: the file is closed, the lock released, the memory returned at a precise, predictable point, which matters for scarce resources such as locks, file handles, GPU memory and sockets that a garbage collector knows nothing about and would release "eventually". RAII also composes: a class whose members are RAII types is automatically RAII (rule of zero), and destruction order is well defined. Garbage collection manages only memory and costs pauses and extra memory. (Python's `with` and Java's try-with-resources are attempts to bring RAII's benefits to those languages.)
:::

**2.** A function `void use(std::shared_ptr<Widget> w)` is called millions of times in a hot loop, always with the same widget. What does it cost, and what signature should it have?

:::answer Answer
Passing by value copies the `shared_ptr`: an **atomic** increment on entry and an atomic decrement on exit, each of which can cost tens of cycles, much more under contention between threads, plus possible cache-line ping-pong. If `use` doesn't keep a copy, it shouldn't receive ownership at all: take `const Widget&` (or `Widget*` if it may be null) and call `use(*w)`. Take `shared_ptr` by value only when the function stores it (a sink); take `const shared_ptr&` only in the rare case that the function might decide to copy it.
:::

**3.** Why is `std::make_shared<T>(args)` usually preferred over `std::shared_ptr<T>(new T(args))`, and when might the second form be better?

:::answer Answer
`make_shared` performs **one** allocation for both the control block and the object (faster, better locality, less memory), and never leaks even if something throws between allocating and constructing the `shared_ptr`. The downside of the single block: the memory of the object can't be released until the last `weak_ptr` is gone too, because the control block lives in the same allocation. For a large object observed by long-lived `weak_ptr`s, the separate-allocation form (or a custom deleter) lets the big object's memory be freed as soon as the last owner releases it. Custom deleters also require the two-step form.
:::

## Module project: a binary search tree on unique_ptr

**Goal.** A `BST` class storing `int` keys with associated `std::string` values, where every node is owned by a `std::unique_ptr` (the root by the tree, each child by its parent), so that the tree can't leak and needs no destructor:

- `insert(key, value)` (replace the value if the key exists), `find(key)` returning a pointer to the value or `nullptr`, `contains`, `size()`;
- `erase(key)` handling all three cases (leaf, one child, two children);
- in-order traversal producing the keys in sorted order, `height()`, `min_key()`, `max_key()`;
- a demonstration inserting random keys, checking that the in-order traversal is sorted, erasing half the keys and checking again; and a comparison of the height for random insertion order versus sorted insertion order.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <cstdint>
#include <memory>
#include <print>
#include <string>
#include <vector>

class BST {
public:
    void insert(int key, std::string value) {
        std::unique_ptr<Node>* slot = &root_;            // the owning pointer we may fill
        while (*slot) {
            Node& n = **slot;
            if (key == n.key) { n.value = std::move(value); return; }
            slot = key < n.key ? &n.left : &n.right;
        }
        *slot = std::make_unique<Node>(key, std::move(value));
        ++size_;
    }

    const std::string* find(int key) const {
        const Node* n = root_.get();
        while (n) {
            if (key == n->key) return &n->value;
            n = key < n->key ? n->left.get() : n->right.get();
        }
        return nullptr;
    }
    bool contains(int key) const { return find(key) != nullptr; }

    bool erase(int key) {
        std::unique_ptr<Node>* slot = &root_;
        while (*slot && (*slot)->key != key) slot = key < (*slot)->key ? &(*slot)->left : &(*slot)->right;
        if (!*slot) return false;
        Node& n = **slot;
        if (!n.left) {
            *slot = std::move(n.right);                  // 0 or 1 child: splice it in; old node freed
        } else if (!n.right) {
            *slot = std::move(n.left);
        } else {
            // two children: take the smallest node of the right subtree (the in-order successor)
            std::unique_ptr<Node>* succ = &n.right;
            while ((*succ)->left) succ = &(*succ)->left;
            n.key = (*succ)->key;
            n.value = std::move((*succ)->value);
            *succ = std::move((*succ)->right);           // the successor has no left child
        }
        --size_;
        return true;
    }

    std::size_t size() const { return size_; }
    int height() const { return height(root_.get()); }
    int min_key() const { const Node* n = root_.get(); while (n->left) n = n->left.get(); return n->key; }
    int max_key() const { const Node* n = root_.get(); while (n->right) n = n->right.get(); return n->key; }

    std::vector<int> keys_in_order() const {
        std::vector<int> out;
        out.reserve(size_);
        in_order(root_.get(), out);
        return out;
    }

private:
    struct Node {
        Node(int k, std::string v) : key(k), value(std::move(v)) {}
        int key;
        std::string value;
        std::unique_ptr<Node> left, right;               // each node owns its children
    };

    static int height(const Node* n) {
        if (!n) return -1;                               // an empty tree has height -1
        return 1 + std::max(height(n->left.get()), height(n->right.get()));
    }
    static void in_order(const Node* n, std::vector<int>& out) {
        if (!n) return;
        in_order(n->left.get(), out);
        out.push_back(n->key);
        in_order(n->right.get(), out);
    }

    std::unique_ptr<Node> root_;
    std::size_t size_ = 0;
};

// a tiny deterministic random-number generator (xorshift), so the run is reproducible
std::uint32_t next_random(std::uint32_t& s) {
    s ^= s << 13; s ^= s >> 17; s ^= s << 5;
    return s;
}

int main() {
    BST tree;
    for (auto [k, v] : std::vector<std::pair<int, const char*>>{{50, "fifty"}, {30, "thirty"}, {70, "seventy"},
                                                                {20, "twenty"}, {40, "forty"}, {60, "sixty"}, {80, "eighty"}}) {
        tree.insert(k, v);
    }
    std::println("size {}, height {}, min {}, max {}", tree.size(), tree.height(), tree.min_key(), tree.max_key());
    if (const auto* v = tree.find(40)) std::println("find(40) -> {}", *v);
    tree.insert(40, "FORTY");
    std::println("find(40) after replace -> {}, contains(45)? {}", *tree.find(40), tree.contains(45));
    tree.erase(50);                                      // the root, with two children
    tree.erase(20);                                      // a leaf
    tree.erase(70);                                      // two children
    auto keys = tree.keys_in_order();
    std::print("after erasing 50, 20, 70:");
    for (int k : keys) std::print(" {}", k);
    std::println("");

    // random insertion order
    BST random_tree;
    std::uint32_t seed = 2463534242u;
    std::vector<int> inserted;
    while (random_tree.size() < 10'000) {
        int k = static_cast<int>(next_random(seed) % 1'000'000);
        if (!random_tree.contains(k)) inserted.push_back(k);
        random_tree.insert(k, std::to_string(k));
    }
    auto sorted = random_tree.keys_in_order();
    std::println("\n10000 random keys: sorted in-order traversal? {}, height {}",
                 std::ranges::is_sorted(sorted), random_tree.height());
    for (std::size_t i = 0; i < inserted.size(); i += 2) random_tree.erase(inserted[i]);
    sorted = random_tree.keys_in_order();
    std::println("after erasing half: size {}, still sorted? {}, height {}",
                 random_tree.size(), std::ranges::is_sorted(sorted), random_tree.height());

    // sorted insertion order: the tree degenerates into a list
    BST list_tree;
    for (int k = 0; k < 2'000; ++k) list_tree.insert(k, "");
    std::println("2000 keys inserted in sorted order: height {}", list_tree.height());
}
```

**Ownership.** `root_` owns the root node, and each node's `left` and `right` own their subtrees. There is no destructor anywhere: destroying the `BST` destroys `root_`, which destroys its node, whose members destroy their subtrees. Running under AddressSanitizer with leak checking confirms nothing leaks, including after erasures.

**Pointer to the owning slot.** `insert` and `erase` walk the tree with a `std::unique_ptr<Node>*`, a pointer *to the owning pointer* (the root or a parent's `left`/`right`). That lets the code replace the owner in place (`*slot = std::make_unique<Node>(…)` or `*slot = std::move(n.right)`) without special cases for the root or for whether the node is a left or right child. When `*slot` is assigned, the node it previously owned is destroyed automatically. Careful with order: `*slot = std::move(n.right)` first moves the right subtree out of `n` and then destroys `n`, which is safe because the moved-from `n.right` is now null.

**Two-child erase.** The node's key and value are replaced by those of its in-order successor (the leftmost node of the right subtree), and the successor node, which has no left child, is spliced out. The BST order is preserved.

**Observers.** `find` and the traversals use plain `const Node*` obtained with `.get()`: they look, they don't own.

**Balance.** With 10 000 random keys the height is 32 (the expected height of a random BST grows like 4.31 ln n − 1.95 ln ln n, about 35 for n = 10 000), so operations take a few tens of steps. Inserting keys in sorted order produces a chain of height 1 999: every operation becomes O(n), and the recursive `height` and `in_order` recurse 2 000 deep (fine here, but a million would overflow the stack, and the recursive destruction would too). Balanced trees (red-black, AVL), as used by `std::map`, keep the height O(log n) by rotating nodes; Module 14 uses `std::map` directly.

**Extensions.** Make it a template `BST<Key, Value>` (Module 11); add an iterator so that it works with range-`for` (Module 15); implement AVL rotations and compare heights; write an iterative destructor so that degenerate trees of a million nodes don't overflow the stack.
:::
