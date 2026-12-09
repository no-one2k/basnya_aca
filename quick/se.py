"""Setups of experiments (СЭ): check, stage, audit, diff. Stdlib only.

python3 -I se.py check <se>
python3 -I se.py stage <se> <stage> <input> <dir> --run <run.json>
  {work} in a СЭ = the folder of run.json (outside the repo); a model stage then goes to <dir> = {work}/<stage>,
  a script stage ("command") takes <dir> = "-" and runs the command from quick/
python3 -I se.py audit <log.jsonl> <dir> [--allow name,name,...]
python3 -I se.py diff <se_a> <se_b>
"""
import fnmatch, hashlib, json, os, re, shlex, shutil, subprocess, sys
from pathlib import Path

QUICK = Path(__file__).resolve().parent
REPO = Path("/home/noone/work/vibe")
FIELDS = ("id", "base", "kind", "data", "stages", "checks", "eval")
# What a model stage must not have in its sandbox, by role (plan, step 5a).
# "dir/" matches the dir and everything under it; other patterns are fnmatch on path or name.
FORBIDDEN = {
    "прогон": ["*_expected*", "runs.md", "outputs/", "prompts/", "questions.md", "setups/"],
    "разметчик": ["inputs/", "outputs/", "runs.md", "prompts/", "*uses*"],
    "автор демо": ["*uses*", "*situations*", "outputs/"],
    "исполнитель": [],
}
SAFE = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr"}
ABS = re.compile(r"""(?:^|[\s'"=(<>;|&,])(/[^\s'"`;|&<>(),]+)""")
BARE = re.compile(r"""(?:^|\s)/(?=$|[\s;|&)])""")  # "/" alone: find /, grep -r x /
QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")  # quoted strings, dropped before the BARE check
DOTS = re.compile(r"""(?:^|[\s/'"=])\.\.(?:/|$|[\s'"])""")
TILDE = re.compile(r"""(?:^|[\s'"=:])~""")
NAME = re.compile(r"[\w./-]+\.(?:md|jsonl|json|txt|tsv|py)")
PATHS = ("file_path", "path", "notebook_path")


def load(se):
    p = QUICK / "setups" / f"{se}.md"
    text = p.read_text(encoding="utf-8")
    m = re.search(r"```json\n(.*?)\n```", text, re.S)
    return text.splitlines()[0], json.loads(m.group(1))


def lines(x):  # task and long texts may be stored as a list of lines
    return "\n".join(x) if isinstance(x, list) else x


def rel(src):  # a project path as seen from quick/: "./a", "x/../a", "/abs/quick/a" -> "a"
    a = Path(os.path.normpath(QUICK / src))
    return str(a.relative_to(QUICK)) if a.is_relative_to(QUICK) else str(a)


def matches(path, pat):
    if pat.endswith("/"):
        return path == pat[:-1] or path.startswith(pat)
    return fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(path.rsplit("/", 1)[-1], pat)


def check(se):
    first, s = load(se)
    bad = [f"нет поля {f}" for f in FIELDS if f not in s]
    if s.get("id") != se or not first.startswith(f"СЭ-{se[2:]}:"):
        bad.append(f"id/первая строка не {se}: {first[:40]}")
    if s.get("base") and not (QUICK / "setups" / f"{s['base']}.md").exists():
        bad.append(f"нет базы {s['base']}")
    files = list(s.get("data", {})) + ([s["eval"]["expected"]] if s.get("eval", {}).get("expected") else [])
    for st in s.get("stages", []):
        if "command" in st:  # files of a script stage: tokens without placeholders that look like files
            files += [t for t in shlex.split(st["command"]) if "{" not in t and NAME.fullmatch(t)]
            continue
        files += [st["prompt"]] if st.get("prompt") else []
        files += [v for v in st["sandbox"].values() if "{input}" not in v and "{work}" not in v]
        if st.get("role") not in FORBIDDEN:
            bad.append(f"этап {st.get('name')}: роль «{st.get('role')}» не из {', '.join(FORBIDDEN)}")
            continue
        own = rel(st["prompt"]) if st.get("prompt") else None
        for name, src in st["sandbox"].items():
            src = rel(src.replace("{input}", "X"))
            for pat in FORBIDDEN[st["role"]]:
                if matches(src, pat) and not (pat == "prompts/" and src == own):
                    bad.append(f"этап {st['name']} ({st['role']}): {name} ← {src} запрещено ({pat})")
        if not str(st["isolation"]).startswith("0") and "/home/noone/work" in lines(st["task"]):
            bad.append(f"этап {st['name']}: в задании путь проекта")
    bad += [f"нет файла {f}" for f in dict.fromkeys(files) if not (QUICK / f).exists()]
    print("\n".join(bad) or "OK")
    return 1 if bad else 0


