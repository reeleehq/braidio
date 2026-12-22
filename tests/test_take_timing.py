"""Where each word of a narration take is spoken (braidio#86): ``time_take``.

The heard words are invented and every synthesis boundary is stubbed: no recogniser,
no ElevenLabs, no ffmpeg.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import braidio
from braidio.align import time_words

nw = pytest.importorskip("nw")
if not braidio.HAS_NW:
    pytest.skip("braidio's nw layer is unavailable", allow_module_level=True)

from braidio.transforms import (  # noqa: E402
    replace_take,
    restore_take,
    take_timing,
    time_take,
)

LINE = "The bridge opened early."
NEXT = "Nobody came."
DURATION = 4.0


def heard(*words, step=0.5):
    """What a recogniser returns: ``words`` said back to back, ``step`` seconds each."""
    return [
        {"text": w, "start": i * step, "end": (i + 1) * step}
        for i, w in enumerate(words)
    ]


HEARD = heard("the", "bridge", "opened", "early")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A woven two-line project; each stub writes bytes that depend on its input."""

    def narrate(text, out, *, return_cache_status=False, **kw):
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return (path, False) if return_cache_status else path

    def weave(items, out, **kw):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"MIX")
        return Path(out)

    monkeypatch.setattr(braidio, "narrate", narrate)
    monkeypatch.setattr(braidio, "weave_timeline", weave)
    monkeypatch.setattr(braidio, "duration_s", lambda path: DURATION)
    monkeypatch.setattr("braidio.transforms._take_timing._decoded_duration", lambda path: DURATION)
    project = braidio.Project.init(tmp_path / "proj", title="timed")
    weave_lines(project)
    return project


def weave_lines(project, *lines):
    beats = [braidio.Narration(text=t) for t in lines or (LINE, NEXT)]
    script = braidio.Script(title="Timed", id_slug="timed", beats=beats)
    return braidio.weave_project(project, script)


def tier(project, name):
    return nw.annotations_at_tier(project.root, name)


def spans(timing):
    return [(w["text"], w["start_s"], w["end_s"]) for w in timing.body["words"]]


def test_a_take_is_timed_with_the_authored_words(project):
    timing = time_take(project, 0, HEARD)
    assert spans(timing) == [
        ("The", 0.0, 0.5),
        ("bridge", 0.5, 1.0),
        ("opened", 1.0, 1.5),
        ("early.", 1.5, 2.0),
    ]
    assert take_timing(project, "0000").id == timing.id
    assert take_timing(project, 1) is None  # the other line was never timed


def test_timing_a_take_changes_nothing_that_was_made(project):
    """The reason it is a node of its own: the mix, and all that is pinned to it, hold."""
    before = {a.id: a.body for a in nw.iter_all_annotations(project.root)}
    fresh = nw.fresh_ids(project)
    episode = project.current_episode()

    timing = time_take(project, 0, HEARD)

    after = {a.id: a.body for a in nw.iter_all_annotations(project.root)}
    added = {i: after.pop(i) for i in set(after) - set(before)}
    assert after == before
    added.pop(timing.id)  # what is left can only be the timing's own trace
    assert {b["for_annotation_id"] for b in added.values()} <= {str(timing.id)}
    assert fresh <= nw.fresh_ids(project)
    assert weave_lines(project).id == episode.id  # a re-weave is still a no-op
    assert take_timing(project, 0).id == timing.id  # and leaves the timing alone


def test_the_recogniser_is_given_the_take_s_audio(project):
    asked = []

    def recognise(path):
        asked.append(Path(path).read_bytes())
        return HEARD

    time_take(project, 0, recognise)
    assert asked == [LINE.encode()]


def test_a_waiting_recording_is_the_take_and_restoring_brings_the_other_back(
    project, tmp_path
):
    synthesized = time_take(project, 0, HEARD)
    recording = tmp_path / "me.wav"
    recording.write_bytes(b"A PERSON")
    override = replace_take(project, 0, recording)
    assert take_timing(project, 0) is None  # another recording: not timed yet

    slower = time_take(project, 0, heard("the", "bridge", "opened", "early", step=0.9))
    assert slower.body["artifact_id"] == override.body["artifact_id"]
    assert slower.id != synthesized.id
    weave_lines(project)  # now heard in the mix: the same bytes, the same timing
    assert take_timing(project, 0).id == slower.id

    restore_take(project, 0)
    weave_lines(project)
    assert take_timing(project, 0).id == synthesized.id


def test_timing_again_replaces_the_record_and_the_same_words_write_nothing(project):
    first = time_take(project, 0, HEARD)
    assert time_take(project, 0, HEARD) == first
    again = time_take(project, 0, heard("the", "bridge", "opened", "early", step=0.6))
    assert again.id == first.id and again.body != first.body
    assert [a.id for a in tier(project, "take-timings")] == [first.id]


def test_a_take_that_no_longer_says_the_line_is_not_timed(project):
    script = braidio.Script(
        title="Timed",
        id_slug="timed",
        beats=[
            braidio.Narration(text="Other words now."),
            braidio.Narration(text=NEXT),
        ],
    )
    braidio.transforms.ingest_script(project, script)
    for verb in (lambda: time_take(project, 0, HEARD), lambda: take_timing(project, 0)):
        with pytest.raises(ValueError, match="weave the project again"):
            verb()
    assert tier(project, "take-timings") == []


