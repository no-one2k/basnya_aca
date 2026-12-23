"""v5: catalog of an aspect in one step, L0 -> L2 (step 5з, last round). Stdlib only; calls and audit are from v4.py.

python3 -I v5.py catalog <top.jsonl> <L0 dir> <aspect,...> <work> [--p <stage>=<prompt.md>,...] [--fake <dir>]
python3 -I v5.py plan
python3 -I v4.py audit <work>

v4 merged inside packs, so situations from different packs never met. Here one list is written first and every
L0 situation is compared with the whole list:
  draft   packs of L0 situations -> general situations of each pack; PASSES times, each time in another order
  reduce  drafts -> one list (a tree of calls when there are more than CAP drafts)
  edit    the list, and every addition to it -> enumerations, bare categories and doubles are fixed
  assign  packs of L0 situations + the whole list -> up to two places for each, or the nearest one when none is true
  fit     groups -> name and description are made true of the group, a little wider for the nearest ones; what does not belong
          is taken out
  rest    situations without a place -> additions to the list
  then assign and fit again, every L0 situation + the full list, and
  final   the list -> enumerations, bare categories and doubles
  check   each pair of L0 and general situation: does it belong; what does not is taken out
  a record left without any place gets a new situation: rest, edit, assign, fit, check. If the list is full, the smallest
  situations whose records all have another place are dropped
<work>/catalogs/<aspect>_L2.jsonl, _L2_merge.jsonl, top_v2_<aspect>_L2.jsonl as in v4; an L0 situation may stand in two
places; _L2_rest.jsonl — L0 situations left without a place (their records have another one).
plan: number of calls and the largest input for 269, 2 690 and 26 900 records.
"""
import json, random, re, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import se, situations, v4
from v4 import ASPECTS, QUICK, dump, listing, need, pool, rows

DRAFT, PASSES, KEEP, CAP = 300, 2, 75, 300  # L0 in a draft pack; times each L0 is in a pack; drafts from a pack; drafts in one reduce
FIRST, FULL, MAX = 62, 90, 100  # size of the list: after reduce, after rest, with situations for records without a place
ASSIGN, CHECK, REST, CHOICES = 60, 80, 300, 2  # L0 situations in one call; places for one situation
FORM = {"use": "инфинитив, как «Отказать просителю»", "act": "третье лицо, как «Отказывает просителю»",
        "state": "что с человеком, как «Остался без помощи»", "att": "как он относится, как «Не верит обещаниям»"}
PROMPTS = {"draft": "v5_draft_c.md", "reduce": "v5_reduce_e.md", "edit": "v5_edit_b.md", "assign": "v5_assign_e.md", "fit": "v5_fit_b.md",
           "final": "v5_final.md", "check": "v5_check_c.md", "rest": "v5_rest_d.md"}
LISTED = re.compile(r"\b(или|либо|иль|то ли|будь то)\b|/", re.I)


def clean(x):
    x = v4.named(x)
    need(not LISTED.search(x["name"] + " " + x["desc"]), f"перечисление: {x['name']!r} — {x['desc']!r}")
    return x


