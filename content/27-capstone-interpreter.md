---
title: "Capstone: An Interpreter for a Small Language"
part: Part VI · Capstones and Practice
focus: ★★★ Capstone
time: 10 h
summary: "How programming languages are implemented, in modern C++. Lexing text into tokens (std::variant, string_view, source positions); grammars, precedence and recursive-descent parsing into an abstract syntax tree; error reporting with std::expected and precise locations; evaluating the tree with std::visit; environments and scopes for variables; user-defined and recursive functions; built-in functions; a read-eval-print loop. Project: an interpreter for a small expression language with variables, arithmetic, comparisons, conditionals, functions and recursion, with friendly error messages."
---

Writing an interpreter is one of the best exercises in program design, and it touches much of this course: text processing (Module 18), `std::variant` and visitation (Module 10), ownership of tree structures (Module 7), recursion (Module 3), error handling with `std::expected` (Module 13) and lambdas (Module 17). The language built here is small, but its architecture (lexer, parser, abstract syntax tree, evaluator, environment) is the same as that of real interpreters and compilers, from Python and Lua to the front end of GCC and Clang.

## 27.1 The pipeline

:::flow From source text to a value
"let x = 2 * (3 + 4)" -> [lexer: characters to tokens] -> LET IDENT(x) '=' NUM(2) '*' '(' NUM(3) '+' NUM(4) ')'
tokens -> [parser: tokens to a tree, following the grammar] -> Let(x, Mul(Num 2, Add(Num 3, Num 4)))
tree -> [evaluator: walks the tree in an environment] -> x = 14
:::

1. The **lexer** (scanner, tokeniser) groups characters into **tokens**: numbers, identifiers, keywords, operators, punctuation. It discards whitespace and comments and records each token's position for error messages.
2. The **parser** checks that the tokens form a valid program according to a **grammar** and builds an **abstract syntax tree** (AST) whose shape encodes precedence and nesting.
3. The **evaluator** walks the tree, computing values, looking up variables in an **environment**, and calling functions.

## 27.2 Lexing

A token is a small value: a kind, the text it came from, and where it starts. `std::string_view` lets tokens refer to the source without copying:

```cpp
#include <cctype>
#include <print>
#include <string_view>
#include <vector>

enum class Kind { number, ident, op, lparen, rparen, end };

struct Token {
    Kind kind;
    std::string_view text;
    int column;
};

std::vector<Token> lex(std::string_view src) {
    std::vector<Token> out;
    std::size_t i = 0;
    while (i < src.size()) {
        unsigned char c = static_cast<unsigned char>(src[i]);
        if (std::isspace(c)) { ++i; continue; }
        std::size_t start = i;
        if (std::isdigit(c) || c == '.') {
            while (i < src.size() && (std::isdigit(static_cast<unsigned char>(src[i])) || src[i] == '.')) ++i;
            out.push_back({Kind::number, src.substr(start, i - start), static_cast<int>(start) + 1});
        } else if (std::isalpha(c) || c == '_') {
            while (i < src.size() && (std::isalnum(static_cast<unsigned char>(src[i])) || src[i] == '_')) ++i;
            out.push_back({Kind::ident, src.substr(start, i - start), static_cast<int>(start) + 1});
        } else if (c == '(' || c == ')') {
            out.push_back({c == '(' ? Kind::lparen : Kind::rparen, src.substr(i, 1), static_cast<int>(i) + 1});
            ++i;
        } else {
            out.push_back({Kind::op, src.substr(i, 1), static_cast<int>(i) + 1});
            ++i;
        }
    }
    out.push_back({Kind::end, "", static_cast<int>(src.size()) + 1});
    return out;
}

int main() {
    const char* names[] = {"number", "ident", "op", "lparen", "rparen", "end"};
    for (const Token& t : lex("area = pi * (r_1 + 0.5)^2"))
        std::println("col {:2}: {:<7} '{}'", t.column, names[static_cast<int>(t.kind)], t.text);
}
```

The tokens' `string_view`s point into the source string, so the source must outlive them, which is natural here (the source lives for the whole run).

## 27.3 Grammar and recursive descent

A grammar describes valid programs. Operator **precedence** and **associativity** are encoded by layering rules, one level per precedence:

