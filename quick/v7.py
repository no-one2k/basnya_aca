"""v7: recursive pairwise merging of situations of one aspect (step 8). Stdlib only; calls, pool and files are from v4.py.

python3 -I v7.py label <pairs.jsonl> <work>                      blind second labels (Opus)
python3 -I v7.py probe <pairs.jsonl> prompts/<prompt> <size> <tag> <work>   pairs per call = size; answers in stage pair_<tag>
python3 -I v7.py wording <pairs.jsonl> <tag> <work>             wordings of a probe: fit (Haiku) and blind judge (Opus)
python3 -I v7.py near <catalog dir> <work>                       close pairs -> <work>/near.jsonl
python3 -I v7.py merge <catalog dir> <work> --t N --f N [--max-rounds N]
python3 -I v7.py check <catalog dir> <out dir> <work>            all merged groups judged by Opus -> <work>/check.jsonl
python3 -I v7.py miss <catalog dir> <n> <work>                  P for n random pairs that near did not select
python3 -I v7.py verify <catalog dir> <out dir> <top.jsonl>
python3 -I v7.py audit <work>

near: Haiku sees the whole list and names up to 12 close situations for each of ASK lines; plus LEX closest by words.
merge: rounds. pair: P(same) for every new close pair, with the generalised wording at once if P >= 50.
  The surest pairs (P >= t), each situation at most once per round, go to fit: every ORIGINAL situation of both sides against
  the new wording. Merged only if every one has >= f. A merged situation inherits the neighbours of both sides, is compared again.
Answers are kept in <work>/calls, a stopped command continues when run again.
"""
import json, math, os, random, re, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import se, situations, v4
from v4 import QUICK, ask, dump, listing, need, rows

HAIKU, LABELLER = "claude-haiku-5-5", "claude-opus-5-5"
PROMPT = "v7_pair.md"
ASK, LEX, PAIRS, FITS = 8, 6, 10, 6  # lines per near call, neighbours by words, pairs per call, groups per fit call
Q = f"Вопрос: {v4.ASPECTS['use'][1]}\n\n"


def obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def arr(**p):
    return obj(v={"type": "array", "items": obj(**p)})


INT, STR, BOOL = {"type": "integer"}, {"type": "string"}, {"type": "boolean"}
SCHEMA = {**dict.fromkeys(("v7_pair.md", "v7_pair_b.md"), arr(n=INT, p=INT, name=STR, desc=STR)), "v7_near.md": arr(n=INT, near={"type": "array", "items": INT}),
          "v7_fit.md": arr(n=INT, p=INT), "v7_label.md": arr(n=INT, same=BOOL, sure=BOOL, why=STR),
          "v7_check.md": arr(n=INT, merge={"type": "string", "enum": ["ok", "false", "disputed"]},
                             wording={"type": "string", "enum": ["ok", "broad", "list", "wrong"]}, why=STR),
          "v7_judge.md": arr(n=INT, fits=BOOL, narrow=BOOL, one=BOOL, why=STR)}


