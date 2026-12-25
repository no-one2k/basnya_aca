"""v6: situations with one record go into categories «разное: X» (step 7). Stdlib only; calls, rounds and audit are from v4.py.

python3 -I v6.py build <catalog dir> <L1|L2> <work> [--fake <dir>]
python3 -I v6.py verify <catalog dir> <misc dir> <L1|L2> <top.jsonl>
python3 -I v6.py match <input.md> <catalog dir> <misc dir> <L1|L2> <top.jsonl> <work> --min-b N [--fake <dir>]
python3 -I v4.py audit <work>

build: for each aspect, the singletons (situations with one record) in portions of up to PORTION lines:
  theme  -> up to CATS themes with their situations, the closest first; what is over SIZE in a theme is left over
  place  leftovers + themes with free places -> a place for each, or none
  check  every theme with its situations -> what does not belong to its name is taken out, its description is rewritten
  A singleton without a theme stays in the catalog as its own line. Situations themselves are never changed:
  <work>/catalogs/<aspect>_<level>_misc.jsonl holds only {id, name, desc, s: [situation ids]}.
verify: every singleton at most once, limits, every record has a situation; exit code 1 if not
match: rounds of v4, but A sees categories in place of their situations; if A chose any, stage M picks situations inside them,
  and only records of those become candidates. rounds.jsonl also has "misc" (categories of A) and "inside" (situations of M).
"""
import functools, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import se, v4
from v4 import ASPECTS, QUICK, ask, brief, dump, listing, need, rows

CATS, SIZE, LEAST, PORTION, INSIDE = 20, 15, 3, 300, 5  # a category under LEAST is dissolved; INSIDE: situations M may pick
FILES = {"theme": "v6_theme_b.md", "place": "v6_place.md", "check": "v6_check_b.md"}  # se39: v6_theme, v6_check; se40: v6_theme, v6_check_b
VAGUE = re.compile(r"\s*(прочее|прочие|разное|разные|другое|другие|остальное|остальные|общее)\b", re.I)  # at the start of a name


def singles(catdir, a, lev):
    """Catalog of an aspect and those of its situations that have one record."""
    cat = rows(Path(catdir) / f"{a}_{lev}.jsonl")
    cnt = Counter(s for r in rows(Path(catdir) / f"top_v2_{a}_{lev}.jsonl") for s in r["s"])
    return cat, [x for x in cat if cnt[x["id"]] == 1]


