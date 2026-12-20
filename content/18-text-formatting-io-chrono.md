---
title: Text, Formatting, Files and Time
part: Part III · The Standard Library
focus: ★★ Important
time: 7 h
summary: Talking to the outside world. std::format and std::print in depth (fill, alignment, width, precision, signs, bases, positional and dynamic arguments, printing to stderr); file streams (ifstream, ofstream, fstream), open modes, error states and robust reading; string streams; binary files and why they need care; std::filesystem (paths, directory iteration, sizes, creating and removing); text encodings and UTF-8 in C++; std::chrono durations, clocks and time points, timing code correctly, and calendar dates with year_month_day. Project: a data-file toolkit that writes measurements to CSV and to a binary checkpoint with a checksum, reads both back, verifies them, and writes a formatted report.
---

Programs read input, write results, and often care about *when* things happen. This module covers the parts of the standard library that deal with the outside world: formatting text precisely, reading and writing files robustly, navigating the file system, handling text encodings, and measuring and representing time. The examples write files into the current directory, which works in the in-browser runner as well as on your own machine.

## 18.1 std::format in depth

`std::format`, `std::print` and `std::println` share one formatting language. A replacement field is `{arg-id:spec}`, where the spec has the form `[[fill]align][sign][#][0][width][.precision][type]`:

```cpp
#include <numbers>
#include <print>

int main() {
    double pi = std::numbers::pi;
    std::println("[{}]", pi);                    // shortest round-trip representation
    std::println("[{:.3f}] [{:10.3f}] [{:<10.3f}] [{:^10.3f}]", pi, pi, pi, pi);
    std::println("[{:*>12.5e}] [{:+.2f}] [{: .2f}]", pi, pi, pi);   // fill '*', scientific, signs
    std::println("[{:g}] [{:g}] [{:.3g}]", 0.0001234, 1234567890.0, pi);
    std::println("[{:d}] [{:x}] [{:#x}] [{:#b}] [{:o}] [{:08d}]", 255, 255, 255, 5, 8, 42);
    std::println("[{:>6}] [{:<6}] [{:^6}]", "ab", "ab", "ab");
    std::println("[{1} {0} {1}]", "world", "hello");               // positional arguments
    int w = 12, p = 4;
    std::println("[{:{}.{}f}]", pi, w, p);                          // dynamic width and precision
    std::println("{{literal braces}}");
}
```

Key facts:

- The format string is **checked at compile time**: a mismatch between a spec and an argument type (`{:d}` for a string) is a compile error, unlike C's `printf`.
- `{}` for a `double` prints the **shortest** decimal string that reads back to exactly the same value, so `0.1` prints as `0.1`, not `0.10000000000000001`; use `{:.17g}` to see all digits.
- `std::format` returns a `std::string`; `std::format_to(out, …)` writes into an output iterator (`std::back_inserter(buffer)`), avoiding allocations in loops.
- `std::print(stderr, …)` and `std::println(stderr, …)` write to standard error, for diagnostics.
- C++23 adds a debug format `{:?}` that prints strings quoted and escaped (`"tab\there"`), handy for logging; GCC supports it from version 15.
- With a runtime format string, use `std::vformat(fmt, std::make_format_args(args…))`.

Module 9 showed how to make your own types formattable with a `std::formatter` specialisation.

## 18.2 File streams

The `<fstream>` classes `std::ofstream` (write), `std::ifstream` (read) and `std::fstream` (both) are RAII types: opening happens in the constructor, closing in the destructor.

```cpp
#include <fstream>
#include <print>
#include <string>

int main() {
    {
        std::ofstream out("planets.txt");                       // creates or truncates
        if (!out) { std::println("cannot open for writing"); return 1; }
        out << "Mercury 0.387\nVenus 0.723\nEarth 1.000\nMars 1.524\n";
        std::println(out, "Jupiter {}", 5.203);                  // std::println works on streams too
    }                                                            // closed (and flushed) here

    std::ifstream in("planets.txt");
    if (!in) { std::println("cannot open for reading"); return 1; }
    std::string name;
    double au = 0.0;
    while (in >> name >> au) {                                   // stops at EOF or bad input
        std::println("{:<8} {:5.3f} AU = {:6.1f} million km", name, au, au * 149.598);
    }
    if (in.bad()) std::println("I/O error");
    else if (!in.eof()) std::println("stopped on bad data");

    std::ofstream log("planets.txt", std::ios::app);             // append mode
    log << "Saturn 9.537\n";
}
```

