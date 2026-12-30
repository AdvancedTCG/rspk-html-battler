#!/usr/bin/env python3
"""Compiles the duel engine for web pages, as WebAssembly.

    python3 engine/web.py TREE [OUT.wasm]        TREE is RSPK/build/ex, as for pack.py. OUT is engine/rspk/engine.wasm if left out

Needs clang, llvm and lld (`sudo apt install clang llvm lld`). The same C code as the PC's runner, so it plays the same duels.
The GBA's addresses are kept: a web page's memory is one long row of bytes, and page.js puts everything at its place in it.
"""
import concurrent.futures, glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build
FLAGS = """--target=wasm32 -O2 -std=gnu17 -w -fsigned-char -fno-strict-aliasing -fwrapv -ffreestanding -fno-builtin -fno-delete-null-pointer-checks
    -Wno-error=implicit-function-declaration -Wno-error=int-conversion -Wno-error=incompatible-pointer-types -Wno-error=return-type
    -mbulk-memory -msimd128 -emit-llvm""".split()
WRAP = "Ai_ScorePosition Ai_ChooseForEffect Ai_PickSmartAction Ai_PickAction".split()

def tool(name):
    for n in [name] + ["%s-%d" % (name, v) for v in range(30, 14, -1)] + sorted(glob.glob("/usr/lib/llvm-*/bin/" + name))[::-1]:
        if shutil.which(n): return n
    sys.exit("Missing: %s. On Ubuntu: sudo apt install clang llvm lld" % name)

ARGS = 8
def one_shape(t):
    """The game calls through pointers with too few or too many arguments, and drops results. A processor doesn't mind, WebAssembly stops.
    So every call through a pointer gets 8 arguments and a result, and every function in a pointer a wrapper of that shape."""
    n = iter(range(1 << 30))
    def call(m):
        depth, i = 1, m.end()
        while depth: depth += {"(": 1, ")": -1}.get(t[i], 0); i += 1
        inside = t[m.end():i - 1]; count, level = bool(inside.strip()), 0
        for c in inside: level += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(c, 0); count += c == "," and not level
        more = ", ".join(["i32 0"] * (ARGS - count)); assert count <= ARGS
        name = "" if m[1] else "%%unused%d = " % next(n)
        return "%s%scall %s %s(%s%s)" % (m[1] or name, "", "i32" if m[2] == "void" else m[2], m[3], inside, (", " if count and more else "") + more), i
    out, at = [], 0
    for m in re.finditer(r"(%[\w.]+ = )?(?:tail |notail )?call (?:(?:noundef|signext|zeroext|nonnull|fastcc) )*(void|i32|ptr) (%[\w.]+)\(", t):
        new, end = call(m); out += [t[at:m.start()], new]; at = end
    t = "".join(out) + t[at:]
    # functions whose address is taken: any use that isn't a call or the function itself
    names = set(re.findall(r"^define [^@\n]*@(\w+)\(", t, re.M)); taken = set()
    def use(m):
        if m[1] not in names: return m[0]
        taken.add(m[1]); return "@__ptr_" + m[1]
    lines = t.split("\n")
    for i, l in enumerate(lines):
        if "@" in l and not l.startswith(("define", "declare")): lines[i] = re.sub(r"@(\w+)\b(?!\()", use, l)
    a = ["%%a%d" % i for i in range(ARGS)]
    return "\n".join(lines) + "".join("\ndefine i32 @__ptr_%s(%s) {\n  %%r = call i32 @%s(%s)\n  ret i32 %%r\n}\n" % (f, ", ".join("i32 " + x for x in a), f, ", ".join("i32 " + x for x in a)) for f in sorted(taken))

def parts(s):
    """The arguments of a call or a function, apart"""
    out, level, at = [], 0, 0
    for i, c in enumerate(s + ","):
        level += (c in "([{") - (c in ")]}")
        if c == "," and not level: out.append(s[at:i].strip()); at = i + 1
    return [x for x in out if x]