```
expression := comparison
comparison := sum ( ('<' | '>' | '==') sum )?
sum        := product ( ('+' | '-') product )*        left-associative
product    := unary ( ('*' | '/') unary )*            left-associative
unary      := '-' unary | power                      so -2^2 = -(2^2), as in mathematics
power      := call ( '^' unary )?                     right-associative: 2^3^2 = 2^(3^2) = 2^9
call       := primary ( '(' arguments ')' )?
primary    := NUMBER | IDENT | '(' expression ')'
```

A **recursive-descent parser** has one function per rule, each calling the functions of the next-tighter level. Because `product` is called from `sum`, `*` binds tighter than `+`; the `*` loop produces left-associative trees, while `power` taking its right operand from `unary` (which leads back to `power`) produces right-associative ones. This simple, fast technique is what GCC and Clang use for C++ itself.

The **shunting-yard algorithm** (Dijkstra) is an alternative for expressions: it converts infix to postfix (reverse Polish) notation with an operator stack, which the exercise below implements.

:::quiz single
With the grammar above, how is `1 - 2 - 3 * 4 ^ 2` grouped?
- [ ] `1 - (2 - ((3 * 4) ^ 2))`
- [x] `(1 - 2) - (3 * (4 ^ 2))`
- [ ] `((1 - 2) - 3) * (4 ^ 2)`
- [ ] `1 - (2 - (3 * (4 ^ 2)))`
> `^` binds tightest, then `*`, then `-`. Subtraction is left-associative because `sum` loops and folds the operands from the left: `(1 - 2) - …`. The right operand of the second `-` is the whole product `3 * (4 ^ 2)`, which is 48, so the value is −1 − 48 = −49.
:::

## 27.4 The syntax tree and evaluation