def cut(xs, size):  # equal packs, none over size
    k = -(-len(xs) // size)
    return [xs[i::k] for i in range(k)]


def catalog(a, src, recs, work, fake=None):
    prev = rows(Path(src) / f"{a}_L0.jsonl")
    recs_of = {i: r["n"] for r in rows(Path(src) / f"top_v2_{a}_L0.jsonl") for i in r["s"]}
    need(set(recs_of) == {x["id"] for x in prev} and set(recs_of.values()) == set(recs), "L0 и привязка расходятся")
    random.Random(1).shuffle(prev)  # neighbours are not siblings of one record
    q = f"Вопрос: {ASPECTS[a][1]}\nФорма названия: {FORM[a]}"
    call = lambda stage, key, msg, valid: v4.ask(work, stage, f"{a}_{key}", PROMPTS[stage], f"{q}\n\n{msg}", valid, fake)

    def fresh(limit, n=None):  # an "or" is allowed here: edit must fix it
        def valid(x):
            res = [{**v4.named(s), "from": s.get("from", [])} for s in x["s"]]
            need(0 < len(res) <= limit, f"ситуаций {len(res)}, предел {limit}")
            need(all(1 <= i <= n for s in res for i in s["from"]) if n else True, "номера нет в списке")
            return res
        return valid

    # the list
    packs = [p for i in range(PASSES) for p in cut(random.Random(i + 2).sample(prev, len(prev)), DRAFT)]
    got = pool(lambda j: call("draft", f"{j + 1:03}", f"Частные ситуации:\n{listing(packs[j])}", fresh(KEEP * 2, len(packs[j]))), range(len(packs)))
    drafts, r = [{**s, "k": max(1, len(set(s["from"])))} for g in got for s in g], 0
    n_drafts = len(drafts)
    while True:
        r += 1
        random.Random(r).shuffle(drafts)
        ps = cut(drafts, CAP)
        lim = FIRST if len(ps) == 1 else KEEP
        f = lambda j: call("reduce", f"{r}_{j + 1:03}", f"Предел: {lim}\n\nЧерновики:\n" + "\n".join(
            f"{i}. {s['name']} — {s['desc']} ({s['k']})" for i, s in enumerate(ps[j], 1)), fresh(lim, len(ps[j])))
        drafts = [{**s, "k": 1, "under": [ps[j][i - 1] for i in s["from"]]} for j, g in enumerate(pool(f, range(len(ps)))) for s in g]
        if len(ps) == 1:
            break

    def edited(xs, tag):
        marked = {n for n, s in enumerate(xs, 1) if LISTED.search(s["name"] + " " + s["desc"])}

        def valid(x):
            res = {f["n"]: [clean(t) for t in f["to"]] for f in x["fix"]}
            need(all(1 <= n <= len(xs) and len(t) <= 2 for n, t in res.items()), "номер вне списка или больше двух замен")
            need(marked <= set(res), f"не исправлены помеченные {sorted(marked - set(res))}")
            return res

        fix = call("edit", tag, "Каталог:\n" + "\n".join(
            f"{n}{'!' if n in marked else ''}. {s['name']} — {s['desc']}" + "".join(f"\n    · {u['name']} — {u['desc']}" for u in s["under"]) for n, s in enumerate(xs, 1)), valid)
        return [s for n, d in enumerate(xs, 1) for s in fix.get(n, [d])]

    cat = edited(drafts, "1")

    def assign(xs, lo, tag):
        """Pairs (number in cat, L0 situation, is it only the nearest) for xs among cat[lo:]."""
        ps, part = cut(xs, ASSIGN), cat[lo:]

        def choice(p):
            def valid(x):
                res = {y["n"]: list(dict.fromkeys(y["s"])) or ([-y["near"]] if y.get("near") else []) for y in x["a"]}
                need(sorted(y["n"] for y in x["a"]) == list(range(1, len(p) + 1)), "не каждая частная ровно один раз")
                need(all(len(s) <= CHOICES and all(1 <= abs(i) <= len(part) for i in s) for s in res.values()), "номера общих")
                return [(lo + abs(i) - 1, p[n - 1], i < 0) for n, s in res.items() for i in s]
            return valid

        got = pool(lambda j: call("assign", f"{tag}_{j + 1:03}", f"Каталог:\n{listing(part)}\n\nЧастные ситуации:\n{listing(ps[j])}", choice(ps[j])), range(len(ps)))
        return sorted((w for g in got for w in g), key=lambda w: (w[0], w[2]))

    def fit(pairs, tag):
        groups, packs = defaultdict(list), [[]]
        for s, x, near in pairs:
            groups[s].append((x, near))
        for s in groups:  # whole groups; of a group over CHECK only the first CHECK are shown
            if packs[-1] and sum(len(groups[t][:CHECK]) for t in packs[-1]) + len(groups[s][:CHECK]) > CHECK:
                packs.append([])
            packs[-1].append(s)

        def one(j):
            shown, msg = [], []
            for g, s in enumerate(packs[j], 1):
                msg.append(f"\nГруппа {g}. {cat[s]['name']} — {cat[s]['desc']}")
                for x, near in groups[s][:CHECK]:
                    shown.append((s, x["id"]))
                    msg.append(f"  {len(shown)}{'~' if near else ''}. {x['name']} — {x['desc']}")

            def valid(y):
                need(sorted(g["g"] for g in y["g"]) == list(range(1, len(packs[j]) + 1)), "не каждая группа ровно один раз")
                out = {n for g in y["g"] for n in g["out"]}
                need(out <= set(range(1, len(shown) + 1)), "номера нет в группах")
                new = {}
                for g in y["g"]:
                    old = cat[packs[j][g["g"] - 1]]
                    t = v4.named({k: g.get(k) or old[k] for k in ("name", "desc")})
                    new[packs[j][g["g"] - 1]] = old if LISTED.search(t["name"] + " " + t["desc"]) else t
                return {shown[n - 1] for n in out}, new, shown
            return call("fit", f"{tag}_{j + 1:03}", "\n".join(msg).strip(), valid)

        res = pool(one, range(len(packs)))
        bad, seen = {p for b, _, _ in res for p in b}, {p for _, _, shown in res for p in shown}
        for _, new, _ in res:
            for s, t in new.items():
                cat[s] = t
        return [(s, x) for s, x, near in pairs if (s, x["id"]) not in bad and ((s, x["id"]) in seen or not near)]

    def check(pairs, tag):
        ks = [pairs[i:i + CHECK] for i in range(0, len(pairs), CHECK)]

        def one(j):
            msg, last = [], None
            for n, (s, x) in enumerate(ks[j], 1):
                if s != last:
                    msg.append(f"\nОбщая: {cat[s]['name']} — {cat[s]['desc']}")
                    last = s
                msg.append(f"  {n}. {x['name']} — {x['desc']}")

            def valid(y):
                need(sorted(o["n"] for o in y["v"]) == list(range(1, len(ks[j]) + 1)), "не каждая пара ровно один раз")
                return {o["n"] for o in y["v"] if o["ok"] is not True}
            bad = call("check", f"{tag}_{j + 1:03}", "\n".join(msg).strip(), valid)
            return [p for n, p in enumerate(ks[j], 1) if n not in bad]
        return [p for g in pool(one, range(len(ks))) for p in g]

    def rest(shown, xs, star, room, tag):
        msg = (f"Предел: {room}\n\nКаталог:\n{listing(shown)}\n\nЧастные ситуации:\n"
               + "\n".join(f"{n}{'*' if x in star else ''}. {x['name']} — {x['desc']}" for n, x in enumerate(xs, 1)))
        return edited([{**s, "under": [xs[i - 1] for i in s["from"]]} for s in call("rest", tag, msg, fresh(room, len(xs)))], tag)

    def homeless(xs, pairs):
        has = {recs_of[x["id"]] for _, x in pairs}
        return [x for x in xs if recs_of[x["id"]] not in has]

    def final(pairs):
        """The last edit of the whole list; pairs follow their situations: into a double, or into both halves."""
        nonlocal cat
        used = sorted({s for s, _ in pairs})
        marked = {n for n, s in enumerate(used, 1) if LISTED.search(cat[s]["name"] + " " + cat[s]["desc"])}

        def valid(x):
            res = {f["n"]: ([clean(t) for t in f["to"]], f.get("into")) for f in x["fix"]}
            need(set(res) <= set(range(1, len(used) + 1)) and marked <= set(res), "номера вне списка или помеченные не исправлены")
            for n, (to, into) in res.items():
                need(1 <= len(to) <= 2 or (not to and into in range(1, len(used) + 1) and into not in {m for m in res if not res[m][0]}), f"{n}: ни замены, ни into")
            return res

        fix = call("final", "1", f"Каталог:\n{listing([cat[s] for s in used])}", valid)
        new, at = [], {}
        for n, s in enumerate(used, 1):
            to = fix[n][0] if n in fix else [cat[s]]
            at[n] = list(range(len(new), len(new) + len(to)))
            new += to
        at.update({n: at[into] for n, (to, into) in fix.items() if not to})
        num = {s: n for n, s in enumerate(used, 1)}
        res = {(c, x["id"]): (c, x) for s, x in pairs for c in at[num[s]]}
        cat = new
        return sorted(res.values(), key=lambda p: p[0]), len(fix)

    def make_room(pairs, want):
        """Drops the smallest situations whose records all have another place until there is room for `want` new ones."""
        while len({s for s, _ in pairs}) + want > MAX:
            of_rec, of_s = defaultdict(set), defaultdict(set)
            for s, x in pairs:
                of_rec[recs_of[x["id"]]].add(s)
                of_s[s].add(recs_of[x["id"]])
            free = [s for s in of_s if all(len(of_rec[n]) > 1 for n in of_s[s])]
            if not free:
                break
            drop = min(free, key=lambda s: (len(of_s[s]), s))
            pairs = [p for p in pairs if p[0] != drop]
        return pairs

    def unplaced(pairs):  # those of records without any place come first
        seen, star = {x["id"] for _, x in pairs}, homeless(prev, pairs)
        return star, (star + [x for x in prev if x["id"] not in seen and x not in star])[:REST]

    pairs = fit(assign(prev, 0, "1"), "1")
    n_first, size, (star, left) = len({x["id"] for _, x in pairs}), len(cat), unplaced(pairs)
    cat += rest(cat, left, star, FULL - len(cat), "2")
    pairs, n_final = final(fit(assign(prev, 0, "2"), "2"))
    got, pairs = pairs, check(pairs, "2")
    pulled, dropped = len(got) - len(pairs), 0
    for i in "3456":
        star = homeless(prev, pairs)[:REST]
        want = len({recs_of[x["id"]] for x in star})
        before = len({s for s, _ in pairs})
        pairs = make_room(pairs, want)
        used, lo = sorted({s for s, _ in pairs}), len(cat)
        dropped += before - len(used)
        if not star or len(used) >= MAX:  # with no room the files are written anyway, the exit code is 1
            break
        cat += rest([cat[s] for s in used], star, star, min(want, MAX - len(used)), i)
        got = fit(assign(star, lo, i), i)
        ok = check(got, i)
        pulled, pairs = pulled + len(got) - len(ok), pairs + ok

    # files
    out, name = Path(work) / "catalogs", f"{a}_L2"
    out.mkdir(exist_ok=True)
    by, homes = defaultdict(list), defaultdict(list)
    for c, x in sorted(pairs, key=lambda p: (p[0], p[1]["id"])):
        by[c].append(x["id"])
        homes[x["id"]].append(c)
    ids = {s: f"{name}_s{i:03}" for i, s in enumerate(sorted(by), 1)}
    dump(out / f"{name}.jsonl", [{"id": ids[s], "name": cat[s]["name"], "desc": cat[s]["desc"]} for s in ids])
    dump(out / f"{name}_merge.jsonl", [{"id": ids[s], "from": by[s]} for s in ids])
    map_ = defaultdict(list)
    for x in sorted(homes):
        map_[recs_of[x]] += [ids[c] for c in homes[x] if ids[c] not in map_[recs_of[x]]]
    dump(out / f"top_v2_{name}.jsonl", [{"n": n, "s": map_[n]} for n in recs if n in map_])
    dump(out / f"{name}_rest.jsonl", [{**x, "n": recs_of[x["id"]]} for x in prev if x["id"] not in homes])
    print(f"{name}: L0 {len(prev)} → черновиков {n_drafts} → список {size} → {len(ids)}; "
          f"место с первого списка у {n_first}, всего у {len(homes)}, два места у {sum(len(c) > 1 for c in homes.values())}, без места {len(prev) - len(homes)}; последняя правка {n_final}, проверка вынула {pulled}, уступили место {dropped}; "
          f"записей без места {len(recs) - len(map_)}")
    return situations.stats(out / f"top_v2_{name}.jsonl", out / f"{name}.jsonl") or len(map_) != len(recs) or len(ids) > MAX


def plan():
    """L0 situations per record and their length are taken from «use», the largest aspect. After the first
    assign 1/2 of L0 has no place, 1/15 belongs to records without a place after check; a pair or a nearest one per L0. A rest over REST goes in packs
    through draft and reduce, as a new small corpus."""
    c, up = 160, lambda x, y: -(-x // y)  # characters in a line of a list
    print("записей | ситуаций L0 | draft | reduce | edit | assign | fit и check | rest и final | всего вызовов | самый большой вход, строк | знаков")

    def tree(s):
        d, r = PASSES * up(s, DRAFT), 0
        drafts = d * KEEP
        while drafts > CAP:
            r, drafts = r + up(drafts, CAP), up(drafts, CAP) * KEEP
        return d, r + 1

    for n in (269, 2690, 26900):
        s = round(n * 584 / 269)
        (d, red), rest, parts = tree(s), 1, [s // 2, s // 15]
        for x in parts:
            rest += 1 if x <= REST else sum(tree(x))
        asg, chk = 2 * up(s, ASSIGN) + up(s // 15, ASSIGN), 3 * up(s, CHECK) + 2 * up(s // 15, CHECK)
        big = max(DRAFT, CAP, MAX + ASSIGN, CHECK * 2, MAX + REST)
        print(f"{n} | {s} | {d} | {red} | 3 | {asg} | {chk} | {rest} | {d + red + 3 + asg + chk + rest} | {big} | ~{big * c}")


def main(a):
    opt = {}
    for o in ("--p", "--fake"):
        if o in a:
            i = a.index(o)
            opt[o] = a[i + 1]
            a = a[:i] + a[i + 2:]
    if a == ["plan"]:
        return plan()
    if len(a) != 5 or a[0] != "catalog":
        sys.exit(__doc__)
    PROMPTS.update(dict(x.split("=") for x in opt["--p"].split(",")) if "--p" in opt else {})
    work = Path(a[4]).resolve()
    if work.is_relative_to(se.REPO):
        sys.exit(f"<work> внутри {se.REPO}")
    work.mkdir(parents=True, exist_ok=True)
    print(f"модель {v4.MODEL}, effort {v4.EFFORT}; промпты: " + ", ".join(f"{p} {se.sha12(QUICK / 'prompts' / p)}" for p in PROMPTS.values()))
    recs = list(v4.v3.top(a[1]))
    return max(int(catalog(x, a[2], recs, work, opt.get("--fake"))) for x in a[3].split(","))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
