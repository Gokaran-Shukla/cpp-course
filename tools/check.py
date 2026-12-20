#!/usr/bin/env python3
"""Compile and run every C++ example in the course with g++ 14 (C++23, strict warnings, AddressSanitizer and
UndefinedBehaviorSanitizer), and validate every exercise: the solution must pass all checks and the starter must not.

usage: tools/check.py [glob]      e.g.  tools/check.py "07-*"
       SHOW=1 tools/check.py "07-*"   also print each program's output
       SLOW=2 ...                     report programs that run longer than 2 s
"""
from __future__ import annotations
import os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = (ROOT / "assets" / "harness.hpp").read_text()
CXX = os.environ.get("CXX", "g++-14")
BASE = [CXX, "-std=c++23", "-D_GLIBCXX_USE_TBB_PAR_BACKEND=0", "-Wall", "-Wextra", "-Wpedantic", "-g", "-O0", "-fno-omit-frame-pointer"]
SAN = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
TSAN = ["-fsanitize=thread"]
LIBS = ["-pthread"]
# extra words on a fence, e.g. ```cpp fast  or  ```cpp error tsan  (must match assets/app.js)
FLAG_WORDS = {
    "fast": ["-O2"],          # optimised, no sanitizers: for timings
    "tsan": [],               # ThreadSanitizer instead of ASan/UBSan
}
KINDS = ("", "error", "warn", "exit", "norun")
SHOW = bool(os.environ.get("SHOW"))
ENV = dict(os.environ, ASAN_OPTIONS="detect_leaks=1:abort_on_error=0", UBSAN_OPTIONS="print_stacktrace=1",
           TSAN_OPTIONS="halt_on_error=1")


def parse_info(words: list[str]) -> tuple[str, list[str]]:
    kind, flags = "", []
    for w in words:
        if w in KINDS:
            kind = w
        elif w in FLAG_WORDS:
            flags += FLAG_WORDS[w]
        else:
            raise SystemExit(f"unknown fence word: {w}")
    if "fast" not in words:
        flags = flags + (TSAN if "tsan" in words else SAN)
    return kind, flags


SLOW = float(os.environ.get('SLOW', '2.0'))


def compile_run(src: str, flags: list[str], stdin: str = "", timeout: int = 30) -> dict:
    with tempfile.TemporaryDirectory() as d:
        f, exe = Path(d) / "main.cpp", Path(d) / "prog"
        f.write_text(src)
        cp = subprocess.run(BASE + flags + [str(f), "-o", str(exe)] + LIBS, capture_output=True, text=True, cwd=d)
        cerr = cp.stderr.replace(str(f), "main.cpp")
        if cp.returncode != 0:
            return {"compiled": False, "cerr": cerr}
        try:
            t0 = time.perf_counter()
            rp = subprocess.run([str(exe)], input=stdin, capture_output=True, text=True, timeout=timeout, cwd=d, env=ENV)
            secs = time.perf_counter() - t0
            return {"compiled": True, "cerr": cerr, "code": rp.returncode, "out": rp.stdout, "err": rp.stderr,
                    "secs": secs}
        except subprocess.TimeoutExpired:
            return {"compiled": True, "cerr": cerr, "code": "timeout", "out": "", "err": ""}


def scan(text: str):
    lines = text.splitlines()
    i = 0
    out, exercises = [], []
    while i < len(lines):
        l = lines[i]
        if l.startswith(":::exercise"):
            j = i + 1; parts = {}; info = ""
            while lines[j].strip() != ":::":
                m = re.match(r"^```cpp\s+(starter|solution|tests)((?:\s+\w+)*)\s*$", lines[j])
                if m:
                    if m.group(2).strip():
                        info = m.group(2).strip()
                    k = j + 1; body = []
                    while not lines[k].startswith("```"):
                        body.append(lines[k]); k += 1
                    parts[m.group(1)] = "\n".join(body); j = k + 1; continue
                j += 1
            exercises.append((l[11:].strip(), parts, info.split(), i + 1))
            i = j + 1; continue
        if l.startswith(":::mem"):
            while lines[i].strip() != ":::":
                i += 1
            i += 1; continue
        m = re.match(r"^```(\w+)((?:\s+\w+)*)\s*$", l)
        if m:
            lang, words = m.group(1), m.group(2).split()
            j = i + 1; body = []
            while not lines[j].startswith("```"):
                body.append(lines[j]); j += 1
            stdin = ""
            k = j + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            if k < len(lines) and lines[k].strip() == "```stdin":
                s = k + 1; sl = []
                while not lines[s].startswith("```"):
                    sl.append(lines[s]); s += 1
                stdin = "\n".join(sl) + "\n"
            if lang == "cpp":
                out.append((words, "\n".join(body), stdin, i + 1))
            i = j + 1; continue
        i += 1
    return out, exercises


