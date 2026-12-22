"""Trim by text (braidio#86): ``plan_trim``, and ``trim_take`` on a woven project.

No synthesis and no recogniser: the takes are tones made with ffmpeg, one pitch a word, so
what was cut can be heard in the result.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import braidio
from braidio.align import TimedWord, time_words
from braidio.take_trim import plan_trim


def said(line, *, step=0.5, pause=0.1, unheard=()):
    """``line`` spoken at one word each ``step`` seconds, the last ``pause`` of it silent."""
    return [
        TimedWord(w, i * step, (i + 1) * step - pause, measured=w not in unheard)
        for i, w in enumerate(line.split())
    ]


def trimmed(line, text, **kw):
    words = said(line, **kw)
    trim = plan_trim(words, text, duration_s=0.5 * len(words))
    return " ".join(w.text for w in trim.removed), [
        (round(a, 3), round(b, 3)) for a, b in trim.cuts
    ]


@pytest.mark.parametrize(
    "text, removed, cuts",
    [
        ("The bridge, opened early.", "I think", [(0.95, 1.95)]),
        ("bridge I think opened early.", "The", [(0.0, 0.45)]),
        ("The bridge I think", "opened early.", [(1.95, 3.0)]),
        ("the bridge OPENED", "I think early.", [(0.95, 1.95), (2.45, 3.0)]),
    ],
)
def test_the_cuts_are_mid_pause_around_the_words_left_out(text, removed, cuts):
    assert trimmed("The bridge I think opened early.", text) == (removed, cuts)


@pytest.mark.parametrize(
    "line, text, cuts",
    [
        # a false start: the first saying goes, in one cut
        ("I went, I went home", "I went home", [(0.0, 0.95)]),
        ("we saw the the bridge", "we saw the bridge", [(0.95, 1.45)]),
        # fewer cuts win over earlier ones
        ("no it was no it was", "no it was", [(0.0, 1.45)]),
        ("so I ask so you know", "so you know", [(0.0, 1.45)]),
    ],
)
def test_of_words_said_twice_the_earlier_go_in_the_fewest_cuts(line, text, cuts):
    assert trimmed(line, text)[1] == cuts


def test_what_is_left_is_timed_on_the_shorter_take_and_spelled_anew():
    trim = plan_trim(said("Well, nobody I think came."), "Nobody came!", duration_s=2.5)
    assert [w.text for w in trim.words] == ["Nobody", "came!"]
    assert trim.removed_s == pytest.approx(1.5 - 0.05)
    (nobody, came) = trim.words
    assert nobody.start_s == pytest.approx(0.05)  # half the pause that was before it
    assert came.start_s - nobody.end_s == pytest.approx(0.1)  # a pause like any other


@pytest.mark.parametrize(
    "text, why",
    [
        ("The bridge closed early.", "own words"),
        ("early opened", "own words"),
        ("The bridge I think opened early. Really.", "own words"),
        ("the bridge I think opened, early", "no word out"),
        ("[sighs]", "no word to time"),
    ],
)
def test_a_text_that_is_not_the_take_s_words_with_some_left_out_is_refused(text, why):
    with pytest.raises(ValueError, match=why):
        trimmed("The bridge I think opened early.", text)


def test_no_cut_is_made_beside_a_word_nobody_heard():
    line = "The bridge I think opened early."
    with pytest.raises(ValueError, match="'think' was not heard"):
        trimmed(line, "The bridge opened early.", unheard=["think"])
    # an unheard word inside what goes, or away from the cuts, is no obstacle
    assert trimmed(line, "The opened early.", unheard=["I"])[1] == [(0.45, 1.95)]
    assert trimmed(line, "The bridge opened early.", unheard=["The"])


def test_what_no_script_has_goes_with_the_words_beside_it():
    """An "um" in the pause a cut falls in: never cut in half, and shown before it goes."""
    words = said("The bridge I think opened early.", pause=0.3)
    um, er = TimedWord("um", 0.8, 0.9), TimedWord("er", 2.25, 2.4)  # beside "I", "opened"
    cut = plan_trim(words, "The bridge opened early.", duration_s=3.0, unscripted=[um, er])
    assert cut.cuts == ((pytest.approx(0.75), pytest.approx(1.85)),)
    assert [w.text for w in cut.removed] == ["um", "I", "think"]
    (left,) = cut.unscripted  # away from the cut: still said, and timed on the shorter take
    assert (left.text, left.start_s) == ("er", pytest.approx(2.25 - 1.1))

    after = TimedWord("uh", 1.75, 1.85)  # between "think" and "opened"
    cut = plan_trim(words, "The bridge opened early.", duration_s=3.0, unscripted=[after])
    assert cut.cuts == ((pytest.approx(0.85), pytest.approx(1.925)),)


def test_a_word_that_stays_is_never_cut_however_the_heard_ones_overlap():
    text = "I think a bridge opened"
    times = [(0.1, 0.25), (0.3, 0.6), (0.75, 1.05), (1.0, 1.08), (1.2, 1.5), (1.6, 1.9)]
    words = [
        {"text": w, "start": s, "end": e}
        for w, (s, e) in zip("I think um a bridge opened".split(), times)
    ]
    timed = time_words(text, words, duration_s=2.0)
    extra = braidio.unscripted_words(text, words, duration_s=2.0)
    assert [w.text for w in extra] == ["um"]
    cut = plan_trim(timed, "a bridge opened", duration_s=2.0, unscripted=extra)
    assert [w.text for w in cut.removed] == ["I", "think", "um"]
    assert cut.cuts == ((0.0, pytest.approx(1.05)),)
    assert [w.start_s for w in cut.words] == pytest.approx([0.0, 0.15, 0.55])


def test_a_word_heard_as_another_or_with_a_slip_is_no_ad_lib():
    words = [
        {"text": "in", "start": 0.0, "end": 0.2},
        {"text": "nineteen", "start": 0.3, "end": 0.6},
        {"text": "ten", "start": 0.6, "end": 0.8},
        {"text": "a", "start": 1.0, "end": 0.95},
    ]
    assert braidio.unscripted_words("in 1910 a", words, duration_s=1.5) == ()


def test_the_pieces_of_one_word_are_no_ad_lib_however_they_overlap():
    words = [
        {"text": "twenty", "start": 0.3, "end": 0.6},
        {"text": "five", "start": 0.3, "end": 0.29},  # a slip back before "twenty"
        {"text": "boats", "start": 0.8, "end": 1.1},
        {"text": "five", "start": 1.3, "end": 1.5},
    ]
    extra = braidio.unscripted_words("Twenty-five boats", words, duration_s=1.6)
    assert [(w.text, w.start_s) for w in extra] == [("five", 1.3)]


def test_an_um_that_runs_out_of_a_cut_is_timed_from_the_join():
    words = [TimedWord("So", 0.0, 0.4), TimedWord("we", 0.6, 1.0), TimedWord("left", 1.0, 1.5)]
    um = TimedWord("um", 0.9, 1.4)  # said over "left", from before the cut ends
    cut = plan_trim(words, "we left", duration_s=2.0, unscripted=[um])
    assert cut.cuts == ((0.0, 0.5),)
    assert (cut.unscripted[0].start_s, cut.unscripted[0].end_s) == pytest.approx((0.4, 0.9))
    cut = plan_trim(words, "So left", duration_s=2.0, unscripted=[um])
    assert cut.cuts == ((pytest.approx(0.5), 1.0),)
    (left,) = cut.unscripted
    assert (left.start_s, left.end_s) == pytest.approx((0.5, 0.9))


# --- in a project ---------------------------------------------------------------------

nw = pytest.importorskip("nw")
if not braidio.HAS_NW:
    pytest.skip("braidio's nw layer is unavailable", allow_module_level=True)

from braidio.transforms import (  # noqa: E402
    pending_takes,
    preview_trim,
    replace_take,
    restore_take,
    take_timing,
    time_take,
    trim_take,
)

LINE = "The bridge I think opened early."
SHORT = "The bridge opened early."
#: One pitch a word, far enough apart to tell by ear.
PITCHES = (300, 500, 800, 1200, 1700, 2300)


def tones(path, pitches=PITCHES, *, step=0.5):
    """A recording that says one word as a tone of its own, ``step`` seconds each."""
    path.parent.mkdir(parents=True, exist_ok=True)
    chain = "".join(f"sine={p}:d={step}:r=22050[a{i}];" for i, p in enumerate(pitches))
    joined = "".join(f"[a{i}]" for i in range(len(pitches)))
    graph = f"{chain}{joined}concat=n={len(pitches)}:v=0:a=1"
    subprocess.run(
        [
            *("ffmpeg", "-y", "-v", "error", "-filter_complex", graph),
            *("-c:a", "pcm_s16le", "-f", "wav", str(path)),
        ],
        check=True,
    )
    return path


def pitch_at(path, t):
    """The pitch heard at ``t`` seconds of ``path``, in Hz."""
    import numpy as np

    raw = subprocess.run(
        [
            *("ffmpeg", "-v", "error", "-i", str(path), "-ss", str(t), "-t", "0.1"),
            *("-ac", "1", "-ar", "22050", "-f", "s16le", "-"),
        ],
        check=True,
        capture_output=True,
    ).stdout
    wave = np.frombuffer(raw, "<i2").astype(float)
    return int(np.argmax(np.abs(np.fft.rfft(wave))) * 22050 / len(wave))


def heard(line, *, step=0.5):
    words = line.split()
    return [
        {"text": w, "start": i * step, "end": (i + 1) * step - 0.1}
        for i, w in enumerate(words)
    ]


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A woven project whose TTS takes are tones; ``synthesized`` lists what was paid for."""
    synthesized = []

    def narrate(text, out, *, return_cache_status=False, **kw):
        synthesized.append(text)
        tones(Path(out), PITCHES[: len(text.split())])
        return (Path(out), False) if return_cache_status else Path(out)

    monkeypatch.setattr(braidio, "narrate", narrate)
    project = braidio.Project.init(tmp_path / "proj", title="trimmed")
    project.synthesized = synthesized
    weave(project, LINE)
    synthesized.clear()
    return project