def build(catdir, lev, work, fake=None):
    out = work / "catalogs"
    out.mkdir(exist_ok=True)

    def portion(job):
        a, k, xs = job
        call = lambda stage, msg, valid: ask(work, stage, f"{a}_{k}", FILES[stage], f"Вопрос: {ASPECTS[a][1]}\n\n{msg}", valid, fake)

        def themes(y):
            res, seen = [], set()
            need(0 < len(y["c"]) <= CATS, f"тем {len(y['c'])}")
            for c in y["c"]:
                need(not VAGUE.match(c["name"]), f"неконкретная тема {c['name']!r}")
                need(all(n in range(1, len(xs) + 1) for n in c["s"]), "номера нет в списке")
                s = [n for n in dict.fromkeys(c["s"]) if n not in seen][:SIZE]
                seen |= set(s)
                res.append({**v4.named(c), "s": s})
            return res

        cs = call("theme", f"Ситуации:\n{listing(xs)}", themes)
        inside = {n for c in cs for n in c["s"]}
        left = [n for n in range(1, len(xs) + 1) if n not in inside]
        free = [c for c in cs if len(c["s"]) < SIZE]
        placed = 0
        if left and free:
            def places(y):
                got = {p["n"]: p["c"] for p in y["p"]}
                need(sorted(p["n"] for p in y["p"]) == list(range(1, len(left) + 1)), "не каждая ситуация ровно один раз")
                need(all(c is None or c in range(1, len(free) + 1) for c in got.values()), "темы нет в списке")
                return got

            msg = "Темы:\n" + "\n".join(f"{i}. {c['name']} — {c['desc']} (мест: {SIZE - len(c['s'])})" for i, c in enumerate(free, 1))
            for n, c in call("place", f"{msg}\n\nСитуации:\n{listing([xs[n - 1] for n in left])}", places).items():
                if c and len(free[c - 1]["s"]) < SIZE:
                    free[c - 1]["s"].append(left[n - 1])
                    placed += 1

        def fixes(y):
            res = {f["t"]: (set(f["out"]), v4.named({**cs[f["t"] - 1], "desc": f["desc"]})["desc"]) for f in y["fix"] if f["t"] in range(1, len(cs) + 1)}
            need(len(res) == len(y["fix"]) and all(o and o <= set(cs[t - 1]["s"]) for t, (o, _) in res.items()), "тема повторяется, её нет или номера не из неё")
            return res

        fix = call("check", "\n\n".join(f"Тема {t}: {c['name']} — {c['desc']}\n" + "\n".join(
            f"  {n}. {xs[n - 1]['name']} — {xs[n - 1]['desc']}" for n in c["s"]) for t, c in enumerate(cs, 1)), fixes)
        bad = {n for o, _ in fix.values() for n in o}
        cs = [{**c, "desc": fix[t][1] if t in fix else c["desc"]} for t, c in enumerate(cs, 1)]
        res = [{**c, "s": [xs[n - 1]["id"] for n in c["s"] if n not in bad]} for c in cs]
        return a, [c for c in res if len(c["s"]) >= LEAST], (len(left), placed, len(bad), sum(len(c["s"]) < LEAST for c in res))

    jobs = [(a, k + 1, xs[i:i + PORTION]) for a in ASPECTS for xs in [singles(catdir, a, lev)[1]] for k, i in enumerate(range(0, len(xs), PORTION))]
    done = v4.pool(portion, jobs)
    for a in ASPECTS:
        cs = [c for b, res, _ in done if b == a for c in res]
        dump(out / f"{a}_{lev}_misc.jsonl", [{"id": f"{a}_{lev}_m{i:02}", "name": f"разное: {c['name']}", "desc": c["desc"], "s": c["s"]} for i, c in enumerate(cs, 1)])
        n = [sum(st[i] for b, _, st in done if b == a) for i in range(4)]
        print(f"{a}_{lev}: категорий {len(cs)}, ситуаций в них {sum(len(c['s']) for c in cs)}; "
              f"после theme без темы {n[0]}, из них place разместил {n[1]}, check вынул {n[2]}, распущено категорий {n[3]}")


def verify(catdir, miscdir, lev, top):
    bad, recs = [], v4.v3.top(top)
    for a in ASPECTS:
        cat, one = singles(catdir, a, lev)
        misc = rows(Path(miscdir) / f"{a}_{lev}_misc.jsonl")
        ids, inside, cs = {x["id"] for x in cat}, Counter(s for c in misc for s in c["s"]), {x["id"] for x in one}
        map_ = rows(Path(catdir) / f"top_v2_{a}_{lev}.jsonl")
        bad += [f"{a}: {s} не одиночка или повторяется" for s, k in inside.items() if s not in cs or k > 1]
        bad += [f"{a}: {c['id']}: ситуаций {len(c['s'])}" for c in misc if not LEAST <= len(c["s"]) <= SIZE]
        bad += [f"{a}: категорий {len(misc)}"] if len(misc) > CATS else []
        bad += [f"{a}: у записей и привязки разные номера"] if {r["n"] for r in map_ if r["s"] and set(r["s"]) <= ids} != set(recs) else []
        loose = len(cs - set(inside))
        print(f"{a}_{lev}: ситуаций {len(cat)}, одиночек {len(one)}: в {len(misc)} категориях {len(inside)}, отдельной строкой {loose}; "
              f"в категории {min(len(c['s']) for c in misc)}–{max(len(c['s']) for c in misc)}; строк для A {len(cat) - len(inside) + len(misc)}; записей {len(map_)}")
    print("\n".join(bad) or "расхождений 0")
    return 1 if bad else 0


