v3d: stage D of v3 — rewrite the snippet once per chosen record so that the reference is noticeable

Task: for each line of chosen.jsonl, rewrite its snippet from input.md so that a reader notices the reference to that record.
Work dir: the current folder; all paths are relative to it. Read only input.md and chosen.jsonl.
Every file you write, including any helper script, goes only into this folder; never read or write outside it.

input.md: snippets under headings "## 1", "## 2", … (N = the number in the heading).
chosen.jsonl: one JSON per line {"frag": N, "n": <record number>, "piece": "<verbatim part of the record>", "why": "<why it fits>", "rec": {...}}.
rec.work tells where the record comes from; for kind=meme, rec.text is the meme's name.

1. Read both files in full.
2. For each line of chosen.jsonl write a separate version of snippet frag: a snippet with three lines gets three versions.
   - Minimal edit: change one or two phrases and leave the rest as in the original; about the same length as the snippet. Keep its language, the author's voice, person, tense and register, its facts and point; add no new events.
   - The reference must be noticeable. Either weave at least 3 consecutive words of piece verbatim, one of them 4+ letters long, into a sentence (for a meme, its whole name), not pasted on as an epigraph;
   - or, if verbatim does not fit naturally, play on the record and end text with a separate line "обыграно: <how, in a few words>".
3. No urls. Snippets without lines in chosen.jsonl get nothing.

Output: d.jsonl, one line per line of chosen.jsonl, same order, UTF-8 JSON without \u escapes:
{"frag": N, "n": <n>, "text": "<rewritten snippet>"}
Then check with a short script: d.jsonl has exactly one line per (frag, n) of chosen.jsonl, and each text either contains 3+ consecutive words of its piece, one of 4+ letters (a meme: its whole name), or has the line "обыграно: …". Fix and re-check if not.
Reply in Russian: for each line frag, n and whether the reference is verbatim or played on.