A stream has four state flags: `good`, `eof` (end of input reached), `fail` (a read or conversion failed, recoverable) and `bad` (a serious I/O error). Testing the stream as a condition (`if (in)`, `while (in >> x)`) checks `!fail()`. After a failed read, call `in.clear()` before reading again. Typical open modes: `std::ios::app` (append), `std::ios::binary`, `std::ios::in | std::ios::out`.

### Reading line by line

The robust pattern for text is to read whole lines with `std::getline` and parse each line separately (from a `std::istringstream`, or with `std::from_chars`), so a bad line can't derail the rest of the input:

```cpp
#include <fstream>
#include <print>
#include <sstream>
#include <string>

int main() {
    std::ofstream("matrix.txt") << "# a 3x3 matrix\n1 2 3\n4 five 6\n7 8 9\n";

    std::ifstream in("matrix.txt");
    std::string line;
    int line_no = 0;
    while (std::getline(in, line)) {
        ++line_no;
        if (line.empty() || line[0] == '#') continue;
        std::istringstream fields(line);
        double a, b, c;
        if (fields >> a >> b >> c) std::println("row {}: sum {}", line_no, a + b + c);
        else std::println("line {}: could not parse '{}'", line_no, line);
    }
}
```

`std::ostringstream` builds text in memory and `str()` returns it; `std::istringstream` parses from a string. With `std::format` available, `ostringstream` is mostly needed only for types that have an `operator<<` but no formatter.

### Binary files

Binary I/O writes the raw bytes of values: compact and fast (no conversion to text), but **not portable** unless you fix the byte order, the sizes (`std::int32_t`, not `int`) and the layout (no padding, no pointers inside). Use it only for trivially copyable types:

```cpp
#include <cstdint>
#include <fstream>
#include <print>
#include <type_traits>
#include <vector>

struct Sample {
    std::int32_t id;
    float value;
};
static_assert(std::is_trivially_copyable_v<Sample> && sizeof(Sample) == 8);

int main() {
    std::vector<Sample> data{{1, 0.5f}, {2, 1.25f}, {3, -3.0f}};
    {
        std::ofstream out("samples.bin", std::ios::binary);
        std::uint64_t n = data.size();
        out.write(reinterpret_cast<const char*>(&n), sizeof n);
        out.write(reinterpret_cast<const char*>(data.data()), static_cast<std::streamsize>(n * sizeof(Sample)));
    }
    std::ifstream in("samples.bin", std::ios::binary);
    std::uint64_t n = 0;
    in.read(reinterpret_cast<char*>(&n), sizeof n);
    std::vector<Sample> back(n);
    in.read(reinterpret_cast<char*>(back.data()), static_cast<std::streamsize>(n * sizeof(Sample)));
    std::println("read {} samples, ok: {}, last = ({}, {})", n, static_cast<bool>(in), back.back().id, back.back().value);
}
```

For data that must survive across machines and years, prefer a documented format: text (CSV, JSON), or a self-describing binary format such as HDF5, NetCDF or Protocol Buffers.

:::quiz multi
Which statements about streams are true? (Select all that apply.)
- [x] `while (in >> x)` stops both at the end of input and at the first value that can't be parsed
- [ ] After a failed read, further reads succeed automatically once valid data follows
- [x] An `std::ofstream` is flushed and closed when it is destroyed
- [x] Opening with `std::ios::app` appends instead of truncating
- [ ] Writing a `struct` containing a `std::string` with `write()` saves the string's characters
> A failed read sets `failbit`, and every later read does nothing until `clear()` is called. File streams are RAII objects. A `std::string` member holds a pointer (for long strings) and sizes; writing its bytes saves the pointer value, not the text, which is meaningless when read back.
:::

## 18.3 std::filesystem

`<filesystem>` (C++17) manipulates paths and the file system portably:

