"""v4: four equal aspect catalogs and rounds over them (step 5з). Stdlib only.

python3 -I v4.py l0 <top.jsonl> <work> [--only 11,27] [--fake <dir>]
python3 -I v4.py catalogs <top.jsonl> <work> [--fake <dir>]
python3 -I v4.py match <input.md> <catalog dir> <L1|L2> <top.jsonl> <work> --min-b N [--fake <dir>]
python3 -I v4.py audit <work>

l0: one model call per record, all aspects at once -> <work>/catalogs/<aspect>_L0.jsonl, top_v2_<aspect>_L0.jsonl
catalogs: L0 -> L1 -> L2 for each aspect: split into packs, merge each pack, check each merge, compose the map
match: per snippet a round A -> B -> C on each aspect in order, then D, then <work>/out.md
audit: every call log: model, tool calls (must be 0), tokens, cache

A model call is `claude -p` with no tools: it sees its prompt file and the message, nothing else.
Answers are kept in <work>/calls/<stage>/<key>.json, so a stopped command continues when run again.
--fake takes answers from <dir>/<stage>/<key>.json instead of the model (dry run).
"""
import contextlib, hashlib, io, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUICK = Path(__file__).resolve().parent
sys.path.insert(0, str(QUICK))  # run with python3 -I: import neighbours from this folder explicitly
sys.dont_write_bytecode = True
import se, situations, v3

MODEL, EFFORT, POOL, TRIES, PACK = "claude-opus-5-5", "high", 10, 3, 40
# Aspects in the order of rounds: key -> (name, question about a record, question about a snippet).
ASPECTS = {
    "use": ("употребление", "для чего и в каких случаях запись используют в речи?", "для чего и в каком случае человек это говорит?"),
    "act": ("действие", *["что человек делает?"] * 2),
    "state": ("состояние", *["в каком положении он находится, что вокруг него происходит?"] * 2),
    "att": ("отношение", *["как он относится к этой ситуации?"] * 2),
}
L0 = "v4_l0b.md"  # se30 ran on v4_l0.md
STOP = threading.Event()  # the usage limit is reached: no new calls
BANNED = re.compile("ирон|отсылк|панчлайн|пафос", re.I)
rows = v3.rows


def dump(p, xs):  # files in <work> are rebuilt from the kept answers on every run
    Path(p).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in xs), encoding="utf-8")


def ask(work, stage, key, prompt, msg, valid, fake=None):
    """One model call. valid(answer) returns the parsed result or raises ValueError; then the call is repeated."""
    d = Path(work) / "calls" / stage
    d.mkdir(parents=True, exist_ok=True)
    out, pf = d / f"{key}.json", QUICK / "prompts" / prompt
    sha = hashlib.sha256((pf.read_text(encoding="utf-8") + "\0" + msg).encode()).hexdigest()[:12]
    if out.exists():
        r = json.loads(out.read_text(encoding="utf-8"))
        if r["sha12"] != sha:
            sys.exit(f"{out}: промпт или вход изменились, нужен новый <work>")
        if r["fake"] != bool(fake):
            sys.exit(f"{out}: ответ-заготовка в настоящем прогоне или наоборот, нужен новый <work>")
        return valid(r["answer"])
    (d / f"{key}.in.txt").write_text(msg, encoding="utf-8")
    err, before = [], len(list(d.glob(f"{key}.*.log.jsonl")))  # logs of an earlier start are kept
    for i in range(before + 1, before + TRIES + 1):
        if STOP.is_set():
            raise RuntimeError(f"{stage}/{key}: не вызывался, лимит исчерпан")
        try:
            if fake:
                text = (Path(fake) / stage / f"{key}.json").read_text(encoding="utf-8")
            else:
                text = claude(pf, msg, d / f"{key}.{i}.log.jsonl", work)
            m = re.search(r"\{.*\}", text, re.S)
            if not m:
                raise ValueError("в ответе нет JSON")
            ans = json.loads(m.group(0))
            res = valid(ans)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as e:
            err.append(f"{type(e).__name__}: {e}"[:300])
            if isinstance(e, OSError) and not fake:
                STOP.set() if re.search("limit", str(e), re.I) else time.sleep(20)
            continue
        out.write_text(json.dumps({"sha12": sha, "fake": bool(fake), "errors": err, "answer": ans}, ensure_ascii=False) + "\n", encoding="utf-8")
        return res
    raise RuntimeError(f"{stage}/{key}: попытки неудачны: {err}")


