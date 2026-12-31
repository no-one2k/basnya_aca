"""Теги корпуса: происхождение, известность, «банально». Правила: ../../docs/basnya_aca/tags_2026-12-30.md.

python3 tags.py build   собрать tags_v2.jsonl из файлов корпуса, tags_v1_judged.json и banal_author.jsonl
python3 tags.py check   проверить tags_v2.jsonl и показать счёт
python3 tags.py filter --origin кино,песня --no-banal --not-fame фанатская [--dups] [--count]

«Банально»: «да» и «нет» — оценка автора, «возможно» и «вряд ли» — догадка агента.
--no-banal убирает только «да», --strict ещё и «возможно» (вместе с ним уходит около половины хороших записей).
Новая оценка автора: дописать строку в banal_author.jsonl и запустить build.

Из кода: from tags import select; select(origin=["кино"], not_banal=["да"])
"""
import argparse, collections, json
from pathlib import Path

Q = Path(__file__).resolve().parent
FILES = ["top_v2", "kino_ogon_top", "phrases_top"]
ORIGINS = ["кино", "литература", "песня", "Библия и античность", "политика", "высказывание", "реклама", "ТВ и юмор", "спорт", "интернет"]
FAMES = ["сверхизвестная", "популярная", "фанатская"]
BANALS = ["да", "нет", "возможно", "вряд ли"]
PHRASE_ORIGIN = {"песня": "песня", "песня из кино": "песня", "пьеса": "литература", "басня": "литература", "нехудожественная книга": "литература",
                 "Библия": "Библия и античность", "античный автор": "Библия и античность", "реклама": "реклама", "эстрада и ТВ": "ТВ и юмор",
                 "анекдот": "ТВ и юмор", "спорт": "спорт"}
PHRASE_FAME = {"широко известная": "сверхизвестная", "известная": "популярная", "малоизвестная": "фанатская"}


def read(name):
    return [json.loads(x) for x in (Q / name).read_text(encoding="utf-8").splitlines() if x.strip()]


def nums(s):
    """'1-3 7~' → {1: False, 2: False, 3: False, 7: True}; True = на границе."""
    out = {}
    for w in s.split():
        a, _, b = w.rstrip("~").partition("-")
        for n in range(int(a), int(b or a) + 1):
            assert n not in out, f"номер {n} дважды"
            out[n] = w.endswith("~")
    return out


def by_num(d):
    out = {}
    for v, s in d.items():
        for n in nums(s):
            assert n not in out, f"номер {n} в двух значениях"
            out[n] = v
    return out


