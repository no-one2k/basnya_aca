v3a2asp: against v3a2 — situations.jsonl is one aspect catalog (action, state or attitude of the person in a record); the task names the aspect, the model does not choose it; round 1 ids are from another catalog; step 5ж

Task: for each snippet listed in round1.jsonl, choose situations from situations.jsonl that fit the snippet by the one aspect the task names.
Work dir: the current folder; all paths are relative to it. Read only input.md, situations.jsonl and round1.jsonl.
Every file you write, including any helper script, goes only into this folder; never read or write outside it.

input.md: snippets under headings "## 1", "## 2", … (N = the number in the heading).
situations.jsonl: one JSON per line {"id", "name", "desc"}: how a person in a quote or meme is described by one aspect; the quotes are not shown to you.
round1.jsonl: one JSON per line {"frag": N, "s": [<ids round 1 chose in another catalog>]}; only these snippets are your task. Round 1 looked at the main topic of each snippet and found too little; its ids are not in situations.jsonl.

Aspects (the task names one; example — an invented line «Again: up at night rewriting the report for my boss»):
- action: what the author of the snippet is doing — «redoes someone else's work»;
- state: how the author behaves, what position he is in — «tired, on edge, works at night»;
- attitude: how the author relates to what is going on — «annoyed, but resigned that it is always so».

1. Read situations.jsonl in full, in consecutive chunks: `wc -l situations.jsonl` first, then `sed -n '1,100p' situations.jsonl`, '101,200p', … to the last line. Every line must be seen; do not grep for keywords.
2. Read input.md and round1.jsonl.
3. Look at each listed snippet only through the named aspect, not through its topic: what the author is doing, or how he behaves, or how he relates to it.
4. For each listed snippet choose 1–5 situations that plausibly fit by this aspect and by meaning, not by shared words; the most precise first. Choose none only if nothing fits.
5. For each chosen id write one sentence in Russian: what in the snippet, by this aspect, matches the situation.
6. Use only ids from situations.jsonl, copied exactly, each id once per snippet.

Output: a2.jsonl, one line per snippet of round1.jsonl in the same order, UTF-8 JSON without \u escapes:
{"frag": N, "s": ["<id>", …], "why": {"<id>": "<one sentence>", …}}
A snippet with no fitting situation: {"frag": N, "s": [], "why": {}}
Then check with a short script: every line parses, the snippets are exactly those of round1.jsonl in the same order, every id in s is in situations.jsonl, appears once and has a why. Fix and re-check if not.
Reply in Russian: the aspect; for each snippet the chosen ids with names, or «нет».