def test_words_of_another_audio_are_refused(project):
    with pytest.raises(ValueError, match="matched"):
        time_take(project, 0, heard("quite", "unrelated"))
    with pytest.raises(ValueError, match="clock"):
        time_take(project, 0, heard("the", "bridge", "opened", "early", step=2.0))
    assert tier(project, "take-timings") == []


def test_the_same_recording_after_a_text_edit_is_not_timed_by_the_old_words(
    project, tmp_path
):
    recording = tmp_path / "me.wav"
    recording.write_bytes(b"A PERSON")
    replace_take(project, 0, recording)
    old = time_take(project, 0, HEARD)
    weave_lines(project, "The bridge closed early.", NEXT)
    again = replace_take(project, 0, recording)
    assert again.body["artifact_id"] == old.body["artifact_id"]
    assert take_timing(project, 0) is None


def test_a_line_the_recogniser_writes_another_way_can_still_be_timed(project):
    weave_lines(project, "Track 7, 1997.", NEXT)
    said = heard("track", "seven", "nineteen", "ninety", "seven")
    with pytest.raises(ValueError, match="min_matched"):
        time_take(project, 0, said)
    timing = time_take(project, 0, said, min_matched=0.3)
    assert [w["measured"] for w in timing.body["words"]] == [True, False, False]


def test_the_record_says_which_audio_it_came_from(project):
    timing = time_take(project, 0, HEARD)
    assert timing.provenance.activity == "derive"
    (source,) = timing.provenance.was_derived_from
    assert timing.body["artifact_id"] in str(source)


# --- the pure half ----------------------------------------------------------------


def test_words_stay_in_order_inside_the_audio_whatever_was_heard():
    text = "One, two — three four-five <break time='1s'/> six [sighs] seven."
    got = time_words(text, heard("two", "uh", "four", "five", "seven"), duration_s=3.0)
    assert [w.text for w in got] == [
        "One,", "two —", "three", "four-five", "six", "seven.",
    ]  # fmt: skip
    assert [w.measured for w in got] == [False, True, False, True, False, True]
    edges = [t for w in got for t in (w.start_s, w.end_s)]
    assert edges == sorted(edges) and 0 <= edges[0] and edges[-1] <= 3.0
    assert (got[3].start_s, got[3].end_s) == (1.0, 2.0)  # both halves of the word


def test_the_first_and_last_words_are_timed_to_the_audio_s_ends_when_unheard():
    got = time_words("Well, it opened early then.", heard("it", "opened", "early"), duration_s=2.0)
    assert (got[0].start_s, got[-1].end_s, got[-1].measured) == (0.0, 2.0, False)


@pytest.mark.parametrize("start, end", [(1.0, 4.2), (9.0, 1.5)])
def test_a_word_off_the_audio_s_clock_is_refused(start, end):
    with pytest.raises(ValueError, match="clock"):
        time_words("End", [{"text": "end", "start": start, "end": end}], duration_s=4.0)


def test_a_word_may_overrun_the_audio_by_a_rounding_and_no_more():
    def words(end):
        return [{"text": "the", "start": 0, "end": end}, {"text": "end", "start": 1, "end": 2}]

    got = time_words("The end", words(1) + [{"text": "uh", "start": 2, "end": 4.004}], duration_s=4.0)
    assert got[-1].end_s == 2.0
    late = [{"text": "end", "start": 3.5, "end": 4.004}]
    assert time_words("End", late, duration_s=4.0)[0].end_s == 4.0
    with pytest.raises(ValueError, match="clock"):  # not the last word, and it says which
        time_words("The end", words(9.0), duration_s=4.0)


def test_spread_words_do_not_cross_their_measured_neighbours():
    """The aligner rounds what it spreads to the microsecond and not what it measured."""
    third = 1 / 3
    said = [
        {"text": "a", "start": 0.0, "end": third},
        {"text": "z", "start": 2 * third, "end": 1.0 + third},
    ]
    got = time_words("a b z c", said, duration_s=1.4 + third / 7)
    edges = [t for w in got for t in (w.start_s, w.end_s)]
    assert edges == sorted(edges) and edges[-1] <= 1.4 + third / 7


def test_audio_that_shares_a_word_with_the_text_is_not_its_audio():
    text = "The bridge opened early on Monday."
    for said, matched in [(("the", "cat", "sat"), 1), (("the", "bridge", "is", "up"), 2)]:
        with pytest.raises(ValueError, match=f"{matched} of the 6"):
            time_words(text, heard(*said), duration_s=2.0)
    assert time_words(text, heard("the"), duration_s=2.0, min_matched=0)[0].measured


def test_a_leading_mark_joins_the_first_word():
    assert [w.text for w in time_words("— Yes.", heard("yes"), duration_s=1.0)] == [
        "— Yes."
    ]


@pytest.mark.parametrize("text", ["", "[sighs]", "— …"])
def test_a_text_without_words_is_refused(text):
    with pytest.raises(ValueError, match="no word"):
        time_words(text, heard("yes"), duration_s=1.0)
