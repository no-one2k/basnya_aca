"""Situation catalog levels (step 5v). Stdlib only.

python3 -I situations.py compose <map_k-1> <merge_k> > <map_k>
python3 -I situations.py compose <map_k-1> <merge_k> --out <map_k>   (step 5ж: for se.py script stages, no shell; never overwrites)
python3 -I situations.py stats <map> <catalog> [--prev <out.jsonl>]
python3 -I situations.py shuffle <in> <out> --seed N
"""
import json, random, statistics, sys
from collections import Counter


def rows(p):
    return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]


def compose(map_prev, merge, out=None):
    """Map of level k from map of level k-1 and merge map k; merge must be a partition of k-1 ids."""
    prev = rows(map_prev)
    used = list(dict.fromkeys(i for r in prev for i in r["s"]))
    to, err = {}, []
    for m in rows(merge):
        for i in m["from"]:
            if i in to:
                err.append(f"{i} в двух ситуациях: {to[i]}, {m['id']}")
            to[i] = m["id"]
    err += [f"{i} не входит ни в одну ситуацию" for i in used if i not in to]
    err += [f"{i} из карты склейки нет в привязке k-1" for i in to if i not in set(used)]
    if err:
        sys.exit("не разбиение:\n" + "\n".join(err))
    res = [json.dumps({"n": r["n"], "s": list(dict.fromkeys(to[i] for i in r["s"]))}, ensure_ascii=False) for r in prev]
    if out:
        with open(out, "x", encoding="utf-8") as f:
            f.writelines(x + "\n" for x in res)
    else:
        print("\n".join(res))


def stats(map_, catalog, prev_out=None):
    cat, m = rows(catalog), rows(map_)
    cnt = Counter(i for r in m for i in r["s"])
    ids = [c["id"] for c in cat]
    bad = [f"{i} есть в привязке, нет в каталоге" for i in cnt if i not in set(ids)]
    bad += [f"{i} без записей" for i in ids if not cnt[i]]
    c = [cnt[i] for i in ids]
    print(f"записей: {len(m)}; ситуаций: {len(ids)}; медиана: {statistics.median(c)}; максимум: {max(c)}; одиночных: {c.count(1)}")
    bins = ((1, 1), (2, 2), (3, 3), (4, 5), (6, 10), (11, 20), (21, 50), (51, 10**9))
    for lo, hi in bins:
        k = sum(lo <= x <= hi for x in c)
        print(f"  {lo if lo == hi else f'{lo}–{hi}' if hi < 10**9 else f'{lo}+':>6}: {k:4} {'#' * min(k, 60)}")
    print("\n".join(bad) or "каталог и привязка сходятся")
    if prev_out:
        with open(prev_out, "x", encoding="utf-8") as f:
            for x in cat:
                f.write(json.dumps({**x, "count": cnt[x["id"]]}, ensure_ascii=False) + "\n")
    return 1 if bad else 0


def shuffle(src, out, seed):
    """Same lines in a fixed random order, so neighbours in prev.jsonl are not siblings of one record."""
    xs = open(src, encoding="utf-8").read().splitlines(keepends=True)
    random.Random(seed).shuffle(xs)
    with open(out, "x", encoding="utf-8") as f:
        f.writelines(xs)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["compose"] and len(a) == 3:
        sys.exit(compose(a[1], a[2]))
    if a[:1] == ["compose"] and len(a) == 5 and a[3] == "--out":
        sys.exit(compose(a[1], a[2], a[4]))
    if a[:1] == ["stats"] and len(a) in (3, 5) and (len(a) == 3 or a[3] == "--prev"):
        sys.exit(stats(a[1], a[2], a[4] if len(a) == 5 else None))
    if a[:1] == ["shuffle"] and len(a) == 5 and a[3] == "--seed":
        sys.exit(shuffle(a[1], a[2], int(a[4])))
    sys.exit(__doc__)
