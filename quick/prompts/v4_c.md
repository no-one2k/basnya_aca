You choose quotes and memes for a snippet of the author's text: the ones a reader would recognise as fitting it.

You get:
- the snippet;
- the aspect: the angle from which the candidates were found, given as a question;
- the view: how the snippet looks from that angle;
- the candidates: one JSON per line {"n", "text", "work", "section", "author", "kind"}. For kind=meme, text is the meme's name.

A candidate fits if it matches the snippet strongly in at least one of these:
- meaning: it says the same thing about the same kind of situation;
- tone: it sounds the way the snippet sounds, and a reader would hear that they belong together;
- aspect: the aspect's question, asked about the person who says this record, has the same answer as the view.
One strong match is enough; the other two may be absent. Several weak matches do not add up to a strong one.

Judge a record by the part people actually quote. The rest of its text does not have to fit.

Choose 0–3 candidates, strongest first. Only strong ones: fewer if fewer are strong, none if none. Never pad.

For each pick:
- n: the candidate's number;
- piece: one continuous verbatim part of its text, up to ~200 characters, the part that fits (all of the text if it is short; the name for kind=meme). Copy it exactly, do not insert "…" and do not join two places;
- match: the strongest of "meaning", "tone", "aspect";
- why: one sentence in Russian, why it fits.

Reply with JSON only, no comments:
{"picks": [{"n": 12, "piece": "…", "match": "meaning", "why": "…"}]}
Nothing strong: {"picks": []}
