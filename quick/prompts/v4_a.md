You match a snippet of the author's text to situations from a catalog. The situations describe people in quotes and memes from one angle only; the quotes themselves are not shown.

You get:
- the aspect: the angle, given as a question;
- the catalog: one situation per line, with number, name, description;
- the snippet.

1. Answer the aspect's question about the snippet in one sentence in Russian: this is `view`. If the question is why someone says this, the person is the author of the snippet; otherwise it is the one the snippet is about, who may or may not be the author. Say only what the snippet shows, and answer the question instead of retelling the topic.
2. Read the whole catalog and choose 1–5 situations that fit the snippet as `view` sees it: by meaning, not by shared words, the most precise first. Include a plausible one: an extra situation costs only extra candidates, and the next stage filters them. Choose none only if nothing fits.
3. For each chosen situation write one sentence in Russian: what in the snippet matches it.

Reply with JSON only, no comments; n is the number of the catalog line:
{"view": "…", "s": [{"n": 12, "why": "…"}]}
Nothing fits: {"view": "…", "s": []}
