# braidio.take_trim

Trim by text: which words leave a take, and where its audio is cut (braidio#86).

An aside, a false start, a closing line that fell flat: what a person wants to change is
the **words**, and the cut should follow. [`plan_trim()`](#braidio.take_trim.plan_trim) takes a take’s timed words
([`braidio.align.time_words()`](braidio.align.html.md#braidio.align.time_words)) and the text with words left out, and says which spans
of the audio go and where every remaining word is then spoken. It is pure: no audio is
read. In a woven project `braidio.transforms.trim_take()` cuts by it.

Each cut is made in the middle of the pause on either side of what is removed, never on a
word’s edge (an aligner’s edges are a few hundredths of a second off), so half of each
pause is left and the join breathes about as the speaker did. An “um” beside the words
that go is in no script and goes with them.

### Functions

| [`plan_trim`](#braidio.take_trim.plan_trim)(words, text, \*, duration_s[, ...])   | Plan cutting the take `words` were timed on down to what `text` says.   |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|

### Classes

| [`TextTrim`](#braidio.take_trim.TextTrim)(cuts, removed, words[, unscripted])   | What a trim takes out of a take, and what is left.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* braidio.take_trim.TextTrim(cuts, removed, words, unscripted=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a trim takes out of a take, and what is left.

`cuts` are the spans of the take’s audio that go, in seconds, in order.
`removed` is everything said in them, timed on the take as it was; `words` are the
remaining words, spelled as the new text spells them and timed on the shorter take,
and `unscripted` what is still heard between those.

#### *property* removed_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

How much shorter the take becomes, in seconds.

### braidio.take_trim.plan_trim(words, text, \*, duration_s, unscripted=(), normalize=<function tokens>)

Plan cutting the take `words` were timed on down to what `text` says.

`text` is the take’s text with words left out, in the same order. Punctuation and
capitals may change with them; a word may not (a symbol alone, “&”, is no word). When
a phrase was said twice and one is left out (“I went, I went home”), the earlier is
cut: a false start gives way to what was meant. `duration_s` is the take’s length,
and `unscripted` what else was heard in it
([`braidio.align.unscripted_words()`](braidio.align.html.md#braidio.align.unscripted_words)).

```pycon
>>> said = [TimedWord("Well,", 0.2, 0.5), TimedWord("nobody", 0.9, 1.3), TimedWord("came.", 1.4, 1.8)]
>>> trim = plan_trim(said, "Nobody came.", duration_s=2.0)
>>> trim.cuts, [(w.text, round(w.start_s, 3)) for w in trim.words]
(((0.0, 0.7),), [('Nobody', 0.2), ('came.', 0.7)])
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `text` says a word the take does not (in that order), or leaves none
      out; or a cut would fall beside a word that was never heard, whose times are
      only a guess.
* **Return type:**
  [`TextTrim`](#braidio.take_trim.TextTrim)
