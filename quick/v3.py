"""v3 pipeline scripts between model stages (step 5g). Stdlib only. Output files are never overwritten.

python3 -I v3.py candidates <a.jsonl> <map.jsonl> <top.jsonl> <out.jsonl>
python3 -I v3.py chosen <c.jsonl> <candidates.jsonl> <top.jsonl> <out.jsonl>
python3 -I v3.py round2 <a.jsonl> <candidates.jsonl> <c.jsonl> --min-b N <round1.jsonl>
python3 -I v3.py prefix <aspect_> <in.jsonl> <out.jsonl>   (step 5ж: ids of an aspect catalog/map/a2 get the prefix)
python3 -I v3.py union <out.jsonl> <a2_1.jsonl> <a2_2.jsonl> …   (step 5ж: one a2 per snippet, s and why of all aspects)
python3 -I v3.py concat <out.jsonl> <in_1.jsonl> <in_2.jsonl> …   (step 5ж: lines of all files byte for byte; catalog ids must not repeat)
python3 -I v3.py render <input.md> <a.jsonl> <c.jsonl> <d.jsonl> [<a2.jsonl> <c2.jsonl> <d2.jsonl> …] <top.jsonl> <situations.jsonl> <out.md>
  render takes one a/c/d triple per round (step 5e); with two or more rounds every record is marked with its round
round2, prefix and union serve only the setups se22-se29; since se31 the rounds are in v4.py
"""
import json, os, re, sys
from collections import defaultdict


def rows(p):
    return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]


def top(p):  # record number n = line number from 1 -> (raw line, parsed record)
    return {i: (x.rstrip("\n"), json.loads(x)) for i, x in enumerate(open(p, encoding="utf-8"), 1)}


def write(p, lines):
    if os.path.exists(p):
        sys.exit(f"ошибка: {p} уже есть, не перезаписываю")
    with open(p, "x", encoding="utf-8") as f:
        f.writelines(x + "\n" for x in lines)


def candidates(a, map_, top_p, out):
    recs, by_s, res = top(top_p), defaultdict(list), []
    for r in rows(map_):
        for s in r["s"]:
            by_s[s].append(r["n"])
    for f in rows(a):
        ns = sorted({n for s in f["s"] for n in by_s.get(s, [])})
        miss = [s for s in f["s"] if s not in by_s]
        res += [f'{{"frag": {f["frag"]}, "n": {n}, "rec": {recs[n][0]}}}' for n in ns]  # rec byte for byte
        print(f"фрагмент {f['frag']}: ситуаций {len(f['s'])}, кандидатов {len(ns)}"
              + (f"; нет в привязке: {', '.join(miss)}" if miss else ""))
    write(out, res)


def picks(c, recs, cand=None):  # c.jsonl rows {"frag", "picks": [{"n", "piece", "why"}]}, checked
    res, err, frags = [], [], set()
    for f in rows(c):
        e = lambda m, p=None: err.append(f"фрагмент {f['frag']}" + (f", запись {p['n']!r}" if p else "") + f": {m}")
        if f["frag"] in frags:
            e("второй раз в c.jsonl")
        frags.add(f["frag"])
        if len(f["picks"]) > 3:
            e(f"записей {len(f['picks'])} > 3")
        if len({p["n"] for p in f["picks"]}) < len(f["picks"]):
            e("номер записи повторяется")
        for p in f["picks"]:
            pc = p.get("piece") if isinstance(p.get("piece"), str) else ""
            if cand is not None and (f["frag"], p["n"]) not in cand:
                e("не из кандидатов этого фрагмента", p)
            elif p["n"] not in recs:
                e("нет в top", p)
            elif not (3 <= len(pc.strip()) and len(pc) <= 250):
                e(f"piece короче 3 или длиннее 250 символов: {len(pc)}", p)
            elif pc not in recs[p["n"]][1]["text"]:
                e(f"piece не дословно из text: {pc[:60]!r}", p)
            res.append({"frag": f["frag"], **p})
    if err:
        sys.exit("ошибка:\n" + "\n".join(err))
    return res