def sha12(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]


def save_run(rp, se, inp, name, rec):
    r = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else {"se": se, "input": inp, "stages": {}}
    r["stages"][name] = rec
    rp.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def stage(se, name, inp, folder, run):
    _, s = load(se)
    st = next(x for x in s["stages"] if x.get("name") == name)
    if "/" in inp or ".." in inp:
        sys.exit(f"вход без «/» и «..»: {inp}")
    rp, work = Path(run).resolve(), str(Path(run).resolve().parent)
    sub = lambda x: x.replace("{input}", inp).replace("{work}", work)
    if "{work}" in json.dumps(s, ensure_ascii=False) and Path(work).is_relative_to(REPO):
        sys.exit(f"{{work}} (папка run.json) внутри {REPO}: {work}")
    if "command" in st:  # script stage: run from quick/, hash every file the command names
        if folder != "-":
            sys.exit("у скриптового этапа вместо папки «-»")
        if rp.exists() and name in json.loads(rp.read_text(encoding="utf-8"))["stages"]:
            sys.exit(f"этап {name} уже есть в {rp}: повтор — новый прогон с новым {{work}}")
        cmd = shlex.split(sub(st["command"]))
        p = subprocess.run(cmd, cwd=QUICK, capture_output=True, text=True)
        print(p.stdout + p.stderr, end="")
        sha = {t: sha12(QUICK / t) for t in cmd[1:] if (QUICK / t).is_file()}
        save_run(rp, se, inp, name, {"command": shlex.join(cmd), "exit": p.returncode,
                                     "stdout": (p.stdout + p.stderr).splitlines(), "sha12": sha})
        print(f"код выхода: {p.returncode}; записано в {rp}")
        return 1 if p.returncode else 0
    d = Path(folder).resolve()
    if d.exists() or d.is_relative_to(REPO):
        sys.exit(f"папка существует или внутри {REPO}: {d}")
    if "{work}" in json.dumps(s, ensure_ascii=False) and d != Path(work) / name:
        sys.exit(f"в СЭ с {{work}} папка этапа — {work}/{name}, а не {d}")
    pairs = [(sub(k), QUICK / sub(v)) for k, v in st["sandbox"].items()]
    for dst, _ in pairs:
        if os.path.isabs(dst) or ".." in Path(dst).parts:
            sys.exit(f"имя в песочнице выходит за папку: {dst}")
    d.mkdir(parents=True)
    sha = {}
    try:
        for dst, src in pairs:
            (d / dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d / dst)
            sha[dst] = sha12(d / dst)
    except OSError as e:
        shutil.rmtree(d)
        sys.exit(f"копирование не удалось, папка удалена: {e}")
    if st["agent"] == "aca-runner":  # guard.py reads the sandbox root from here
        (QUICK / ".sandbox_root").write_text(f"{d}\n", encoding="utf-8")
        print(f".sandbox_root ← {d}")
    save_run(rp, se, inp, name, {"dir": str(d), "agent": st["agent"], "sha12": sha})
    print(subprocess.run(["ls", "-laR", str(d)], capture_output=True, text=True).stdout)
    print("---- задание субагенту ----")
    print(lines(st["task"]).replace("{dir}", str(d)).replace("{input}", inp))
    return 0


def inside(p, root):
    return p in SAFE or Path(p).resolve().is_relative_to(root)


def phantom(p):
    """A path-like token copied from a corpus text ("/b/" of meme 261), whose top dir does not exist.
    Only exact tokens from top_v2.jsonl: globs, braces, quotes and $VAR expand after the check."""
    global CORPUS
    if CORPUS is None:
        CORPUS = {t for x in open(QUICK / "top_v2.jsonl", encoding="utf-8") for t in ABS.findall(json.loads(x)["text"])}
    top = p.lstrip("/").split("/")[0]
    return p in CORPUS and bool(top) and not os.path.lexists("/" + top)


CORPUS = None


