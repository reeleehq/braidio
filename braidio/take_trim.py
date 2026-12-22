"""Trim by text: which words leave a take, and where its audio is cut (braidio#86).

An aside, a false start, a closing line that fell flat: what a person wants to change is
the **words**, and the cut should follow. :func:`plan_trim` takes a take's timed words
(:func:`braidio.align.time_words`) and the text with words left out, and says which spans
of the audio go and where every remaining word is then spoken. It is pure: no audio is
read. In a woven project :func:`braidio.transforms.trim_take` cuts by it.

Each cut is made in the middle of the pause on either side of what is removed, never on a
word's edge (an aligner's edges are a few hundredths of a second off), so half of each
pause is left and the join breathes about as the speaker did.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from braidio.align import TimedWord, authored_words, tokens

__all__ = ["TextTrim", "plan_trim"]


@dataclass(frozen=True)
class TextTrim:
    """What a trim takes out of a take, and what is left.

    ``cuts`` are the spans of the take's audio that go, in seconds, in order.
    ``removed`` are the words in them, timed on the take as it was; ``words`` are the
    remaining ones, spelled as the new text spells them and timed on the shorter take.
    """

    cuts: tuple[tuple[float, float], ...]
    removed: tuple[TimedWord, ...]
    words: tuple[TimedWord, ...]

    @property
    def removed_s(self) -> float:
        """How much shorter the take becomes, in seconds."""
        return sum(end - start for start, end in self.cuts)


def plan_trim(
    words: Sequence[TimedWord],
    text: str,
    *,
    duration_s: float,
    normalize: Callable[[str], list[str]] = tokens,
) -> TextTrim:
    """Plan cutting the take ``words`` were timed on down to what ``text`` says.

    ``text`` is the take's text with words left out, in the same order. Punctuation and
    capitals may change with them; a word may not. When a phrase was said twice and one
    is left out ("I went, I went home"), the earlier is cut: a false start gives way to
    what was meant. ``duration_s`` is the take's length.

    >>> said = [TimedWord("Well,", 0.2, 0.5), TimedWord("nobody", 0.9, 1.3), TimedWord("came.", 1.4, 1.8)]
    >>> trim = plan_trim(said, "Nobody came.", duration_s=2.0)
    >>> trim.cuts, [(w.text, round(w.start_s, 3)) for w in trim.words]
    (((0.0, 0.7),), [('Nobody', 0.2), ('came.', 0.7)])

    Raises:
        ValueError: ``text`` says a word the take does not (in that order), or leaves none
            out; or a cut would fall beside a word that was never heard, whose times are
            only a guess.
    """
    kept_texts = authored_words(text, normalize=normalize)
    kept = _kept(
        [tuple(normalize(w.text)) for w in words],
        [tuple(normalize(w)) for w in kept_texts],
    )
    if kept is None:
        raise ValueError(
            "the new text must be the take's own words with some left out, in the same "
            f"order; the take says: {' '.join(w.text for w in words)}"
        )
    if len(kept) == len(words):
        raise ValueError("the new text leaves no word out: there is nothing to trim")

    cuts = []
    for first, last in _runs(sorted(set(range(len(words))) - set(kept))):
        start = _mid_pause(words, first - 1, first) if first else 0.0
        end = _mid_pause(words, last, last + 1) if last + 1 < len(words) else duration_s
        cuts.append((start, end))

    def shifted(word: TimedWord, spelled: str) -> TimedWord:
        before = sum(end - start for start, end in cuts if end <= word.start_s)
        return replace(
            word,
            text=spelled,
            start_s=max(word.start_s - before, 0.0),
            end_s=max(word.end_s - before, 0.0),
        )

    return TextTrim(
        cuts=tuple(cuts),
        removed=tuple(w for k, w in enumerate(words) if k not in set(kept)),
        words=tuple(shifted(words[k], text) for k, text in zip(kept, kept_texts)),
    )


def _kept(said: list[tuple], wanted: list[tuple]) -> list[int] | None:
    """The indices of ``said`` that spell ``wanted``, in the fewest cuts; ``None``: not there.

    Among equally few cuts the earlier words go.
    """
    never = float("inf")
    n, m = len(said), len(wanted)
    # cost[i][j][cutting]: fewest further cuts to spell wanted[j:] from said[i:], where
    # `cutting` says whether the word before i was cut (so cutting i too starts none)
    cost = [[[never, never] for _ in range(m + 1)] for _ in range(n + 1)]
    cost[n][m] = [0, 0]
    for i in reversed(range(n)):
        for j in range(m + 1):
            keep = cost[i + 1][j + 1][0] if j < m and said[i] == wanted[j] else never
            cut = cost[i + 1][j][1]
            cost[i][j] = [min(keep, cut + 1), min(keep, cut)]
    if cost[0][0][0] == never:
        return None
    kept, j, cutting = [], 0, 0
    for i in range(n):
        cut = cost[i + 1][j][1] + (0 if cutting else 1)
        cutting = int(cut == cost[i][j][cutting])
        if not cutting:
            kept.append(i)
            j += 1
    return kept


def _runs(indices: Sequence[int]) -> list[tuple[int, int]]:
    """``(first, last)`` of each run of consecutive ``indices``.

    >>> _runs([0, 1, 4])
    [(0, 1), (4, 4)]
    """
    runs: list[tuple[int, int]] = []
    for k in indices:
        if runs and k == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], k)
        else:
            runs.append((k, k))
    return runs


def _mid_pause(words: Sequence[TimedWord], before: int, after: int) -> float:
    """The middle of the pause between two neighbouring words, both of them heard."""
    left, right = words[before], words[after]
    unheard = [w.text for w in (left, right) if not w.measured]
    if unheard:
        raise ValueError(
            f"cannot cut between {left.text!r} and {right.text!r}: "
            f"{' and '.join(map(repr, unheard))} was not heard in the take, so where it "
            "is spoken is a guess. Move the cut by a word, or time the take again with "
            "a better transcript"
        )
    return (left.end_s + right.start_s) / 2