def weave(project, line):
    beats = [braidio.Narration(text=t) for t in (line, "Nobody came.")]
    return braidio.weave_project(
        project, braidio.Script(title="Trimmed", id_slug="trimmed", beats=beats)
    )


def file_of(override):
    from braidio.transforms._common import url_to_path

    return url_to_path(override.body["url"])


def words_of(project):
    return [w["text"] for w in take_timing(project, 0).body["words"]]


def test_the_trimmed_take_is_heard_once_the_script_says_the_shorter_text(project):
    time_take(project, 0, heard(LINE))
    before = project.current_episode().body["duration_s"]
    preview = preview_trim(project, 0, SHORT)
    trim = trim_take(project, 0, SHORT)

    assert [w.text for w in preview.removed] == ["I", "think"]
    assert trim.body["duration_s"] == pytest.approx(3.0 - preview.removed_s, abs=0.01)
    pitches = [pitch_at(file_of(trim), t) for t in (0.2, 0.7, 1.2, 1.7)]
    assert pitches == pytest.approx([300, 500, 1700, 2300], abs=12)

    assert project.current_episode().body["duration_s"] == before  # nothing heard yet
    episode = weave(project, SHORT)
    assert project.synthesized == []  # the person's cut, never a new synthesis
    assert episode.body["duration_s"] == pytest.approx(
        before - preview.removed_s, abs=0.05
    )
    assert words_of(project) == SHORT.split()  # timed without hearing it again


