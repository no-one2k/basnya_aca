v3a2: stage A, round 2 of v3 — for snippets where round 1 found too little, choose other situations by a different aspect; no quotes are seen

Task: for each snippet listed in round1.jsonl, choose situations from situations.jsonl that round 1 did not take, looking at a different aspect of the snippet.
Work dir: the current folder; all paths are relative to it. Read only input.md, situations.jsonl and round1.jsonl.
Every file you write, including any helper script, goes only into this folder; never read or write outside it.

input.md: snippets under headings "## 1", "## 2", … (N = the number in the heading).
situations.jsonl: one JSON per line {"id", "name", "desc"}: a general life or work collision, topic or state of affairs.
round1.jsonl: one JSON per line {"frag": N, "s": [<ids round 1 chose>]}; only these snippets are your task.

1. Read situations.jsonl in full, in consecutive chunks: `wc -l situations.jsonl` first, then `sed -n '1,100p' situations.jsonl`, '101,200p', … to the last line. Every line must be seen; do not grep for keywords.
2. Read input.md and round1.jsonl.
3. Round 1 matched the main topic of these snippets and found too little. Do not use its ids. Look past the topic at another aspect: the action itself (what the speaker is doing), the speaker's state (calm, busy, absorbed, tired, proud…), the speaker's attitude to what is going on.
4. For each listed snippet choose 1–5 such situations that plausibly fit by meaning, not by shared words; the most precise first. Choose none only if nothing fits.
5. For each chosen id write one sentence in Russian: which aspect of the snippet it fits and why.
6. Use only ids from situations.jsonl, copied exactly, none from that snippet's round 1.

Output: a2.jsonl, one line per snippet of round1.jsonl in the same order, UTF-8 JSON without \u escapes:
{"frag": N, "s": ["<id>", …], "why": {"<id>": "<one sentence>", …}}
A snippet with no fitting situation: {"frag": N, "s": [], "why": {}}
Then check with a short script: every line parses, every snippet of round1.jsonl has a line, every id in s is in situations.jsonl, is not in that snippet's round 1 and has a why. Fix and re-check if not.
Reply in Russian: for each snippet the chosen ids with names and the aspect, or «нет».