```cpp
#include <filesystem>
#include <fstream>
#include <print>

namespace fs = std::filesystem;

int main() {
    fs::path dir = fs::current_path() / "demo_dir";                  // operator/ joins paths
    fs::create_directories(dir / "raw");
    std::ofstream(dir / "raw" / "a.csv") << "1,2,3\n";
    std::ofstream(dir / "raw" / "b.csv") << "4,5,6,7,8,9\n";
    std::ofstream(dir / "notes.txt") << "hello\n";

    fs::path p = dir / "raw" / "b.csv";
    std::println("filename {}, stem {}, extension {}, parent {}",
                 p.filename().string(), p.stem().string(), p.extension().string(), p.parent_path().filename().string());

    std::uintmax_t total = 0;
    for (const auto& entry : fs::recursive_directory_iterator(dir)) {
        if (entry.is_regular_file()) {
            total += entry.file_size();
            std::println("  {:<10} {:>3} bytes", entry.path().filename().string(), entry.file_size());
        }
    }
    std::println("total {} bytes; exists(a.csv)? {}", total, fs::exists(dir / "raw" / "a.csv"));
    fs::rename(dir / "notes.txt", dir / "readme.txt");
    std::println("removed {} entries", fs::remove_all(dir));
}
```

Most functions come in a throwing version and an overload taking `std::error_code&` (Module 13). `path` handles the platform's separator and encoding; convert to text with `.string()`.

## 18.4 Text and encodings

A `std::string` is a sequence of **bytes**, not characters. Modern text is almost always **UTF-8**, which encodes each Unicode code point in 1–4 bytes: ASCII characters take one byte, `é` two, `€` and most CJK characters three, emoji four. So `size()` counts bytes, indexing gives bytes, and functions like `toupper` only work on ASCII:

```cpp
#include <print>
#include <string>
#include <string_view>

std::size_t count_code_points(std::string_view s) {
    std::size_t n = 0;
    for (unsigned char c : s) {
        if ((c & 0xC0) != 0x80) ++n;          // count every byte that is not a continuation byte (10xxxxxx)
    }
    return n;
}

int main() {
    std::string word = "naïve café: 3€ 😀";
    std::println("'{}' has {} bytes and {} code points", word, word.size(), count_code_points(word));
    for (unsigned char c : std::string("é")) std::print("{:#04x} ", c);
    std::println("<- the 2 UTF-8 bytes of 'é'");
    std::u8string u8 = u8"Grüße";             // char8_t: explicitly UTF-8 (C++20)
    std::println("u8string of {} code units", u8.size());
}
```

Even counting code points isn't counting *characters as users see them*: `é` can also be written as `e` plus a combining accent, and many emoji are sequences of several code points. Serious text processing (case conversion, normalisation, collation, word breaking) needs a library such as ICU. For most scientific and systems code the rule is simple: store UTF-8 in `std::string`, treat it as opaque bytes, and never split it in the middle of a multi-byte sequence.

## 18.5 std::chrono: durations, clocks and time points

`<chrono>` represents time with types, so that seconds can't be confused with milliseconds:

- a **duration** is a count of ticks of some period: `std::chrono::seconds`, `milliseconds`, `nanoseconds`, or `duration<double>` for fractional seconds;
- a **clock** gives the current **time point**: `steady_clock` (monotonic, for measuring intervals), `system_clock` (wall-clock time, can jump when the clock is adjusted);
- a **time point** is a duration since a clock's epoch.

```cpp
#include <chrono>
#include <cmath>
#include <print>
#include <thread>

int main() {
    using namespace std::chrono_literals;
    using namespace std::chrono;

    auto d = 1h + 30min + 15s;                                  // a duration in seconds
    std::println("{} = {} min = {:.3f} h", d, duration_cast<minutes>(d).count(), duration<double, std::ratio<3600>>(d).count());
    milliseconds ms = 2s;                                       // lossless conversions are implicit
    // seconds s = 2500ms;                                      // error: would lose precision
    auto s = duration_cast<seconds>(2500ms);                    // explicit truncation
    std::println("{} -> {}; rounded {}", ms, s, round<seconds>(2500ms));

    auto t0 = steady_clock::now();                              // timing code: use steady_clock
    double acc = 0.0;
    for (int i = 1; i <= 2'000'000; ++i) acc += std::sin(i) / i;
    auto elapsed = steady_clock::now() - t0;
    std::println("sum {:.6f} computed in {:.2f} ms", acc, duration<double, std::milli>(elapsed).count());

    std::this_thread::sleep_for(20ms);
    std::println("slept; total since t0 at least {} ms", duration_cast<milliseconds>(steady_clock::now() - t0).count());
}
```