def claude(pf, msg, log, work):  # v4.claude with a JSON schema and the model of the stage
    cwd = Path(work) / "empty"
    cwd.mkdir(exist_ok=True)
    cmd = ["claude", "-p", "--safe-mode", "--tools", "", "--model", LABELLER if pf.name in ("v7_label.md", "v7_judge.md", "v7_check.md") else HAIKU, "--effort", "high",
           "--system-prompt-file", str(pf), "--json-schema", json.dumps(SCHEMA[pf.name]), "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    p = subprocess.run(cmd, input=msg, cwd=cwd, env=env, capture_output=True, text=True, timeout=600)
    log.write_text(p.stdout, encoding="utf-8")
    res = [e for e in map(json.loads, filter(str.strip, p.stdout.splitlines())) if e.get("type") == "result"]
    if p.returncode or not res or res[-1].get("is_error"):
        raise OSError(f"claude -p, код {p.returncode}: {(p.stderr or str(res))[-250:]}")
    if "structured_output" not in res[-1]:
        raise ValueError("нет structured_output")
    return json.dumps(res[-1]["structured_output"], ensure_ascii=False)


v4.claude = claude


def every(y, k):
    need(sorted(x["n"] for x in y["v"]) == list(range(1, k + 1)), "не каждый номер ровно один раз")
    return sorted(y["v"], key=lambda x: x["n"])


def side(x, orig):
    s = f"{x['name']} — {x['desc']}"
    if len(x["from"]) > 1:
        s += "".join(f"\n    исходная: {orig[i]['name']} — {orig[i]['desc']}" for i in x["from"])
    return s


def pairs_msg(ps, orig):
    return Q + "\n\n".join(f"Пара {i}\nА: {side(a, orig)}\nБ: {side(b, orig)}" for i, (a, b) in enumerate(ps, 1))


def score(ps, orig, prompt, size, stage, work, tag=""):
    """[(p, name, desc)] for pairs of nodes, `size` pairs per call."""
    def one(job):
        k, xs = job

        def valid(y):
            res = []
            for v in every(y, len(xs)):
                need(0 <= v["p"] <= 100, f"p {v['p']}")
                n, d = (v["name"].strip(), v["desc"].strip()) if v["p"] >= 50 else ("", "")
                need(v["p"] < 50 or n and d and len(n.split()) <= 12, f"пустое или длинное название: {n!r}")  # asked: up to 8 words
                need(not v4.BANNED.search(n + d), f"запрещённое слово: {n!r}")
                res.append((v["p"], n, d))
            return res

        return ask(work, stage, f"{tag}{k:04}", prompt, pairs_msg(xs, orig), valid)

    return [r for rs in v4.pool(one, list(enumerate([ps[i:i + size] for i in range(0, len(ps), size)], 1))) for r in rs]


def leaf(x):
    return {**x, "from": [x["id"]]}


def label(path, work):
    ps = [(leaf({"id": "a", **r["a"]}), leaf({"id": "b", **r["b"]})) for r in rows(path)]
    res = ask(work, "label", "all", "v7_label.md", pairs_msg(ps, {}), lambda y: every(y, len(ps)))
    dump(work / "label.jsonl", res)


def probe(path, prompt, size, tag, work):
    ps = [(leaf({"id": "a", **r["a"]}), leaf({"id": "b", **r["b"]})) for r in rows(path)]
    res = score(ps, {}, prompt, size, f"pair_{tag}", work)
    dump(work / f"probe_{tag}.jsonl", [{"i": r["i"], "p": p, "name": n, "desc": d} for r, (p, n, d) in zip(rows(path), res)])


def wording(path, tag, work):
    ps = {r["i"]: r for r in rows(path)}
    gs = [x for x in rows(work / f"probe_{tag}.jsonl") if x["name"]]

    def fits(job):
        k, xs = job
        msg = [f"Группа {g}: {x['name']} — {x['desc']}\n" + "\n".join(
            f"  {2 * g - 1 + j}. {ps[x['i']][s]['name']} — {ps[x['i']][s]['desc']}" for j, s in enumerate("ab")) for g, x in enumerate(xs, 1)]
        y = ask(work, f"fit_{tag}", f"{k:03}", "v7_fit.md", Q + "\n".join(msg), lambda y: every(y, 2 * len(xs)))
        return [[y[2 * g]["p"], y[2 * g + 1]["p"]] for g in range(len(xs))]

    fit = [v for vs in v4.pool(fits, list(enumerate([gs[i:i + FITS] for i in range(0, len(gs), FITS)], 1))) for v in vs]
    msg = "\n\n".join(f"Пара {n}\nА: {ps[x['i']]['a']['name']} — {ps[x['i']]['a']['desc']}\nБ: {ps[x['i']]['b']['name']} — {ps[x['i']]['b']['desc']}\n"
                      f"Общая: {x['name']} — {x['desc']}" for n, x in enumerate(gs, 1))
    y = ask(work, f"judge_{tag}", "all", "v7_judge.md", Q + msg, lambda y: every(y, len(gs)))
    dump(work / f"wording_{tag}.jsonl", [{**x, "fit": f, **{k: v[k] for k in ("fits", "narrow", "one", "why")}} for x, f, v in zip(gs, fit, y)])


def lexical(cat):
    """Closest situations by word beginnings (tf-idf, cosine)."""
    docs = [Counter(w[:5] for w in re.findall(r"[а-яa-z]+", f"{x['name']} {x['name']} {x['desc']}".lower().replace("ё", "е")) if len(w) > 3) for x in cat]
    df = Counter(w for d in docs for w in d)
    vs = [{w: c * math.log(len(docs) / df[w]) for w, c in d.items()} for d in docs]
    ln = [math.sqrt(sum(x * x for x in v.values())) or 1 for v in vs]
    return lambda i: sorted((j for j in range(len(cat)) if j != i),
                            key=lambda j: -sum(x * vs[j].get(w, 0) for w, x in vs[i].items()) / ln[i] / ln[j])[:LEX]


def near(catdir, work):
    cat = rows(Path(catdir) / "use_L2.jsonl")
    order = list(range(1, len(cat) + 1))
    random.Random(1).shuffle(order)  # neighbours in the list are neighbours in topic: do not ask about them together

    def one(job):
        k, ns = job

        def valid(y):
            need(sorted(x["n"] for x in y["v"]) == sorted(ns), "не те номера")
            need(all(m in range(1, len(cat) + 1) for x in y["v"] for m in x["near"]), "номера нет в списке")
            return {x["n"]: [m for m in x["near"] if m != x["n"]][:12] for x in y["v"]}

        return ask(work, "near", f"{k:03}", "v7_near.md", f"{Q}Список:\n{listing(cat)}\n\nНомера: {', '.join(map(str, ns))}", valid)

    got = {}
    for r in v4.pool(one, list(enumerate([order[i:i + ASK] for i in range(0, len(order), ASK)], 1))):
        got.update(r)
    src = defaultdict(set)
    lex = lexical(cat)
    for i, x in enumerate(cat):
        for m in got[i + 1]:
            src[frozenset((x["id"], cat[m - 1]["id"]))].add("model")
        for j in lex(i):
            src[frozenset((x["id"], cat[j]["id"]))].add("words")
    dump(work / "near.jsonl", [{"a": a, "b": b, "by": sorted(s)} for (a, b), s in sorted((sorted(p), s) for p, s in src.items())])
    print(f"пар {len(src)}: модель {sum('model' in s for s in src.values())}, слова {sum('words' in s for s in src.values())}")


def merge(catdir, work, t, f, max_rounds):
    orig = {x["id"]: x for x in rows(Path(catdir) / "use_L2.jsonl")}
    alive = {i: leaf(x) for i, x in orig.items()}
    nb = defaultdict(set)
    for p in rows(work / "near.jsonl"):
        nb[p["a"]].add(p["b"])
        nb[p["b"]].add(p["a"])
    known, refused, log, new = {}, set(), [], 0
    for r in range(1, max_rounds + 1):
        todo = sorted({tuple(sorted((a, b))) for a in alive for b in nb[a]} - set(known))
        random.Random(r).shuffle(todo)  # pairs of one situation should not stand side by side in a call
        if todo:
            for p, s in zip(todo, score([(alive[a], alive[b]) for a, b in todo], orig, PROMPT, PAIRS, "pair", work, f"r{r:02}_")):
                known[p] = s
        busy, chosen = set(), []
        for p, (v, n, d) in sorted(known.items(), key=lambda x: (-x[1][0], x[0])):
            if v >= t and p not in refused and set(p) <= set(alive) and not busy & set(p):
                busy |= set(p)
                chosen.append(p)
        print(f"раунд {r}: пар {len(todo)}, p ≥ {t}: {sum(known[p][0] >= t for p in todo)}, выбрано {len(chosen)}", end="")
        if not chosen:
            print()
            break

        def fits(job):
            k, ps = job
            ns, msg, n = [], [], 0
            for g, p in enumerate(ps, 1):
                msg.append(f"Группа {g}: {known[p][1]} — {known[p][2]}")
                for i in alive[p[0]]["from"] + alive[p[1]]["from"]:
                    n += 1
                    ns.append((p, i))
                    msg.append(f"  {n}. {orig[i]['name']} — {orig[i]['desc']}")
            y = ask(work, "fit", f"r{r:02}_{k:03}", "v7_fit.md", Q + "\n".join(msg), lambda y: every(y, n))
            res = defaultdict(dict)
            for (p, i), v in zip(ns, y):
                res[p][i] = v["p"]
            return res

        ok = 0
        for res in v4.pool(fits, list(enumerate([chosen[i:i + FITS] for i in range(0, len(chosen), FITS)], 1))):
            for p, vs in res.items():
                v, n, d = known[p]
                good = min(vs.values()) >= f
                row = {"round": r, "a": p[0], "b": p[1], "p": v, "name": n, "desc": d, "fit": vs, "merged": None}
                if good:
                    ok, new = ok + 1, new + 1
                    i = row["merged"] = f"use_L3_n{new:03}"
                    alive[i] = {"id": i, "name": n, "desc": d, "from": alive[p[0]]["from"] + alive[p[1]]["from"]}
                    nb[i] = (nb[p[0]] | nb[p[1]]) - set(p)
                    for j in nb[i]:
                        nb[j].add(i)
                    for j in p:
                        del alive[j]
                else:
                    refused.add(p)
                log.append(row)
        for x in nb:
            nb[x] = {j for j in nb[x] if j in alive}
        print(f", объединено {ok}, отклонено сверкой {len(chosen) - ok}; ситуаций {len(alive)}", flush=True)
    else:
        sys.exit("раунды кончились раньше пар")
    out = work / "catalogs"
    out.mkdir(exist_ok=True)
    xs = sorted(alive.values(), key=lambda x: x["from"][0])
    ids = {x["id"]: f"use_L3_s{k:03}" for k, x in enumerate(xs, 1)}
    dump(out / "use_L3.jsonl", [{"id": ids[x["id"]], "name": x["name"], "desc": x["desc"]} for x in xs])
    dump(out / "use_L3_merge.jsonl", [{"id": ids[x["id"]], "from": x["from"]} for x in xs])
    dump(out / "use_L3_steps.jsonl", [{**x, "final": ids.get(x["merged"])} for x in log])
    to = {i: ids[x["id"]] for x in xs for i in x["from"]}
    dump(out / "top_v2_use_L3.jsonl", [{"n": r["n"], "s": list(dict.fromkeys(to[i] for i in r["s"]))}
                                       for r in rows(Path(catdir) / "top_v2_use_L2.jsonl")])
    dump(work / "pairs_scored.jsonl", [{"a": a, "b": b, "p": s[0], "name": s[1], "desc": s[2]} for (a, b), s in sorted(known.items())])


def check(catdir, out, work):
    orig = {x["id"]: x for x in rows(Path(catdir) / "use_L2.jsonl")}
    cat = {x["id"]: x for x in rows(Path(out) / "use_L3.jsonl")}
    gs = [m for m in rows(Path(out) / "use_L3_merge.jsonl") if len(m["from"]) > 1]

    def one(job):
        k, xs = job
        msg = "\n\n".join(f"Группа {n}: {cat[m['id']]['name']} — {cat[m['id']]['desc']}\n" + "\n".join(
            f"  исходная: {orig[i]['name']} — {orig[i]['desc']}" for i in m["from"]) for n, m in enumerate(xs, 1))
        return ask(work, "check", f"{k:03}", "v7_check.md", Q + msg, lambda y: every(y, len(xs)))

    vs = [v for y in v4.pool(one, list(enumerate([gs[i:i + 20] for i in range(0, len(gs), 20)], 1))) for v in y]
    dump(work / "check.jsonl", [{"id": m["id"], **{k: v[k] for k in ("merge", "wording", "why")}} for m, v in zip(gs, vs)])
    print(f"групп {len(gs)}; объединение {dict(Counter(v['merge'] for v in vs))}; формулировка {dict(Counter(v['wording'] for v in vs))}")


def miss(catdir, n, work):
    cat = {x["id"]: leaf(x) for x in rows(Path(catdir) / "use_L2.jsonl")}
    seen = {(p["a"], p["b"]) for p in rows(work / "near.jsonl")}
    ids = sorted(cat)
    rest = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:] if (a, b) not in seen]
    ps = random.Random(1).sample(rest, n)
    res = score([(cat[a], cat[b]) for a, b in ps], cat, PROMPT, PAIRS, "miss", work)
    dump(work / "miss.jsonl", [{"a": a, "b": b, "p": p, "name": m, "desc": d} for (a, b), (p, m, d) in zip(ps, res)])
    print(f"вне отбора пар {len(rest)}, проверено {n}: " + ", ".join(f"p ≥ {t}: {sum(r[0] >= t for r in res)}" for t in (30, 50, 60, 70)))