def claude(pf, msg, log, work):
    cwd = Path(work) / "empty"
    cwd.mkdir(exist_ok=True)
    cmd = ["claude", "-p", "--safe-mode", "--tools", "", "--model", MODEL, "--effort", EFFORT, "--system-prompt-file", str(pf),
           "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    p = subprocess.run(cmd, input=msg, cwd=cwd, env=env, capture_output=True, text=True, timeout=900)
    log.write_text(p.stdout, encoding="utf-8")
    res = [e for e in map(json.loads, filter(str.strip, p.stdout.splitlines())) if e.get("type") == "result"]
    if p.returncode or not res or res[-1].get("is_error"):
        raise OSError(f"claude -p, код {p.returncode}: {(p.stderr or str(res))[-250:]}")
    return res[-1]["result"]


def pool(f, xs):
    """f over xs: the first alone, so that the shared prompt is in the cache for the rest. All errors at the end."""
    xs, res, err = list(xs), [], []

    def safe(x):
        try:
            return f(x)
        except RuntimeError as e:
            err.append(str(e))

    res += [safe(x) for x in xs[:1]]
    with ThreadPoolExecutor(POOL) as ex:
        res += ex.map(safe, xs[1:])
    if err:
        sys.exit(f"не получено {len(err)} из {len(xs)}, запусти ту же команду ещё раз:\n" + "\n".join(err))
    return res


def need(ok, why):
    if not ok:
        raise ValueError(why)


def named(x):
    n, d = x["name"].strip(), x["desc"].strip()
    need(n and d and len(n.split()) <= 8, f"name не 1–8 слов или пустой desc: {n!r}")
    need(not BANNED.search(n + d), f"запрещённое слово: {n!r}")
    return {"name": n, "desc": d}


def listing(xs):
    return "\n".join(f"{i}. {x['name']} — {x['desc']}" for i, x in enumerate(xs, 1))


def brief(n, r):
    return json.dumps({"n": n, **{k: r[k] for k in ("text", "work", "section", "author", "kind")}}, ensure_ascii=False)


# ---- catalogs

def l0(top, work, only=None, fake=None):
    recs, prompt = v3.top(top), (QUICK / "prompts" / L0).read_text(encoding="utf-8")
    for k, (name, q, _) in ASPECTS.items():
        if f"- {k}, {name}: {q}\n" not in prompt:
            sys.exit(f"определение аспекта {k} в {L0} и в ASPECTS расходится")

    def valid(a):
        need(set(a) == set(ASPECTS), f"ключи {sorted(a)}")
        need(all(1 <= len(a[k]) <= 3 for k in a), "не 1–3 ситуации на аспект")
        return {k: [named(x) for x in a[k]] for k in ASPECTS}

    ns = only or list(recs)
    f = lambda n: ask(work, "l0", f"{n:03}", L0, json.dumps({k: recs[n][1][k] for k in ("text", "work", "section", "author", "kind")}, ensure_ascii=False), valid, fake)
    res = dict(zip(ns, pool(f, ns)))
    if only:
        return print(f"L0: записей {len(res)} (проба)")
    out = Path(work) / "catalogs"
    out.mkdir(exist_ok=True)
    for a in ASPECTS:
        cat, map_ = [], []
        for n in ns:
            ids = [f"{a}_L0_s{len(cat) + i:03}" for i in range(1, len(res[n][a]) + 1)]
            cat += [{"id": i, **x} for i, x in zip(ids, res[n][a])]
            map_.append({"n": n, "s": ids})
        dump(out / f"{a}_L0.jsonl", cat)
        dump(out / f"top_v2_{a}_L0.jsonl", map_)
        print(f"{a}_L0: записей {len(map_)}, ситуаций {len(cat)}")


def level(a, k, work, fake=None):
    """Catalog L<k> of one aspect from L<k-1>: packs -> merges -> check of merges -> map."""
    out, name = Path(work) / "catalogs", f"{a}_L{k}"
    tmp = Path(work) / f"{name}_prev.jsonl"
    tmp.unlink(missing_ok=True)
    situations.shuffle(out / f"{a}_L{k - 1}.jsonl", tmp, 1)  # neighbours are not siblings of one record
    prev = rows(tmp)

    def packs(a_):
        left, res = dict.fromkeys(range(1, len(prev) + 1)), []
        for p in a_["packs"]:
            p = [n for n in dict.fromkeys(p) if n in left]
            for n in p:
                del left[n]
            k_ = -(-len(p) // PACK)  # a pack over the limit is cut into equal parts
            res += [p[i::k_] for i in range(k_)]
        need(len(left) <= len(prev) * 0.05, f"вне пачек {len(left)} из {len(prev)}")
        rest = list(left)
        return [p for p in res if p] + ([rest] if rest else []), len(rest)

    ps, rest = ask(work, "split", name, "v4_split.md", listing(prev), packs, fake)

    def merge(j):
        xs = [prev[n - 1] for n in ps[j]]

        def groups(a_):
            got = sorted(n for g in a_["groups"] for n in g["from"])
            need(got == list(range(1, len(xs) + 1)), "номера не разбиты на группы ровно по одному разу")
            need(all(len(g["from"]) == 1 or g.get("name") for g in a_["groups"]), "склейка без name")
            return [{"from": g["from"], **(named(g) if g.get("name") else {})} for g in a_["groups"]]

        gs = ask(work, f"merge_L{k}", f"{name}_{j + 1:02}", f"v4_l{k}.md", listing(xs), groups, fake)
        big = [g for g in gs if g.get("name") and (k == 2 or len(g["from"]) > 1)]  # every new name is checked
        bad = set()
        if big:
            def outs(a_):
                res = {x["n"] for x in a_["out"]}
                need(res <= {n for g in big for n in g["from"]}, "номер не из групп")
                return res
            msg = "\n\n".join(f"Новая: {g['name']} — {g['desc']}\n" + "\n".join(
                f"  {n}. {xs[n - 1]['name']} — {xs[n - 1]['desc']}" for n in g["from"]) for g in big)
            bad = ask(work, f"check_L{k}", f"{name}_{j + 1:02}", "v4_check.md", msg, outs, fake)
        res = []
        for g in gs:
            keep = [n for n in g["from"] if n not in bad]
            if keep:  # on L1 a group of one is not a merge: the situation keeps its own name
                own = not g.get("name") or (k == 1 and len(keep) == 1)
                res.append((xs[keep[0] - 1] if own else g, keep))
            res += [(xs[n - 1], [n]) for n in g["from"] if n in bad]
        res = [{"name": x["name"], "desc": x["desc"], "from": [xs[n - 1]["id"] for n in ns]} for x, ns in res]
        return res, len(bad), sum(len(g["from"]) for g in big)

    done = pool(merge, range(len(ps)))
    cat, mrg = [], []
    for res, _, _ in done:
        for x in res:
            i = f"{name}_s{len(cat) + 1:03}"
            cat.append({"id": i, "name": x["name"], "desc": x["desc"]})
            mrg.append({"id": i, "from": x["from"]})
    dump(out / f"{name}.jsonl", cat)
    dump(out / f"{name}_merge.jsonl", mrg)
    m = out / f"top_v2_{name}.jsonl"
    m.unlink(missing_ok=True)
    situations.compose(out / f"top_v2_{a}_L{k - 1}.jsonl", out / f"{name}_merge.jsonl", m)
    print(f"{name}: {len(prev)} → {len(cat)}; пачек {len(ps)}, самая большая {max(map(len, ps))}, вне пачек было {rest}; "
          f"под новыми названиями {sum(d[2] for d in done)}, проверка вынула {sum(d[1] for d in done)}")
    return situations.stats(m, out / f"{name}.jsonl")


# ---- rounds

def snippets(p):
    parts = re.split(r"^## (\d+)\s*$", open(p, encoding="utf-8").read(), flags=re.M)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def rounds(f, txt, cats, recs, work, min_b, fake=None):
    """All rounds of one snippet. Next aspect if C chose nothing or there were fewer than min_b candidates; picks of all rounds are kept."""
    res, taken = [], set()
    for r, (a, (name, _, q)) in enumerate(ASPECTS.items(), 1):
        cat, by_s = cats[a]
        head = f"Aspect: {name} — {q}"

        def view(x):
            ns = [s["n"] for s in x["s"]]
            need(isinstance(x["view"], str) and x["view"].strip(), "нет view")
            need(len(ns) <= 5 and len(set(ns)) == len(ns) and all(1 <= n <= len(cat) for n in ns), f"ситуации {ns}")
            return x["view"].strip(), {cat[s["n"] - 1]["id"]: s["why"] for s in x["s"]}

        v, why = ask(work, "A", f"{f}_{r}_{a}", "v4_a.md", f"{head}\n\nCatalog:\n{listing(cat)}\n\nSnippet:\n{txt}", view, fake)
        found = sorted({n for s in why for n in by_s[s]})
        cand = [n for n in found if n not in taken]  # B; a record chosen in an earlier round is not offered again

        def picks(x):
            ps = x["picks"]
            need(len(ps) <= 3 and len({p["n"] for p in ps}) == len(ps), "больше 3 записей или повтор")
            for p in ps:
                need(p["n"] in cand, f"{p['n']} не из кандидатов")
                need(3 <= len(p["piece"].strip()) and len(p["piece"]) <= 250 and p["piece"] in recs[p["n"]][1]["text"], f"piece не дословно: {p['piece'][:60]!r}")
                need(p["match"] in ("meaning", "tone", "aspect") and p["why"], "match или why")
            return [{k: p[k] for k in ("n", "piece", "match", "why")} for p in ps]

        ps = ask(work, "C", f"{f}_{r}_{a}", "v4_c.md", f"Snippet:\n{txt}\n\n{head}\nView: {v}\n\nCandidates:\n"
                 + "\n".join(brief(n, recs[n][1]) for n in cand), picks, fake) if cand else []
        taken |= {p["n"] for p in ps}
        go = [w for w, hit in ((f"кандидатов {len(cand)} < {min_b}", len(cand) < min_b), ("C ничего не выбрал", not ps)) if hit]
        res.append({"frag": f, "round": r, "aspect": a, "view": v, "s": list(why), "why": why, "candidates": cand,
                    "already_chosen": [n for n in found if n in taken and n not in cand], "picks": ps, "next": go})
        if not go:
            break
    return res


def match(inp, catdir, lev, top, work, min_b, fake=None):
    recs, frs, cats = v3.top(top), snippets(inp), {}
    for a in ASPECTS:
        by_s = {}
        for r in rows(Path(catdir) / f"top_v2_{a}_{lev}.jsonl"):
            for s in r["s"]:
                by_s.setdefault(s, []).append(r["n"])
        cats[a] = rows(Path(catdir) / f"{a}_{lev}.jsonl"), by_s
    rs = [x for xs in pool(lambda f: rounds(f, frs[f], cats, recs, work, min_b, fake), frs) for x in xs]
    dump(work / "rounds.jsonl", rs)
    for x in rs:
        print(f"фрагмент {x['frag']}, раунд {x['round']} ({ASPECTS[x['aspect']][0]}): ситуаций {len(x['s'])}, кандидатов {len(x['candidates'])}, "
              f"выбрано {[p['n'] for p in x['picks']]}" + (f"; {'; '.join(x['next'])}" if x["next"] else "") + ("; дальше" if x["next"] and x["round"] < len(ASPECTS) else "; стоп"))

    chosen = {}
    for x in rs:
        chosen.setdefault(x["frag"], []).extend(x["picks"])

    def rewrite(f):
        ps = chosen[f]

        def texts(x):
            need([d["n"] for d in x["d"]] == [p["n"] for p in ps] and all(d["text"].strip() for d in x["d"]), "не по одному тексту на запись")
            return {d["n"]: d["text"] for d in x["d"]}

        msg = f"Snippet:\n{frs[f]}\n\nRecords:\n" + "\n".join(json.dumps(
            {**{k: p[k] for k in ("n", "piece", "why")}, **{k: recs[p["n"]][1][k] for k in ("text", "work", "kind")}}, ensure_ascii=False) for p in ps)
        return f, ask(work, "D", str(f), "v4_d.md", msg, texts, fake)

    d = dict(pool(rewrite, [f for f in chosen if chosen[f]]))
    trip = []  # files in the form v3.py render reads: one a/c/d triple per round
    for r in range(1, max(x["round"] for x in rs) + 1):
        xs = [x for x in rs if x["round"] == r]
        dump(work / f"a{r}.jsonl", [{k: x[k] for k in ("frag", "s", "why")} for x in xs])
        dump(work / f"c{r}.jsonl", [{"frag": x["frag"], "picks": x["picks"]} for x in xs])
        dump(work / f"d{r}.jsonl", [{"frag": x["frag"], "n": p["n"], "text": d[x["frag"]][p["n"]]} for x in xs for p in x["picks"]])
        trip += [work / f"{t}{r}.jsonl" for t in "acd"]
    dump(work / "names.jsonl", [c for cat, _ in cats.values() for c in cat])
    (work / "out.md").unlink(missing_ok=True)
    v3.render(inp, *trip, top, work / "names.jsonl", work / "out.md")


def audit(work):
    """se.py audit on every call log, tokens by stage; every answer must have a log of a finished call."""
    bad, st = [], {}
    for p in sorted((work / "calls").glob("*/*.json")):
        logs = sorted(p.parent.glob(f"{p.stem}.*.log.jsonl"))
        t = st.setdefault(p.parent.name, [0] * 8)
        t[0] += 1
        good = 0
        for g in logs:
            r = next((e for e in rows(g) if e.get("type") == "result"), {})
            if not r or r.get("is_error"):
                t[2] += 1
                continue
            good += 1
            t[1] += 1
            with contextlib.redirect_stdout(io.StringIO()) as o:
                se.audit(g, work / "empty")
            last = o.getvalue().strip().splitlines()[-1]
            if last != f"модель: {MODEL}; вызовов: 0; нарушений: 0":
                bad.append(f"{p.parent.name}/{g.name}: {last}")
            u = r["usage"]
            for i, x in enumerate([u.get("cache_read_input_tokens", 0) > 0, *(u.get(k, 0) for k in (
                    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))], 3):
                t[i] += x
        if not good:
            bad.append(f"{p.parent.name}/{p.name}: ответ без лога вызова")
    for s, t in st.items():
        print(f"{s}: ответов {t[0]}, вызовов {t[1]} (повторов {t[1] - t[0]}), сбоев {t[2]}, с чтением кэша {t[3]}; "
              f"токены: вход {t[4]}, запись кэша {t[5]}, чтение кэша {t[6]}, выход {t[7]}")
    if not st:
        bad.append("ответов нет")
    print("\n".join(bad) or f"у каждого ответа есть лог; модель {MODEL}, вызовов инструментов 0, нарушений 0")
    return 1 if bad else 0


def main(a):
    opt = {}
    for o in ("--only", "--fake", "--min-b"):
        if o in a:
            i = a.index(o)
            opt[o] = a[i + 1]
            a = a[:i] + a[i + 2:]
    fake = opt.get("--fake")
    if len(a) != {"l0": 3, "catalogs": 3, "match": 6, "audit": 2}.get(a[0] if a else None):
        sys.exit(__doc__)
    work = Path(a[-1]).resolve()
    if work.is_relative_to(se.REPO):
        sys.exit(f"<work> внутри {se.REPO}")
    work.mkdir(parents=True, exist_ok=True)
    if a[0] != "audit":
        print(f"модель {MODEL}, effort {EFFORT}; промпты: " + ", ".join(f"{x.name} {se.sha12(x)}" for x in sorted((QUICK / "prompts").glob("v4_*.md"))))
    if a[0] == "l0":
        return l0(a[1], work, [int(n) for n in opt["--only"].split(",")] if "--only" in opt else None, fake)
    if a[0] == "catalogs":
        l0(a[1], work, None, fake)
        return max(level(x, k, work, fake) for x in ASPECTS for k in (1, 2))
    if a[0] == "match":
        return match(a[1], a[2], a[3], a[4], work, int(opt["--min-b"]), fake)
    return audit(work)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