Timing rules: always use `steady_clock` (never `system_clock`) for intervals; time enough work to be well above the clock resolution; repeat measurements and look at the minimum or median; and compile with optimisation, or you're timing the debug build (Module 22 is about measuring performance properly).

### Calendar dates

C++20 added a calendar library built on `system_clock`'s `days`:

```cpp
#include <chrono>
#include <print>

int main() {
    using namespace std::chrono;
    year_month_day launch = 1969y / July / 16;
    year_month_day landing = 1969y / July / 20;
    auto days_between = sys_days{landing} - sys_days{launch};
    std::println("{} to {}: {} days; landing was a {}", launch, landing, days_between.count(), weekday{sys_days{landing}});

    year_month_day d = 2024y / February / 29;
    std::println("{} valid? {}; 2023-02-29 valid? {}", d, d.ok(), (2023y / February / 29).ok());
    auto next_month = d + months{1};                             // calendar arithmetic on fields
    std::println("one month after {} is {}", d, next_month);
    auto last = year_month_day_last{2025y, month_day_last{February}};
    std::println("last day of Feb 2025: {}", year_month_day{last});

    auto stamp = sys_days{2026y / March / 14} + 13h + 37min;
    std::println("{:%Y-%m-%d %H:%M} (ISO week day {:%u})", stamp, stamp);
}
```

`year_month_day::ok()` checks validity; arithmetic with `months` and `years` works on the fields (it can produce invalid dates like January 31 plus one month, which `ok()` reports); converting to `sys_days` gives a count of days for exact differences. Time zones (`std::chrono::zoned_time`) are also standardised, with library support arriving in recent compilers.

:::quiz single
Which call prints `[  3.14]`?
- [ ] `std::println("[{:6.3f}]", 3.14159)`
- [x] `std::println("[{:6.2f}]", 3.14159)`
- [ ] `std::println("[{:<6.2f}]", 3.14159)`
- [ ] `std::println("[{:06.2f}]", 3.14159)`
> Width 6 with 2 decimals gives `3.14` right-aligned (the default for numbers) in 6 columns: two spaces then `3.14`. `.3f` would print `3.142`; `<` would left-align (`3.14  `); `0` pads with zeros (`003.14`).
:::

:::exercise Formatting a report table
Write `std::string format_table(const std::vector<std::string>& names, const std::vector<double>& values, int precision)` returning a text table:

- the first column is left-aligned and as wide as the longest name (at least 4, the width of the header `name`);
- the second column is right-aligned, header `value`, each number with `precision` decimals and a width equal to the longest formatted number (at least 5);
- a separator line of `-` under the header, as wide as the table (the two column widths plus 3 for the `" | "` between them);
- each line ends with `\n`; there is no trailing space.

For `{"H", "Helium"}` and `{1.008, 4.0026}` with precision 3:

```
name   | value
-------+------
H      | 1.008
Helium | 4.003
```

(with the separator as wide as each row).

```cpp starter
#include <string>
#include <vector>

std::string format_table(const std::vector<std::string>& names, const std::vector<double>& values, int precision) {
    return "";
}
```

```cpp solution
#include <algorithm>
#include <format>
#include <string>
#include <vector>

std::string format_table(const std::vector<std::string>& names, const std::vector<double>& values, int precision) {
    std::vector<std::string> nums;
    for (double v : values) nums.push_back(std::format("{:.{}f}", v, precision));
    std::size_t w1 = 4, w2 = 5;
    for (const auto& n : names) w1 = std::max(w1, n.size());
    for (const auto& s : nums) w2 = std::max(w2, s.size());

    std::string out = std::format("{:<{}} | {:>{}}\n", "name", w1, "value", w2);
    out += std::string(w1 + 1, '-') + "+" + std::string(w2 + 1, '-') + "\n";
    for (std::size_t i = 0; i < names.size(); ++i)
        out += std::format("{:<{}} | {:>{}}\n", names[i], w1, nums[i], w2);
    return out;
}
```

```cpp tests
#include <string>
#include <vector>
int main() {
    std::string t = format_table({"H", "Helium"}, {1.008, 4.0026}, 3);
    check_eq("example table", t, std::string("name   | value\n-------+------\nH      | 1.008\nHelium | 4.003\n"));
    std::string u = format_table({"x"}, {-12345.678}, 1);
    check_eq("wide numbers", u, std::string("name |    value\n-----+---------\nx    | -12345.7\n"));
    std::string e = format_table({}, {}, 2);
    check_eq("empty table", e, std::string("name | value\n-----+------\n"));
    return check_done();
}
```