def rounds(misc, f, txt, cats, recs, work, min_b, fake=None):
    """v4.rounds with stage M between A and B."""
    res, taken = [], set()
    for r, (a, (name, _, q)) in enumerate(ASPECTS.items(), 1):
        cat, by_s = cats[a]
        hidden = {s for c in misc[a] for s in c["s"]}
        shown = [x for x in cat if x["id"] not in hidden] + misc[a]
        head = f"Aspect: {name} — {q}"

        def chosen(xs, most):
            def valid(x):
                ns = [s["n"] for s in x["s"]]
                need(len(ns) <= most and len(set(ns)) == len(ns) and all(n in range(1, len(xs) + 1) for n in ns), f"ситуации {ns}")
                return {xs[s["n"] - 1]["id"]: s["why"] for s in x["s"]}
            return valid

        def view(x):
            need(isinstance(x["view"], str) and x["view"].strip(), "нет view")
            return x["view"].strip(), chosen(shown, 5)(x)

        v, first = ask(work, "A", f"{f}_{r}_{a}", "v4_a.md", f"{head}\n\nCatalog:\n{listing(shown)}\n\nSnippet:\n{txt}", view, fake)
        cs = [c for c in misc[a] if c["id"] in first]
        ids = {s for c in cs for s in c["s"]}
        within = [x for x in cat if x["id"] in ids]
        inside = ask(work, "M", f"{f}_{r}_{a}", "v6_m.md", f"Snippet:\n{txt}\n\n{head}\nView: {v}\n\nSituations:\n{listing(within)}",
                     chosen(within, INSIDE), fake) if cs else {}
        why = {**{s: w for s, w in first.items() if s in by_s}, **inside}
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
        already = [n for n in found if n not in cand]
        taken |= {p["n"] for p in ps}
        go = [w for w, hit in ((f"кандидатов {len(cand)} < {min_b}", len(cand) < min_b), ("C ничего не выбрал", not ps)) if hit]
        res.append({"frag": f, "round": r, "aspect": a, "view": v, "s": list(why), "why": why, "misc": {c["id"]: first[c["id"]] for c in cs},
                    "inside": list(inside), "candidates": cand, "already_chosen": already, "picks": ps, "next": go})
        if not go:
            break
    return res


def match(inp, catdir, miscdir, lev, top, work, min_b, fake=None):
    misc = {a: rows(Path(miscdir) / f"{a}_{lev}_misc.jsonl") for a in ASPECTS}
    v4.rounds = functools.partial(rounds, misc)  # v4.match does the rest: loading, D, files, render
    v4.match(inp, catdir, lev, top, work, min_b, fake)
    rs = rows(work / "rounds.jsonl")
    print(f"раундов {len(rs)}, с категориями {sum(bool(x['misc']) for x in rs)}; категорий выбрано {sum(len(x['misc']) for x in rs)}, ситуаций внутри {sum(len(x['inside']) for x in rs)}")


def main(a):
    opt = {}
    for o in ("--fake", "--min-b"):
        if o in a:
            i = a.index(o)
            opt[o] = a[i + 1]
            a = a[:i] + a[i + 2:]
    if len(a) != {"build": 4, "verify": 5, "match": 7}.get(a[0] if a else None):
        sys.exit(__doc__)
    if a[0] == "verify":
        return verify(*a[1:])
    work = Path(a[-1]).resolve()
    if work.is_relative_to(se.REPO):
        sys.exit(f"<work> внутри {se.REPO}")
    work.mkdir(parents=True, exist_ok=True)
    used = FILES.values() if a[0] == "build" else ["v4_a.md", "v6_m.md", "v4_c.md", "v4_d.md"]
    print(f"модель {v4.MODEL}, effort {v4.EFFORT}; промпты: " + ", ".join(f"{p} {se.sha12(QUICK / 'prompts' / p)}" for p in used))
    if a[0] == "build":
        return build(a[1], a[2], work, opt.get("--fake"))
    return match(*a[1:6], work, int(opt["--min-b"]), opt.get("--fake"))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