def narrow(t):
    """Some functions take a byte or a half word, and other files hand them a whole word. This puts the conversion in between"""
    kind = lambda x: x.split()[0]; defs, made = {}, {}
    def inside(at):
        depth, i = 1, at
        while depth: depth += (t[i] == "(") - (t[i] == ")"); i += 1
        return t[at:i - 1]
    for m in re.finditer(r"^define [^@\n]*?(void|i\d+|ptr) @(\w+)\(", t, re.M): defs[m[2]] = m[1], [kind(x) for x in parts(inside(m.end()))]
    def one(m):
        ret, name = m[2], m[3]
        if name not in defs: return m[0]
        has, want = [kind(x) for x in parts(inside(m.end()))], defs[name][1]
        same = lambda a, b: a == b or {a, b} == {"i32", "ptr"}
        if all(map(same, has, want)) and (ret == "void" or same(ret, defs[name][0]) or defs[name][0] == "void"): return m[0]
        new = "__as_%s_%s_%s" % (name, ret, "_".join(has)); made[new] = name, ret, has; return m[1] + ret + " @" + new + "("
    t = re.sub(r"(call [^@\n]*?)(void|i\d+|ptr) @(\w+)\(", one, t)
    for new, (name, ret, has) in sorted(made.items()):
        real, want = defs[name]; body, args = [], []
        def turn(x, a, b, to):
            op = "inttoptr" if b == "ptr" else "ptrtoint" if a == "ptr" else "trunc" if a == "i32" else "zext"
            body.append("  %s = %s %s %s to %s" % (to, op, a, x, b)); return to
        for i, w in enumerate(want): args.append("%s %s" % (w, ("null" if w == "ptr" else "0") if i >= len(has) else "%%a%d" % i if has[i] == w else turn("%%a%d" % i, has[i], w, "%%b%d" % i)))
        body.append("  %scall %s @%s(%s)" % ("" if real == "void" else "%r = ", real, name, ", ".join(args)))
        if ret == "void": body.append("  ret void")
        elif real == "void": body.append("  ret %s %s" % (ret, "null" if ret == "ptr" else "0"))
        else: body.append("  ret %s %s" % (ret, "%r" if ret == real else turn("%r", real, ret, "%s")))
        t += "\ndefine %s @%s(%s) {\n%s\n}\n" % (ret, new, ", ".join("%s %%a%d" % (k, i) for i, k in enumerate(has)), "\n".join(body))
    return t

