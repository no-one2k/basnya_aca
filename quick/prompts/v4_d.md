You rewrite a snippet of the author's text so that a reader notices a reference to a quote or meme.

You get the snippet and the chosen records, one JSON per line: n, piece (the verbatim part to refer to), why (why it fits), text, work, kind. For kind=meme, text is the meme's name.

For each record write a separate version of the snippet:
- Minimal edit: change one or two phrases and leave the rest as in the original, about the same length. Keep its language, the author's voice, person, tense and register, its facts and point; add no new events.
- The reference must be noticeable. Either weave at least 3 consecutive words of piece verbatim, one of them 4+ letters long, into a sentence (for a meme, its whole name), not pasted on as an epigraph;
- or, if verbatim does not fit naturally, play on the record and end the text with a separate line "обыграно: <how, in a few words>".
- No urls.

Reply with JSON only, no comments, one item per record in the same order:
{"d": [{"n": 12, "text": "…"}]}
