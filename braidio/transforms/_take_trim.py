"""Leave words out of a narration take, and have the audio follow (braidio#86).

:func:`trim_take` is given the beat's text with words left out. It cuts them from the take
the beat has (a person's recording or a synthesized one; :mod:`braidio.take_trim` says
where), with no synthesis and no spend, and records the shorter take as the one that says
the shorter text. Weave a script whose beat reads that text and the trim is heard;
everything after it moves up.

Nothing is taken away until then, or after. The record is **for the new words**, beside
the take that says the old ones, so a script left as it was still plays the whole take,
and one that brings the words back brings the recording back too.

A trimmed synthesized take is kept like a recording: its words are the ones that were
spoken, in the voice that spoke them, so changing the production's voice later does not
change it. :func:`~braidio.transforms.restore_take` has the line synthesized again.

Cuts are lossless (:func:`mixing.splice.replace_span_file`, FLAC), so trimming a trim does
not wear the voice down, and the new take is timed from the old one's words: it can be
trimmed again without another transcript.
"""

from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

from lacing import Annotation, Artifact

from braidio.align import TimedWord
from braidio.take_trim import TextTrim, plan_trim
from braidio.transforms._common import media_path
from braidio.transforms._take_timing import (
    _current_take,
    _decoded_duration,
    _record_timing,
    _timing_of,
)
from braidio.transforms._takes import (
    REPLACE_TAKE,
    TRIM_TAKE,
    _ATTRIBUTED_TO,
    _content_provenance,
    _cut_from,
    _narration_beat,
    _overrides_of,
    _overrides_saying,
    _recording_duration,
    _refuse_imported,
    _store_recording,
    _trims_of,
    _write_override,
    text_digest,
)


def preview_trim(project, beat, text: str) -> TextTrim:
    """What :func:`trim_take` would cut from ``beat``'s take. Free; writes nothing.

    ``.removed`` are the words that go, with their times; ``.removed_s`` is how much
    shorter the take gets. Refuses exactly what :func:`trim_take` refuses.
    """
    return _planned(project, beat, text)[-1]


def trim_take(project, beat, text: str) -> Annotation:
    """Cut ``beat``'s take down to ``text``; return the take-override that says it.

    ``beat`` is the narration beat's script position (``int``) or its ``beat_id``;
    ``text`` is its text with words left out, exactly as the script will read (see
    :func:`braidio.take_trim.plan_trim` for what may change with them). The take must have
    been timed (:func:`~braidio.transforms.time_take`). To hear it, weave the script with
    ``text`` as that beat; until then this take is not used. Trimming the same take to
    another text replaces the trim that was waiting; a recording made for other words of
    the beat stays.

    Raises ``ValueError`` when the take was never timed or is an imported production's,
    when the beat has a recording of its own that says ``text``, or when the cut cannot be
    made.
    """
    node, take, path, trim = _planned(project, beat, text)
    with tempfile.TemporaryDirectory() as tmp:
        shorter = _cut(path, trim.cuts, Path(tmp) / "trimmed.flac")
        duration = _recording_duration(shorter)
        artifact_id = Artifact.from_path(
            shorter,
            kind="audio",
            was_generated_by=TRIM_TAKE,
            was_attributed_to=_ATTRIBUTED_TO,
        ).asset_id
        copy = _store_recording(project, shorter, artifact_id=artifact_id)
    digest = text_digest(text)
    beat_id = str(node.body["beat_id"])
    earlier = next(  # what the take was itself cut from, when it is a trim
        (
            _cut_from(o)
            for o in _overrides_of(project, beat_id)
            if o.body["artifact_id"] == take["artifact_id"]
        ),
        [],
    )
    override = _write_override(
        project,
        beat_id=beat_id,
        artifact_id=artifact_id,
        copy=copy,
        duration=duration,
        digest=digest,
        replacing=[
            *_overrides_saying(project, beat_id, digest),
            *(
                o
                for o in _trims_of(project, beat_id, take["artifact_id"])
                if o.body["text_digest"] != digest
            ),
        ],
        provenance=_content_provenance(
            artifact_id,
            take["artifact_id"],
            *earlier,
            generated_by=TRIM_TAKE,
            activity="derive",
        ),
    )
    _record_timing(
        project,
        artifact_id,
        digest,
        _inside(trim.words, duration),
        unscripted=_inside(trim.unscripted, duration),
    )
    return override


def _planned(project, beat, text: str) -> tuple[Annotation, dict, Path, TextTrim]:
    """The beat, the body and file of its take, and the plan that takes it to ``text``."""
    node = _narration_beat(project, beat)
    _refuse_imported(project, node)
    take = _current_take(project, node)
    said, wanted = (text_digest(t) for t in (node.body.get("text", "") or "", text))
    beat_id = str(node.body["beat_id"])
    if wanted != said and any(
        o.provenance.was_generated_by == REPLACE_TAKE
        for o in _overrides_saying(project, beat_id, wanted)
    ):
        raise ValueError(
            f"narration beat {beat_id!r} already has a recording that says {text!r}: "
            "weave the script with these words to hear it, or remove it with "
            "restore_take(..., text=...)"
        )
    timing = _timing_of(project, take["artifact_id"], said)
    if timing is None:
        raise ValueError(
            f"the take of narration beat {beat_id!r} has no word times: "
            "record where its words are spoken with time_take first"
        )
    path = media_path(project.root, take, what=f"the take of beat {beat_id!r}")
    words, unscripted = (
        [TimedWord(**w) for w in timing.body.get(kind) or ()]
        for kind in ("words", "unscripted")
    )
    trim = plan_trim(
        words, text, duration_s=_decoded_duration(path), unscripted=unscripted
    )
    return node, take, path, trim


def _cut(src: Path, cuts, out: Path) -> Path:
    """Write ``src`` without the ``cuts`` to ``out`` (lossless), each join faded."""
    import numpy as np
    from mixing.splice import replace_span_file

    nothing = np.zeros(0)
    for span in reversed(cuts):  # last first, so the earlier times still hold
        replace_span_file(src, span, nothing, output=out)
        src = out
    return out


def _inside(words, duration: float) -> list[TimedWord]:
    """``words`` with no time past ``duration``: a cut falls on a sample, not on a time."""
    return [
        replace(w, start_s=min(w.start_s, duration), end_s=min(w.end_s, duration))
        for w in words
    ]
