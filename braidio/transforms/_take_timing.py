"""Where each word of a narration take is spoken (braidio#86, item 3).

A take knows its length and nothing of its inside, so a line, a word to trim or a
picture to land on a word has no address. :func:`time_take` gives it one: the beat's
authored words, each with its start and end in the take, recorded as a
``take-timing/v1`` node.

The record is **about the audio** (its content id and the words it was aligned to),
beside the render rather than on it. Rewriting a render to add its timings would
change its value, and with it re-stale the mix it is in and every picture pinned to
that mix; timing a take this way changes nothing that was already made. It also
means the timing is found again wherever the same recording is played, and that a
build older than this one, which knows no such tier, still reads the project.

braidio hears nothing itself: the words come from a recogniser or a forced aligner of
the caller's (ElevenLabs Scribe, Whisper, a synthesis that returned timestamps),
which is also where any cost is.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional, Union

from lacing import Annotation

from braidio.align import DFLT_MIN_MATCHED, TimedWord, time_words, unscripted_words
from braidio.bodies import TAKE_TIMING_V1, TakeTimingBodyV1
from braidio.transforms._common import TIER_TAKE_TIMING, media_path, node_ref
from braidio.transforms._takes import (
    _content_provenance,
    _heard_take,
    _narration_beat,
    take_override_for,
    text_digest,
)

#: The ``was_generated_by`` of a take-timing node.
TIME_TAKE = "braidio:time_take"

#: What a recogniser heard: ``{"text" (or "word"), "start", "end"}`` in playback order.
HeardWords = Iterable[Mapping[str, Any]]


def time_take(
    project,
    beat,
    words: Union[HeardWords, Callable[[Path], HeardWords]],
    *,
    min_matched: float = DFLT_MIN_MATCHED,
) -> Annotation:
    """Record where each word of ``beat``'s take is spoken; return the timing node.

    ``beat`` is the narration beat's script position (``int``) or its ``beat_id``. Its
    take is the recording waiting to be woven in when there is one
    (:func:`~braidio.transforms.replace_take`), else the one the current mix plays.
    ``words`` is what was heard in that audio, or a function of the audio's path that
    returns it. The words recorded are the **authored** ones; a word nobody heard has
    ``measured=False`` and times spread between its neighbours, and what was heard and is
    not in the text ("um") is kept apart, as ``unscripted``. Nothing else in the
    project changes or reads stale. Timing the same take again replaces its record.

    Raises ``ValueError`` when the take no longer says the beat's current words, or
    when the heard words are not of this audio: not on its clock, or fewer than
    ``min_matched`` of the line's words among them. Lower it for a line the recogniser
    writes another way, such as one of figures ("1997" heard as "nineteen ninety seven").
    """
    node = _narration_beat(project, beat)
    take = _current_take(project, node)
    path = media_path(project.root, take, what=f"the take of beat {_name(node)}")
    text = node.body.get("text", "") or ""
    heard = list(words(path) if callable(words) else words)
    duration = _decoded_duration(path)
    timed = time_words(text, heard, duration_s=duration, min_matched=min_matched)
    return _record_timing(
        project,
        take["artifact_id"],
        text_digest(text),
        timed,
        unscripted=unscripted_words(text, heard, duration_s=duration),
    )


def _record_timing(
    project,
    artifact_id: str,
    digest: str,
    words: Iterable[TimedWord],
    *,
    unscripted: Iterable[TimedWord] = (),
) -> Annotation:
    """Write (or rewrite) the timing of recording ``artifact_id`` for the words of ``digest``."""
    body = TakeTimingBodyV1(
        artifact_id=artifact_id,
        text_digest=digest,
        words=tuple(asdict(w) for w in words),
        unscripted=tuple(asdict(w) for w in unscripted),
    ).model_dump(mode="json")
    current = _timing_of(project, artifact_id, digest)
    if current is not None and current.body == body:
        return current
    ann = Annotation(
        id=current.id if current else uuid.uuid4(),
        tier=TIER_TAKE_TIMING,
        reference=current.reference if current else node_ref(TIER_TAKE_TIMING),
        body=body,
        body_schema_uri=TAKE_TIMING_V1,
        provenance=_content_provenance(
            artifact_id, generated_by=TIME_TAKE, activity="derive"
        ),
    )
    if current is not None:
        project.graph.remove_annotation(current.id)
    project.graph.add_annotation(ann)
    return ann


def take_timing(project, beat) -> Optional[Annotation]:
    """The timing record of ``beat``'s take (see :func:`time_take`), or ``None``.

    ``None`` when the take was never timed. Raises ``ValueError``, as
    :func:`time_take` does, when the beat has no take that says its current words.
    """
    node = _narration_beat(project, beat)
    take = _current_take(project, node)
    digest = text_digest(node.body.get("text", "") or "")
    return _timing_of(project, take["artifact_id"], digest)


def _decoded_duration(path: Path) -> float:
    """The length of the audio itself. A header can be wrong (an MP3 written without one is
    guessed at), and then words are "past the end", or a cut stops short of it."""
    from mixing.decode import decode_float_chunks

    rate, chunks = decode_float_chunks(path)
    return sum(len(chunk) for chunk in chunks) / rate


def _name(beat: Annotation) -> str:
    return repr(beat.body.get("beat_id"))


def _current_take(project, beat: Annotation) -> dict:
    """The body holding ``beat``'s take: its override, else the render the mix plays.

    A render is refused once it reads stale: the beat's words or voice changed after it
    was made, so aligning today's text to it would time words it does not say.
    """
    import nw

    override = take_override_for(project, beat)
    if override is not None:
        return override.body
    _episode, render = _heard_take(project, beat)
    if render.id not in nw.fresh_ids(project):
        raise ValueError(
            f"the take of narration beat {_name(beat)} is out of date (its words or "
            "voice changed since): weave the project again first"
        )
    return render.body


def _timing_of(project, artifact_id: str, digest: str) -> Optional[Annotation]:
    import nw

    return next(
        (
            a
            for a in nw.annotations_at_tier(project.root, TIER_TAKE_TIMING)
            if a.body.get("artifact_id") == artifact_id
            and a.body.get("text_digest") == digest
        ),
        None,
    )
