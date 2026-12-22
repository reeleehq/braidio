# braidio.align

Time an authored script on narration braidio did not render (braidio#212).

[`captions_for()`](braidio.captions.html.md#braidio.captions.captions_for) and [`plan_spans()`](braidio.video.html.md#braidio.video.plan_spans) both
need the [`TimelineBreakdown`](braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) of braidio’s *own* render.
Narration made elsewhere has none: a long script voiced track by track through
another TTS, or a recording somebody made by hand. This module builds that
timeline from the audio’s **measured word times** (any word-level transcript of
it: ElevenLabs Scribe, Whisper, a forced aligner), while the words that appear in
a caption stay the **authored** ones. Only the *times* are measured; a recogniser
that heard “mate” for «Matte.» never reaches a subtitle.

The entry point for a whole script is [`align_script()`](#braidio.align.align_script); [`time_words()`](#braidio.align.time_words) times
one text word by word (one take of one beat):

```default
alignment = align_script(script_or_text, words)
alignment.timeline          # plugs into braidio.video.plan_spans
captions_from_cues(alignment.cues)   # the SRT
```

Free, offline and pure; the word alignment is `mixing.transcript`’s
(stdlib only), imported when a script is aligned.

Seams (keyword-only, each defaulting to the strongest built-in):

- `normalize`: how a text is reduced to comparable tokens (default: lowercase,
  accents folded, letters and digits of any alphabet).
- `unit`: what a timeline beat is, one per `"paragraph"` or one per `"beat"`.
- `max_chars`: the longest caption *cue* before it is cut at whitespace (the
  SRT’s line width is [`captions_from_cues()`](braidio.captions.html.md#braidio.captions.captions_from_cues)’s own
  `max_chars`).

A dialogue beat is timed as its turns’ text, one unit per turn; the speaker labels
are not spoken, so they appear in no cue (unlike [`cues_for()`](braidio.captions.html.md#braidio.captions.cues_for)).

The word alignment (authored tokens against timed words) is the fleet’s shared one,
`mixing.transcript.align_words` (braidio#250); this module keeps the chunk
ownership and where a chunk nothing matched is placed.

### Examples

```pycon
>>> words = [
...     {"text": "Hello", "start": 0.5, "end": 0.9},
...     {"text": "there.", "start": 0.9, "end": 1.4},
...     {"text": "Goodbye", "start": 3.0, "end": 3.4},
... ]
>>> a = align_script("Hello there.\n\nGoodbye.", words, duration_s=4.0)
>>> [(c.text, c.start_s, c.end_s) for c in a.cues]
[('Hello there.', 0.5, 1.4), ('Goodbye.', 3.0, 3.4)]
>>> [(b.start, b.duration) for b in a.timeline.beats]
[(0.0, 3.0), (3.0, 1.0)]
>>> a.unmatched, a.matched, a.total
((), 3, 3)
```

### Functions

| [`align_script`](#braidio.align.align_script)(script_or_text, words, \*[, ...])   | Align the authored `script_or_text` to the measured `words` of its audio.        |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`authored_words`](#braidio.align.authored_words)(text, \*[, normalize])            | The words of an authored `text` as they are timed, each with its punctuation.    |
| [`time_words`](#braidio.align.time_words)(text, words, \*, duration_s[, ...])   | Time every word of the authored `text` on the audio `words` were heard in.       |
| [`tokens`](#braidio.align.tokens)(text)                                     | Comparable tokens of `text`: lowercase, accents folded, letters and digits.      |
| [`unscripted_words`](#braidio.align.unscripted_words)(text, words, \*, duration_s)    | What was heard between the words of `text` and is not in it: an "um", an ad-lib. |

### Classes

| [`Alignment`](#braidio.align.Alignment)(timeline, cues, unmatched, ...)   | What [`align_script()`](#braidio.align.align_script) measured.   |
|----------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`TimedWord`](#braidio.align.TimedWord)(text, start_s, end_s[, measured]) | One authored word and where it is spoken in its audio, in seconds.               |

### *class* braidio.align.Alignment(timeline, cues, unmatched, matched, total)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`align_script()`](#braidio.align.align_script) measured.

`timeline`: one sequential beat per unit, contiguous from 0 to the end of
the audio (a beat is its text plus the silence after it, the first also
holds the lead-in), so `plan_spans` and `captions` take it as they take a
render’s. `cues`: caption cues carrying the authored text at measured
times, never overlapping. `unmatched`: the chunks no heard word matched,
whose times were interpolated. `matched` / `total`: authored tokens a
heard word matched, over all of them: gate on `matched / total` before
trusting the times of audio you are unsure belongs to this text.

### *class* braidio.align.TimedWord(text, start_s, end_s, measured=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One authored word and where it is spoken in its audio, in seconds.

`measured` is `False` when the recogniser heard nothing that matches the word:
its times are then spread between its neighbours’, good enough to place a picture
and not to cut on.

### braidio.align.align_script(script_or_text, words, \*, duration_s=None, unit='paragraph', max_chars=84, normalize=<function tokens>, title='')

Align the authored `script_or_text` to the measured `words` of its audio.

* **Parameters:**
  * **script_or_text** ([`Script`](braidio.script.html.md#braidio.script.Script) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a [`Script`](braidio.script.html.md#braidio.script.Script) (its narration and
    dialogue beats; segment beats are other audio and are skipped) or
    plain text, paragraphs separated by a blank line. `[tags]` and
    `<break/>` markup is not spoken and is dropped.
  * **words** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – `{"text" (or "word"), "start", "end"}` mappings in playback
    order, times in seconds on the audio’s own clock. Entries whose
    `type` is `spacing` / `audio_event` are ignored. For audio
    made in several tracks, offset each track’s words and concatenate.
  * **duration_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – length of the audio; the last beat runs to it. Default: the
    end of the last cue.
  * **unit** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"paragraph"` (a timeline beat per paragraph) or `"beat"` (one
    per script beat; for plain text, the whole text).
  * **max_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – longest caption cue, cut at whitespace.
  * **normalize** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – text to comparable tokens, see [`tokens()`](#braidio.align.tokens).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the timeline’s title.
* **Return type:**
  [`Alignment`](#braidio.align.Alignment)
* **Returns:**
  An [`Alignment`](#braidio.align.Alignment).
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `unit` unknown; no text or no usable words; `words` out
      of order (an un-offset track) or running well past `duration_s`; or no
      authored word matched a heard one (wrong audio, or `normalize`
      drops everything).

### braidio.align.authored_words(text, \*, normalize=<function tokens>)

The words of an authored `text` as they are timed, each with its punctuation.

`[tags]` and `<break/>` markup is not spoken, so it is no word, and a mark standing
alone (”—”) stays with the word before it (the first word, when it opens the text).

```pycon
>>> authored_words("[softly] — I did — ask!")
['— I', 'did —', 'ask!']
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `text` has no word to speak.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.align.time_words(text, words, \*, duration_s, normalize=<function tokens>, min_matched=0.5)

Time every word of the authored `text` on the audio `words` were heard in.

`words` and `normalize` are as in [`align_script()`](#braidio.align.align_script); `duration_s` is the
audio’s length. The words are those of [`authored_words()`](#braidio.align.authored_words); they come in order,
never overlap, and stay inside the audio. A word is what stands between spaces, so a
language written without them is not timed word by word.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> for w in time_words("[softly] I did — ask!", heard, duration_s=1.0):
...     print(w.text, w.start_s, w.end_s, w.measured)
I 0.1 0.2 True
did — 0.2 0.6 False
ask! 0.6 0.9 True
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no words in `text` or none heard; heard words out of order, ending
      well before they start, or well outside the audio; or fewer than
      `min_matched` of the authored words were heard (0 to 1; likely the wrong
      audio).
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### braidio.align.tokens(text)

Comparable tokens of `text`: lowercase, accents folded, letters and digits.

```pycon
>>> tokens("Été, déjà-vu 2!")
['ete', 'deja', 'vu', '2']
>>> tokens("Привет, мир")
['привет', 'мир']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.align.unscripted_words(text, words, \*, duration_s, normalize=<function tokens>)

What was heard between the words of `text` and is not in it: an “um”, an ad-lib.

The arguments are those of [`time_words()`](#braidio.align.time_words), whose words these fall between. A pause
with one of these in it is no pause, so a cut has to know of them. A word heard \*in
place of\* a scripted one (“nineteen” for “19”) is that word, not one of these.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2}, {"text": "um", "start": 0.3, "end": 0.5},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> [w.text for w in unscripted_words("I ask", heard, duration_s=1)]
['um']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]
