#!/usr/bin/env python3
"""Списки «Кино Огонь»: скачанные страницы -> quick/kino_ogon_quotes.jsonl.
python3 -I kino_ogon_parse.py pages.jsonl  (строка: b = wq|lm, page, title, wikitext, backlinks)
Разбор повторяет fetch.py, плюс диалоги, размеченные строками «:» и «;»; добавлены поля lists и titles (списки и названия, от которых пришла страница)."""
import collections, csv, html, json, re, sys, urllib.parse
from pathlib import Path

Q = Path(__file__).resolve().parent
MIN_LEN = 15
SKIP = {"См. также", "Ссылки", "Примечания", "Источники"}
Q_RE = re.compile(r"\{\{\s*(?:[Qq]|[Цц]итата)\s*\|")
TAGS = r"</?(?:del|small|big|span|div|poem|center|i|b|u|s|sup|sub|font|blockquote|p|nowiki|code|tt)\b[^>]*>"

def close(w, i):
    depth = 0
    for m in re.finditer(r"\{\{|\}\}", w[i:]):
        depth += 1 if m.group() == "{{" else -1
        if depth == 0:
            return i + m.end()
    return len(w)

def split_params(body):
    parts, cur, depth = [], "", 0
    for tok in re.split(r"(\{\{|\}\}|\[\[|\]\]|\|)", body):
        if tok in ("{{", "[["):
            depth += 1
        elif tok in ("}}", "]]"):
            depth -= 1
        elif tok == "|" and depth == 0:
            parts, cur = parts + [cur], ""
            continue
        cur += tok
    return parts + [cur]

def parse_q(body):
    named, pos = {}, []
    for p in split_params(body)[1:]:
        m = re.match(r"\s*([A-Za-zА-Яа-яЁё]\w{0,15}|\d)\s*=(?!=)", p)
        named.update({m[1]: p[m.end():]}) if m else pos.append(p)
    pos += [""] * 2
    return named.get("Цитата") or named.get("1") or pos[0], named.get("Автор") or named.get("2") or pos[1]

def clean(s):
    s = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\{\{\s*comment\s*\|([^{}|]*)[^{}]*\}\}", r"\1", s, flags=re.I)
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:Файл|File|Изображение|Image):[^\]]*\]\]", "", s, flags=re.I)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", s)
    s = html.unescape(re.sub(TAGS, "", re.sub(r"'{2,}", "", s), flags=re.I))
    # пустые скобки остаются от вырезанных шаблонов с оригиналом фразы
    s = re.sub(r"(?<=[!?…])[ ]*\([ ]*\)\.|[ ]*\([ ]*(?:,[ ]*\d+)?[ ]*\)", "", s)
    lines = (re.sub(r"\s+", " ", ln).strip(" :*") for ln in s.split("\n"))
    return " / ".join(ln for ln in lines if ln)

def quotes(w, stars):
    w = re.sub(r"<br\s*/?\s*>", "<br/>", w, flags=re.I)  # тег бывает разорван переносом строки
    w = re.sub(r"<hr\b[^>]*>", "\n\n", w, flags=re.I)
    qs, flat, pos = [], "", 0
    while m := Q_RE.search(w, pos):
        end = close(w, m.start())
        qs.append(w[m.start() + 2:end - 2])
        flat, pos = flat + w[pos:m.start()] + f"\0{len(qs) - 1}\0", end
    section, skip, block = "", False, []  # block: строки диалога «:» / «;», в т. ч. продолжение строки «*»
    def flush():
        text = " / ".join(filter(None, (clean(x) for x in block)))
        block.clear()
        return [(section, text, "")] if text else []
    for line in (flat + w[pos:]).split("\n") + [""]:
        star = re.match(r"\*(?!\*)", line)
        if stars and not skip and (star or re.match(r"[:;]", line)) and "\0" not in line:
            if star:
                yield from flush()
            block.append(line.lstrip("*:; "))
            continue
        yield from flush()
        if h := re.match(r"(=+)\s*(.*?)\s*\1\s*$", line):
            section = clean(h[2])
            skip = section in SKIP
        elif skip:
            continue
        elif ids := re.findall(r"\0(\d+)\0", line):
            for i in ids:
                text, author = parse_q(qs[int(i)])
                yield section, clean(text), clean(author)

if __name__ == "__main__":
    src = collections.defaultdict(lambda: ([], []))  # (b, page) -> списки, названия
    name = lambda b, u: (b, urllib.parse.unquote(u.strip().split("/wiki/" if b == "wq" else "lurkmore.media/")[-1]).replace("_", " "))
    with open(Q / "kino_ogon_titles.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            for b, c in (("wq", "wikiquote_url"), ("lm", "lurk_url")):
                for u in filter(str.strip, r[c].split(" ; ")):
                    for acc, v in zip(src[name(b, u)], (r["list"], f'{r["title"]} ({r["year"]})')):
                        if v not in acc:
                            acc.append(v)
    pages = {}
    for x in map(json.loads, open(sys.argv[1], encoding="utf-8")):
        if x.get("wikitext"):
            pages[x["b"], x["title"]] = pages.get((x["b"], x["title"]), (x, []))
            pages[x["b"], x["title"]][1].append((x["b"], x["page"]))
    rows, short = [], []
    for (b, title), (x, keys) in pages.items():
        lists = sorted({l for k in keys for l in src[k][0]})
        titles = sorted({t for k in keys for t in src[k][1]})
        base = "https://ru.wikiquote.org/wiki/" if b == "wq" else "https://lurkmore.media/"
        def rec(text, section, author, kind):
            return dict(text=text, work=title if b == "wq" else f"Lurkmore: {title}", section=section, author=author,
                        url=base + urllib.parse.quote(title.replace(" ", "_")),
                        source="wikiquote" if b == "wq" else "lurkmore", kind=kind,
                        backlinks=x.get("backlinks"), lists=lists, titles=titles)
        if b == "lm":
            rows.append(rec(title, "", "", "meme"))
        for s, t, a in quotes(x["wikitext"], stars=b == "wq"):
            r = rec(t, s if b == "wq" else "", "" if b == "wq" else a, "quote" if b == "wq" else "meme_quote")
            (rows if len(t) >= MIN_LEN else short).append(r)
    (Q / "kino_ogon_quotes.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    n = collections.Counter(r["work"] for r in rows)
    print("записей", len(rows), dict(collections.Counter(r["kind"] for r in rows)), "короче", MIN_LEN, "отброшено", len(short))
    print("пустые или почти пустые страницы:", [(t, n[t if b == "wq" else f"Lurkmore: {t}"]) for (b, t) in pages if n[t if b == "wq" else f"Lurkmore: {t}"] < 3])
    print("короткие:", " | ".join(r["text"] for r in short if r["text"]))