def chosen(c, cand_p, top_p, out):
    recs = top(top_p)
    ch = picks(c, recs, {(x["frag"], x["n"]) for x in rows(cand_p)})
    write(out, [json.dumps({k: p[k] for k in ("frag", "n", "piece", "why")}, ensure_ascii=False)[:-1]
                + f', "rec": {recs[p["n"]][0]}}}' for p in ch])
    print(f"выбрано записей: {len(ch)}, все из кандидатов, piece дословно у всех")


def words(s):
    return re.findall(r"\w+", s.lower().replace("ё", "е"))


def label(piece, text):
    """дословно = 3 consecutive words of piece in text, one of them 4+ letters (a shorter piece: all its words);
    lines starting with "обыграно:" are dropped first, they only mark "обыграно"."""
    body = [x for x in text.splitlines() if not x.strip().lower().startswith("обыграно:")]
    p, t, k = words(piece), " " + " ".join(words(" ".join(body))) + " ", min(3, len(words(piece)))
    if any(f" {' '.join(w)} " in t and (k < 3 or max(map(len, w)) >= 4)
           for w in (p[i:i + k] for i in range(len(p) - k + 1)) if k):
        return "дословно"
    return "обыграно" if len(body) < len(text.splitlines()) else "НЕТ ОТСЫЛКИ"


def round2(a, cand_p, c, min_b, out):
    """Snippets for round 2 (step 5e): C chose nothing or B gave fewer than min_b candidates."""
    nc, picked, res = defaultdict(int), {x["frag"]: len(x["picks"]) for x in rows(c)}, []
    for x in rows(cand_p):
        nc[x["frag"]] += 1
    for f in rows(a):
        k, m = nc[f["frag"]], picked.get(f["frag"], 0)
        why = [w for w, hit in ((f"кандидатов {k} < {min_b}", k < min_b), ("C ничего не выбрал", m == 0)) if hit]
        print(f"фрагмент {f['frag']}: кандидатов {k}, выбрано {m}" + (f" → раунд 2 ({'; '.join(why)})" if why else ""))
        res += [json.dumps({"frag": f["frag"], "s": f["s"]}, ensure_ascii=False)] if why else []
    write(out, res)
    print(f"в раунд 2: {len(res)} фрагм.")


def prefix(p, pre, out):  # step 5ж: catalog rows (id), map rows (s), a2 rows (s, why) get the aspect prefix
    res = []
    for x in rows(p):
        if "id" in x:
            x = {**x, "id": pre + x["id"]}
        if "s" in x:
            x = {**x, "s": [pre + s for s in x["s"]]}
        if "why" in x:
            x = {**x, "why": {pre + k: v for k, v in x["why"].items()}}
        res.append(json.dumps(x, ensure_ascii=False))
    write(out, res)


def union(out, *paths):  # step 5ж: same snippets in every aspect file; s and why of all aspects, order of the first file
    by, order = {}, []
    for k, p in enumerate(paths):
        seen = [x["frag"] for x in rows(p)]
        if k == 0:
            order = seen
        elif sorted(seen) != sorted(order):
            sys.exit(f"ошибка: в {p} другой набор фрагментов")
        for x in rows(p):
            f = by.setdefault(x["frag"], {"frag": x["frag"], "s": [], "why": {}})
            f["s"] += [s for s in dict.fromkeys(x["s"]) if s not in f["s"]]
            f["why"].update(x["why"])
    write(out, [json.dumps(by[n], ensure_ascii=False) for n in order])


def concat(out, *paths):  # step 5ж: three aspect maps -> one map for B2; catalogs -> one names file for render
    res = [x.rstrip("\n") for p in paths for x in open(p, encoding="utf-8") if x.strip()]
    ids = [json.loads(x).get("id") for x in res]
    dup = sorted({i for i in ids if i is not None and ids.count(i) > 1})
    if dup:
        sys.exit(f"ошибка: id повторяется: {', '.join(dup[:10])}")
    write(out, res)
    print(f"строк: {len(res)} из {len(paths)} файлов")