def verify(catdir, out, top):
    out, catdir, bad = Path(out), Path(catdir), []
    old, new = (rows(d / f"use_{lev}.jsonl") for d, lev in ((catdir, "L2"), (out, "L3")))
    m0, m1 = ({r["n"]: r["s"] for r in rows(d / f"top_v2_use_{lev}.jsonl")} for d, lev in ((catdir, "L2"), (out, "L3")))
    frm = {m["id"]: m["from"] for m in rows(out / "use_L3_merge.jsonl")}
    cnt = Counter(i for f in frm.values() for i in f)
    bad += [f"{x['id']} вошла {cnt[x['id']]} раз" for x in old if cnt[x["id"]] != 1]
    bad += [f"{i} нет в L2" for i in cnt if i not in {x["id"] for x in old}]
    bad += ["каталог и склейка расходятся"] if [x["id"] for x in new] != list(frm) else []
    by = {x["id"]: x for x in old}
    bad += [f"{x['id']} не объединялась, но переписана" for x in new if len(frm[x["id"]]) == 1 and any(x[k] != by[frm[x["id"]][0]][k] for k in ("name", "desc"))]
    bad += ["номера записей не те"] if set(m1) != set(m0) or set(m0) != set(v4.v3.top(top)) else []
    to = {i: k for k, f in frm.items() for i in f}
    bad += [f"запись {n}: привязка {m1.get(n)}" for n, s in m0.items() if not s or set(m1.get(n, [])) != {to[i] for i in s}]
    one = lambda m: sum(v == 1 for v in Counter(s for x in m.values() for s in x).values())
    print(f"ситуаций {len(old)} → {len(new)}, объединённых {sum(len(f) > 1 for f in frm.values())}, крупнейшая из {max(map(len, frm.values()))}; "
          f"одиночек {one(m0)} → {one(m1)}; записей {len(m1)}; привязок {sum(map(len, m0.values()))} → {sum(map(len, m1.values()))}")
    only = lambda m: sum(all(c[s] == 1 for s in x) for c in [Counter(s for y in m.values() for s in y)] for x in m.values())
    print(f"записей только с одиночками {only(m0)} → {only(m1)}")
    print("261 и 140 вместе:", ", ".join(set(m1[261]) & set(m1[140])) or "нет")
    print("\n".join(bad) or "расхождений 0")
    return 1 if bad else 0