**Line by line.** The numbers are formatted first, because their widths determine the column width; `{:.{}f}` takes the precision as an extra argument (dynamic precision). Widths are also dynamic: `{:<{}}` left-aligns in a width given by the next argument. The separator line is built from the same widths, `w1 + 1` dashes, a `+` under the `|`, and `w2 + 1` dashes, so it lines up with the ` | ` column separator. Computing widths from the data rather than hard-coding them is what makes such tables robust.
:::

:::exercise Date arithmetic with chrono
Using `std::chrono` calendar types, write:

- `int days_between(int y1, unsigned m1, unsigned d1, int y2, unsigned m2, unsigned d2)`: the signed number of days from the first date to the second.
- `std::string weekday_name(int y, unsigned m, unsigned d)`: `"Monday"` … `"Sunday"`.
- `int day_of_year(int y, unsigned m, unsigned d)`: 1 for January 1.
- `bool is_valid(int y, unsigned m, unsigned d)`.

```cpp starter
#include <string>

int days_between(int y1, unsigned m1, unsigned d1, int y2, unsigned m2, unsigned d2) { return 0; }
std::string weekday_name(int y, unsigned m, unsigned d) { return ""; }
int day_of_year(int y, unsigned m, unsigned d) { return 0; }
bool is_valid(int y, unsigned m, unsigned d) { return true; }
```

```cpp solution
#include <chrono>
#include <string>

using namespace std::chrono;

static sys_days to_days(int y, unsigned m, unsigned d) {
    return sys_days{year{y} / month{m} / day{d}};
}

int days_between(int y1, unsigned m1, unsigned d1, int y2, unsigned m2, unsigned d2) {
    return static_cast<int>((to_days(y2, m2, d2) - to_days(y1, m1, d1)).count());
}

std::string weekday_name(int y, unsigned m, unsigned d) {
    static const char* names[] = {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"};
    return names[weekday{to_days(y, m, d)}.c_encoding()];       // c_encoding: Sunday = 0
}

int day_of_year(int y, unsigned m, unsigned d) {
    return static_cast<int>((to_days(y, m, d) - to_days(y, 1, 1)).count()) + 1;
}

bool is_valid(int y, unsigned m, unsigned d) {
    return (year{y} / month{m} / day{d}).ok();
}
```

```cpp tests
#include <string>
int main() {
    check_eq("Apollo 11 launch to landing", days_between(1969, 7, 16, 1969, 7, 20), 4);
    check_eq("negative difference", days_between(2000, 1, 2, 2000, 1, 1), -1);
    check_eq("a leap century", days_between(2000, 1, 1, 2001, 1, 1), 366);
    check_eq("a non-leap century", days_between(1900, 1, 1, 1901, 1, 1), 365);
    check_eq("epoch weekday", weekday_name(1970, 1, 1), std::string("Thursday"));
    check_eq("moon landing weekday", weekday_name(1969, 7, 20), std::string("Sunday"));
    check_eq("day of year Jan 1", day_of_year(2026, 1, 1), 1);
    check_eq("day of year Dec 31 leap", day_of_year(2024, 12, 31), 366);
    check("Feb 29 2024 valid", is_valid(2024, 2, 29));
    check("Feb 29 2023 invalid", !is_valid(2023, 2, 29));
    check("April 31 invalid", !is_valid(2026, 4, 31));
    check("month 13 invalid", !is_valid(2026, 13, 1));
    return check_done();
}
```

**Line by line.** `year{y} / month{m} / day{d}` builds a `year_month_day` with the `/` operator syntax; converting it to `sys_days` gives a count of days since 1970-01-01, so differences between dates are exact integers, with leap years (including the century rules) handled by the library. `weekday` constructed from `sys_days` gives the day of the week, and `c_encoding()` numbers it 0 (Sunday) to 6, as C's `tm_wday` does. The day of the year is the difference from January 1 of the same year, plus 1. `ok()` validates month and day against the year, so February 29 is valid only in leap years.
:::

## Challenge questions