def test_a_script_left_as_it_was_still_plays_the_whole_take(project, tmp_path):
    mine = replace_take(project, 0, tones(tmp_path / "me.wav", PITCHES[::-1]))
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    assert pending_takes(project) == ("0000",)  # the whole recording: not woven yet

    weave(project, LINE)
    assert pending_takes(project) == ()
    assert words_of(project) == LINE.split()

    weave(project, SHORT)  # the words go, and the trim is heard
    assert pending_takes(project) == ()
    assert words_of(project) == SHORT.split()

    assert restore_take(project, 0).id == trim.id  # the trim alone
    weave(project, LINE)  # the words come back, and so does the recording
    assert project.synthesized == []
    assert take_timing(project, 0).body["artifact_id"] == mine.body["artifact_id"]


def test_a_second_thought_replaces_the_trim_that_was_waiting(project):
    time_take(project, 0, heard(LINE))
    first = trim_take(project, 0, SHORT)
    second = trim_take(
        project, 0, "The bridge opened."
    )  # cut from the whole take again
    assert second.id == first.id
    assert second.body["duration_s"] < first.body["duration_s"]
    assert trim_take(project, 0, "The bridge opened.").body == second.body
    overrides = nw.annotations_at_tier(project.root, "take-overrides")
    assert [o.id for o in overrides] == [second.id]