def audit(work):
    bad, st = [], {}
    for p in sorted((work / "calls").glob("*/*.json")):
        t = st.setdefault(p.parent.name, Counter())
        t["ответов"] += 1
        good = 0
        for g in p.parent.glob(f"{p.stem}.*.log.jsonl"):
            es = rows(g)
            r = next((e for e in es if e.get("type") == "result"), {})
            if not r or r.get("is_error"):
                t["сбоев"] += 1
                continue
            good += 1
            t["вызовов"] += 1
            want = LABELLER if p.parent.name.startswith(("label", "judge", "check")) else HAIKU
            ms = [e["message"] for e in es if e.get("type") == "assistant"]
            tools = {c["name"] for m in ms for c in m["content"] if c["type"] == "tool_use"} - {"StructuredOutput"}
            if {m["model"] for m in ms} != {want} or tools:
                bad.append(f"{g.name}: модель {({m['model'] for m in ms})}, инструменты {tools}")
            t["секунд"] += r["duration_ms"] / 1000
            u = r["usage"]
            t["вход"] += sum(u.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            t["выход"] += u["output_tokens"]
        if not good:
            bad.append(f"{p.name}: ответ без лога")
    for s, t in st.items():
        print(s + ": " + ", ".join(f"{k} {round(v)}" for k, v in t.items()) + f"; среднее на вызов {t['секунд'] / max(t['вызовов'], 1):.0f} с")
    print("\n".join(bad) or "у каждого ответа есть лог; модель верная, инструментов кроме StructuredOutput 0, нарушений 0")
    return 1 if bad else 0


def main(a):
    opt = {"--t": None, "--f": None, "--max-rounds": 30}
    for o in opt:
        if o in a:
            i = a.index(o)
            opt[o] = int(a[i + 1])
            a = a[:i] + a[i + 2:]
    if len(a) != {"label": 3, "probe": 6, "wording": 4, "near": 3, "merge": 3, "check": 4, "miss": 4, "verify": 4, "audit": 2}.get(a[0] if a else None):
        sys.exit(__doc__)
    if a[0] == "verify":
        return verify(*a[1:])
    work = Path(a[-1]).resolve()
    if work.is_relative_to(se.REPO):
        sys.exit(f"<work> внутри {se.REPO}")
    work.mkdir(parents=True, exist_ok=True)
    if a[0] == "audit":
        return audit(work)
    if a[0] == "label":
        return label(a[1], work)
    if a[0] == "probe":
        return probe(a[1], Path(a[2]).name, int(a[3]), a[4], work)
    if a[0] == "wording":
        return wording(a[1], a[2], work)
    if a[0] == "near":
        return near(a[1], work)
    if a[0] == "check":
        return check(a[1], a[2], work)
    if a[0] == "miss":
        return miss(a[1], int(a[2]), work)
    need(opt["--t"] and opt["--f"], "нужны --t и --f")
    return merge(a[1], work, opt["--t"], opt["--f"], opt["--max-rounds"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