**1.** Why does `std::println("{}", 0.1 + 0.2)` print `0.30000000000000004` while `printf("%f", 0.1 + 0.2)` prints `0.300000`? Which output is "right"?

:::answer Answer
`std::format`'s default for floating point is the **shortest round-trip** representation: the shortest decimal string that converts back to exactly the same `double`. The sum `0.1 + 0.2` is not the same double as `0.3`, so it needs 17 significant digits to be distinguished. `%f` always rounds to 6 decimal places, hiding the difference. Both are correct for their purpose: the `std::format` default is exact (no information is lost, ideal for logs and data files), while fixed precision is for human-readable reports. Choose explicitly with `{:.6f}` or `{:.17g}`.
:::

**2.** A program reading a 2 GB text file of numbers with `while (in >> x)` takes 30 s. What makes it slow, and how can you speed it up by 10× or more?

:::answer Answer
Formatted stream extraction is slow: each `>>` goes through the stream's sentry, locale facets (`num_get`), virtual calls and per-character buffer checks. Faster approaches: read large chunks (or the whole file, or memory-map it) into a buffer and parse with `std::from_chars`, which is locale-free and allocation-free and typically 10–50× faster; if you must use streams, call `std::ios::sync_with_stdio(false)` for `cin` and give the file stream a large buffer. For truly large numeric data, use a binary format instead of text.
:::

**3.** Why must interval timing use `steady_clock` rather than `system_clock`, and what can go wrong with `high_resolution_clock`?