def main():
    tree = os.path.abspath(sys.argv[1]); out = sys.argv[2] if len(sys.argv) > 2 else HERE + "/rspk/engine.wasm"
    _, _, syms = build.elf(tree + "/build/c/tcgadvanced.elf"); clang, link, dis, nm, ld = map(tool, ("clang", "llvm-link", "llvm-dis", "llvm-nm", "wasm-ld"))
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [("c", f, ["-I" + tree + "/src/c", "-I" + tree + "/build/c"]) for f in glob.glob(tree + "/src/c/*.c")]
        jobs += [("m", f, ["-DMODDABLE=1", "-DC_BUILD=1"]) for f in glob.glob(tree + "/src/matched/*.c")] + [("x", tree + "/src/mod/effects.c", [])]
        jobs += [("own", HERE + "/" + f, ["-I" + tree + "/src/mod"]) for f in ("host.c", "brain.c")] + [("own", HERE + "/net.c", ["-O3", "-ffast-math"])]
        def compile_(job):
            kind, f, extra = job; obj = "%s/%s_%s.bc" % (tmp, kind, os.path.basename(f)[:-2])
            if kind != "own":
                text = open(f, encoding="utf-8").read(); new = build.fixed(os.path.basename(f), text)
                if new != text:
                    extra = extra + ["-I" + os.path.dirname(f)]; f = "%s/%s_%s" % (tmp, kind, os.path.basename(f))
                    open(f, "w", encoding="utf-8").write(new.replace('"../types.h"', '"%s/src/types.h"' % tree))
            r = build.run([clang, *FLAGS, *extra, "-c", "-o", obj, f], quiet=kind != "own")
            if r.returncode: return obj, None, r.stderr
            have, need = set(), set()
            for l in build.run([nm, obj]).stdout.split("\n"):
                p = l.split()
                if len(p) > 1: (need if p[-2] in "Uw" else have).add(p[-1])
            return obj, have, need
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool: objs = list(pool.map(compile_, jobs))
        bad = {o: e for o, h, e in objs if h is None}; good = sorted((o, h, n) for o, h, n in objs if h is not None)
        own = [x for x in good if "/own_" in x[0]]; where = {}
        for x in good:
            if x not in own:
                for s in x[1]: where.setdefault(s, x)
        use, have, need = list(own), set().union(*(x[1] for x in own)), set().union(*(x[2] for x in own))
        for w in WRAP: need |= {w}               # __real_NAME is the game's NAME
        while todo := sorted(s for s in need - have if s in where):
            x = where[todo[0]]; use.append(x); have |= x[1]; need |= x[2]
        missing = {s for s in need - have if not s.startswith(("__real_", "llvm.")) and s not in ("io", "stopped")}
        code = sorted(s for s in missing if s not in syms or not re.match(r"g[A-Z_]|str_|UNK_", s))
        if code:
            for o, e in list(bad.items()): print(os.path.basename(o), e[:300]) if any(c in o for c in code) else None
            sys.exit("These functions have no C version: " + ", ".join(code))
        build.run([link, "-S", "-o", tmp + "/all.ll"] + [x[0] for x in use]); t = open(tmp + "/all.ll").read()
        # Tables and texts stay at their GBA address: their names become numbers
        t = re.sub(r"^@(\w+) = external .*\n", lambda m: "" if m[1] in missing else m[0], t, flags=re.M)
        t = re.sub(r"@(\w+)\b", lambda m: "inttoptr (i32 %d to ptr)" % syms[m[1]] if m[1] in missing else m[0], t)
        # what ld --wrap does for the PC
        for w in WRAP:
            t = re.sub(r"@%s\b" % w, "@__was_" + w, t); t = re.sub(r"(define [^@\n]*)@__was_%s\b" % w, r"\1@__real_" + w, t)
            t = re.sub(r"^declare [^@\n]*@__real_%s\b.*\n" % w, "", t, flags=re.M); t = re.sub(r"^declare [^@\n]*@__was_%s\b.*\n" % w, "", t, flags=re.M)
            t = t.replace("@__was_" + w, "@__wrap_" + w)
        open(tmp + "/all.ll", "w").write(narrow(one_shape(t)))
        r = build.run([clang, "--target=wasm32", "-O2", "-mbulk-memory", "-msimd128", "-w", "-c", "-o", tmp + "/all.o", tmp + "/all.ll"], quiet=True)
        if r.returncode: shutil.copy(tmp + "/all.ll", "/tmp/all.ll"); sys.exit(r.stderr[:2000])
        r = build.run([ld, "--no-entry", "--import-memory", "--stack-first", "-z", "stack-size=8388608", "--global-base=167772160", "--max-memory=218103808", "--initial-memory=218103808", "--strip-all", "--export=__heap_base", "-o", out, tmp + "/all.o"])
        if len(sys.argv) < 3:       # release.py checks that both belong together
            info = json.load(open(HERE + "/rspk/info.json")); info["wasm"] = hashlib.sha1(open(out, "rb").read()).hexdigest(); json.dump(info, open(HERE + "/rspk/info.json", "w"))
        if r.stderr: print(r.stderr[:2000])
        print("%s: %d KB, %d files" % (out, os.path.getsize(out) // 1024, len(use)))

if __name__ == "__main__": main()