def test_a_trim_can_be_trimmed_again(project):
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)
    weave(project, SHORT)
    again = trim_take(project, 0, "Opened early.")
    assert [pitch_at(file_of(again), t) for t in (0.2, 0.7)] == pytest.approx(
        [1700, 2300], abs=12
    )


def overrides(project):
    return nw.annotations_at_tier(project.root, "take-overrides")


def test_a_recording_made_for_other_words_of_the_beat_is_never_dropped(project, tmp_path):
    mine = replace_take(project, 0, tones(tmp_path / "me.wav", PITCHES[::-1]))
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)
    weave(project, SHORT)
    trim_take(project, 0, "Opened early.")  # the trim in use is cut again
    assert mine.id in {o.id for o in overrides(project)}

    short = replace_take(project, 0, tones(tmp_path / "short.wav", PITCHES[:4]))
    assert {o.id for o in overrides(project)} == {mine.id, short.id}  # its trim went with it
    weave(project, LINE)
    trim_take(project, 0, "Opened early.")
    assert {mine.id, short.id} < {o.id for o in overrides(project)}
    assert project.synthesized == []
    assert take_timing(project, 0).body["artifact_id"] == mine.body["artifact_id"]


def test_recording_a_line_again_drops_the_trim_of_the_old_take_only(project, tmp_path):
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)  # of the synthesized take
    first = replace_take(project, 0, tones(tmp_path / "me.wav", PITCHES[::-1]))
    assert [o.id for o in overrides(project)] == [first.id]
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    replace_take(project, 0, tmp_path / "me.wav")  # the same recording: nothing changes
    assert {o.id for o in overrides(project)} == {first.id, trim.id}


def test_recording_a_line_again_drops_a_trim_of_its_trim_too(project, tmp_path):
    replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)
    weave(project, SHORT)
    trim_take(project, 0, "Opened early.")
    weave(project, LINE)
    again = replace_take(project, 0, tones(tmp_path / "again.wav", PITCHES[::-1]))
    assert [o.id for o in overrides(project)] == [again.id]


def test_it_does_even_when_the_trim_between_them_is_gone(project, tmp_path):
    replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)
    weave(project, SHORT)
    trim_take(project, 0, "Opened early.")
    restore_take(project, 0)
    weave(project, LINE)
    again = replace_take(project, 0, tones(tmp_path / "again.wav", PITCHES[::-1]))
    assert [o.id for o in overrides(project)] == [again.id]


def test_it_does_for_trims_that_name_only_the_take_right_before_them(project, tmp_path):
    """As braidio 0.0.166 wrote them."""
    replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim_take(project, 0, SHORT)
    weave(project, SHORT)
    last = trim_take(project, 0, "Opened early.")
    named = last.provenance.was_derived_from
    assert len(named) == 3  # itself, the trim, the recording
    provenance = last.provenance.model_copy(update={"was_derived_from": named[:2]})
    older = last.model_copy(update={"provenance": provenance})
    project.graph.remove_annotation(last.id)
    project.graph.add_annotation(older)
    weave(project, LINE)
    again = replace_take(project, 0, tones(tmp_path / "again.wav", PITCHES[::-1]))
    assert [o.id for o in overrides(project)] == [again.id]


def test_a_trim_that_waits_can_be_removed_by_its_words(project, tmp_path):
    mine = replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    assert restore_take(project, 0, text="Never said.") is None
    assert restore_take(project, 0, text=SHORT).id == trim.id
    assert [o.id for o in overrides(project)] == [mine.id]
    with pytest.raises(ValueError, match="give one"):
        restore_take(project, 0, text=SHORT, every_wording=True)


def test_a_trim_of_a_take_that_is_not_replaced_stays(project, tmp_path, monkeypatch):
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    from braidio.transforms import ingest_script

    beats = [braidio.Narration(text="Something else entirely.")]
    ingest_script(project, braidio.Script(title="T", id_slug="trimmed", beats=beats))
    replace_take(project, 0, tones(tmp_path / "me.wav", PITCHES[:3]))
    assert trim.id in {o.id for o in overrides(project)}