def violations(inp, cwd, root, tool, allow=None):
    """(reason, token) for each way one tool call reaches outside root. Shared with guard.py."""
    root = Path(root).resolve()
    text = " ".join(str(inp[k]) for k in (*PATHS, "pattern", "command") if k in inp)
    v = []
    if "/home/noone/work" in text and not root.is_relative_to("/home/noone/work"):
        v.append(("путь проекта", "/home/noone/work"))
    v += [("вне папки", p) for p in ABS.findall(text) if not inside(p, root) and not phantom(p)]
    v += [("вне папки", "/")] if BARE.search(QUOTED.sub("''", text)) else []
    v += [("«..»", "..")] if DOTS.search(text) else []
    v += [("«~»", "~")] if TILDE.search(text) else []
    if tool == "Bash":
        cd = re.match(rf"""cd\s+(['"]?){re.escape(str(root))}/?\1(?=$|[\s;&|])""", text.lstrip())
        if cwd and not inside(cwd, root) and not cd:
            v.append(("cwd вне папки", cwd))
    else:  # relative paths resolve from cwd; Grep/Glob without path search cwd
        ps = [str(inp[k]) for k in PATHS if inp.get(k)] or ([""] if tool in ("Grep", "Glob") else [])
        for p in ps:
            if not os.path.isabs(p) and not (cwd and inside(os.path.join(cwd, p), root)):
                v.append(("относительный путь от cwd вне папки", f"{p or '(нет path)'} от {cwd}"))
    if allow is not None:
        v += [("имя не из списка", n) for n in NAME.findall(text) if n.rsplit("/", 1)[-1] not in allow]
    return list(dict.fromkeys(v))


def audit(log, folder, allow=None):
    seen, n, models = set(), 0, set()
    for line in open(log, encoding="utf-8"):
        e = json.loads(line)
        m = e.get("message")
        if e.get("type") != "assistant" or not isinstance(m, dict):
            continue
        models.add(m.get("model"))
        for c in m.get("content") or []:
            if c.get("type") != "tool_use" or c["id"] in seen:
                continue
            seen.add(c["id"])
            i = c["input"]
            text = " ".join(str(i[k]) for k in (*PATHS, "pattern", "command") if k in i)
            cwd = (e.get("wireIngestContext") or {}).get(c["id"], {}).get("cwd") or e.get("cwd")
            v = violations(i, cwd, folder, c["name"], allow)
            if v:
                n += 1
                print(f"{c['name']}: {text[:80]!r}")
                for why, tok in v:
                    k = max(text.find(tok), 0)
                    print(f"  {why}: {tok} | …{text[max(0, k - 60):k + len(tok) + 30]!r}…")
    print(f"модель: {', '.join(sorted(x for x in models if x))}; вызовов: {len(seen)}; нарушений: {n}")
    return 1 if n else 0


def fields(s):  # СЭ fields at the level the plan names them: top fields, data.<file>, stages[i].<field>
    f = {k: v for k, v in s.items() if k not in ("id", "base", "data", "stages")}
    f.update({f"data.{k}": v for k, v in s.get("data", {}).items()})
    f.update({f"stages[{i}].{k}": v for i, st in enumerate(s.get("stages", [])) for k, v in st.items()})
    return f


def short(x):
    t = json.dumps(x, ensure_ascii=False)
    return t if len(t) <= 160 else t[:160] + "…"


def diff(a, b):
    (la, sa), (lb, sb) = load(a), load(b)
    fa, fb = fields(sa), fields(sb)
    print(f"первая строка: {la} → {lb}")
    keys = [k for k in dict.fromkeys([*fa, *fb]) if fa.get(k) != fb.get(k)]
    for k in keys:
        print(f"{k}: {short(fa.get(k))} → {short(fb.get(k))}")
    print(f"различий: {len(keys)}")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["check"] and len(a) == 2:
        sys.exit(check(a[1]))
    if a[:1] == ["stage"] and len(a) == 7 and a[5] == "--run":
        sys.exit(stage(*a[1:5], a[6]))
    if a[:1] == ["audit"] and len(a) in (3, 5):
        sys.exit(audit(a[1], a[2], set(a[4].split(",")) if len(a) == 5 and a[3] == "--allow" else None))
    if a[:1] == ["diff"] and len(a) == 3:
        sys.exit(diff(a[1], a[2]))
    sys.exit(__doc__)