def assemble(user: str, tests: str) -> str:
    return f"{user}\n{HARNESS}\n{tests}\n"


def check_block(where: str, words: list[str], code: str, stdin: str):
    kind, flags = parse_info(words)
    if kind == "norun":
        return None, ""
    r = compile_run(code, flags, stdin)
    if r.get("secs", 0.0) > SLOW:
        print(f"SLOW {where}: {r['secs']:.1f} s")
    shown = f"----- {where}\n{r.get('out', '')}{r.get('err', '')}" if SHOW else ""
    if kind in ("", "exit"):
        if not r["compiled"]:
            return f"{where}: compile error\n{r['cerr']}", shown
        if r["cerr"].strip():
            return f"{where}: unexpected warning\n{r['cerr']}", shown
        if r["code"] == "timeout":
            return f"{where}: timed out", shown
        if kind == "" and r["code"] != 0:
            return f"{where}: run failed (exit {r['code']})\n{r['out'][-800:]}\n{r['err'][-1500:]}", shown
        if kind == "exit" and r["code"] == 0:
            return f"{where}: expected a non-zero exit status", shown
        return "", shown
    if kind == "warn":
        if not r["compiled"] or "warning:" not in r["cerr"]:
            return f"{where}: expected a compiler warning\n{r.get('cerr', '')}", shown
        if r["code"] != 0:
            return f"{where}: warn block should still run cleanly (exit {r['code']})\n{r['err'][-800:]}", shown
        return "", shown
    if kind == "error":
        if r["compiled"] and r["code"] == 0:
            return f"{where}: expected a compile error or a run-time failure, but it ran cleanly\n{r['out'][-500:]}", shown
        return "", shown
    return f"{where}: unknown kind {kind}", shown


def check_exercise(where: str, parts: dict, words: list[str]):
    if not all(k in parts for k in ("starter", "solution", "tests")):
        return f"{where}: missing parts"
    _, flags = parse_info(words)
    r = compile_run(assemble(parts["solution"], parts["tests"]), flags)
    if r.get("secs", 0.0) > SLOW:
        print(f"SLOW {where}: {r['secs']:.1f} s")
    if not r["compiled"]:
        return f"{where}: solution does not compile\n{r['cerr']}"
    if r["cerr"].strip():
        return f"{where}: solution compiles with warnings\n{r['cerr']}"
    if r["code"] != 0 or "@@CM:FAIL@@" in r["out"] or "@@CM:END@@" not in r["out"]:
        return f"{where}: solution fails its tests (exit {r['code']})\n{r['out'][-1500:]}\n{r['err'][-1200:]}"
    r2 = compile_run(assemble(parts["starter"], parts["tests"]), flags)
    if r2["compiled"] and r2["code"] == 0 and "@@CM:FAIL@@" not in r2["out"]:
        return f"{where}: the STARTER already passes all tests"
    return ""


def main():
    pat = sys.argv[1] if len(sys.argv) > 1 else "[0-9]*"
    files = sorted((ROOT / "content").glob(f"{pat}.md"))
    jobs = []
    for f in files:
        bl, exs = scan(f.read_text())
        for words, code, stdin, ln in bl:
            jobs.append(("b", f"{f.name}:{ln} [{' '.join(words) or 'run'}]", words, code, stdin))
        for title, parts, words, ln in exs:
            jobs.append(("e", f"{f.name}:{ln} exercise '{title}'", parts, words))
    fails, nb, ne = [], 0, 0
    with ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2)) as pool:
        futs = []
        for j in jobs:
            if j[0] == "b":
                futs.append(("b", pool.submit(check_block, j[1], j[2], j[3], j[4])))
            else:
                futs.append(("e", pool.submit(check_exercise, j[1], j[2], j[3])))
        for kind, fu in futs:
            if kind == "b":
                res, shown = fu.result()
                if res is None:
                    continue
                nb += 1
                if shown:
                    print(shown)
                if res:
                    fails.append(res)
            else:
                ne += 1
                res = fu.result()
                if res:
                    fails.append(res)
    for x in fails:
        print("PROBLEM", x, "\n")
    print(f"checked {nb} code blocks, {ne} exercises: " + ("ALL OK" if not fails else f"{len(fails)} problem(s)"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
