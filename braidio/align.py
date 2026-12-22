"""Time an authored script on narration braidio did not render (braidio#212).

:func:`~braidio.captions.captions_for` and :func:`~braidio.video.plan_spans` both
need the :class:`~braidio.timeline.TimelineBreakdown` of braidio's *own* render.
Narration made elsewhere has none: a long script voiced track by track through
another TTS, or a recording somebody made by hand. This module builds that
timeline from the audio's **measured word times** (any word-level transcript of
it: ElevenLabs Scribe, Whisper, a forced aligner), while the words that appear in
a caption stay the **authored** ones. Only the *times* are measured; a recogniser
that heard "mate" for «Matte.» never reaches a subtitle.

The entry point for a whole script is :func:`align_script`; :func:`time_words` times
one text word by word (one take of one beat)::

    alignment = align_script(script_or_text, words)
    alignment.timeline          # plugs into braidio.video.plan_spans
    captions_from_cues(alignment.cues)   # the SRT

Free, offline and pure; the word alignment is ``mixing.transcript``'s
(stdlib only), imported when a script is aligned.

Seams (keyword-only, each defaulting to the strongest built-in):

- ``normalize``: how a text is reduced to comparable tokens (default: lowercase,
  accents folded, letters and digits of any alphabet).
- ``unit``: what a timeline beat is, one per ``"paragraph"`` or one per ``"beat"``.
- ``max_chars``: the longest caption *cue* before it is cut at whitespace (the
  SRT's line width is :func:`~braidio.captions.captions_from_cues`'s own
  ``max_chars``).

A dialogue beat is timed as its turns' text, one unit per turn; the speaker labels
are not spoken, so they appear in no cue (unlike :func:`~braidio.captions.cues_for`).

The word alignment (authored tokens against timed words) is the fleet's shared one,
``mixing.transcript.align_words`` (braidio#250); this module keeps the chunk
ownership and where a chunk nothing matched is placed.

Examples:
    >>> words = [
    ...     {"text": "Hello", "start": 0.5, "end": 0.9},
    ...     {"text": "there.", "start": 0.9, "end": 1.4},
    ...     {"text": "Goodbye", "start": 3.0, "end": 3.4},
    ... ]
    >>> a = align_script("Hello there.\\n\\nGoodbye.", words, duration_s=4.0)
    >>> [(c.text, c.start_s, c.end_s) for c in a.cues]
    [('Hello there.', 0.5, 1.4), ('Goodbye.', 3.0, 3.4)]
    >>> [(b.start, b.duration) for b in a.timeline.beats]
    [(0.0, 3.0), (3.0, 1.0)]
    >>> a.unmatched, a.matched, a.total
    ((), 3, 3)
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from braidio.captions import Cue, _wrap
from braidio.script import Dialogue, Narration, Script
from braidio.timeline import TimelineBreakdown, build_timeline

__all__ = [
    "Alignment",
    "TimedWord",
    "align_script",
    "authored_words",
    "time_words",
    "tokens",
    "unscripted_words",
]

#: Timeline beat granularities :func:`align_script` knows.
UNITS = ("paragraph", "beat")

#: Longest caption cue (chars) before it is cut at whitespace.
DEFAULT_MAX_CHARS = 84

#: Where a sentence ends: end punctuation (or a closing guillemet), whitespace,
#: then a capital or an opening quote. The text is authored, so no NLP splitter.
_SENTENCE_END = re.compile(r"(?<=[.!?…»])\s+(?=[A-ZÀ-Ý«\"“])")

#: Markup that is not spoken: ``[audio tags]`` and SSML ``<break .../>`` tags.
_UNSPOKEN = re.compile(r"\[[^\]]*\]|<[^>]*>")

#: A blank line separates paragraphs.
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")

#: A chunk no heard word matched is placed after its predecessor: this far (s)
#: past it, at least this long, at most this long, and never past the next
#: matched chunk or the end of the audio.
_MISSED_GAP_S = 0.2
_MISSED_MIN_S = 0.2
_MISSED_MAX_S = 2.0

#: Word-list entry types that are not speech (Scribe's ``spacing`` / ``audio_event``).
_NON_SPEECH = frozenset({"spacing", "audio_event"})

#: A heard word may end this far (s) past the audio, and is cut there: recognisers round,
#: and a file's stated length is not always its decoded one. Further is another clock.
_CLOCK_SLACK_S = 0.1

#: The least share of the authored words that must have been heard for the audio to be
#: taken as theirs. Two texts share a "the"; accepting the wrong recording puts every
#: later cut in the wrong place, refusing a bad transcript costs one more try.
DFLT_MIN_MATCHED = 0.5

#: Beat kind recorded on the timeline.
_KIND = "narration"

#: How much of a unit's text names its timeline beat.
_LABEL_CHARS = 40


@dataclass(frozen=True)
class Alignment:
    """What :func:`align_script` measured.

    ``timeline``: one sequential beat per unit, contiguous from 0 to the end of
    the audio (a beat is its text plus the silence after it, the first also
    holds the lead-in), so ``plan_spans`` and ``captions`` take it as they take a
    render's. ``cues``: caption cues carrying the authored text at measured
    times, never overlapping. ``unmatched``: the chunks no heard word matched,
    whose times were interpolated. ``matched`` / ``total``: authored tokens a
    heard word matched, over all of them: gate on ``matched / total`` before
    trusting the times of audio you are unsure belongs to this text.
    """

    timeline: TimelineBreakdown
    cues: tuple[Cue, ...]
    unmatched: tuple[str, ...]
    matched: int
    total: int


def tokens(text: str) -> list[str]:
    """Comparable tokens of ``text``: lowercase, accents folded, letters and digits.

    >>> tokens("Été, déjà-vu 2!")
    ['ete', 'deja', 'vu', '2']
    >>> tokens("Привет, мир")
    ['привет', 'мир']
    """
    folded = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(c for c in folded if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", stripped)


def align_script(
    script_or_text: Script | str,
    words: Iterable[Mapping[str, Any]],
    *,
    duration_s: float | None = None,
    unit: str = "paragraph",
    max_chars: int = DEFAULT_MAX_CHARS,
    normalize: Callable[[str], list[str]] = tokens,
    title: str = "",
) -> Alignment:
    """Align the authored ``script_or_text`` to the measured ``words`` of its audio.

    Args:
        script_or_text: a :class:`~braidio.script.Script` (its narration and
            dialogue beats; segment beats are other audio and are skipped) or
            plain text, paragraphs separated by a blank line. ``[tags]`` and
            ``<break/>`` markup is not spoken and is dropped.
        words: ``{"text" (or "word"), "start", "end"}`` mappings in playback
            order, times in seconds on the audio's own clock. Entries whose
            ``type`` is ``spacing`` / ``audio_event`` are ignored. For audio
            made in several tracks, offset each track's words and concatenate.
        duration_s: length of the audio; the last beat runs to it. Default: the
            end of the last cue.
        unit: ``"paragraph"`` (a timeline beat per paragraph) or ``"beat"`` (one
            per script beat; for plain text, the whole text).
        max_chars: longest caption cue, cut at whitespace.
        normalize: text to comparable tokens, see :func:`tokens`.
        title: the timeline's title.

    Returns:
        An :class:`Alignment`.

    Raises:
        ValueError: ``unit`` unknown; no text or no usable words; ``words`` out
            of order (an un-offset track) or running well past ``duration_s``; or no
            authored word matched a heard one (wrong audio, or ``normalize``
            drops everything).
    """
    if unit not in UNITS:
        raise ValueError(f"unit must be one of {UNITS}, got {unit!r}")
    spoken = _heard(words, duration_s=duration_s)
    units = _units(script_or_text, unit)
    chunks = [  # (unit index, caption text)
        (i, piece)
        for i, text in enumerate(units)
        for piece in _cue_pieces(text, max_chars)
        if normalize(piece)  # punctuation alone is not spoken, so not timed
    ]
    if not chunks:
        raise ValueError("align_script found no text to align")

    spans, unmatched, matched, total = _chunk_times(
        [piece for _, piece in chunks],
        spoken,
        normalize=normalize,
        end_s=duration_s,
    )
    if not matched:
        raise ValueError(_NOTHING_MATCHED)
    cues = _non_overlapping(
        [Cue(s, e, piece) for (_, piece), (s, e) in zip(chunks, spans)]
    )
    timeline = _timeline(
        units,
        [i for i, _ in chunks],
        cues,
        total=duration_s if duration_s is not None else cues[-1].end_s,
        title=title,
    )
    return Alignment(timeline, tuple(cues), tuple(unmatched), matched, total)


@dataclass(frozen=True)
class TimedWord:
    """One authored word and where it is spoken in its audio, in seconds.

    ``measured`` is ``False`` when the recogniser heard nothing that matches the word:
    its times are then spread between its neighbours', good enough to place a picture
    and not to cut on.
    """

    text: str
    start_s: float
    end_s: float
    measured: bool = True


def authored_words(
    text: str, *, normalize: Callable[[str], list[str]] = tokens
) -> list[str]:
    """The words of an authored ``text`` as they are timed, each with its punctuation.

    ``[tags]`` and ``<break/>`` markup is not spoken, so it is no word, and a mark standing
    alone ("—") stays with the word before it (the first word, when it opens the text).

    >>> authored_words("[softly] — I did — ask!")
    ['— I', 'did —', 'ask!']

    Raises:
        ValueError: ``text`` has no word to speak.
    """
    words: list[str] = []
    for word in _clean(text).split():
        if normalize(word) or not words:
            words.append(word)
        else:
            words[-1] += f" {word}"
    if len(words) > 1 and not normalize(words[0]):
        words[:2] = [" ".join(words[:2])]
    if not any(normalize(word) for word in words):
        raise ValueError("the text has no word to time")
    return words


def time_words(
    text: str,
    words: Iterable[Mapping[str, Any]],
    *,
    duration_s: float,
    normalize: Callable[[str], list[str]] = tokens,
    min_matched: float = DFLT_MIN_MATCHED,
) -> tuple[TimedWord, ...]:
    """Time every word of the authored ``text`` on the audio ``words`` were heard in.

    ``words`` and ``normalize`` are as in :func:`align_script`; ``duration_s`` is the
    audio's length. The words are those of :func:`authored_words`; they come in order,
    never overlap, and stay inside the audio. A word is what stands between spaces, so a
    language written without them is not timed word by word.

    >>> heard = [{"text": "I", "start": 0.1, "end": 0.2},
    ...          {"text": "ask", "start": 0.6, "end": 0.9}]
    >>> for w in time_words("[softly] I did — ask!", heard, duration_s=1.0):
    ...     print(w.text, w.start_s, w.end_s, w.measured)
    I 0.1 0.2 True
    did — 0.2 0.6 False
    ask! 0.6 0.9 True

    Raises:
        ValueError: no words in ``text`` or none heard; heard words out of order, ending
            well before they start, or well outside the audio; or fewer than
            ``min_matched`` of the authored words were heard (0 to 1; likely the wrong
            audio).
    """
    if not 0 <= min_matched <= 1:
        raise ValueError(f"min_matched is a share, 0 to 1, got {min_matched}")
    timed, _ = _timed_and_unscripted(
        text, words, duration_s, normalize=normalize, min_matched=min_matched
    )
    return timed


def unscripted_words(
    text: str,
    words: Iterable[Mapping[str, Any]],
    *,
    duration_s: float,
    normalize: Callable[[str], list[str]] = tokens,
) -> tuple[TimedWord, ...]:
    """What was heard between the words of ``text`` and is not in it: an "um", an ad-lib.

    The arguments are those of :func:`time_words`, whose words these fall between. A pause
    with one of these in it is no pause, so a cut has to know of them. A word heard *in
    place of* a scripted one ("nineteen" for "19") is that word, not one of these.

    >>> heard = [{"text": "I", "start": 0.1, "end": 0.2}, {"text": "um", "start": 0.3, "end": 0.5},
    ...          {"text": "ask", "start": 0.6, "end": 0.9}]
    >>> [w.text for w in unscripted_words("I ask", heard, duration_s=1)]
    ['um']
    """
    return _timed_and_unscripted(
        text, words, duration_s, normalize=normalize, min_matched=0
    )[1]


def _timed_and_unscripted(
    text, words, duration_s, *, normalize, min_matched
) -> tuple[tuple[TimedWord, ...], tuple[TimedWord, ...]]:
    """What :func:`time_words` and :func:`unscripted_words` return, from one alignment."""
    from mixing.transcript import align_words

    authored = authored_words(text, normalize=normalize)
    spoken = _heard(words, duration_s=duration_s)
    for word, start, end in spoken:
        if start < -_CLOCK_SLACK_S or end < start - _CLOCK_SLACK_S:
            raise ValueError(
                f"{word!r} is said to be spoken from {start}s to {end}s: "
                "these are no times on this audio's clock"
            )
    aligned = align_words(
        authored,
        spoken,
        bounds=(0.0, duration_s),
        normalize=lambda word: " ".join(normalize(word)),
        split=lambda word: normalize(word),
    )
    heard = len(aligned.anchors)
    if not heard:
        raise ValueError(_NOTHING_MATCHED)
    if heard < min_matched * len(authored):
        raise ValueError(
            f"only {heard} of the {len(authored)} authored words matched a heard one: is "
            "this the audio of this text? (min_matched= accepts fewer)"
        )
    timed: list[TimedWord] = []
    at = 0.0  # the aligner rounds the times it spreads, so neighbours can cross by a hair
    for k, (word, start, end) in enumerate(aligned.words):
        start = min(max(start, at), duration_s)
        at = min(max(end, start), duration_s)
        timed.append(TimedWord(word, start, at, measured=k in aligned.anchors))

    # Matched by index first: overlapping words are timed apart, so a matched word's own
    # times can fall outside the ones it was given
    matched = {
        j
        for k, first in aligned.anchors.items()
        for j in _pieces_heard(normalize(authored[k]), spoken, first, normalize)
    }

    def is_scripted(k: int, middle: float) -> bool:
        return k in matched or any(w.start_s <= middle <= w.end_s for w in timed)

    unscripted = (
        TimedWord(word, max(start, 0.0), max(end, start, 0.0))
        for k, (word, start, end) in enumerate(spoken)
        if not is_scripted(k, (start + end) / 2)
    )
    return tuple(timed), tuple(unscripted)


def _pieces_heard(pieces, spoken, first: int, normalize) -> Iterator[int]:
    """Where ``pieces`` of one authored word ("twenty-five") were heard, from ``first`` on."""
    left = list(pieces)
    for k in range(first, len(spoken)):
        before = len(left)
        for token in normalize(spoken[k][0]):
            if left and token == left[0]:
                left.pop(0)
        if len(left) < before:
            yield k
        if not left:
            return


_NOTHING_MATCHED = (
    "no authored word matched a heard one: are these the words of this "
    "audio, does `normalize` keep this script's alphabet, and is the text written "
    "with spaces between its words?"
)


def _heard(words, *, duration_s: float | None) -> list[tuple[str, float, float]]:
    """The spoken entries of ``words`` inside the audio, refused when not on its clock."""
    spoken = _speech(words)
    if not spoken:
        raise ValueError("aligning needs at least one word with a start and end")
    if duration_s is None:
        return spoken
    text, start, end = max(spoken, key=lambda word: max(word[1:]))
    end = max(start, end)
    if end > duration_s + _CLOCK_SLACK_S:
        raise ValueError(
            f"{text!r} ends at {end}s, past duration_s={duration_s}: "
            "these words are not on this audio's clock"
        )
    return [(w, min(s, duration_s), min(e, duration_s)) for w, s, e in spoken]


def _speech(words) -> list[tuple[str, float, float]]:
    """``(text, start, end)`` of the spoken entries, in the order given."""
    out: list[tuple[str, float, float]] = []
    for w in words:
        if w.get("type") in _NON_SPEECH:
            continue
        text = w.get("text", w.get("word"))
        start, end = w.get("start"), w.get("end")
        if not text or start is None or end is None:
            continue
        if out and float(start) < out[-1][1]:
            raise ValueError(
                f"words are out of order: {text!r} starts at {start}s, before the "
                f"previous word's start {out[-1][1]}s (offset each track's words)"
            )
        out.append((str(text), float(start), float(end)))
    return out


def _clean(text: str) -> str:
    return " ".join(_UNSPOKEN.sub(" ", text).split())


def _units(script_or_text, unit: str) -> list[str]:
    """The texts that become timeline beats."""
    if isinstance(script_or_text, str):
        texts = [script_or_text]
    elif isinstance(script_or_text, Script):
        texts = [t for t in map(_beat_text, script_or_text.beats) if t]
    else:
        raise TypeError("script_or_text must be a Script or a str")
    if unit == "paragraph":
        texts = [p for t in texts for p in _PARAGRAPH_BREAK.split(t)]
    return [c for c in map(_clean, texts) if c]


def _beat_text(beat) -> str:
    if isinstance(beat, Narration):
        return beat.text
    if isinstance(beat, Dialogue):
        return "\n\n".join(text for _, text in beat.turns)
    return ""  # a segment beat is other audio, not narration to time


def _cue_pieces(text: str, max_chars: int) -> list[str]:
    pieces = [s for s in _SENTENCE_END.split(text) if s]
    if max_chars > 0:
        pieces = [p for piece in pieces for p in _wrap(piece, max_chars)]
    return pieces


def _chunk_times(chunks, spoken, *, normalize, end_s):
    """``([(start, end)] per chunk, [unmatched chunk], matched, total tokens)``.

    The authored tokens are timed by :func:`mixing.transcript.align_words`
    (braidio#250); a chunk takes the times of the words that
    matched it, and a chunk nothing matched is placed between its neighbours
    (inside the audio, when its length ``end_s`` is known).
    """
    from mixing.transcript import align_words

    authored, owner = [], []
    for ci, chunk in enumerate(chunks):
        for tok in normalize(chunk):
            authored.append(tok)
            owner.append(ci)
    aligned = align_words(
        authored,
        spoken,
        bounds=(0.0, end_s) if end_s is not None else None,
        normalize=lambda word: " ".join(normalize(word)),
        split=lambda word: normalize(word),  # heard words cut like the script's
    )
    matched = aligned.matched
    times: dict[int, tuple[float, float]] = {}
    for k in aligned.anchors:  # a chunk's span: the words that anchored its tokens
        _, lo, hi = aligned.words[k]
        cur = times.get(owner[k])
        times[owner[k]] = (
            (lo, hi) if cur is None else (min(cur[0], lo), max(cur[1], hi))
        )
    unmatched = []
    for ci, chunk in enumerate(chunks):
        if ci in times:
            continue
        unmatched.append(chunk)
        previous_end = times.get(ci - 1, (0.0, 0.0))[1]
        ceiling = previous_end + _MISSED_MAX_S
        if end_s is not None:
            ceiling = min(ceiling, end_s)
        next_start = next(
            (times[k][0] for k in range(ci + 1, len(chunks)) if k in times), ceiling
        )
        start = min(previous_end + _MISSED_GAP_S, ceiling)
        end = max(
            previous_end + _MISSED_MIN_S, min(next_start - _MISSED_GAP_S, ceiling)
        )
        times[ci] = (round(start, 3), round(min(max(end, start), ceiling), 3))
    return (
        [times[ci] for ci in range(len(chunks))],
        unmatched,
        matched,
        aligned.total,
    )


def _non_overlapping(cues: Sequence[Cue]) -> list[Cue]:
    """Each cue starts no earlier than the one before it ended."""
    out: list[Cue] = []
    for cue in cues:
        start = max(cue.start_s, out[-1].end_s if out else 0.0)
        out.append(Cue(start, max(cue.end_s, start), cue.text))
    return out


def _timeline(units, owners, cues, *, total, title) -> TimelineBreakdown:
    """One beat per unit: from its first cue to the next unit's first cue."""
    first: dict[int, float] = {}
    for owner, cue in zip(owners, cues):
        first.setdefault(owner, cue.start_s)
    present = [i for i in range(len(units)) if i in first]
    bounds = [0.0] + [first[i] for i in present[1:]] + [max(total, cues[-1].end_s)]
    durations = [max(b - a, 0.0) for a, b in zip(bounds, bounds[1:])]
    return build_timeline(
        kinds=[_KIND] * len(present),
        durations=durations,
        labels=[units[i][:_LABEL_CHARS] for i in present],
        narration_crossfade_s=0.0,
        title=title,
    )