The AST can be a class hierarchy (Module 10's project) or a **variant** of node types, each owning its children through `std::unique_ptr`. With the variant, evaluation is a `std::visit` over the node kinds, and adding a new *operation* on the tree (printing, evaluation, constant folding, type checking) is just another visitor:

```cpp
#include <cmath>
#include <memory>
#include <print>
#include <variant>

struct Num;
struct Bin;
using Node = std::variant<Num, Bin>;
using NodePtr = std::unique_ptr<Node>;

struct Num { double value; };
struct Bin { char op; NodePtr left, right; };

template <typename... Fs> struct overloaded : Fs... { using Fs::operator()...; };

double eval(const Node& n) {
    return std::visit(overloaded{
        [](const Num& x) { return x.value; },
        [](const Bin& b) {
            double l = eval(*b.left), r = eval(*b.right);
            switch (b.op) {
                case '+': return l + r;
                case '-': return l - r;
                case '*': return l * r;
                case '/': return l / r;
                default: return std::pow(l, r);
            }
        },
    }, n);
}

NodePtr num(double v) { return std::make_unique<Node>(Num{v}); }
NodePtr bin(char op, NodePtr l, NodePtr r) { return std::make_unique<Node>(Bin{op, std::move(l), std::move(r)}); }

int main() {
    auto tree = bin('-', bin('-', num(1), num(2)), bin('*', num(3), bin('^', num(4), num(2))));   // (1-2) - 3*4^2
    std::println("value = {}", eval(*tree));
}
```

### Environments and scope

Variables live in an **environment**: a map from names to values, linked to an enclosing environment for outer scopes. A lookup searches the current scope, then the enclosing ones; a function call creates a new scope for its parameters, whose parent is the scope where the function was **defined** (lexical scoping), so a function sees the globals of its definition, not the caller's locals.

:::quiz multi
Which statements are true? (Select all that apply.)
- [x] A recursive-descent parser uses one function per grammar rule
- [x] Precedence can be encoded by the order in which the rule functions call each other
- [ ] An AST must keep the parentheses of the source as separate nodes
- [x] With lexical scoping, a function body looks up free variables in the scope where the function was defined
- [ ] The lexer decides whether `a - b` is a subtraction or a negative number `-b`
> Recursive descent mirrors the grammar. Grouping is expressed by the tree's shape, so parentheses disappear after parsing. Lexical (static) scoping resolves names by the program's nesting, as in C++ itself. The lexer only produces an operator token; whether `-` is binary or unary is the parser's decision, from context.
:::

:::exercise A tokeniser with positions and errors
Write `std::expected<std::vector<Tok>, std::string> tokenize(std::string_view src)` for arithmetic expressions:

- `Tok` has `std::string text` and `int col` (1-based column);
- numbers: digits with an optional single decimal point (`3`, `2.5`, `.5` and `7.` are valid; `1.2.3` is an error);
- identifiers: a letter or `_`, then letters, digits or `_`;
- single-character tokens: `+ - * / ^ ( ) , =`;
- whitespace separates tokens; any other character is an error.

Errors return `std::unexpected("col N: …message…")`.

```cpp starter
#include <expected>
#include <string>
#include <string_view>
#include <vector>

struct Tok { std::string text; int col; };

std::expected<std::vector<Tok>, std::string> tokenize(std::string_view src) {
    return std::vector<Tok>{};
}
```

```cpp solution
#include <cctype>
#include <expected>
#include <format>
#include <string>
#include <string_view>
#include <vector>

struct Tok { std::string text; int col; };

std::expected<std::vector<Tok>, std::string> tokenize(std::string_view src) {
    std::vector<Tok> out;
    std::size_t i = 0;
    auto is = [&](std::size_t k, auto pred) { return k < src.size() && pred(static_cast<unsigned char>(src[k])); };
    while (i < src.size()) {
        unsigned char c = static_cast<unsigned char>(src[i]);
        int col = static_cast<int>(i) + 1;
        if (std::isspace(c)) { ++i; continue; }
        std::size_t start = i;
        if (std::isdigit(c) || c == '.') {
            int dots = 0;
            while (is(i, [](unsigned char d) { return std::isdigit(d) || d == '.'; })) {
                if (src[i] == '.' && ++dots > 1) return std::unexpected(std::format("col {}: malformed number", col));
                ++i;
            }
            if (i - start == 1 && src[start] == '.') return std::unexpected(std::format("col {}: '.' is not a number", col));
            out.push_back({std::string(src.substr(start, i - start)), col});
        } else if (std::isalpha(c) || c == '_') {
            while (is(i, [](unsigned char d) { return std::isalnum(d) || d == '_'; })) ++i;
            out.push_back({std::string(src.substr(start, i - start)), col});
        } else if (std::string_view("+-*/^(),=").contains(static_cast<char>(c))) {
            out.push_back({std::string(1, static_cast<char>(c)), col});
            ++i;
        } else {
            return std::unexpected(std::format("col {}: unexpected character '{}'", col, static_cast<char>(c)));
        }
    }
    return out;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    auto r = tokenize("f(x_1, 2.5) ^ .5");
    check("valid input", r.has_value());
    std::string joined;
    for (const auto& t : *r) joined += t.text + "|";
    check_eq("tokens", joined, std::string("f|(|x_1|,|2.5|)|^|.5|"));
    check_eq("column of 2.5", (*r)[4].col, 8);
    check_eq("column of .5", (*r)[7].col, 15);
    check_eq("trailing dot", tokenize("7.")->front().text, std::string("7."));
    auto bad = tokenize("1 + 2.3.4");
    check("malformed number", !bad && bad.error() == "col 5: malformed number");
    auto bad2 = tokenize("a $ b");
    check("bad character", !bad2 && bad2.error() == "col 3: unexpected character '$'");
    check("lone dot", !tokenize("3 + .").has_value());
    check("empty input", tokenize("   ")->empty());
    return check_done();
}
```

**Line by line.** Each branch consumes a maximal run of characters belonging to one token: the longest-match rule used by real lexers. The column is recorded before consuming, so errors and tokens point to where they start. The helper lambda `is(k, pred)` combines the bounds check with the character test, so the loops can't read past the end. Characters are converted to `unsigned char` before calling the `<cctype>` functions (Module 14). Returning `std::expected` lets the caller distinguish a valid empty token list (blank input) from an error, and carries a message with the exact column.
:::

:::exercise Shunting-yard to reverse Polish notation
Write `std::expected<double, std::string> evaluate(const std::vector<std::string>& tokens)` for tokens that are numbers or the operators `+ - * / ^` and parentheses (no unary minus). Use Dijkstra's **shunting-yard algorithm** to convert to postfix (RPN) with an operator stack, respecting precedence (`^` highest and right-associative; `* /` then `+ -`, both left-associative), then evaluate the postfix sequence with a value stack. Report mismatched parentheses, missing operands and division by zero as errors.

```cpp starter
#include <expected>
#include <string>
#include <vector>

std::expected<double, std::string> evaluate(const std::vector<std::string>& tokens) {
    return 0.0;
}
```

```cpp solution
#include <cmath>
#include <expected>
#include <string>
#include <vector>

namespace {
int precedence(const std::string& op) { return op == "^" ? 3 : (op == "*" || op == "/") ? 2 : 1; }
bool right_assoc(const std::string& op) { return op == "^"; }
bool is_op(const std::string& t) { return t == "+" || t == "-" || t == "*" || t == "/" || t == "^"; }
}

std::expected<double, std::string> evaluate(const std::vector<std::string>& tokens) {
    std::vector<std::string> output, ops;
    for (const auto& t : tokens) {
        if (is_op(t)) {
            while (!ops.empty() && is_op(ops.back()) &&
                   (precedence(ops.back()) > precedence(t) ||
                    (precedence(ops.back()) == precedence(t) && !right_assoc(t)))) {
                output.push_back(ops.back());
                ops.pop_back();
            }
            ops.push_back(t);
        } else if (t == "(") {
            ops.push_back(t);
        } else if (t == ")") {
            while (!ops.empty() && ops.back() != "(") { output.push_back(ops.back()); ops.pop_back(); }
            if (ops.empty()) return std::unexpected("mismatched ')'");
            ops.pop_back();                                   // discard the '('
        } else {
            output.push_back(t);                              // a number
        }
    }
    while (!ops.empty()) {
        if (ops.back() == "(") return std::unexpected("mismatched '('");
        output.push_back(ops.back());
        ops.pop_back();
    }

    std::vector<double> stack;
    for (const auto& t : output) {
        if (!is_op(t)) {
            try { stack.push_back(std::stod(t)); } catch (...) { return std::unexpected("bad number '" + t + "'"); }
            continue;
        }
        if (stack.size() < 2) return std::unexpected("missing operand for '" + t + "'");
        double b = stack.back(); stack.pop_back();
        double a = stack.back(); stack.pop_back();
        if (t == "+") stack.push_back(a + b);
        else if (t == "-") stack.push_back(a - b);
        else if (t == "*") stack.push_back(a * b);
        else if (t == "/") { if (b == 0) return std::unexpected("division by zero"); stack.push_back(a / b); }
        else stack.push_back(std::pow(a, b));
    }
    if (stack.size() != 1) return std::unexpected("malformed expression");
    return stack.back();
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    check_close("precedence", evaluate({"1", "+", "2", "*", "3"}).value(), 7.0, 0.0);
    check_close("parentheses", evaluate({"(", "1", "+", "2", ")", "*", "3"}).value(), 9.0, 0.0);
    check_close("left-assoc minus", evaluate({"10", "-", "4", "-", "3"}).value(), 3.0, 0.0);
    check_close("right-assoc power", evaluate({"2", "^", "3", "^", "2"}).value(), 512.0, 0.0);
    check_close("mixed", evaluate({"1", "-", "2", "-", "3", "*", "4", "^", "2"}).value(), -49.0, 0.0);
    check_close("division", evaluate({"7", "/", "2"}).value(), 3.5, 0.0);
    check_eq("division by zero", evaluate({"1", "/", "0"}).error(), std::string("division by zero"));
    check_eq("unclosed", evaluate({"(", "1", "+", "2"}).error(), std::string("mismatched '('"));
    check_eq("extra close", evaluate({"1", ")"}).error(), std::string("mismatched ')'"));
    check_eq("missing operand", evaluate({"1", "+"}).error(), std::string("missing operand for '+'"));
    return check_done();
}
```

**Line by line.** Numbers go straight to the output. An operator first pops operators of higher precedence (or equal precedence, for left-associative operators) to the output, so they are applied first, then waits on the stack itself. `(` waits on the stack until the matching `)` flushes everything above it. At the end the remaining operators are flushed; a leftover `(` means unbalanced parentheses. Evaluating RPN needs only a stack: each operator pops two operands (note the order: the second pop is the left operand) and pushes the result. The value stack must end with exactly one value, otherwise operands and operators didn't match. This is how calculators, Forth and many virtual machines evaluate expressions.
:::

## Challenge questions

**1.** Why do most interpreters compile the AST to a **bytecode** for a virtual machine instead of evaluating the tree directly, as this module does?

:::answer Answer
Tree-walking evaluation chases pointers between scattered heap nodes and makes a recursive (often virtual or variant-dispatched) call per node, which is cache-unfriendly and branch-heavy. A compact, linear bytecode (instructions in an array, operands on a stack or in registers) is faster to execute, can be optimised once (constant folding, peephole optimisation), stored, and later compiled further (just-in-time compilation to machine code, as in LuaJIT, V8, PyPy and the JVM). CPython compiles to bytecode; its "computed goto" dispatch loop and specialised instructions are a large part of its speed. Tree-walking remains the simplest correct design, ideal for small languages and prototypes.
:::

**2.** How would you add short-circuit evaluation (`a and b` doesn't evaluate `b` when `a` is false) to the evaluator, and why can't it be implemented as an ordinary built-in function?

:::answer Answer
Make `and`/`or` distinct AST nodes whose evaluator evaluates the left operand, inspects it, and only then decides whether to evaluate the right one. A built-in function receives already-evaluated arguments (the language uses eager evaluation for calls), so by the time it runs, `b` has been evaluated, including any side effects or errors (or infinite recursion) it causes. The same is true of `if` expressions and of C++'s own `&&`/`||` (which is why overloading them loses short-circuiting, Module 9). Lazy evaluation of arguments (as in Haskell, or with thunks/lambdas) is the alternative.
:::

**3.** A user writes `def f(n) = f(n - 1) + 1` and calls `f(10)`. What happens in this interpreter, and how should it be handled?

:::answer Answer
There is no base case, so the recursion never ends: each call recurses through several C++ evaluator frames, and eventually the C++ stack overflows, crashing the interpreter (a segmentation fault, not a language-level error). A robust interpreter limits the language's call depth (Python's `RecursionError` at depth 1000 by default): keep a depth counter in the evaluator, and report "maximum recursion depth exceeded" with a clean error when it exceeds a limit well below what the C++ stack can hold. The project implements exactly this.
:::

## Module project: an interpreter for "Calc"

**Goal.** Implement an interpreter for this language, reading statements line by line from standard input:

```
let r = 2.5                        # variables
area = 3.14159 * r ^ 2             # assignment of an expression (also prints it)
def sq(x) = x * x                  # functions, single expression body
def fact(n) = if n < 2 then 1 else n * fact(n - 1)    # recursion, conditionals
sq(3) + fact(5)                    # an expression statement prints its value
sqrt(2), sin(pi / 2)               # built-in functions and constants (comma-separated: several prints)
```

Requirements: numbers are doubles; operators `+ - * / ^`, unary minus, comparisons `< > <= >= == !=` (producing 1 or 0), `if … then … else …`; built-ins `sqrt sin cos exp log abs min max`, constants `pi e`; lexical scoping for function parameters; errors (syntax errors with column, undefined names, wrong argument counts, division by zero, recursion deeper than 500) are reported with a message and the interpreter continues with the next line; `#` starts a comment.

:::answer Full solution with line-by-line explanation
```cpp
#include <cctype>
#include <cmath>
#include <expected>
#include <format>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <numbers>
#include <print>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

// ================================ lexer ===========================================================
enum class T { num, ident, op, end };
struct Token { T kind; std::string text; int col; double value = 0; };

struct CalcError : std::runtime_error {
    int col;
    CalcError(int c, const std::string& msg) : std::runtime_error(msg), col(c) {}
};

std::vector<Token> lex(std::string_view s) {
    std::vector<Token> out;
    std::size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        int col = static_cast<int>(i) + 1;
        if (std::isspace(c)) { ++i; continue; }
        if (c == '#') break;                                       // comment to end of line
        if (std::isdigit(c) || c == '.') {
            std::size_t start = i;
            while (i < s.size() && (std::isdigit(static_cast<unsigned char>(s[i])) || s[i] == '.')) ++i;
            if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {        // optional exponent: 1e-12, 6.02E23
                std::size_t j = i + 1;
                if (j < s.size() && (s[j] == '+' || s[j] == '-')) ++j;
                if (j < s.size() && std::isdigit(static_cast<unsigned char>(s[j]))) {
                    i = j;
                    while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
                }
            }
            std::string text(s.substr(start, i - start));
            std::size_t used = 0;
            double v = 0;
            try { v = std::stod(text, &used); } catch (...) { used = 0; }
            if (used != text.size()) throw CalcError(col, "malformed number '" + text + "'");
            out.push_back({T::num, text, col, v});
        } else if (std::isalpha(c) || c == '_') {
            std::size_t start = i;
            while (i < s.size() && (std::isalnum(static_cast<unsigned char>(s[i])) || s[i] == '_')) ++i;
            out.push_back({T::ident, std::string(s.substr(start, i - start)), col});
        } else {
            std::string two(s.substr(i, 2));
            if (two == "<=" || two == ">=" || two == "==" || two == "!=") { out.push_back({T::op, two, col}); i += 2; continue; }
            if (std::string_view("+-*/^()<>=,").contains(static_cast<char>(c))) { out.push_back({T::op, std::string(1, static_cast<char>(c)), col}); ++i; continue; }
            throw CalcError(col, std::format("unexpected character '{}'", static_cast<char>(c)));
        }
    }
    out.push_back({T::end, "", static_cast<int>(s.size()) + 1});
    return out;
}

// ================================ AST ==============================================================
struct Expr;
using ExprPtr = std::shared_ptr<const Expr>;                    // immutable trees, shared by function definitions

struct Number { double value; };
struct Variable { std::string name; int col; };
struct Unary { char op; ExprPtr operand; };
struct Binary { std::string op; ExprPtr left, right; int col; };
struct If { ExprPtr cond, then_branch, else_branch; };
struct Call { std::string name; std::vector<ExprPtr> args; int col; };
struct Expr { std::variant<Number, Variable, Unary, Binary, If, Call> node; };

template <typename N> ExprPtr make(N n) { return std::make_shared<const Expr>(Expr{std::move(n)}); }

// ================================ parser (recursive descent) ===================================
class Parser {
public:
    explicit Parser(std::vector<Token> toks) : t_(std::move(toks)) {}

    const Token& peek() const { return t_[pos_]; }
    bool at_op(std::string_view op) const { return peek().kind == T::op && peek().text == op; }
    bool at_word(std::string_view w) const { return peek().kind == T::ident && peek().text == w; }
    const Token& next() { return t_[pos_++]; }
    void expect_op(std::string_view op) {
        if (!at_op(op)) throw CalcError(peek().col, std::format("expected '{}' but found '{}'", op, describe(peek())));
        ++pos_;
    }
    std::string expect_ident() {
        if (peek().kind != T::ident) throw CalcError(peek().col, std::format("expected a name but found '{}'", describe(peek())));
        return next().text;
    }
    bool done() const { return peek().kind == T::end; }

    ExprPtr expression() {
        if (at_word("if")) {
            next();
            auto c = expression();
            if (!at_word("then")) throw CalcError(peek().col, "expected 'then'");
            next();
            auto a = expression();
            if (!at_word("else")) throw CalcError(peek().col, "expected 'else'");
            next();
            auto b = expression();
            return make(If{c, a, b});
        }
        return comparison();
    }

private:
    static std::string describe(const Token& t) { return t.kind == T::end ? "end of line" : t.text; }

    ExprPtr comparison() {
        auto left = sum();
        for (std::string_view op : {"<", ">", "<=", ">=", "==", "!="}) {
            if (at_op(op)) { int col = next().col; return make(Binary{std::string(op), left, sum(), col}); }
        }
        return left;
    }
    ExprPtr sum() {
        auto left = product();
        while (at_op("+") || at_op("-")) { const Token& t = next(); left = make(Binary{t.text, left, product(), t.col}); }
        return left;
    }
    ExprPtr product() {
        auto left = unary();
        while (at_op("*") || at_op("/")) { const Token& t = next(); left = make(Binary{t.text, left, unary(), t.col}); }
        return left;
    }
    ExprPtr unary() {
        if (at_op("-")) { next(); return make(Unary{'-', unary()}); }
        return power();
    }
    ExprPtr power() {
        auto base = call();
        if (at_op("^")) { int col = next().col; return make(Binary{"^", base, unary(), col}); }   // right-associative
        return base;
    }
    ExprPtr call() {
        const Token& t = peek();
        if (t.kind == T::num) { next(); return make(Number{t.value}); }
        if (t.kind == T::ident) {
            if (t.text == "if" || t.text == "then" || t.text == "else" || t.text == "let" || t.text == "def")
                throw CalcError(t.col, std::format("unexpected keyword '{}'", t.text));
            Token name = next();
            if (!at_op("(")) return make(Variable{name.text, name.col});
            next();
            std::vector<ExprPtr> args;
            if (!at_op(")")) {
                args.push_back(expression());
                while (at_op(",")) { next(); args.push_back(expression()); }
            }
            expect_op(")");
            return make(Call{name.text, std::move(args), name.col});
        }
        if (at_op("(")) { next(); auto e = expression(); expect_op(")"); return e; }
        throw CalcError(t.col, std::format("unexpected '{}'", describe(t)));
    }

    std::vector<Token> t_;
    std::size_t pos_ = 0;
};

// ================================ evaluator ========================================================
struct Function { std::vector<std::string> params; ExprPtr body; };

class Interpreter {
public:
    Interpreter() {
        globals_["pi"] = std::numbers::pi;
        globals_["e"] = std::numbers::e;
        auto unary_fn = [](double (*f)(double)) { return [f](const std::vector<double>& a) { return f(a.at(0)); }; };
        builtins_["sqrt"] = {1, unary_fn(std::sqrt)};
        builtins_["sin"] = {1, unary_fn(std::sin)};
        builtins_["cos"] = {1, unary_fn(std::cos)};
        builtins_["exp"] = {1, unary_fn(std::exp)};
        builtins_["log"] = {1, unary_fn(std::log)};
        builtins_["abs"] = {1, unary_fn(std::fabs)};
        builtins_["min"] = {2, [](const std::vector<double>& a) { return std::min(a[0], a[1]); }};
        builtins_["max"] = {2, [](const std::vector<double>& a) { return std::max(a[0], a[1]); }};
    }

    void run_line(std::string_view line) {
        try {
            Parser p(lex(line));
            if (p.done()) return;                                   // blank or comment-only line
            if (p.at_word("def")) {                                 // def name(params) = body
                p.next();
                std::string name = p.expect_ident();
                p.expect_op("(");
                std::vector<std::string> params;
                if (!p.at_op(")")) {
                    params.push_back(p.expect_ident());
                    while (p.at_op(",")) { p.next(); params.push_back(p.expect_ident()); }
                }
                p.expect_op(")");
                p.expect_op("=");
                functions_[name] = Function{std::move(params), p.expression()};
                expect_end(p);
                std::println("defined {}({} parameter(s))", name, functions_[name].params.size());
                return;
            }
            bool is_let = p.at_word("let");
            if (is_let) p.next();
            if (is_let || is_assignment(line)) {                   // name = expression
                std::string name = p.expect_ident();
                p.expect_op("=");
                double v = eval(*p.expression(), {});
                expect_end(p);
                globals_[name] = v;
                std::println("{} = {}", name, v);
                return;
            }
            std::vector<double> values{eval(*p.expression(), {})};   // expression statement(s), comma-separated
            while (p.at_op(",")) { p.next(); values.push_back(eval(*p.expression(), {})); }
            expect_end(p);
            for (double v : values) std::println("{}", v);
        } catch (const CalcError& e) {
            std::println("  {}^", std::string(static_cast<std::size_t>(std::max(0, e.col - 1)), ' '));
            std::println("error at column {}: {}", e.col, e.what());
        }
    }

private:
    using Scope = std::map<std::string, double>;

    static bool is_assignment(std::string_view line) {            // NAME '=' but not '=='
        auto toks = lex(line);
        return toks.size() > 2 && toks[0].kind == T::ident && toks[1].kind == T::op && toks[1].text == "=";
    }
    static void expect_end(Parser& p) {
        if (!p.done()) throw CalcError(p.peek().col, std::format("unexpected '{}' after the expression", p.peek().text));
    }

    double eval(const Expr& e, const Scope& locals) {
        return std::visit([&](const auto& n) { return eval_node(n, locals); }, e.node);
    }

    double eval_node(const Number& n, const Scope&) { return n.value; }

    double eval_node(const Variable& v, const Scope& locals) {
        if (auto it = locals.find(v.name); it != locals.end()) return it->second;     // parameters first
        if (auto it = globals_.find(v.name); it != globals_.end()) return it->second;
        throw CalcError(v.col, std::format("undefined variable '{}'", v.name));
    }

    double eval_node(const Unary& u, const Scope& locals) { return -eval(*u.operand, locals); }

    double eval_node(const Binary& b, const Scope& locals) {
        double l = eval(*b.left, locals), r = eval(*b.right, locals);
        const std::string& op = b.op;
        if (op == "+") return l + r;
        if (op == "-") return l - r;
        if (op == "*") return l * r;
        if (op == "/") { if (r == 0) throw CalcError(b.col, "division by zero"); return l / r; }
        if (op == "^") return std::pow(l, r);
        if (op == "<") return l < r;
        if (op == ">") return l > r;
        if (op == "<=") return l <= r;
        if (op == ">=") return l >= r;
        if (op == "==") return l == r;
        return l != r;
    }

    double eval_node(const If& i, const Scope& locals) {              // only the chosen branch is evaluated
        return eval(*i.cond, locals) != 0 ? eval(*i.then_branch, locals) : eval(*i.else_branch, locals);
    }

    double eval_node(const Call& c, const Scope& locals) {
        std::vector<double> args;
        for (const auto& a : c.args) args.push_back(eval(*a, locals));
        if (auto it = builtins_.find(c.name); it != builtins_.end()) {
            if (args.size() != it->second.arity)
                throw CalcError(c.col, std::format("{} expects {} argument(s), got {}", c.name, it->second.arity, args.size()));
            return it->second.fn(args);
        }
        auto it = functions_.find(c.name);
        if (it == functions_.end()) throw CalcError(c.col, std::format("undefined function '{}'", c.name));
        const Function& f = it->second;
        if (args.size() != f.params.size())
            throw CalcError(c.col, std::format("{} expects {} argument(s), got {}", c.name, f.params.size(), args.size()));
        if (depth_ >= 500) throw CalcError(c.col, "maximum recursion depth (500) exceeded");
        Scope frame;                                                  // lexical scope: parameters + globals only
        for (std::size_t k = 0; k < args.size(); ++k) frame[f.params[k]] = args[k];
        ++depth_;
        struct DepthGuard { int& d; ~DepthGuard() { --d; } } guard{depth_};   // RAII: restored even on errors
        return eval(*f.body, frame);
    }

    struct Builtin { std::size_t arity; std::function<double(const std::vector<double>&)> fn; };
    std::map<std::string, double> globals_;
    std::map<std::string, Function> functions_;
    std::map<std::string, Builtin> builtins_;
    int depth_ = 0;
};

int main() {
    Interpreter calc;
    std::string line;
    while (std::getline(std::cin, line)) {
        std::println("> {}", line);
        calc.run_line(line);
    }
}
```

```stdin
# geometry
let r = 2.5
area = pi * r ^ 2
def sq(x) = x * x
def hyp(a, b) = sqrt(sq(a) + sq(b))
hyp(3, 4), 2 ^ 3 ^ 2, -2 ^ 2
def fact(n) = if n < 2 then 1 else n * fact(n - 1)
fact(10)
def fib(n) = if n < 2 then n else fib(n - 1) + fib(n - 2)
fib(20)
abs(sin(pi / 6) - 0.5) < 1e-12, max(2, 3)
x + 1
1 / (r - 2.5)
hyp(1)
def loop(n) = loop(n + 1)
loop(0)
3 * (4 + 5
let y = 2 $ 3
```

**Lexer.** It produces tokens with columns, accepts numbers with an optional exponent (`1e-12`), recognises two-character operators before one-character ones (longest match), parses numbers with `std::stod` and checks that the whole lexeme was consumed, and stops at `#` comments. Errors are thrown as `CalcError`, which carries the column.

**Parser.** One function per precedence level, as in section 27.3. `power` takes its right operand from `unary`, which leads back to `power`, giving right-associativity; the `while` loops in `sum` and `product` build left-associative trees; `unary` sits *above* `power`, so `-2 ^ 2` parses as `-(2 ^ 2) = −4`, as in mathematics (and Python). The sample compares `sin(π/6)` with 0.5 using a tolerance: an exact `==` would give 0, because the result is 0.49999999999999994. Keywords can't be used as variables. Every error points at the offending token's column.

**AST.** Nodes are a `std::variant` held through `std::shared_ptr<const Expr>`: trees are immutable after parsing, and a function definition can share its body tree safely. Evaluation dispatches with `std::visit` to an overload set of `eval_node` member functions, one per node type.

**Semantics.** Statements starting with `def` define functions; `let NAME = …` or `NAME = …` assign globals; anything else is an expression statement, and comma-separated expressions print several values. `if` is a separate node so that only the selected branch is evaluated (making recursion terminate). Calls evaluate their arguments, check the arity, and evaluate the body in a new scope containing only the parameters; free names in the body resolve to globals (lexical scoping, since all functions are defined at the top level). A depth counter, restored by an RAII guard even when an error propagates, turns runaway recursion into a clean language error rather than a C++ stack overflow.

**Errors.** Every error is a `CalcError` caught per line, so the interpreter reports it (with a caret under the column) and continues. (For an error inside a function body, such as the recursion limit, the column refers to the line where the function was defined; a production interpreter would also print a traceback of the calls.) The sample input triggers an undefined variable, a division by zero, a wrong argument count, the recursion limit, a missing parenthesis and a bad character.

**Extensions.** Add closures and anonymous functions (`fn x -> x * 2`) with captured environments; `and`/`or` with short-circuiting; strings and a `print` function; multi-line function bodies with `let … in …`; compile the AST to a stack-based bytecode and compare the speed of `fib(25)`; add a constant-folding pass as another visitor.
:::