:::answer Answer
`system_clock` tracks wall-clock time, which can be adjusted at any moment (NTP corrections, the user changing the time, leap-second smearing), so a measured interval can be wrong or even negative. `steady_clock` is guaranteed monotonic: it never goes backwards, which is what interval measurement needs. `high_resolution_clock` is just an alias for one of the two (it's `system_clock` in libstdc++ and `steady_clock` in libc++ and MSVC), so its steadiness isn't portable; the standard itself recommends not using it.
:::

## Module project: a data-file toolkit

**Goal.** A small toolkit that exercises everything in this module:

1. Generate a day of simulated measurements (one per 10 minutes: timestamp, temperature, humidity) with timestamps from `std::chrono`.
2. Write them to a **CSV** file with a header, using `std::println` on an `std::ofstream`, timestamps in ISO 8601 format.
3. Write the same data to a **binary checkpoint**: a small header (magic number, version, record count), the records, and a 32-bit **checksum** (FNV-1a) of the payload.
4. Read the CSV back with `std::getline` and `std::from_chars`, and the checkpoint with `read()`, verifying the magic number, version and checksum; deliberately corrupt one byte of a copy and show that the checksum catches it.
5. Use `std::filesystem` to list the files with their sizes, and write a formatted text **report** with daily statistics.
6. Time each step with `steady_clock`.

:::answer Full solution with line-by-line explanation
```cpp
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <optional>
#include <print>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

namespace fs = std::filesystem;
using namespace std::chrono;

struct Record {                                   // fixed-size, trivially copyable: safe for binary I/O
    std::int64_t unix_seconds;
    float temperature;
    float humidity;
};
static_assert(std::is_trivially_copyable_v<Record> && sizeof(Record) == 16);

struct Header {
    std::array<char, 4> magic{'M', 'E', 'A', 'S'};
    std::uint32_t version = 1;
    std::uint64_t count = 0;
};

std::uint32_t fnv1a(const void* data, std::size_t n) {              // FNV-1a 32-bit hash
    auto* p = static_cast<const unsigned char*>(data);
    std::uint32_t h = 2166136261u;
    for (std::size_t i = 0; i < n; ++i) { h ^= p[i]; h *= 16777619u; }
    return h;
}

std::vector<Record> simulate() {
    std::vector<Record> rs;
    sys_seconds start = sys_days{2026y / June / 21};
    for (int k = 0; k < 144; ++k) {
        auto t = start + minutes{10 * k};
        double hours = k / 6.0;
        double temp = 18.0 + 7.0 * std::sin((hours - 9.0) * 3.141592653589793 / 12.0) + 0.3 * std::sin(17.0 * k);
        double hum = 70.0 - 2.0 * (temp - 18.0);
        rs.push_back({t.time_since_epoch().count(), static_cast<float>(temp), static_cast<float>(hum)});
    }
    return rs;
}

void write_csv(const fs::path& p, const std::vector<Record>& rs) {
    std::ofstream out(p);
    std::println(out, "time,temperature,humidity");
    for (const auto& r : rs)
        std::println(out, "{:%Y-%m-%dT%H:%M}Z,{:.2f},{:.1f}", sys_seconds{seconds{r.unix_seconds}}, r.temperature, r.humidity);
}

std::optional<Record> parse_csv_line(std::string_view line) {
    // expected: YYYY-MM-DDTHH:MMZ,temp,hum
    if (line.size() < 18 || line[4] != '-' || line[10] != 'T' || line[16] != 'Z' || line[17] != ',') return std::nullopt;
    auto num = [&](std::size_t pos, std::size_t len) {
        int v = 0;
        std::from_chars(line.data() + pos, line.data() + pos + len, v);
        return v;
    };
    year_month_day ymd{year{num(0, 4)}, month{static_cast<unsigned>(num(5, 2))}, day{static_cast<unsigned>(num(8, 2))}};
    if (!ymd.ok()) return std::nullopt;
    sys_seconds t = sys_days{ymd} + hours{num(11, 2)} + minutes{num(14, 2)};
    std::string_view rest = line.substr(18);
    auto comma = rest.find(',');
    if (comma == std::string_view::npos) return std::nullopt;
    Record r{t.time_since_epoch().count(), 0.0f, 0.0f};
    auto a = std::from_chars(rest.data(), rest.data() + comma, r.temperature);
    auto b = std::from_chars(rest.data() + comma + 1, rest.data() + rest.size(), r.humidity);
    if (a.ec != std::errc{} || b.ec != std::errc{}) return std::nullopt;
    return r;
}

std::vector<Record> read_csv(const fs::path& p) {
    std::ifstream in(p);
    std::string line;
    std::getline(in, line);                                         // header
    std::vector<Record> rs;
    while (std::getline(in, line))
        if (auto r = parse_csv_line(line)) rs.push_back(*r);
    return rs;
}

void write_checkpoint(const fs::path& p, const std::vector<Record>& rs) {
    std::ofstream out(p, std::ios::binary);
    Header h;
    h.count = rs.size();
    std::uint32_t sum = fnv1a(rs.data(), rs.size() * sizeof(Record));
    out.write(reinterpret_cast<const char*>(&h), sizeof h);
    out.write(reinterpret_cast<const char*>(rs.data()), static_cast<std::streamsize>(rs.size() * sizeof(Record)));
    out.write(reinterpret_cast<const char*>(&sum), sizeof sum);
}

std::optional<std::vector<Record>> read_checkpoint(const fs::path& p, std::string& why) {
    std::ifstream in(p, std::ios::binary);
    Header h;
    if (!in.read(reinterpret_cast<char*>(&h), sizeof h)) { why = "truncated header"; return std::nullopt; }
    if (h.magic != Header{}.magic) { why = "bad magic number"; return std::nullopt; }
    if (h.version != 1) { why = "unsupported version"; return std::nullopt; }
    std::vector<Record> rs(h.count);
    std::uint32_t stored = 0;
    in.read(reinterpret_cast<char*>(rs.data()), static_cast<std::streamsize>(h.count * sizeof(Record)));
    in.read(reinterpret_cast<char*>(&stored), sizeof stored);
    if (!in) { why = "truncated data"; return std::nullopt; }
    if (fnv1a(rs.data(), rs.size() * sizeof(Record)) != stored) { why = "checksum mismatch"; return std::nullopt; }
    return rs;
}

template <typename F>
auto timed(const char* what, F f) {
    auto t0 = steady_clock::now();
    auto result = f();
    std::println("{:<22} {:7.3f} ms", what, duration<double, std::milli>(steady_clock::now() - t0).count());
    return result;
}

int main() {
    fs::path dir = "toolkit_out";
    fs::create_directories(dir);
    auto data = timed("simulate", [] { return simulate(); });
    timed("write CSV", [&] { write_csv(dir / "day.csv", data); return 0; });
    timed("write checkpoint", [&] { write_checkpoint(dir / "day.bin", data); return 0; });
    auto csv = timed("read CSV", [&] { return read_csv(dir / "day.csv"); });
    std::string why;
    auto bin = timed("read checkpoint", [&] { return read_checkpoint(dir / "day.bin", why); });

    std::println("\nCSV: {} records; checkpoint: {}", csv.size(), bin ? std::format("{} records, checksum OK", bin->size()) : why);
    bool same = bin && std::ranges::equal(*bin, data, [](const Record& a, const Record& b) {
        return std::memcmp(&a, &b, sizeof a) == 0; });
    double max_csv_err = 0;
    for (std::size_t i = 0; i < csv.size(); ++i) max_csv_err = std::max<double>(max_csv_err, std::abs(csv[i].temperature - data[i].temperature));
    std::println("binary round trip exact: {}; CSV round trip max temperature error {:.4f} (2 decimals written)", same, max_csv_err);

    fs::copy_file(dir / "day.bin", dir / "corrupt.bin", fs::copy_options::overwrite_existing);
    {
        std::fstream f(dir / "corrupt.bin", std::ios::in | std::ios::out | std::ios::binary);
        f.seekp(100);                                             // flip one byte in the payload
        char c = 0; f.seekg(100); f.read(&c, 1); c ^= 0x01; f.seekp(100); f.write(&c, 1);
    }
    auto bad = read_checkpoint(dir / "corrupt.bin", why);
    std::println("corrupted copy: {}", bad ? "accepted?!" : "rejected (" + why + ")");

    std::println("\nfiles in {}:", dir.string());
    std::vector<fs::directory_entry> entries(fs::directory_iterator(dir), fs::directory_iterator{});
    std::ranges::sort(entries, {}, [](const auto& e) { return e.path().filename().string(); });
    for (const auto& e : entries) std::println("  {:<12} {:>6} bytes", e.path().filename().string(), e.file_size());

    auto [tmin, tmax] = std::ranges::minmax(data, {}, &Record::temperature);
    double tmean = 0;
    for (const auto& r : data) tmean += r.temperature;
    tmean /= static_cast<double>(data.size());
    std::ofstream report(dir / "report.txt");
    std::println(report, "Daily report for {}", year_month_day{floor<days>(sys_seconds{seconds{data.front().unix_seconds}})});
    std::println(report, "{:-<40}", "");
    std::println(report, "{:<16}{:>8.2f} C at {:%H:%M}", "minimum", tmin.temperature, sys_seconds{seconds{tmin.unix_seconds}});
    std::println(report, "{:<16}{:>8.2f} C at {:%H:%M}", "maximum", tmax.temperature, sys_seconds{seconds{tmax.unix_seconds}});
    std::println(report, "{:<16}{:>8.2f} C", "mean", tmean);
    report.close();
    std::ifstream back(dir / "report.txt");
    std::string line;
    std::println("");
    while (std::getline(back, line)) std::println("{}", line);
    fs::remove_all(dir);
}
```

**Records.** `Record` uses fixed-width types and has no padding (8 + 4 + 4 = 16 bytes, checked by `static_assert`), so its bytes can be written and read directly. Timestamps are stored as seconds since the Unix epoch and converted to and from `sys_seconds` when formatting or parsing.

**CSV.** `std::println(out, …)` writes formatted lines to the file stream; the `chrono` format spec `{:%Y-%m-%dT%H:%M}` prints ISO 8601 timestamps. Parsing reads whole lines and decodes fixed positions with `std::from_chars`, validates the date with `ok()`, and skips malformed lines. Writing temperatures with 2 decimals loses precision, so the CSV round trip has errors up to 0.005, while the binary round trip is exact (byte-for-byte equal, checked with `memcmp`).

**Binary checkpoint.** A header with a **magic number** (to recognise the file type) and a **version** (to evolve the format later), then the payload, then an FNV-1a checksum. Reading validates each part and reports precisely what is wrong. Flipping a single bit in a copy (using an `fstream` opened for reading and writing, with `seekg`/`seekp`) makes the checksum mismatch, so the corruption is detected. (This format is not portable between machines of different endianness; a production format would fix the byte order.)

**Files and timing.** `directory_iterator` lists the output files, sorted by name with a projection; `steady_clock` times each step through a small generic `timed` helper that runs any lambda and passes its result through. Everything is created in a scratch directory that `remove_all` deletes at the end.

**Extensions.** Write and read the checkpoint in little-endian order explicitly (`std::endian` and `std::byteswap`, C++23) so that it is portable; compress the CSV; add a JSON export; accept the output directory as a command-line argument; use `std::chrono::zoned_time` to print local times.
:::
