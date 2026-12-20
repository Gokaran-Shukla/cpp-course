// ---------------- C++ Mastery test harness ----------------
#include <cmath>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>
namespace cm {
inline int pass_ = 0, fail_ = 0;
inline void report_(bool ok, std::string_view label, const std::string& msg) {
    if (ok) { ++pass_; std::cout << "\n@@CM:PASS@@" << label << std::endl; }
    else { ++fail_; std::cout << "\n@@CM:FAIL@@" << label << "@@" << msg << std::endl; }
}
template <class T> std::string show_(const T& v) {
    if constexpr (requires(std::ostream& os) { os << v; }) {
        std::ostringstream os; os.precision(12); os << v; return os.str();
    } else if constexpr (requires { v.begin(); v.end(); }) {
        std::string s = "{"; bool first = true;
        for (const auto& x : v) { if (!first) s += ", "; s += show_(x); first = false; }
        return s + "}";
    } else { return "(unprintable)"; }
}
inline std::string show_(const std::string& s) { return "\"" + s + "\""; }
inline std::string show_(const char* s) { return show_(std::string(s)); }
inline std::string show_(bool b) { return b ? "true" : "false"; }
}  // namespace cm
inline void check(std::string_view label, bool cond) { cm::report_(cond, label, "condition is false"); }
template <class A, class B> void check_eq(std::string_view label, const A& got, const B& expected) {
    bool ok = (got == expected);
    cm::report_(ok, label, ok ? "" : "got " + cm::show_(got) + ", expected " + cm::show_(expected));
}
inline void check_close(std::string_view label, double got, double expected, double tol) {
    bool ok = std::abs(got - expected) <= tol;                 // false for NaN
    cm::report_(ok, label, ok ? "" : "got " + cm::show_(got) + ", expected " + cm::show_(expected) +
                                         " (tolerance " + cm::show_(tol) + ")");
}
inline void check_close(std::string_view label, const std::vector<double>& got, const std::vector<double>& expected,
                        double tol) {
    bool ok = got.size() == expected.size();
    for (std::size_t i = 0; ok && i < got.size(); ++i) ok = std::abs(got[i] - expected[i]) <= tol;
    cm::report_(ok, label, ok ? "" : "got " + cm::show_(got) + ", expected " + cm::show_(expected));
}
inline int check_done() {
    std::cout << "\n@@CM:END@@" << cm::pass_ << "/" << (cm::pass_ + cm::fail_) << std::endl;
    return cm::fail_ != 0 ? 1 : 0;
}
// ---------------- end of harness ----------------