def test_restoring_twice_never_reaches_a_recording_of_other_words(project, tmp_path):
    mine = replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    weave(project, SHORT)
    assert restore_take(project, 0).id == trim.id
    assert restore_take(project, 0) is None
    assert [o.id for o in overrides(project)] == [mine.id]
    assert restore_take(project, 0, every_wording=True).id == mine.id
    assert overrides(project) == []


def test_a_recording_of_the_shorter_words_is_not_trimmed_over(project, tmp_path):
    weave(project, SHORT)
    mine = replace_take(project, 0, tones(tmp_path / "me.wav", PITCHES[:4]))
    weave(project, LINE)
    time_take(project, 0, heard(LINE))
    for ask in (preview_trim, trim_take):
        with pytest.raises(ValueError, match="already has a recording"):
            ask(project, 0, SHORT)
    assert [o.id for o in overrides(project)] == [mine.id]


def test_an_ad_lib_is_kept_with_the_timing_and_cut_whole(project):
    words = heard(LINE)
    words[1]["end"] = 0.7
    words.insert(2, {"text": "um", "start": 0.8, "end": 0.95})
    timing = time_take(project, 0, iter(words))
    assert [w["text"] for w in timing.body["unscripted"]] == ["um"]
    assert [w.text for w in preview_trim(project, 0, SHORT).removed] == ["um", "I", "think"]
    trim_take(project, 0, "The bridge I think")
    weave(project, "The bridge I think")
    assert [w["text"] for w in take_timing(project, 0).body["unscripted"]] == ["um"]


def test_the_shorter_take_names_the_one_it_was_cut_from(project, tmp_path):
    mine = replace_take(project, 0, tones(tmp_path / "me.wav"))
    time_take(project, 0, heard(LINE))
    trim = trim_take(project, 0, SHORT)
    assert mine.body["artifact_id"] in trim.provenance.was_derived_from


def test_a_closing_cut_goes_to_the_end_of_the_audio_whatever_the_header_says(
    project, tmp_path, monkeypatch
):
    replace_take(project, 0, tones(tmp_path / "me.wav"))
    real = braidio.duration_s
    monkeypatch.setattr(  # a header that says the first take is half a second short
        braidio, "duration_s", lambda p: real(p) - (0.5 if real(p) > 2.9 else 0)
    )
    time_take(project, 0, heard(LINE))  # whose last word ends past what the header says
    trim = trim_take(project, 0, "The bridge")
    assert real(file_of(trim)) == pytest.approx(0.95, abs=0.01)


def test_no_word_is_timed_past_the_end_of_the_shorter_take():
    from braidio.transforms._take_trim import _inside

    (word,) = _inside([TimedWord("end", 0.9, 1.00001)], 1.0)
    assert (word.start_s, word.end_s) == (0.9, 1.0)


def test_a_take_nobody_timed_is_not_cut(project):
    with pytest.raises(ValueError, match="time_take first"):
        trim_take(project, 0, SHORT)
    assert nw.annotations_at_tier(project.root, "take-overrides") == []


# --- what a recogniser may say --------------------------------------------------------


@pytest.mark.parametrize("start, end", [(1.5, 0.9), (-0.2, 0.4)])
def test_a_word_that_ends_before_it_starts_or_starts_before_the_audio_is_refused(
    start, end
):
    words = [{"text": "the", "start": 0.0, "end": 0.5}]
    words.insert(int(start > 0), {"text": "end", "start": start, "end": end})
    with pytest.raises(ValueError, match="spoken from"):
        time_words("the end", words, duration_s=4.0)


def test_small_slips_of_a_recogniser_are_forgiven():
    words = [
        {"text": "the", "start": -0.02, "end": 0.5},
        {"text": "end", "start": 0.6, "end": 0.59},
    ]
    assert [(w.start_s, w.end_s) for w in time_words("the end", words, duration_s=1.0)] == [
        (0.0, 0.5),
        (0.6, 0.6),
    ]
    assert braidio.align_script("the end", words, duration_s=1.0).matched == 2


@pytest.mark.parametrize("share", [-0.1, 1.5, 40])
def test_the_least_matched_share_is_a_share(share):
    with pytest.raises(ValueError, match="min_matched"):
        time_words("the end", heard("the end"), duration_s=4.0, min_matched=share)
