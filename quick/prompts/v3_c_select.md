v3c: stage C of v3 — from each snippet's candidate records choose up to 3 strong ones

Task: for each snippet of input.md, choose from its candidates in candidates.jsonl the quotes or memes that fit it by meaning and tone.
Work dir: the current folder; all paths are relative to it. Read only input.md and candidates.jsonl.
Every file you write, including any helper script, goes only into this folder; never read or write outside it.

input.md: snippets under headings "## 1", "## 2", … (N = the number in the heading).
candidates.jsonl: one JSON per line {"frag": N, "n": <record number>, "rec": {...}}; a snippet's candidates are the lines with its frag.
rec fields: text, work, section, author, url, source, kind (quote | meme | meme_quote), backlinks. For kind=meme, text is the meme's name.

1. Read candidates.jsonl in full, in consecutive chunks: `wc -l candidates.jsonl` first, then `sed -n '1,50p' candidates.jsonl`, '51,100p', … If a chunk is cut off, re-read it in smaller parts. Every line must be seen.
2. Read input.md.
3. For each snippet choose 0–3 of its own candidates (same frag) that a reader would recognise as fitting it by meaning and tone, strongest first. Only strong ones: fewer if fewer are strong, none if none. Never pad.
4. For each pick write:
   - n: the record number from its candidate line;
   - piece: one continuous verbatim part of rec.text, up to ~200 characters, the part that fits the snippet (all of text if short; the name for kind=meme). Copy it exactly; JSON escapes like \" are plain quotes in the text. Do not insert "…" to skip text and do not join two places (a "…" that is in the text itself is fine);
   - why: one sentence in Russian, why it fits.
5. Quote text appears only in piece. Do not write urls.

Output: c.jsonl, one line per snippet in heading order, UTF-8 JSON without \u escapes:
{"frag": N, "picks": [{"n": <n>, "piece": "<verbatim>", "why": "<sentence>"}, …]}
A snippet with nothing strong: {"frag": N, "picks": []}
Then check with a short script: every snippet has a line, every n is a candidate of its frag, every piece is a substring of that rec.text. Fix by copying again from rec.text and re-check.
Reply in Russian: for each snippet the chosen n, or «ничего не подходит».