def render(inp, *rest):
    *trip, top_p, sit, out = rest
    if not trip or len(trip) % 3:
        sys.exit("ошибка: render ждёт тройки a/c/d по раундам")
    recs, names = top(top_p), {x["id"]: x["name"] for x in rows(sit)}
    parts = re.split(r"^## (\d+)\s*$", open(inp, encoding="utf-8").read(), flags=re.M)
    frags = {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}
    rounds = []  # per round: (A by frag, C picks by frag, D texts by (frag, n))
    for a, c, d in zip(trip[::3], trip[1::3], trip[2::3]):
        dr, ch = rows(d), defaultdict(list)
        rw = {(x["frag"], x["n"]): x["text"] for x in dr}
        if len(rw) < len(dr):
            sys.exit(f"ошибка: в {d} пара (frag, n) повторяется")
        for p in picks(c, recs):
            ch[p["frag"]].append(p)
        extra = [k for k in rw if k not in {(p["frag"], p["n"]) for v in ch.values() for p in v}]
        if extra:
            sys.exit(f"ошибка: строки D без пары в выборе C (frag, n) в {d}: {extra}")
        rounds.append(({x["frag"]: x for x in rows(a)}, ch, rw))
    many = len(rounds) > 1
    md, labels = [], defaultdict(int)
    for n, txt in frags.items():
        md += [f"## {n}", "", *(f"> {x}" for x in txt.splitlines()), ""]
        for r_i, (a_by, ch, rw) in enumerate(rounds, 1):
            if many and n not in a_by:
                continue  # this round did not run on the snippet
            sa = a_by.get(n, {"s": [], "why": {}})
            md += [f"Ситуации{f' (раунд {r_i})' if many else ''}: "
                   + ("; ".join(f"{names.get(s, s + ' (НЕТ В КАТАЛОГЕ)')} — {sa['why'].get(s, '')}"
                                for s in sa["s"]) or "нет"), ""]
        md += [] if any(ch[n] for _, ch, _ in rounds) else ["ничего не подходит", ""]
        i = 0
        for r_i, (_, ch, rw) in enumerate(rounds, 1):
            for p in ch[n]:
                i += 1
                r, t = recs[p["n"]][1], rw.get((n, p["n"]), "")
                lb = label(p["piece"], t) if t else "НЕТ ТЕКСТА D"
                labels[(r_i, lb)] += 1
                q = p["piece"] if p["piece"][0] + p["piece"][-1] in ("«»", '""', "„“") else f"«{p['piece']}»"
                md += [f"{i}. запись {p['n']}{f' (раунд {r_i})' if many else ''} — {q}",
                       f"   - источник: {', '.join(x for x in (r['work'], r['section'], r['author']) if x)}",
                       f"   - ссылка: {r['url']}", f"   - почему: {p['why']}",
                       f"   - переписано ({lb}): " + (t or "—").replace("\n", "\n     "), ""]
    write(out, md)
    print(f"фрагментов: {len(frags)}; записей: {sum(labels.values())}; "
          + ", ".join(f"{f'раунд {r} ' if many else ''}{k}: {v}" for (r, k), v in labels.items()))


if __name__ == "__main__":
    a = sys.argv[1:]
    cmds = {"candidates": (candidates, 4), "chosen": (chosen, 4)}
    if a[:1] and a[0] in cmds and len(a) == cmds[a[0]][1] + 1:
        sys.exit(cmds[a[0]][0](*a[1:]))
    if a[:1] == ["round2"] and len(a) == 7 and a[4] == "--min-b" and a[5].isdigit():
        sys.exit(round2(a[1], a[2], a[3], int(a[5]), a[6]))
    if a[:1] == ["prefix"] and len(a) == 4:
        sys.exit(prefix(a[2], a[1], a[3]))
    if a[:1] == ["union"] and len(a) >= 3:
        sys.exit(union(a[1], *a[2:]))
    if a[:1] == ["concat"] and len(a) >= 3:
        sys.exit(concat(a[1], *a[2:]))
    if a[:1] == ["render"] and len(a) >= 8 and (len(a) - 5) % 3 == 0:
        sys.exit(render(*a[1:]))
    sys.exit(__doc__)