def build():
    J = json.loads((Q / "tags_v1_judged.json").read_text(encoding="utf-8"))
    author = {}
    for a in read("banal_author.jsonl"):  # последняя оценка важнее
        author[a["key"]] = a["banal"]
    levels = {r["text"]: r["level"] for r in read("kino_ogon_levels.jsonl")}
    same = collections.defaultdict(list)
    for g in J["same_as"]:
        for k in g:
            same[k] += [x for x in g if x != k]
    out = []
    for f in FILES:
        j, recs = J[f], read(f + ".jsonl")
        origin, banal, edge_no = by_num(j["origin"]), nums(j["banal"]), nums(j["edge_no"])
        assert not set(banal) & set(edge_no) and max([*banal, *edge_no, *origin]) <= len(recs)
        fame = by_num(j["fame"]) if f == "top_v2" else {}
        if f == "phrases_top":
            fame = by_num({"сверхизвестная": j["fame_up"], "популярная": j["fame_down"], "фанатская": j["fame_fan"]})
        for n, r in enumerate(recs, 1):
            t = {"key": f"{f}:{n}", "text": r["text"], "work": r["work"]}
            if n in origin:
                t["origin"], t["origin_by"] = origin[n], "judgement"
            elif f == "kino_ogon_top":
                t["origin"], t["origin_by"] = "кино", "rule"
            elif f == "phrases_top" and r["origin"] in PHRASE_ORIGIN:
                t["origin"], t["origin_by"] = PHRASE_ORIGIN[r["origin"]], "rule"
            elif f == "phrases_top":  # высказывание, лозунг, документ, картина: читал все, остальное после чтения — политика
                t["origin"], t["origin_by"] = "политика", "judgement"
            else:
                raise SystemExit(f"нет происхождения: {t['key']}")
            if n in fame:
                t["fame"], t["fame_by"] = fame[n], "judgement"
            elif f == "kino_ogon_top":
                t["fame"], t["fame_by"] = levels[r["text"]], "rule"
            elif f == "phrases_top":
                t["fame"], t["fame_by"] = PHRASE_FAME[r["level"]], "rule"
            else:
                raise SystemExit(f"нет известности: {t['key']}")
            a = next((author[k] for k in [t["key"], *same.get(t["key"], [])] if k in author), None)
            t["banal"], t["banal_by"] = (a, "author") if a else ("возможно" if n in banal else "вряд ли", "judgement")
            t["edge"] = banal.get(n, n in edge_no)
            t["same_as"] = same.get(t["key"], [])
            out.append(t)
    K = {t["key"]: t["fame"] for t in out}
    for t in out:  # у вариантов одной фразы уровень общий, берём высший
        top = min([K[k] for k in [t["key"], *t["same_as"]]], key=FAMES.index)
        if top != t["fame"]:
            t["fame"], t["fame_by"] = top, "same_as"
    (Q / "tags_v2.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in out), encoding="utf-8")
    print(len(out), "записей → tags_v2.jsonl")


def select(origin=None, not_origin=(), fame=None, not_fame=(), banal=None, not_banal=(), dups=False):
    """Записи под фильтр. origin и fame — списки допустимых значений, None — любые. banal так же, значения в BANALS.
    Одинаковые фразы из разных файлов (same_as) отдаются один раз, если не dups."""
    for v in [*(origin or []), *not_origin]:
        assert v in ORIGINS, f"нет такого происхождения: {v}; есть {ORIGINS}"
    for v in [*(fame or []), *not_fame]:
        assert v in FAMES, f"нет такой известности: {v}; есть {FAMES}"
    for v in [*(banal or []), *not_banal]:
        assert v in BANALS, f"нет такого значения «банально»: {v}; есть {BANALS}"
    out, seen = [], set()
    for t in read("tags_v2.jsonl"):
        if (origin and t["origin"] not in origin) or t["origin"] in not_origin or (fame and t["fame"] not in fame) or t["fame"] in not_fame:
            continue
        if (banal and t["banal"] not in banal) or t["banal"] in not_banal or (not dups and seen & set(t["same_as"])):
            continue
        seen.add(t["key"])
        out.append(t)
    return out


def check():
    T, src = read("tags_v2.jsonl"), {f"{f}:{n}": r for f in FILES for n, r in enumerate(read(f + ".jsonl"), 1)}
    K = {t["key"]: t for t in T}
    assert len(T) == len(K) == len(src) and set(K) == set(src), "ключи не сошлись"
    assert all(t["text"] == src[k]["text"] and t["work"] == src[k]["work"] for k, t in K.items()), "текст не совпал"
    assert all(t["origin"] in ORIGINS and t["fame"] in FAMES and t["banal"] in BANALS for t in T), "значение вне списка"
    assert all((t["banal"] in ("да", "нет")) == (t["banal_by"] == "author") for t in T), "«да» и «нет» ставит только автор"
    assert all(K[a["key"]]["banal_by"] == "author" for a in read("banal_author.jsonl")), "оценка автора потерялась"
    for t in T:
        for s in t["same_as"]:
            assert (K[s]["fame"], K[s]["banal"]) == (t["fame"], t["banal"]), f"у одинаковых разные теги: {t['key']} {s}"
    C = collections.Counter
    print("все проверки прошли,", len(T), "записей; групп одинаковых", len({frozenset([t["key"], *t["same_as"]]) for t in T if t["same_as"]}))
    for f in FILES:
        X = [t for t in T if t["key"].startswith(f + ":")]
        print(f, len(X), dict(C(t["fame"] for t in X)), "банально:", dict(C(t["banal"] for t in X)))
    for k in ("origin_by", "fame_by"):
        print(k, dict(C(t[k] for t in T)))
    for ax, vals in (("fame", FAMES), ("origin", ORIGINS)):
        for v in vals:
            X = [t for t in T if t[ax] == v]
            print(f"{v:20} всего {len(X):4}", {b: sum(t["banal"] == b for t in X) for b in BANALS}, {fm: sum(t["fame"] == fm for t in X) for fm in FAMES} if ax == "origin" else "")
    print("банально всего", dict(C(t["banal"] for t in T)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["build", "check", "filter"])
    for o in ("--origin", "--not-origin", "--fame", "--not-fame"):
        p.add_argument(o, type=lambda s: [x.strip() for x in s.split(",")], help="значения через запятую")
    p.add_argument("--banal", action="store_true", help="только «да»")
    p.add_argument("--no-banal", action="store_true", help="без «да»")
    p.add_argument("--strict", action="store_true", help="без «да» и «возможно»")
    p.add_argument("--dups", action="store_true", help="не склеивать одинаковые фразы")
    p.add_argument("--count", action="store_true", help="только число")
    a = p.parse_args()
    if a.cmd != "filter":
        raise SystemExit(build() if a.cmd == "build" else check())
    if a.banal and (a.no_banal or a.strict):
        p.error("--banal с --no-banal и --strict не сочетается")
    R = select(a.origin, a.not_origin or (), a.fame, a.not_fame or (), ["да"] if a.banal else None, ["да", "возможно"] if a.strict else ["да"] if a.no_banal else (), a.dups)
    if a.count:
        print(len(R))
    else:
        for t in R:
            print(json.dumps(t, ensure_ascii=False))
