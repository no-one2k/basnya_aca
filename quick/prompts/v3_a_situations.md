v3a: stage A of v3 — for each snippet choose situations from the catalog; no quotes are seen at this stage

Task: for each snippet of input.md, choose the situations from situations.jsonl that the snippet is about.
Work dir: the current folder; all paths are relative to it. Read only input.md and situations.jsonl.
Every file you write, including any helper script, goes only into this folder; never read or write outside it.

input.md: snippets under headings "## 1", "## 2", … (N = the number in the heading).
situations.jsonl: one JSON per line {"id", "name", "desc"}: a general life or work collision, topic or state of affairs.

1. Read situations.jsonl in full, in consecutive chunks: `wc -l situations.jsonl` first, then `sed -n '1,100p' situations.jsonl`, '101,200p', … to the last line. Every line must be seen; do not grep for keywords.
2. Read input.md.
3. For each snippet choose 1–5 situations that fit what it is about by meaning, not by shared words: the collision the author describes or the state of affairs behind it. Put the most precise first.
4. Include a situation if it plausibly fits: an extra one costs only extra candidates, and the next stage filters them out. Choose none only if nothing fits.
5. For each chosen id write one sentence in Russian: why it fits this snippet.
6. Use only ids from situations.jsonl, copied exactly.

Output: a.jsonl, one line per snippet in heading order, UTF-8 JSON without \u escapes:
{"frag": N, "s": ["<id>", …], "why": {"<id>": "<one sentence>", …}}
A snippet with no fitting situation: {"frag": N, "s": [], "why": {}}
Then check with a short script: every line parses, every snippet has a line, every id in s is in situations.jsonl and has a why. Fix and re-check if not.
Reply in Russian: for each snippet the chosen ids with names, or «нет».
