"""Offline tests for braidio's nw.Transform pipeline (reeleehq/braidio#6).

Drives the whole ``commentary_weave`` chain (ingest → voice-assignment →
narration-render → segment-extraction → weave-to-episode) with the synthesis
boundaries (``narrate`` / ``extract_padded`` / ``weave_timeline``)
monkeypatched, so no ElevenLabs / ffmpeg runs. Asserts:

- every authoring + render node lands in the project graph;
- ``nw.stale_after`` (over ``project.graph``, not braidio's standalone store)
  returns exactly the right partial-re-render frontier for a config change, a
  narration-beat change, and a source change;
- the explicit ``cache_key`` compare-and-skip reuses an existing render;
- the ``commentary_weave`` genre is registered and ready.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest

import braidio

pytestmark = pytest.mark.skipif(
    not braidio.HAS_NW, reason="nw (and lacing) not available"
)


class _FakeSource:
    """A SegmentSource that resolves any reference to a fixed window."""

    def __init__(self, asset_path: Path, *, start_s: float = 1.0, end_s: float = 4.0):
        self._asset_path = asset_path
        self._start_s = start_s
        self._end_s = end_s

    def resolve(self, reference: str):
        from braidio.sources import ResolvedSegment

        return ResolvedSegment(
            asset_path=self._asset_path,
            start_s=self._start_s,
            end_s=self._end_s,
            score=1.0,
            matched_text=reference,
        )


@pytest.fixture
def patched_synthesis(monkeypatch):
    """Replace the audio boundaries with file-writing stubs (no real synth)."""

    def _write(out_path, tag: bytes):
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(tag)
        return p

    def _weave(out, *, voice_out_path=None, bed_out_path=None, **kw):
        # the mixer's contract: with a bed, the stems are written too (braidio#227)
        if kw.get("bed") is not None:
            for stem, tag in ((voice_out_path, b"VOICE"), (bed_out_path, b"BED")):
                if stem is not None:
                    _write(stem, tag)
        return _write(out, b"EPISODE")

    def _narrate(text, out, *, return_cache_status=False, **kw):
        p = _write(out, b"TTS")  # default: live synth (was_cached=False)
        return (p, False) if return_cache_status else p

    monkeypatch.setattr(braidio, "narrate", _narrate)
    monkeypatch.setattr(
        braidio,
        "extract_padded",
        lambda asset, start, end, out, **kw: _write(out, b"CLIP"),
    )
    monkeypatch.setattr(
        braidio, "weave_timeline", lambda items, out, **kw: _weave(out, **kw)
    )
    # scene breaks: stub the two ffmpeg-backed structure primitives too, so this
    # module stays ffmpeg-free (the real-audio graph path is covered in
    # tests/test_transforms_structure.py).
    monkeypatch.setattr(
        braidio.structure, "prepare_sting", lambda st, out, **kw: _write(out, b"STING")
    )
    monkeypatch.setattr(
        braidio.structure, "prepare_pause", lambda s, out, **kw: _write(out, b"PAUSE")
    )
    monkeypatch.setattr(braidio, "duration_s", lambda path: 2.0)


@pytest.fixture
def project(tmp_path):
    return braidio.Project.init(tmp_path / "proj", title="test weave")


@pytest.fixture
def script_and_source(tmp_path):
    """A 3-beat script (narration, segment, narration) + a fake source."""
    song = tmp_path / "song.mp3"
    song.write_bytes(b"SONG")
    script = braidio.Script(
        title="Demo",
        id_slug="demo",
        beats=[
            braidio.Narration(text="Opening line about the song."),
            braidio.SegmentBeat(reference="the famous hook", label="hook"),
            braidio.Narration(text="Closing thought on the hook."),
        ],
    )
    return script, _FakeSource(song)


def _tier_ids(project, tier):
    import nw

    return {a.id for a in nw.annotations_at_tier(project.root, tier)}


def _rewrite_in_place(project, ann, *, body: dict):
    """Replace ``ann``'s body keeping its id — what a real edit does.

    ``nw.stale_after`` grew a verifying-trace early cutoff (nw#24): freshly
    derived nodes whose traces match their parents' *current* digests are
    fresh, so querying it right after a weave — with nothing changed — is
    correctly empty. To assert a re-render frontier the fixture must actually
    change the parent. ``store.add`` is a plain INSERT, so in-place update is
    remove-then-add; going back through ``add_annotation`` is the point — it
    re-records the trace (idiom from nw's tests/test_freshness.py).
    """
    import nw
    from lacing.time import RationalTime

    updated = ann.model_copy(
        update={
            "body": body,
            "provenance": ann.provenance.model_copy(
                update={"generated_at_time": RationalTime.now()}
            ),
        }
    )
    with nw.open_project_stores(project.root) as stores:
        for store in stores:
            if store.remove(ann.id) is not None:
                break
    project.graph.add_annotation(updated)
    return updated


def test_weave_project_populates_graph(project, script_and_source, patched_synthesis):
    import nw

    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)

    # The episode is complete: it references the assembled audio.
    assert episode.tier == "episode-renders"
    assert episode.body["artifact_id"]
    assert episode.body["url"].startswith("file://")
    assert len(episode.body["ordered_member_ids"]) == 3  # 2 narration + 1 segment

    # Every authoring + render node landed in the project graph.
    counts = {
        t: len(nw.annotations_at_tier(project.root, t))
        for t in (
            "weave-configs",
            "narrative-beats",
            "source-media",
            "audio-clips",
            "voice-assignments",
            "narration-renders",
            "segment-extractions",
            "episode-renders",
        )
    }
    assert counts == {
        "weave-configs": 1,
        "narrative-beats": 2,
        "source-media": 1,
        "audio-clips": 1,
        "voice-assignments": 2,
        "narration-renders": 2,
        "segment-extractions": 1,
        "episode-renders": 1,
    }

    # The produced audio files exist on disk.
    for nr in nw.annotations_at_tier(project.root, "narration-renders"):
        assert braidio.transforms._common.url_to_path(nr.body["url"]).exists()


def test_stale_after_config_restales_all_renders(
    project, script_and_source, patched_synthesis
):
    import nw

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)

    (cfg,) = nw.annotations_at_tier(project.root, "weave-configs")
    render_ids = (
        _tier_ids(project, "voice-assignments")
        | _tier_ids(project, "narration-renders")
        | _tier_ids(project, "segment-extractions")
        | _tier_ids(project, "episode-renders")
    )
    # Actually change the config (a fresh weave is correctly all-fresh).
    _rewrite_in_place(
        project,
        cfg,
        body={**cfg.body, "config": {**cfg.body["config"], "voice_seed": 8}},
    )
    stale = {a.id for a in nw.stale_after(project.root, cfg.id)}
    # A weave-config change re-stales every render node, and nothing authoring.
    assert stale == render_ids
    assert stale.isdisjoint(
        _tier_ids(project, "narrative-beats") | _tier_ids(project, "source-media")
    )


def test_stale_after_narration_beat_scope(
    project, script_and_source, patched_synthesis
):
    import nw

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)

    beats = nw.annotations_at_tier(project.root, "narrative-beats")
    beat = beats[0]
    (episode_id,) = _tier_ids(project, "episode-renders")
    # Actually change the beat's text (a fresh weave is correctly all-fresh).
    _rewrite_in_place(
        project, beat, body={**beat.body, "text": beat.body["text"] + " (edited)"}
    )
    stale = {a.id for a in nw.stale_after(project.root, beat.id)}
    # Change one narration beat → its voice-assignment, its narration-render,
    # and the episode re-stale (3 nodes) — not the other beat's renders.
    assert len(stale) == 3
    assert episode_id in stale


def test_stale_after_source_scope(project, script_and_source, patched_synthesis):
    import nw

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)

    (source_media,) = nw.annotations_at_tier(project.root, "source-media")
    (episode_id,) = _tier_ids(project, "episode-renders")
    # Actually repoint the source (a fresh weave is correctly all-fresh).
    _rewrite_in_place(
        project,
        source_media,
        body={**source_media.body, "asset_id": source_media.body["asset_id"] + ".v2"},
    )
    stale = {a.id for a in nw.stale_after(project.root, source_media.id)}
    # A source change re-stales its segment-extraction + the episode only.
    assert stale == (_tier_ids(project, "segment-extractions") | {episode_id})


def test_narration_render_cache_skip(project, script_and_source, patched_synthesis):
    import nw
    from nw import TransformInputs

    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    beat = nw.annotations_at_tier(project.root, "narrative-beats")[0]
    voice = nw.get_transform("beat_to_voice_assignment.default")
    narration = nw.get_transform("narration_render.tts")

    voice.execute(project, *voice.plan(project, TransformInputs(primary=(beat,))))
    plan1, skel1 = narration.plan(project, TransformInputs(primary=(beat,)))
    first = narration.execute(project, plan1, skel1).annotations[0]

    # A second render of the same beat hits the cache_key: no new node.
    plan2, skel2 = narration.plan(project, TransformInputs(primary=(beat,)))
    second = narration.execute(project, plan2, skel2).annotations[0]
    assert second.id == first.id
    assert len(nw.annotations_at_tier(project.root, "narration-renders")) == 1


def test_narration_render_reports_real_cost(
    project, script_and_source, patched_synthesis, monkeypatch
):
    # The whole point of the cost model: an actual synthesis reports real dollars
    # on both the TransformResult and the produced Artifact (not a fake 0.0).
    import nw
    from nw import TransformInputs
    from braidio.cost import RATE_ENV_VAR, tts_cost_usd

    monkeypatch.delenv(RATE_ENV_VAR, raising=False)  # default per-char rate

    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    beat = nw.annotations_at_tier(project.root, "narrative-beats")[0]
    voice = nw.get_transform("beat_to_voice_assignment.default")
    narration = nw.get_transform("narration_render.tts")

    voice.execute(project, *voice.plan(project, TransformInputs(primary=(beat,))))
    plan1, skel1 = narration.plan(project, TransformInputs(primary=(beat,)))
    result = narration.execute(project, plan1, skel1)

    expected = tts_cost_usd(beat.body["text"])
    assert expected > 0  # the beat carries real narration text
    assert result.cost_usd_actual == pytest.approx(expected)
    assert result.artifacts[0].cost_usd == pytest.approx(expected)
    assert result.has_unknown_costs is False  # priced: the number is the truth
    # the pre-run quote is the same number: the empty Plan must not read as free
    # (braidio#278)
    assert plan1.calls == ()
    assert narration.quote(skel1) == pytest.approx(expected)


def test_narration_render_cache_hit_reports_savings(
    project, script_and_source, patched_synthesis, monkeypatch
):
    # On a graph cache hit no synthesis happens ($0 spent), but the avoided cost
    # is reported as cache_hit_savings_usd — symmetric with the spend path.
    import nw
    from nw import TransformInputs
    from braidio.cost import RATE_ENV_VAR, tts_cost_usd

    monkeypatch.delenv(RATE_ENV_VAR, raising=False)
    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    beat = nw.annotations_at_tier(project.root, "narrative-beats")[0]
    voice = nw.get_transform("beat_to_voice_assignment.default")
    narration = nw.get_transform("narration_render.tts")
    voice.execute(project, *voice.plan(project, TransformInputs(primary=(beat,))))

    narration.execute(
        project, *narration.plan(project, TransformInputs(primary=(beat,)))
    )
    hit = narration.execute(
        project, *narration.plan(project, TransformInputs(primary=(beat,)))
    )

    assert hit.artifacts == ()  # nothing produced on a hit
    assert hit.cost_usd_actual == 0.0  # nothing spent
    assert hit.cache_hit_savings_usd == pytest.approx(tts_cost_usd(beat.body["text"]))


def test_narration_render_mixing_cache_hit_reports_zero_actual(
    project, script_and_source, patched_synthesis, monkeypatch
):
    # braidio#8: the graph cache MISSES (fresh project) but mixing's on-disk cache
    # HITS — the synthesis branch runs yet real spend was $0. cost_usd_actual must
    # be 0 (the estimate would over-report), while the Artifact keeps the estimate.
    import nw
    from nw import TransformInputs
    from braidio.cost import RATE_ENV_VAR, tts_cost_usd

    monkeypatch.delenv(RATE_ENV_VAR, raising=False)

    def _cached_narrate(text, out, *, return_cache_status=False, **kw):
        p = Path(out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"TTS")
        return (p, True) if return_cache_status else p  # was_cached=True

    monkeypatch.setattr(braidio, "narrate", _cached_narrate)

    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    beat = nw.annotations_at_tier(project.root, "narrative-beats")[0]
    voice = nw.get_transform("beat_to_voice_assignment.default")
    narration = nw.get_transform("narration_render.tts")
    voice.execute(project, *voice.plan(project, TransformInputs(primary=(beat,))))

    result = narration.execute(
        project, *narration.plan(project, TransformInputs(primary=(beat,)))
    )
    expected = tts_cost_usd(beat.body["text"])
    assert expected > 0
    assert result.cost_usd_actual == 0.0  # real spend was $0 (mixing cache hit)
    assert result.cache_hit_savings_usd == pytest.approx(expected)
    assert result.artifacts[0].cost_usd == pytest.approx(expected)  # estimate kept


def test_narration_render_unpriced_cost(
    project, script_and_source, patched_synthesis, monkeypatch
):
    # Rate disabled: spend is honestly unpriced — Artifact.cost_usd is None (never a
    # fake 0.0). nw's cost_usd_actual is a plain float, so the unknown rides on
    # has_unknown_costs: a 0.0 with the flag clear would be the fake zero the
    # cost model forbids (#57 review).
    import nw
    from nw import TransformInputs
    from braidio.cost import RATE_ENV_VAR

    monkeypatch.setenv(RATE_ENV_VAR, "none")
    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    beat = nw.annotations_at_tier(project.root, "narrative-beats")[0]
    voice = nw.get_transform("beat_to_voice_assignment.default")
    narration = nw.get_transform("narration_render.tts")
    voice.execute(project, *voice.plan(project, TransformInputs(primary=(beat,))))
    result = narration.execute(
        project, *narration.plan(project, TransformInputs(primary=(beat,)))
    )

    assert result.artifacts[0].cost_usd is None
    assert result.cost_usd_actual == 0.0
    assert result.has_unknown_costs is True
    # ...and the unknown survives a cache hit: the saving is unknown too
    hit = narration.execute(
        project, *narration.plan(project, TransformInputs(primary=(beat,)))
    )
    assert hit.cost_usd_actual == 0.0 and hit.cache_hit_savings_usd == 0.0
    assert hit.has_unknown_costs is True


def test_commentary_weave_genre_ready():
    import nw

    from braidio.formats import FORMATS

    genre = nw.get_genre("commentary_weave")
    assert genre.is_ready()
    assert genre.projection_entrypoint == "weave_to_episode.default"
    # braidio#6: the genre is self-describing — its 7 Formats are Templates,
    # plus intake_kinds + a cost_profile, so a host can expose it straight from nw.
    assert {t.slug for t in genre.templates} == set(FORMATS)
    assert all(t.params["format_id"] in FORMATS for t in genre.templates)
    assert genre.intake_kinds and genre.cost_profile == "tts"
    assert genre.defaults["format_id"] in FORMATS


# --- structural music in the graph path (braidio#39) ------------------------


def _script_with_break(script):
    """``script`` with a scene break between its first two beats."""
    from braidio import SceneBreak

    beats = list(script.beats)
    return braidio.Script(
        title=script.title,
        id_slug=script.id_slug,
        beats=[beats[0], SceneBreak(label="act 2"), *beats[1:]],
    )


def test_ingest_writes_scene_breaks_in_order(project, script_and_source):
    """The boundary is a node the episode can order between the beats — it used
    to be refused outright (NotImplementedError, no structural tier)."""
    script, source = script_and_source
    ingested = braidio.transforms.ingest_script(
        project, _script_with_break(script), source=source
    )
    assert [k for k, _ in ingested.ordered] == [
        "narration",
        "scene_break",
        "segment",
        "narration",
    ]
    (brk,) = ingested.scene_breaks
    assert brk.tier == "scene-breaks"
    assert brk.body["label"] == "act 2" and brk.body["marker"] is None
    # No structure was declared, so no production-structure node was written.
    assert ingested.structure is None
    assert _tier_ids(project, "production-structures") == set()


def test_ingest_records_the_structure_decision_with_asset_ids(
    project, script_and_source, tmp_path
):
    sting_asset = tmp_path / "hit.mp3"
    sting_asset.write_bytes(b"STING-ASSET")
    bed_asset = tmp_path / "bed.mp3"
    bed_asset.write_bytes(b"BED-ASSET")

    ingested = braidio.transforms.ingest_script(
        project,
        _script_with_break(script_and_source[0]),
        source=script_and_source[1],
        structure=braidio.MusicStructure(
            sting=braidio.Sting(str(sting_asset)), spotlight_clips=True
        ),
        bed=braidio.MusicBed(str(bed_asset)),
    )
    body = ingested.structure.body
    assert ingested.structure.tier == "production-structures"
    assert body["structure"]["spotlight_clips"] is True
    # The assets are recorded as content-addressed ids, not only as locations.
    assert body["sting_asset_id"] and body["bed_asset_id"]
    assert body["sting_asset_id"] != body["bed_asset_id"]
    assert body["sting_url"].endswith("hit.mp3")
    assert body["sting"]["gain_db"] == braidio.Sting(str(sting_asset)).gain_db
    assert "asset_path" not in body["sting"] and "asset_path" not in body["bed"]


def test_weave_project_places_the_break_between_the_renders(
    project, script_and_source, patched_synthesis, tmp_path
):
    import nw

    sting_asset = tmp_path / "hit.mp3"
    sting_asset.write_bytes(b"STING-ASSET")
    script, source = script_and_source
    episode = braidio.weave_project(
        project,
        _script_with_break(script),
        source=source,
        structure=braidio.MusicStructure(sting=braidio.Sting(str(sting_asset))),
    )
    members = [
        m
        for m in nw.iter_all_annotations(project.root)
        if str(m.id) in episode.body["ordered_member_ids"]
    ]
    by_id = {str(m.id): m.tier for m in members}
    assert [by_id[i] for i in episode.body["ordered_member_ids"]] == [
        "narration-renders",
        "scene-breaks",
        "segment-extractions",
        "narration-renders",
    ]
    # The break's audio was prepared into the project (not skipped).
    (brk,) = nw.annotations_at_tier(project.root, "scene-breaks")
    assert (project.root / "data" / "breaks" / f"{brk.id}.mp3").exists()


def test_structure_change_restales_only_the_episode(
    project, script_and_source, patched_synthesis, tmp_path
):
    """Swap the sting and only the episode is stale — the narration renders and
    the extraction keep their audio."""
    import nw

    sting_asset = tmp_path / "hit.mp3"
    sting_asset.write_bytes(b"STING-ASSET")
    script, source = script_and_source
    braidio.weave_project(
        project,
        _script_with_break(script),
        source=source,
        structure=braidio.MusicStructure(sting=braidio.Sting(str(sting_asset))),
    )
    (structure,) = nw.annotations_at_tier(project.root, "production-structures")
    (episode_id,) = _tier_ids(project, "episode-renders")
    _rewrite_in_place(
        project,
        structure,
        body={**structure.body, "sting_asset_id": "a" * 64},
    )
    stale = {a.id for a in nw.stale_after(project.root, structure.id)}
    assert stale == {episode_id}


def test_profile_change_restales_only_the_episode(
    project, script_and_source, patched_synthesis
):
    """The rights profile is a real graph input, so changing it re-stales the
    episode through ordinary freshness — no special case (braidio#47).

    Read this together with ``test_episode_refuses_members_its_profile_forbids``:
    the stale signal says *this episode no longer matches its inputs*, NOT
    "re-run the weave". Because the filter ran at ingest, only re-ingest can
    honour a changed profile, and re-weaving alone is refused rather than
    allowed to mislabel the old cut. Re-ingest is what ``weave_project`` does
    on a second run — see the re-ingest tests below (braidio#51).
    """
    import nw

    script, source = script_and_source
    braidio.weave_project(
        project, script, source=source, profile=braidio.Profile.PERSONAL
    )
    (profile_node,) = nw.annotations_at_tier(project.root, "render-profiles")
    (episode_id,) = _tier_ids(project, "episode-renders")
    _rewrite_in_place(
        project, profile_node, body={**profile_node.body, "profile": "published"}
    )
    stale = {a.id for a in nw.stale_after(project.root, profile_node.id)}
    assert stale == {episode_id}


def test_episode_refuses_members_its_profile_forbids(
    project, script_and_source, patched_synthesis
):
    """A profile flipped after ingest must not produce a mislabelled episode.

    The filtering happens once, at ingest. Re-staling the episode alone
    therefore *invites* the wrong repair: re-run only ``weave_to_episode`` and
    it would weave the members the OLD profile chose while stamping the NEW
    profile's name on them — a published-labelled episode with an owned-local
    clip in it. The transform verifies its members against the profile it is
    about to claim, and refuses (braidio#47 review).
    """
    import nw

    script, source = script_and_source
    braidio.weave_project(
        project, script, source=source, profile=braidio.Profile.PERSONAL
    )
    (profile_node,) = nw.annotations_at_tier(project.root, "render-profiles")
    episode = nw.annotations_at_tier(project.root, "episode-renders")[-1]
    index = {a.id: a for a in nw.iter_all_annotations(project.root)}
    members = tuple(index[UUID(m)] for m in episode.body["ordered_member_ids"])
    _rewrite_in_place(
        project, profile_node, body={**profile_node.body, "profile": "published"}
    )

    with pytest.raises(braidio.RightsViolation) as ei:
        nw.get_transform(braidio.transforms.EPISODE_TRANSFORM).plan(
            project, nw.TransformInputs(primary=members)
        )
    # names the beat and what to do about it, not just "invalid"
    assert "hook" in str(ei.value) and "re-ingest" in str(ei.value)


def test_no_declared_profile_writes_no_render_profile_node(
    project, script_and_source, patched_synthesis
):
    """The absence is load-bearing: an undeclared profile leaves the graph — and
    so the episode's provenance — exactly as it was before braidio#47, while the
    episode still reports the profile the fast path would have used."""
    import nw

    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)

    assert nw.annotations_at_tier(project.root, "render-profiles") == []
    assert episode.body["profile"] == braidio.DEFAULT_PROFILE.value


def test_weave_project_applies_a_format_and_its_declared_structure(
    project, script_and_source, patched_synthesis
):
    """The reelee-shaped path: hand the genre's Format to the graph driver and
    its declared structure lands in the graph (braidio#39)."""
    import nw

    script, source = script_and_source
    braidio.weave_project(
        project, _script_with_break(script), source=source, fmt=braidio.SOLO_EXPLAINER
    )
    (structure,) = nw.annotations_at_tier(project.root, "production-structures")
    assert structure.body["structure"] == {
        "scene_marker": braidio.SOLO_EXPLAINER.structure.scene_marker,
        "spotlight_clips": braidio.SOLO_EXPLAINER.structure.spotlight_clips,
        "pause_s": braidio.SOLO_EXPLAINER.structure.pause_s,
    }
    assert structure.body["sting_asset_id"] is None  # no asset supplied
    (cfg,) = nw.annotations_at_tier(project.root, "weave-configs")
    # the format's narration voice rides in the config (braidio#115), and so do
    # its delivery's model and settings, which is what the fast path speaks with
    # (braidio#120: the graph used to record the weave's v2 default instead)
    delivery = braidio.SOLO_EXPLAINER.narration_delivery
    expected = braidio.SOLO_EXPLAINER.weave.with_(
        narration_voice=braidio.SOLO_EXPLAINER.narration_voice,
        model_id=delivery.model_id,
        voice_settings=dict(delivery.voice_settings),
    )
    assert cfg.body["config"] == expected.to_dict()


def test_a_format_narrates_with_its_delivery_on_the_graph(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """Fast/graph parity (braidio#120): the model a format's narrator speaks
    with is its ``narration_delivery``'s on both paths."""
    seen = []
    real = braidio.narrate

    def _narrate(text, out, **kw):
        seen.append(kw["model_id"])
        return real(text, out, **kw)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, fmt=braidio.DEEP_DIVE)
    assert seen and set(seen) == {braidio.DEEP_DIVE.narration_delivery.model_id}


def test_a_delivery_without_a_format_voices_the_graph(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#182: ``weave_project(delivery=)`` is the fast path's
    ``delivery=``, by object or by name, with no format and no hand-built
    config."""
    seen = []
    real = braidio.narrate

    def _narrate(text, out, **kw):
        seen.append((kw["model_id"], kw["voice_settings"]))
        return real(text, out, **kw)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, delivery="v3-narrator")
    expected = braidio.DELIVERIES["v3-narrator"]
    assert seen and set(m for m, _ in seen) == {expected.model_id}
    assert all(v == dict(expected.voice_settings) for _, v in seen)


def test_an_unnamed_delivery_resolves_like_the_fast_path(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#191: no format, config or delivery -> ``default_delivery()``, the
    resolution ``render_production`` uses (env, user config, package default)."""
    monkeypatch.setenv("BRAIDIO_DELIVERY", "v3-narrator")
    seen = []
    real = braidio.narrate

    def _narrate(text, out, **kw):
        seen.append((kw["model_id"], kw["voice_settings"]))
        return real(text, out, **kw)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    expected = braidio.default_delivery()
    assert expected.name == "v3-narrator"
    assert seen and all(
        v == dict(expected.voice_settings) and m == expected.model_id for m, v in seen
    )


def test_an_unnamed_delivery_leaves_a_voiced_project_alone(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#191 must not re-bill: the default applies before the first render
    only, and says nothing when the caller named nothing."""
    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, delivery=braidio.V2_TUNED)
    voiced = len(calls)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        braidio.weave_project(project, script, source=source)
    assert len(calls) == voiced


def test_no_fallback_delivery_keeps_the_bare_weave_config(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#191's seam: ``fallback_delivery=None`` is the old behaviour (what
    the MCP graph tools pass), and a later unnamed re-weave of a project voiced
    that way neither warns nor reports a delivery as kept."""
    import warnings

    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, fallback_delivery=None)
    voiced = len(calls)
    assert set(calls) == {braidio.WeaveConfig().model_id}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        again = braidio.weave_project(
            project, script, source=source, fallback_delivery=None, return_receipt=True
        )
    assert len(calls) == voiced and not again.delivery_kept


def test_a_new_delivery_does_not_re_bill_a_voiced_project(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """The delivery is protected exactly as a format's is (braidio#135): it sets
    a project's first render; ``config=`` is how to change a later one."""
    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, delivery=braidio.V2_TUNED)
    voiced = len(calls)
    with pytest.warns(UserWarning, match="was not applied"):
        braidio.weave_project(
            project, script, source=source, delivery=braidio.V3_NARRATOR
        )
    assert len(calls) == voiced
    assert set(calls) == {braidio.V2_TUNED.model_id}


def test_a_named_delivery_kept_off_a_voiced_project_says_so(
    project, script_and_source, patched_synthesis
):
    """braidio#192: the re-bill protection keeps the project's voice; a caller
    who named another delivery is told, not silently ignored."""
    script, source = script_and_source
    first = braidio.weave_project(
        project, script, source=source, delivery=braidio.V2_TUNED, return_receipt=True
    )
    assert not first.delivery_kept
    with pytest.warns(UserWarning, match="was not applied"):
        kept = braidio.weave_project(
            project,
            script,
            source=source,
            delivery=braidio.V3_NARRATOR,
            return_receipt=True,
        )
    assert kept.delivery_kept  # on the receipt, which a long-running host keeps
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")  # the same delivery again: nothing to say
        same = braidio.weave_project(
            project,
            script,
            source=source,
            delivery=braidio.V2_TUNED,
            return_receipt=True,
        )
    assert not same.delivery_kept


def test_an_unknown_delivery_name_is_refused_before_anything_is_written(project):
    import nw

    with pytest.raises(ValueError, match="unknown delivery 'v9'"):
        braidio.weave_project(
            project, braidio.Script(title="t", id_slug="t", beats=[]), delivery="v9"
        )
    assert not nw.annotations_at_tier(project.root, "weave-configs")


def test_a_delivery_applies_over_a_format_and_over_an_explicit_config():
    from braidio.transforms import format_config

    over_fmt = format_config(braidio.DEEP_DIVE, delivery=braidio.V3_NARRATOR)
    assert over_fmt.model_id == braidio.V3_NARRATOR.model_id
    assert over_fmt.crossfade_s == braidio.DEEP_DIVE.weave.crossfade_s  # format's knobs
    cfg = braidio.WeaveConfig(crossfade_s=0.3)
    both = format_config(config=cfg, delivery=braidio.V3_NARRATOR)
    assert (both.crossfade_s, both.model_id) == (0.3, braidio.V3_NARRATOR.model_id)
    assert format_config(config=cfg) is cfg  # unchanged without a delivery
    # an explicit config keeps its own voice over the format's delivery
    mine = braidio.WeaveConfig(model_id="eleven_multilingual_v2")
    assert format_config(braidio.DEEP_DIVE, config=mine).model_id == mine.model_id
    with pytest.raises(TypeError, match="Delivery or its name"):
        format_config(delivery={"model_id": "x"})


def _counting_narrate(monkeypatch):
    """Count synthesis calls over the patched stub (the re-bill measure)."""
    calls = []
    real = braidio.narrate

    def _narrate(text, out, **kw):
        calls.append(kw["model_id"])
        return real(text, out, **kw)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    return calls


def test_an_existing_project_keeps_the_model_it_recorded(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """No surprise re-bill (braidio#135): a project woven before the delivery
    rule keeps its model and settings when re-woven under a format."""
    import nw

    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    legacy = braidio.SOLO_EXPLAINER.weave.with_(
        narration_voice=braidio.SOLO_EXPLAINER.narration_voice
    )  # what the graph recorded before #120
    braidio.weave_project(project, script, source=source, config=legacy)
    synthesized = len(calls)

    braidio.weave_project(project, script, source=source, fmt=braidio.SOLO_EXPLAINER)
    (cfg,) = nw.annotations_at_tier(project.root, "weave-configs")
    assert cfg.body["config"] == legacy.to_dict()
    assert len(calls) == synthesized  # nothing re-synthesized


def test_dropping_and_restoring_the_format_never_re_bills(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """Woven under a format, re-woven without it, then with it again: the
    voice it was synthesized with is kept throughout (#138 review)."""
    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    braidio.weave_project(project, script, source=source, fmt=braidio.DEEP_DIVE)
    first = list(calls)
    assert set(first) == {braidio.DEEP_DIVE.narration_delivery.model_id}
    braidio.weave_project(project, script, source=source)
    braidio.weave_project(project, script, source=source, fmt=braidio.DEEP_DIVE)
    assert calls == first


def test_a_script_saved_before_its_first_weave_still_gets_the_delivery(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """reelee's flow: ingest with the format's bare weave, then weave with the
    format. Nothing was rendered yet, so nothing is kept: the delivery applies."""
    calls = _counting_narrate(monkeypatch)
    script, source = script_and_source
    braidio.transforms.ingest_script(
        project, script, config=braidio.DEEP_DIVE.weave, source=source
    )
    braidio.weave_project(project, script, source=source, fmt=braidio.DEEP_DIVE)
    assert calls and set(calls) == {braidio.DEEP_DIVE.narration_delivery.model_id}


# --- re-ingest: identity, freshness, retry (braidio#49, braidio#51) ------------


def _authoring_identities(project):
    """``{(tier, identity): id}`` over every authoring node — the graph's shape.

    Fails on a doubled identity, which is the #49 corruption itself.
    """
    import nw
    from braidio.transforms._common import AUTHORING_TIERS, node_identity

    out = {}
    for tier in AUTHORING_TIERS:
        for a in nw.annotations_at_tier(project.root, tier):
            key = (tier, node_identity(a))
            assert key not in out, f"doubled {key} node"
            out[key] = a.id
    return out


#: The identities the 3-beat fixture script ingests to, under any profile that
#: keeps the segment (config + narration, segment (source + clip), narration).
_FIXTURE_IDENTITIES = {
    ("weave-configs", "weave-configs"),
    ("narrative-beats", "0000"),
    ("source-media", "0001"),
    ("audio-clips", "0001"),
    ("narrative-beats", "0002"),
}


def test_first_ingest_stamps_every_node_with_its_identity(project, script_and_source):
    """The identity a re-ingest will match by is on the node from day one:
    the singleton tiers by tier, every beat-derived node by ``beat_id`` —
    including the clip and its source-media, which carry it as of #51."""
    script, source = script_and_source
    ing = braidio.transforms.ingest_script(project, script, source=source)

    ids = _authoring_identities(project)
    assert set(ids) == _FIXTURE_IDENTITIES
    assert ids[("weave-configs", "weave-configs")] == ing.config.id
    assert ids[("narrative-beats", "0000")] == ing.narration_beats[0].id
    assert ids[("narrative-beats", "0002")] == ing.narration_beats[1].id
    (clip,) = ing.audio_clips
    assert ids[("audio-clips", "0001")] == clip.id
    assert clip.body["beat_id"] == "0001"
    assert ids[("source-media", "0001")] == UUID(clip.body["source_node_id"])


def test_reingest_of_the_same_script_writes_nothing(project, script_and_source):
    """Idempotence, observed: same ids, same bodies, same timestamps, still one
    of each singleton. A no-op re-ingest must not re-date a node, or
    ``generated_at_time`` stops meaning "a real change" (the property nw's
    entity upsert protects)."""
    import nw

    script, source = script_and_source
    first = braidio.transforms.ingest_script(project, script, source=source)
    before = {a.id: a for a in nw.iter_all_annotations(project.root)}

    second = braidio.transforms.ingest_script(project, script, source=source)

    after = {a.id: a for a in nw.iter_all_annotations(project.root)}
    assert second.config.id == first.config.id
    assert [a.id for _, a in second.ordered] == [a.id for _, a in first.ordered]
    assert set(after) == set(before)
    for aid, ann in before.items():
        assert after[aid].body == ann.body
        assert (
            after[aid].provenance.generated_at_time == ann.provenance.generated_at_time
        )
    assert len(nw.annotations_at_tier(project.root, "weave-configs")) == 1


def test_reingest_with_changed_profile_restales_through_provenance(
    project, script_and_source, patched_synthesis
):
    """The #51 scenario end to end: a second ``weave_project`` on the same
    project with a different profile is *possible*, and correct.

    The render-profile node is replaced under its own id, so the personal
    episode reads stale through its provenance edge; the clip the published
    profile refuses is removed, so its extraction reads stale too
    (``upstream-missing``); and the new episode carries the new profile with
    no extraction among its members — the label is true (braidio#47).
    """
    import nw

    script, source = script_and_source
    personal = braidio.weave_project(
        project, script, source=source, profile=braidio.Profile.PERSONAL
    )
    (profile_before,) = nw.annotations_at_tier(project.root, "render-profiles")
    (clip_before,) = nw.annotations_at_tier(project.root, "audio-clips")
    (extraction_before,) = nw.annotations_at_tier(project.root, "segment-extractions")

    published = braidio.weave_project(
        project, script, source=source, profile=braidio.Profile.PUBLISHED
    )

    # one profile node, same identity, new value — the change is on the edge
    (profile_after,) = nw.annotations_at_tier(project.root, "render-profiles")
    assert profile_after.id == profile_before.id
    assert profile_after.body["profile"] == "published"
    assert profile_after.body["dropped"] == ["hook"]
    stale = {a.id for a in nw.stale_after(project.root, profile_after.id)}
    assert personal.id in stale
    assert published.id not in stale

    # the refused clip is gone, and what derived from it knows
    assert nw.annotations_at_tier(project.root, "audio-clips") == []
    assert nw.annotations_at_tier(project.root, "source-media") == []
    verdicts = {v.annotation.id: v for v in nw.stale_verdicts_all(project.root)}
    assert verdicts[extraction_before.id].is_stale
    assert verdicts[extraction_before.id].reason == nw.freshness.REASON_UPSTREAM_MISSING
    assert verdicts[personal.id].is_stale
    assert not verdicts[published.id].is_stale

    # the new episode is honestly labelled: published, and no extraction in it
    assert published.body["profile"] == "published"
    index = {a.id: a for a in nw.iter_all_annotations(project.root)}
    member_tiers = {index[UUID(m)].tier for m in published.body["ordered_member_ids"]}
    assert member_tiers == {"narration-renders"}
    assert clip_before.id not in index


def test_reingest_with_changed_config_restales_every_render(
    project, script_and_source, patched_synthesis
):
    """The weave-config is replaced in place too, so every render that derived
    from it — voice, narration, extraction, episode — reads stale, while the
    unchanged beats keep their ids (and so their renders' provenance)."""
    import nw

    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    render_tiers = (
        "voice-assignments",
        "narration-renders",
        "segment-extractions",
        "episode-renders",
    )
    renders_before = {tier: _tier_ids(project, tier) for tier in render_tiers}
    beats_before = _tier_ids(project, "narrative-beats") | _tier_ids(
        project, "audio-clips"
    )

    second = braidio.weave_project(
        project, script, source=source, config=braidio.WeaveConfig(crossfade_s=0.5)
    )

    (cfg,) = nw.annotations_at_tier(project.root, "weave-configs")
    assert cfg.body["config"]["crossfade_s"] == 0.5
    stale = {a.id for a in nw.stale_after(project.root, cfg.id)}
    for tier, ids in renders_before.items():
        assert ids <= stale, tier
    assert first.id in stale
    # the beats did not change → same nodes, nothing rewritten
    beats_after = _tier_ids(project, "narrative-beats") | _tier_ids(
        project, "audio-clips"
    )
    assert beats_after == beats_before
    # ...and the RETURNED episode is current: its members were completed
    # against the new config (cache-keyed audio, fresh provenance), so
    # nothing the caller was just handed reads stale (#56 review, nit 2).
    stale_now = {a.id for a in nw.all_stale(project.root)}
    assert second.id not in stale_now
    assert second.id != first.id
    assert not any(UUID(m) in stale_now for m in second.body["ordered_member_ids"])


def test_failed_plan_leaves_the_graph_untouched(project, script_and_source):
    """Validate before mutating (braidio#49): an unresolvable segment fails
    before the first write, so nothing is left behind — not even the config
    node that used to make the project un-ingestable."""
    import nw

    script, _ = script_and_source

    class _Unresolvable:
        def resolve(self, reference):
            return None

    with pytest.raises(ValueError, match="could not resolve"):
        braidio.transforms.ingest_script(project, script, source=_Unresolvable())
    assert list(nw.iter_all_annotations(project.root)) == []


def test_missing_sting_asset_fails_before_the_first_write(project, script_and_source):
    """The door #45 opened (a sting path that does not exist) now fails in the
    plan, while hashing the asset, with the graph still empty."""
    import nw
    from braidio.structure import MusicStructure, Sting

    script, source = script_and_source
    with pytest.raises(FileNotFoundError):
        braidio.transforms.ingest_script(
            project,
            script,
            source=source,
            structure=MusicStructure(sting=Sting(str(project.root / "nope.mp3"))),
        )
    assert list(nw.iter_all_annotations(project.root)) == []


def test_retry_after_an_injected_mid_commit_failure_converges(
    project, script_and_source, monkeypatch
):
    """A crash *during* the commit — after the config node, before the beats —
    is the #49 shape. The write sequence is idempotent, so the retry does not
    double the config: it keeps the node already there and finishes the rest,
    ending in exactly the graph a clean first ingest would have produced."""
    import nw
    from braidio.transforms._common import singleton

    script, source = script_and_source
    real_add = project.graph.add_annotation
    calls = {"n": 0}

    def _flaky(ann):
        calls["n"] += 1
        if calls["n"] == 3:  # config + first beat written; then the crash
            raise RuntimeError("injected: disk full")
        real_add(ann)

    monkeypatch.setattr(project.graph, "add_annotation", _flaky)
    with pytest.raises(RuntimeError, match="injected"):
        braidio.transforms.ingest_script(project, script, source=source)
    half_written = _authoring_identities(project)
    assert ("weave-configs", "weave-configs") in half_written
    assert set(half_written) < _FIXTURE_IDENTITIES
    monkeypatch.setattr(project.graph, "add_annotation", real_add)

    ing = braidio.transforms.ingest_script(project, script, source=source)

    assert len(nw.annotations_at_tier(project.root, "weave-configs")) == 1
    whole = _authoring_identities(project)
    assert set(whole) == _FIXTURE_IDENTITIES
    # what survived the crash kept its id — the retry reconciled, not re-minted
    for key, aid in half_written.items():
        assert whole[key] == aid
    assert singleton(project, "weave-configs").id == ing.config.id


def test_a_doubled_singleton_tier_is_repaired_by_reingest(project, script_and_source):
    """A project already stuck in the pre-#49 state — two weave-config nodes —
    is reconciled by the next ingest: the earliest node (the one existing
    renders derive from) keeps its id, the stray is removed, and the
    ``singleton`` reads that used to raise ``found 2`` work again."""
    import nw
    from lacing.time import RationalTime
    from braidio.transforms._common import singleton

    script, source = script_and_source
    first = braidio.transforms.ingest_script(project, script, source=source)
    stray = first.config.model_copy(
        update={
            "id": UUID(int=1),
            "provenance": first.config.provenance.model_copy(
                update={"generated_at_time": RationalTime.now()}
            ),
        }
    )
    project.graph.add_annotation(stray)
    with pytest.raises(ValueError, match="found 2.*re-running"):
        singleton(project, "weave-configs")

    again = braidio.transforms.ingest_script(project, script, source=source)

    assert again.config.id == first.config.id
    assert singleton(project, "weave-configs").id == first.config.id
    assert len(nw.annotations_at_tier(project.root, "weave-configs")) == 1


def test_legacy_clip_without_identity_is_rewritten_once(
    project, script_and_source, patched_synthesis
):
    """A clip written before ``beat_id`` existed has no identity: a re-ingest
    cannot claim it, so it is removed and rewritten — the one-time cost of
    upgrading a pre-#51 project, and never a doubled tier. The weave after it
    must then succeed: the extraction's cache-keyed audio is adopted onto a
    node derived from the NEW clip, never the old node whose parents are gone
    (the crash the #56 review reproduced)."""
    import nw

    script, source = script_and_source
    ing = braidio.transforms.ingest_script(project, script, source=source)
    (clip,) = ing.audio_clips
    legacy_body = {k: v for k, v in clip.body.items() if k != "beat_id"}
    _rewrite_in_place(project, clip, body=legacy_body)

    again = braidio.transforms.ingest_script(project, script, source=source)

    (new_clip,) = nw.annotations_at_tier(project.root, "audio-clips")
    assert new_clip.id != clip.id
    assert new_clip.body["beat_id"] == "0001"
    assert again.audio_clips[0].id == new_clip.id

    episode = braidio.weave_project(project, script, source=source)
    _assert_episode_current(project, episode, expect_clip=new_clip.id)


def _assert_episode_current(project, episode, *, expect_clip):
    """``episode`` is fresh, and its one extraction member derives from
    ``expect_clip`` — the clip the CURRENT ingest wrote."""
    import nw

    index = {a.id: a for a in nw.iter_all_annotations(project.root)}
    stale = {a.id for a in nw.all_stale(project.root)}
    assert episode.id not in stale
    members = [index[UUID(m)] for m in episode.body["ordered_member_ids"]]
    assert not any(m.id in stale for m in members)
    (extraction,) = [m for m in members if m.tier == "segment-extractions"]
    assert expect_clip in extraction.provenance.was_derived_from


def _ingest_as_written_by_0_0_34(project, script, source):
    """Write the authoring layer the way braidio 0.0.34 (commit 06affa5) did.

    The shape that build persisted, reproduced literally rather than by
    calling that code: config node first, one fresh uuid per node, and
    ``source-media`` / ``audio-clip`` bodies WITHOUT ``beat_id`` (the field
    arrived in #56). Every guest project on the hosted connector written
    before #56 has exactly this shape, so this is the fixture the upgrade
    path is tested against. Returns the nodes in the order the old
    ``weave_project`` drove them.
    """
    import uuid

    from lacing import Annotation, MediaRef, TimeInterval
    from braidio.bodies import (
        AUDIO_CLIP_V1,
        NARRATIVE_BEAT_V1,
        SOURCE_MEDIA_V1,
        WEAVE_CONFIG_V1,
    )
    from braidio.transforms._common import node_ref
    from braidio.transforms._ingest import _authored_provenance

    def _write(tier, body, uri, reference=None):
        ann = Annotation(
            id=uuid.uuid4(),
            tier=tier,
            reference=reference if reference is not None else node_ref(tier),
            body=body,
            body_schema_uri=uri,
            provenance=_authored_provenance(),
        )
        project.graph.add_annotation(ann)
        return ann

    _write(
        "weave-configs", {"config": braidio.WeaveConfig().to_dict()}, WEAVE_CONFIG_V1
    )
    ordered = []
    for i, beat in enumerate(script.beats):
        if isinstance(beat, braidio.Narration):
            ann = _write(
                "narrative-beats",
                {
                    "beat_id": f"{i:04d}",
                    "text": beat.text,
                    "style": beat.style,
                    "draws_on": [],
                    "plays_clip": None,
                },
                NARRATIVE_BEAT_V1,
            )
            ordered.append(("narration", ann))
        else:
            resolved = source.resolve(beat.reference)
            label = beat.label or beat.reference
            src = _write(
                "source-media",
                {
                    "label": label,
                    "asset_id": str(resolved.asset_path),
                    "rights": beat.rights,
                },
                SOURCE_MEDIA_V1,
            )
            clip = _write(
                "audio-clips",
                {
                    "source_node_id": str(src.id),
                    "label": label,
                    "rights": beat.rights,
                    "gain_db": None,
                    "fade": None,
                    "spotlight": beat.spotlight,
                },
                AUDIO_CLIP_V1,
                reference=MediaRef(
                    asset_id=str(resolved.asset_path),
                    interval=TimeInterval.from_seconds(
                        resolved.start_s, resolved.end_s, rate=1000
                    ),
                ),
            )
            ordered.append(("segment", clip))
    return ordered


def test_reweave_of_a_project_written_by_the_previous_build(
    project, script_and_source, patched_synthesis
):
    """The connector's real upgrade path: a project written and woven by
    0.0.34 is re-woven by this build. Ingest rewrites the identity-less clip,
    and the weave must complete — the old extraction's audio is adopted onto
    a node derived from the new clip instead of the old node (whose parents
    no longer exist) being handed to the episode."""
    import nw
    from braidio.transforms import _run

    script, source = script_and_source
    legacy = _ingest_as_written_by_0_0_34(project, script, source)
    # the 0.0.34 weave: the same transforms, driven the way that build did
    voice = nw.get_transform(braidio.transforms.VOICE_ASSIGNMENT_TRANSFORM)
    narration = nw.get_transform(braidio.transforms.NARRATION_RENDER_TRANSFORM)
    segment = nw.get_transform(braidio.transforms.SEGMENT_EXTRACTION_TRANSFORM)
    episode_t = nw.get_transform(braidio.transforms.EPISODE_TRANSFORM)
    members = []
    for kind, auth in legacy:
        if kind == "narration":
            _run(voice, project, auth)
            members.append(_run(narration, project, auth))
        else:
            members.append(_run(segment, project, auth))
    old_episode = _run(episode_t, project, *members)
    (old_clip,) = nw.annotations_at_tier(project.root, "audio-clips")
    assert "beat_id" not in old_clip.body  # the pre-#56 shape, as intended

    episode = braidio.weave_project(project, script, source=source)

    (new_clip,) = nw.annotations_at_tier(project.root, "audio-clips")
    assert new_clip.id != old_clip.id
    assert episode.id != old_episode.id
    _assert_episode_current(project, episode, expect_clip=new_clip.id)
    # the audio was not re-cut: the extraction member carries the old artifact
    index = {a.id: a for a in nw.iter_all_annotations(project.root)}
    (old_extraction,) = [
        m
        for m in (index[UUID(x)] for x in old_episode.body["ordered_member_ids"])
        if m.tier == "segment-extractions"
    ]
    (new_extraction,) = [
        m
        for m in (index[UUID(x)] for x in episode.body["ordered_member_ids"])
        if m.tier == "segment-extractions"
    ]
    assert new_extraction.body["artifact_id"] == old_extraction.body["artifact_id"]


def test_a_noop_reweave_adds_no_nodes_and_returns_the_same_episode(
    project, script_and_source, patched_synthesis
):
    """Ingest is idempotent, and so is the weave: a second ``weave_project``
    with nothing changed reuses every voice-assignment, render and the
    episode itself (same parents, same planned value, verified fresh) rather
    than appending a new set each run (#56 review, nit 3)."""
    import nw

    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    before = {a.id for a in nw.iter_all_annotations(project.root)}

    second = braidio.weave_project(project, script, source=source)

    assert second.id == first.id
    assert {a.id for a in nw.iter_all_annotations(project.root)} == before


# --- artifact-tier lineage, by declaration (nw#55) ------------------------------


def _weave_with_sting_and_bed(project, script_and_source, tmp_path):
    sting_asset = tmp_path / "hit.mp3"
    sting_asset.write_bytes(b"STING-ASSET")
    bed_asset = tmp_path / "bed.mp3"
    bed_asset.write_bytes(b"BED-ASSET")
    script, source = script_and_source
    return braidio.weave_project(
        project,
        _script_with_break(script),
        source=source,
        structure=braidio.MusicStructure(sting=braidio.Sting(str(sting_asset))),
        bed=braidio.MusicBed(str(bed_asset)),
    )


def test_the_episode_derives_from_the_sting_and_bed_bytes(
    project, script_and_source, patched_synthesis, tmp_path
):
    """The declared ids land in the episode's provenance and it still reads fresh."""
    import nw

    episode = _weave_with_sting_and_bed(project, script_and_source, tmp_path)
    (structure,) = nw.annotations_at_tier(project.root, "production-structures")
    parents = episode.provenance.was_derived_from

    assert structure.body["sting_asset_id"] in parents
    assert structure.body["bed_asset_id"] in parents
    assert structure.id in parents
    verdicts = {v.annotation.id: v for v in nw.stale_verdicts_all(project.root)}
    assert not verdicts[episode.id].is_stale, verdicts[episode.id]


def test_source_media_paths_are_not_declared_as_asset_ids(
    project, script_and_source, patched_synthesis, tmp_path
):
    """``source-media/v1.asset_id`` is a filesystem path: declaring it would make
    every segment extraction raise at plan time. No extraction names an asset."""
    import nw
    from nw.transforms import asset_refs_of

    from braidio.bodies import SOURCE_MEDIA_V1
    from braidio.transforms._asset_refs import ASSET_REF_FIELDS

    _weave_with_sting_and_bed(project, script_and_source, tmp_path)
    assert SOURCE_MEDIA_V1 not in ASSET_REF_FIELDS
    for media in (
        a
        for a in nw.iter_all_annotations(project.root)
        if a.body_schema_uri == SOURCE_MEDIA_V1
    ):
        assert asset_refs_of(media) == ()
    for extraction in nw.annotations_at_tier(project.root, "segment-extractions"):
        assert all(isinstance(p, UUID) for p in extraction.provenance.was_derived_from)


def test_an_episode_woven_before_the_declaration_is_reused_not_re_rendered(
    project, script_and_source, patched_synthesis, tmp_path
):
    """``fresh_equivalent`` compares annotation parents only. A whole-list compare
    never matches a node written before the declaration (it names no assets), so
    the first re-weave after upgrading would add a second episode-render."""
    import nw
    from nw.transforms import register_asset_refs

    from braidio.bodies import PRODUCTION_STRUCTURE_V1
    from braidio.transforms._asset_refs import declare_asset_refs

    register_asset_refs(PRODUCTION_STRUCTURE_V1, lambda body: ())  # "declares nothing"
    try:
        before = _weave_with_sting_and_bed(project, script_and_source, tmp_path)
    finally:
        declare_asset_refs()
    assert all(isinstance(p, UUID) for p in before.provenance.was_derived_from)

    after = _weave_with_sting_and_bed(project, script_and_source, tmp_path)

    assert after.id == before.id
    assert [a.id for a in nw.annotations_at_tier(project.root, "episode-renders")] == [
        before.id
    ]


# --- genre_status: the commentary status a host's project_status serves (braidio#125)


def test_genre_status_follows_the_project_from_empty_to_woven(
    project, script_and_source, patched_synthesis
):
    import nw

    from braidio.project import NEXT_STEP_DONE, NEXT_STEP_SAVE_SCRIPT, NEXT_STEP_WEAVE

    def op(status):
        return status["next_step"]["op"], status["next_step"]["why"]

    fresh = project.genre_status()
    assert fresh["episode_count"] == 0 and fresh["latest_episode"] is None
    assert op(fresh) == NEXT_STEP_SAVE_SCRIPT
    assert fresh["narration_beats"] == fresh["clips"] == 0

    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    saved = project.genre_status()
    assert (saved["narration_beats"], saved["clips"]) == (2, 1)
    assert op(saved) == NEXT_STEP_WEAVE

    first = braidio.weave_project(project, script, source=source)
    changed = braidio.Script(
        title=script.title,
        id_slug=script.id_slug,
        beats=[*script.beats[:2], braidio.Narration(text="A different ending.")],
    )
    second = braidio.weave_project(project, changed, source=source)
    # an in-place rewrite moves the older episode to the end of the store's
    # order: "latest" must come from generation time, not from that order
    with nw.open_project_stores(project.root) as stores:
        for store in stores:
            if store.remove(first.id) is not None:
                break
    project.graph.add_annotation(first)  # same node, same generation time
    woven = project.genre_status()
    # a re-weave adds an episode: the status counts them and names the newest
    assert woven["episode_count"] == 2
    assert woven["latest_episode"] == {
        "episode_id": str(second.id),
        "profile": "personal",
        "duration_s": 2.0,
    }
    assert op(woven) == NEXT_STEP_DONE
    # what a host serves: nw's guard passes it through unchanged (JSON, small,
    # and no string naming the project root — the episode's file:// url is left out)
    assert nw.genre_status_of(project) == woven
    assert str(project.root) not in repr(woven)


# --- the weave reads takes by content, not by recorded path (braidio#86) ---------


def test_a_reweave_reads_the_takes_by_artifact_id_when_their_urls_point_nowhere(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """The server case for an imported project: every take's recorded url is
    the importing machine's path, so the weave must find each take through the
    delivery catalog, keyed by the ``artifact_id`` the graph already records,
    exactly as the stills do (braidio#89/#90)."""
    import shutil

    import nw

    from braidio.importing._catalog import CatalogReport, register_artifact
    from braidio.transforms._common import url_to_path

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)

    takes = [
        a
        for tier in ("narration-renders", "segment-extractions")
        for a in nw.annotations_at_tier(project.root, tier)
    ]
    for take in takes:
        original = url_to_path(take.body["url"])
        inside = project.root / "media" / original.name
        inside.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, inside)
        register_artifact(
            project.root,
            inside,
            artifact_id=take.body["artifact_id"],
            kind="audio",
            generated_at="2026-11-02T00:00:00Z",
            report=CatalogReport(),
        )
        original.unlink()
        _rewrite_in_place(
            project,
            take,
            body={
                **take.body,
                "url": f"file:///Users/someone-else/gone/{original.name}",
            },
        )

    woven = []

    def _capture(items, out, **kw):
        woven.extend(items)
        Path(out).write_bytes(b"EPISODE")
        return Path(out)

    monkeypatch.setattr(braidio, "weave_timeline", _capture)
    braidio.weave_project(project, script, source=source)

    assert len(woven) == len(takes)
    assert all(Path(item.path).exists() for item in woven)
    assert not any("someone-else" in item.path for item in woven)


def test_the_sting_and_bed_are_read_by_asset_id_when_their_urls_point_nowhere(
    project, script_and_source, patched_synthesis, tmp_path
):
    """Same rule for the production-structure assets: ``*_asset_id`` first."""
    import nw

    from braidio.importing._catalog import CatalogReport, register_artifact
    from braidio.transforms._episode import _structure_and_bed

    _weave_with_sting_and_bed(project, script_and_source, tmp_path)
    (node,) = nw.annotations_at_tier(project.root, "production-structures")
    body = dict(node.body)
    for asset, name in (("sting", "hit.mp3"), ("bed", "bed.mp3")):
        inside = project.root / "media" / name
        inside.parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).rename(inside)
        register_artifact(
            project.root,
            inside,
            artifact_id=body[f"{asset}_asset_id"],
            kind="audio",
            generated_at="2026-11-02T00:00:00Z",
            report=CatalogReport(),
        )
        body[f"{asset}_url"] = f"file:///Users/someone-else/gone/{name}"

    structure, bed = _structure_and_bed(
        project.root, node.model_copy(update={"body": body})
    )

    assert Path(structure.sting.asset_path).read_bytes() == b"STING-ASSET"
    assert Path(bed.asset_path).read_bytes() == b"BED-ASSET"


def test_a_reconstructed_timeline_probes_the_takes_found_in_the_catalog(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """``episode_timeline`` on a row with no persisted timeline probes each
    take where ``media_path`` finds it, not at its recorded url."""
    import nw

    from braidio.importing._catalog import CatalogReport, register_artifact
    from braidio.transforms import episode_timeline
    from braidio.transforms._common import url_to_path

    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)
    narration = nw.annotations_at_tier(project.root, "narration-renders")[0]
    original = url_to_path(narration.body["url"])
    inside = project.root / "media" / original.name
    inside.parent.mkdir(parents=True, exist_ok=True)
    original.rename(inside)
    register_artifact(
        project.root,
        inside,
        artifact_id=narration.body["artifact_id"],
        kind="audio",
        generated_at="2026-11-02T00:00:00Z",
        report=CatalogReport(),
    )
    probed = []
    monkeypatch.setattr(braidio, "duration_s", lambda p: probed.append(p) or 2.0)

    stripped = {k: v for k, v in episode.body.items() if k != "timeline"}
    episode_timeline(project, episode.model_copy(update={"body": stripped}))

    assert any(Path(p).parent.name == "blobs" for p in probed), probed


def test_a_missing_bed_does_not_fail_a_read_that_never_plays_it(
    project, script_and_source, patched_synthesis, tmp_path
):
    """Found nowhere, the sting and bed keep their recorded location unchecked:
    only the caller that plays them fails (a timeline read never does)."""
    import nw

    from braidio.transforms._common import url_to_path
    from braidio.transforms._episode import _structure_and_bed

    _weave_with_sting_and_bed(project, script_and_source, tmp_path)
    (node,) = nw.annotations_at_tier(project.root, "production-structures")
    (tmp_path / "bed.mp3").unlink()
    (tmp_path / "hit.mp3").unlink()
    # ingest registers both in the project's catalog (braidio#152); a project from
    # before that (or one whose catalog lost them) has them nowhere
    from nw.media_catalog import HostArtifactCatalog

    catalog = HostArtifactCatalog(project.root)
    for asset in ("bed", "sting"):
        catalog.blob_path(node.body[f"{asset}_asset_id"]).unlink()

    structure, bed = _structure_and_bed(project.root, node)

    assert Path(bed.asset_path) == url_to_path(node.body["bed_url"])
    assert Path(structure.sting.asset_path) == url_to_path(node.body["sting_url"])


# --- what a weave spent (braidio#147) --------------------------------------------


def test_the_receipt_reports_synthesis_once_and_a_reuse_as_savings(
    project, script_and_source, patched_synthesis
):
    """The first weave synthesizes both narration beats; a re-run with nothing
    changed reuses them, so a host bills it ``0.0`` and sees the avoided spend."""
    from braidio.cost import tts_cost_usd
    from braidio.tts import DEFAULT_MODEL_ID

    script, source = script_and_source
    spoken = [b.text for b in script.beats if isinstance(b, braidio.Narration)]
    synthesis = sum(tts_cost_usd(t, model_id=DEFAULT_MODEL_ID) for t in spoken)

    first = braidio.weave_project(project, script, source=source, return_receipt=True)
    again = braidio.weave_project(project, script, source=source, return_receipt=True)

    assert isinstance(first, braidio.WeaveReceipt)
    assert first.cost_usd_actual == pytest.approx(synthesis) and synthesis > 0
    assert first.cache_hit_savings_usd == 0.0
    assert again.episode.id == first.episode.id
    assert again.cost_usd_actual == 0.0
    assert again.cache_hit_savings_usd == pytest.approx(synthesis)
    assert not first.has_unknown_costs and not again.has_unknown_costs


def test_an_unpriced_rate_makes_the_receipt_a_lower_bound(
    project, script_and_source, patched_synthesis, monkeypatch
):
    from braidio.cost import RATE_ENV_VAR

    monkeypatch.setenv(RATE_ENV_VAR, "none")
    script, source = script_and_source
    receipt = braidio.weave_project(project, script, source=source, return_receipt=True)
    assert receipt.has_unknown_costs


def test_the_receipt_totals_with_nws_rule():
    """``WeaveReceipt.of`` totals with ``nw.transforms.total_cost`` (braidio#179):
    the same three fields, and a non-finite total reads as unknown, which a
    plain ``sum`` reported as a known (infinite) spend."""
    from types import SimpleNamespace

    def _result(cost, saved=0.0, unknown=False):
        return SimpleNamespace(
            cost_usd_actual=cost, cache_hit_savings_usd=saved, has_unknown_costs=unknown
        )

    receipt = braidio.WeaveReceipt.of(None, [_result(0.25), _result(0.0, 0.5)])
    assert (receipt.cost_usd_actual, receipt.cache_hit_savings_usd) == (0.25, 0.5)
    assert not receipt.has_unknown_costs
    assert braidio.WeaveReceipt.of(None, [_result(float("inf"))]).has_unknown_costs
    assert braidio.WeaveReceipt.of(None, [_result(float("nan"))]).has_unknown_costs
    assert braidio.WeaveReceipt.of(None, [_result(0.0, float("inf"))]).has_unknown_costs
    assert braidio.WeaveReceipt.of(None, [_result(0.25)], failed=True).has_unknown_costs


def test_without_the_flag_the_episode_is_returned_as_before(
    project, script_and_source, patched_synthesis
):
    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)
    assert episode.tier == "episode-renders"


def test_a_failed_weave_carries_what_it_spent_on_its_exception(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """The first narration beat is synthesized (and billed), the second raises:
    the error is re-raised unchanged, with the partial spend attached and the
    total marked a lower bound (the failed stage may have billed too)."""
    from braidio.cost import tts_cost_usd
    from braidio.tts import DEFAULT_MODEL_ID

    script, source = script_and_source
    first_line = script.beats[0].text
    calls = []

    def _narrate(text, out, *, return_cache_status=False, **kw):
        calls.append(text)
        if len(calls) > 1:
            raise RuntimeError("synthesis failed")
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"TTS")
        return (Path(out), False) if return_cache_status else Path(out)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    with pytest.raises(RuntimeError, match="synthesis failed") as caught:
        braidio.weave_project(project, script, source=source)

    receipt = caught.value.weave_receipt
    assert receipt.episode is None
    assert receipt.cost_usd_actual == pytest.approx(
        tts_cost_usd(first_line, model_id=DEFAULT_MODEL_ID)
    )
    assert receipt.has_unknown_costs


def test_a_reweave_after_an_edit_and_its_revert_settles(
    project, script_and_source, patched_synthesis
):
    """braidio#169: edit beat 0, re-weave, revert it, re-weave: a further
    re-weave with nothing changed is a no-op, like any other."""
    import dataclasses

    import nw

    script, source = script_and_source
    edited = dataclasses.replace(
        script, beats=[braidio.Narration(text="Edited opening."), *script.beats[1:]]
    )
    braidio.weave_project(project, script, source=source)
    braidio.weave_project(project, edited, source=source)
    reverted = braidio.weave_project(project, script, source=source)
    before = {a.id for a in nw.iter_all_annotations(project.root)}

    again = braidio.weave_project(project, script, source=source)

    assert again.id == reverted.id
    assert {a.id for a in nw.iter_all_annotations(project.root)} == before


def test_a_revert_reuses_the_original_take_without_synthesis(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """The reverted text's original take is fresh again: reverting re-weaves
    over it rather than synthesizing (or adopting) a new one."""
    import dataclasses

    script, source = script_and_source
    edited = dataclasses.replace(
        script, beats=[braidio.Narration(text="Edited opening."), *script.beats[1:]]
    )
    first = braidio.weave_project(project, script, source=source)
    braidio.weave_project(project, edited, source=source)
    spoken = []
    real = braidio.narrate
    monkeypatch.setattr(
        braidio, "narrate", lambda t, o, **kw: spoken.append(t) or real(t, o, **kw)
    )
    reverted = braidio.weave_project(project, script, source=source)
    assert spoken == []
    assert reverted.body["ordered_member_ids"][0] == first.body["ordered_member_ids"][0]


@pytest.fixture
def legacy_env_voice(monkeypatch):
    """A project from before braidio#172: its environment voice was never recorded
    in the weave-config, so an env flip still flips its voice (braidio#169)."""
    import braidio.transforms as _t

    monkeypatch.setattr(_t, "_with_env_voice", lambda config: config)


def test_a_voice_flip_and_back_weaves_in_the_voice_the_voice_stage_chose(
    legacy_env_voice, project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#169: the default voice comes from the environment, which no
    node records, so after A→B→A both voice-assignments are FRESH. The
    narration must use the one the voice stage chose — not merely the most
    recent fresh one (that is B), nor the oldest (wrong again on →B)."""
    script, source = script_and_source
    voice_of_take = {}  # the synthesized file's stem (its render's id) → voice
    stub = braidio.narrate

    def spy(text, out, **kw):
        voice_of_take[Path(out).stem] = kw.get("voice_id")
        return stub(text, out, **kw)

    monkeypatch.setattr(braidio, "narrate", spy)

    def voices(voice):
        """The voice of EVERY narration take in the mix (a clip has none)."""
        monkeypatch.setenv("BRAIDIO_TTS_VOICE", voice)
        episode = braidio.weave_project(project, script, source=source)
        members = [str(m) for m in episode.body["ordered_member_ids"]]
        return {voice_of_take[m] for m in members if m in voice_of_take}

    assert voices("voiceA") == {"voiceA"}
    assert voices("voiceB") == {"voiceB"}
    assert voices("voiceA") == {"voiceA"}  # not the most recent fresh
    assert voices("voiceB") == {"voiceB"}  # not the oldest fresh


def test_genre_status_names_the_episode_a_revert_returned(
    project, script_and_source, patched_synthesis
):
    """After weave → edit → revert, the revert returns the ORIGINAL episode,
    older than the edited cut: the status's current episode is that one, not
    the newest by generation time (braidio#169)."""
    import dataclasses

    script, source = script_and_source
    edited = dataclasses.replace(
        script, beats=[braidio.Narration(text="Edited opening."), *script.beats[1:]]
    )
    first = braidio.weave_project(project, script, source=source)
    cut = braidio.weave_project(project, edited, source=source)
    reverted = braidio.weave_project(project, script, source=source)

    assert reverted.id == first.id and project.episodes()[-1].id == cut.id
    assert project.current_episode().id == first.id
    status = project.genre_status()
    assert status["episode_count"] == 2
    assert status["latest_episode"]["episode_id"] == str(first.id)


# --- replace one narration take, then re-weave (braidio#86) ----------------------
#
# A recording is a take-override authoring node, never an edited render: the
# narration transform reads it at plan time and completes an ``upload:``-keyed
# render from it. The review that shaped this (PR #168) probed the in-place
# design and refuted it; its probes are P1-P3 / M1 / M2 below.

_RECORDING_STEM = "my_take"
_RECORDING_S = 5.0
_SYNTH_S = 2.0


def _record(tmp_path, name=f"{_RECORDING_STEM}.wav", data=b"A PERSON SAYING IT"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


@pytest.fixture
def take_durations(monkeypatch, patched_synthesis):
    """A person's recording (and its copy under ``data/takes``) is 5 s; every
    other part 2 s. After ``patched_synthesis``, whose 2 s probe it overrides."""

    def probe(p):
        p = Path(p)
        is_recording = p.name.startswith(_RECORDING_STEM) or "takes" in p.parts
        return _RECORDING_S if is_recording else _SYNTH_S

    monkeypatch.setattr(braidio, "duration_s", probe)


@pytest.fixture
def spoken(monkeypatch, patched_synthesis):
    """The texts ``narrate`` is asked to synthesize, from here on."""
    said = []
    real_narrate = braidio.narrate
    monkeypatch.setattr(
        braidio,
        "narrate",
        lambda text, out, **kw: said.append(text) or real_narrate(text, out, **kw),
    )
    return said


def _members(episode):
    return [str(m) for m in episode.body["ordered_member_ids"]]


def _render(project, render_id):
    return next(
        a
        for a in _tier_nodes(project, "narration-renders")
        if str(a.id) == str(render_id)
    )


def _project_files(project):
    return {
        (str(p), p.stat().st_size) for p in Path(project.root).rglob("*") if p.is_file()
    }


def test_preview_take_says_what_moves_and_writes_nothing(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    import nw

    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)
    before = {a.id for a in nw.iter_all_annotations(project.root)}
    files_before = _project_files(project)

    preview = braidio.transforms.preview_take(project, 0, _record(tmp_path))

    members = _members(episode)
    assert preview.render_id == members[0]
    assert preview.episode_id == str(episode.id)
    assert preview.shifted_member_ids == tuple(members[1:])
    assert (preview.old_duration_s, preview.new_duration_s) == (_SYNTH_S, _RECORDING_S)
    assert preview.delta_s == _RECORDING_S - _SYNTH_S
    assert {a.id for a in nw.iter_all_annotations(project.root)} == before
    assert _project_files(project) == files_before  # no node, and no file either


def test_replace_take_writes_one_override_and_edits_no_render(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    from braidio.transforms._common import url_to_path
    from braidio.transforms._takes import text_digest

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    renders_before = {a.id: a.body for a in _tier_nodes(project, "narration-renders")}

    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))

    assert override.tier == braidio.transforms.TIER_TAKE_OVERRIDE
    assert override.body["beat_id"] == "0000"
    assert override.body["duration_s"] == _RECORDING_S
    assert override.body["text_digest"] == text_digest(script.beats[0].text)
    stored = url_to_path(override.body["url"])
    assert stored.parent == Path(project.root, "data", "takes").resolve()
    assert stored.name == f"{override.body['artifact_id']}.wav"  # named by content
    assert stored.read_bytes() == b"A PERSON SAYING IT"
    assert override.provenance.was_generated_by == "braidio:replace_take"
    assert {
        a.id: a.body for a in _tier_nodes(project, "narration-renders")
    } == renders_before


def test_a_replaced_take_is_heard_on_reweave_with_no_synthesis(
    project, script_and_source, take_durations, spoken, tmp_path, monkeypatch
):
    """The re-weave plans an ``upload:`` render from the override: no narrate
    call, $0, the episode re-woven over the recording; the TTS take stays as
    history, and the override survives the script's re-ingest untouched."""
    from braidio.transforms._common import annotation_parents, url_to_path

    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    old_take = _members(first)[0]
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    spoken.clear()

    woven = []
    monkeypatch.setattr(
        braidio,
        "weave_timeline",
        lambda items, out, **kw: woven.extend(items) or _write_bytes(out),
    )
    receipt = braidio.weave_project(project, script, source=source, return_receipt=True)

    assert spoken == []  # nothing re-synthesized
    assert receipt.cost_usd_actual == 0.0
    assert not receipt.has_unknown_costs
    assert receipt.episode.id != first.id  # the mix was re-woven
    heard = _render(project, _members(receipt.episode)[0])
    assert str(heard.id) != old_take  # a different render now, not an edited one
    assert heard.body["source"] == "upload"
    assert heard.body["cache_key"] == f"upload:{override.body['artifact_id']}"
    assert heard.body["duration_s"] == _RECORDING_S
    # a recording is a known zero to any host that prices the skeleton (braidio#281)
    import nw

    assert nw.get_transform("narration_render.tts").quote((heard,)) == 0.0
    assert override.id in annotation_parents(heard)
    assert override.body["artifact_id"] in heard.provenance.was_derived_from
    assert Path(woven[0].path) == url_to_path(override.body["url"])
    assert _render(project, old_take).body["source"] == "tts"  # history, intact
    assert [a.id for a in _tier_nodes(project, "take-overrides")] == [override.id]
    # and the weave is idempotent over it
    assert braidio.weave_project(project, script, source=source).id == (
        receipt.episode.id
    )


def test_a_second_replace_rewrites_the_one_override_under_its_id(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    first = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    again = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    assert again == first  # the same recording: not rewritten, not re-dated

    other = _record(tmp_path, f"{_RECORDING_STEM}2.mp3", b"SAID AGAIN, BETTER")
    second = braidio.transforms.replace_take(project, "0000", other)

    assert second.id == first.id
    assert second.body["artifact_id"] != first.body["artifact_id"]
    assert [a.id for a in _tier_nodes(project, "take-overrides")] == [first.id]
    episode = braidio.weave_project(project, script, source=source)
    heard = _render(project, _members(episode)[0])
    assert heard.body["artifact_id"] == second.body["artifact_id"]


def test_the_take_replaced_is_the_one_the_mix_plays_not_the_newest_in_history(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    """Review P1: the newest render derived from a beat need not be the one the
    mix plays. Here the mix plays the first TTS take again (fresh, reused after
    a restore) while the newest render of the beat is the upload's; the
    preview compares against the take heard, and the next upload is heard."""
    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    braidio.transforms.replace_take(project, 0, _record(tmp_path))
    uploaded = braidio.weave_project(project, script, source=source)
    braidio.transforms.restore_take(project, 0)
    restored = braidio.weave_project(project, script, source=source)
    assert _members(restored)[0] == _members(first)[0]
    newest = _tier_nodes(project, "narration-renders")[-1]
    assert str(newest.id) == _members(uploaded)[0] != _members(restored)[0]

    other = _record(tmp_path, f"{_RECORDING_STEM}2.wav", b"SAID AGAIN")
    preview = braidio.transforms.preview_take(project, 0, other)
    assert preview.render_id == _members(restored)[0]
    assert preview.episode_id == str(restored.id)
    assert preview.old_duration_s == _SYNTH_S  # the TTS take heard, not the upload

    braidio.transforms.replace_take(project, 0, other)
    episode = braidio.weave_project(project, script, source=source)
    assert _render(project, _members(episode)[0]).body["source"] == "upload"


def test_a_config_round_trip_keeps_the_upload(
    project, script_and_source, take_durations, spoken, tmp_path
):
    """Review P2: an older TTS render with the beat's key must never displace
    the recording — the upload render's key depends on the recording alone."""
    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    braidio.weave_project(
        project, script, source=source, config=braidio.WeaveConfig(crossfade_s=0.5)
    )
    braidio.transforms.replace_take(project, 0, _record(tmp_path))
    spoken.clear()
    for crossfade in (0.7, 0.0):
        episode = braidio.weave_project(
            project,
            script,
            source=source,
            config=braidio.WeaveConfig(crossfade_s=crossfade),
        )
        assert _render(project, _members(episode)[0]).body["source"] == "upload"
    assert script.beats[0].text not in spoken


def test_another_beat_with_the_same_words_never_gets_the_recording(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    """Review P3: a render cache keyed on the text would hand the person's
    recording to every beat that says the same thing."""
    import dataclasses

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    more = dataclasses.replace(
        script, beats=[*script.beats, braidio.Narration(text=script.beats[0].text)]
    )
    episode = braidio.weave_project(project, more, source=source)

    first, last = (
        _render(project, m) for m in (_members(episode)[0], _members(episode)[-1])
    )
    assert first.body["source"] == "upload"
    assert last.body["source"] == "tts"
    assert last.body["artifact_id"] != override.body["artifact_id"]
    # the structural reason: the upload render's key can never be the words'
    # key, so no render cache scan can match it, whichever node it returns
    assert first.body["cache_key"] != last.body["cache_key"]


def test_editing_the_words_drops_the_recording_and_restoring_them_brings_it_back(
    project, script_and_source, take_durations, spoken, tmp_path
):
    import dataclasses

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    edited = dataclasses.replace(
        script, beats=[braidio.Narration(text="A new opening."), *script.beats[1:]]
    )
    spoken.clear()

    episode = braidio.weave_project(project, edited, source=source)
    assert _render(project, _members(episode)[0]).body["source"] == "tts"
    assert spoken == ["A new opening."]  # synthesized again: the person never said it
    assert [a.id for a in _tier_nodes(project, "take-overrides")] == [override.id]

    episode = braidio.weave_project(project, script, source=source)
    assert _render(project, _members(episode)[0]).body["source"] == "upload"


def test_restore_take_brings_back_the_synthesized_take_at_no_cost(
    project, script_and_source, take_durations, spoken, tmp_path
):
    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    braidio.weave_project(project, script, source=source)
    spoken.clear()

    assert braidio.transforms.restore_take(project, 0).id == override.id
    assert braidio.transforms.restore_take(project, 0) is None
    receipt = braidio.weave_project(project, script, source=source, return_receipt=True)
    assert spoken == [] and receipt.cost_usd_actual == 0.0
    assert _members(receipt.episode)[0] == _members(first)[0]  # the fresh TTS take


def test_a_recording_that_is_not_audio_is_refused(
    project, script_and_source, patched_synthesis, tmp_path, monkeypatch
):
    """Review M1: an unprobeable file used to become a 0 s take."""
    import shutil
    import subprocess

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    files_before = _project_files(project)
    notes = _record(tmp_path, "notes.txt", b"not audio at all")

    if shutil.which("ffprobe"):  # the real probe, as a host would run it
        from braidio.weave import duration_s as real_duration_s

        monkeypatch.setattr(braidio, "duration_s", real_duration_s)
    else:

        def ffprobe_refuses(path):
            raise subprocess.CalledProcessError(1, ["ffprobe", str(path)])

        monkeypatch.setattr(braidio, "duration_s", ffprobe_refuses)
    for verb in (braidio.transforms.preview_take, braidio.transforms.replace_take):
        with pytest.raises(ValueError, match="notes.txt is not a playable audio"):
            verb(project, 0, notes)

    monkeypatch.setattr(braidio, "duration_s", lambda p: 0.0)
    with pytest.raises(ValueError, match="holds no audio"):
        braidio.transforms.replace_take(project, 0, _record(tmp_path))
    assert _tier_nodes(project, "take-overrides") == []
    assert _project_files(project) == files_before


def test_a_take_of_an_imported_production_is_refused(
    project, script_and_source, patched_synthesis, take_durations, tmp_path
):
    """Review M2: an imported mix is not the sum of its takes (braidio#86)."""
    from braidio.importing import IMPORTED_CACHE_KEY_PREFIX

    script, source = script_and_source
    episode = braidio.weave_project(project, script, source=source)
    take = _render(project, _members(episode)[0])
    _rewrite_in_place(
        project,
        take,
        body={**take.body, "cache_key": f"{IMPORTED_CACHE_KEY_PREFIX}demo:mix:0000"},
    )
    for verb in (braidio.transforms.preview_take, braidio.transforms.replace_take):
        with pytest.raises(ValueError, match="imported production"):
            verb(project, 0, _record(tmp_path))
    assert _tier_nodes(project, "take-overrides") == []


def test_replace_take_names_the_beats_it_knows(
    project, script_and_source, patched_synthesis, tmp_path
):
    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    with pytest.raises(ValueError, match=r"no narration beat '0001'.*0000, 0002"):
        braidio.transforms.replace_take(project, 1, _record(tmp_path))  # a segment


def _write_bytes(out):
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(b"EPISODE")
    return Path(out)


def _tier_nodes(project, tier):
    import nw

    return nw.annotations_at_tier(project.root, tier)


def test_reflowing_a_recorded_line_keeps_its_recording(
    project, script_and_source, take_durations, spoken, tmp_path
):
    """The override is recorded against the beat's words, whitespace normalized:
    a trailing space or a line break is not a new line to synthesize."""
    import dataclasses

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    braidio.transforms.replace_take(project, 0, _record(tmp_path))
    first = script.beats[0]
    reflowed = dataclasses.replace(
        script,
        beats=[
            braidio.Narration(text="  " + first.text.replace(" ", "\n", 1) + " "),
            *script.beats[1:],
        ],
    )
    spoken.clear()
    episode = braidio.weave_project(project, reflowed, source=source)
    assert spoken == []
    assert _render(project, _members(episode)[0]).body["source"] == "upload"


def test_an_upload_render_does_not_derive_from_the_weave_config(
    project, script_and_source, take_durations, spoken, tmp_path
):
    """The recording's render depends on the beat, its voice-assignment and the
    override, never on synthesis settings: a config change must not re-stale it."""
    from braidio.transforms._common import annotation_parents

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    braidio.transforms.replace_take(project, 0, _record(tmp_path))
    episode = braidio.weave_project(project, script, source=source)
    heard = _render(project, _members(episode)[0])
    (config,) = _tier_nodes(project, "weave-configs")
    assert config.id not in annotation_parents(heard)


def test_two_overrides_for_one_beat_stop_the_weave_with_the_way_out(
    project, script_and_source, take_durations, spoken, tmp_path
):
    import uuid

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    project.graph.add_annotation(override.model_copy(update={"id": uuid.uuid4()}))
    with pytest.raises(ValueError, match="at most one.*restore_take"):
        braidio.weave_project(project, script, source=source)


def test_a_replaced_take_is_pending_until_the_reweave_hears_it(
    project, script_and_source, take_durations, spoken, tmp_path
):
    """``replace_take`` writes an authoring node, so nothing reads stale: the
    project's status says a re-weave is due, and stops saying so once it ran."""
    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    assert braidio.transforms.pending_takes(project) == ()

    braidio.transforms.replace_take(project, 0, _record(tmp_path))
    status = project.genre_status()
    assert braidio.transforms.pending_takes(project) == ("0000",)
    assert status["pending_takes"] == ["0000"]
    assert "recorded take" in status["next_step"]["why"]

    braidio.weave_project(project, script, source=source)
    assert braidio.transforms.pending_takes(project) == ()
    assert project.genre_status()["pending_takes"] == []


def test_one_recording_on_two_beats_is_pending_for_the_second(
    project, take_durations, spoken, tmp_path
):
    """A take is heard as ITS beat's: the same bytes playing at beat 0 do not
    make beat 2's override heard."""
    script = braidio.Script(
        title="t",
        id_slug="two",
        beats=[braidio.Narration(text="One."), braidio.Narration(text="Two.")],
    )
    braidio.weave_project(project, script)
    recording = _record(tmp_path)
    braidio.transforms.replace_take(project, 0, recording)
    braidio.weave_project(project, script)
    braidio.transforms.replace_take(project, 1, recording)
    assert braidio.transforms.pending_takes(project) == ("0001",)


def test_status_reports_two_overrides_instead_of_raising(
    project, script_and_source, take_durations, spoken, tmp_path
):
    import uuid

    script, source = script_and_source
    braidio.weave_project(project, script, source=source)
    override = braidio.transforms.replace_take(project, 0, _record(tmp_path))
    project.graph.add_annotation(override.model_copy(update={"id": uuid.uuid4()}))
    status = project.genre_status()
    assert status["next_step"]["op"] == "restore_take"
    assert "at most one" in status["next_step"]["why"]


def test_a_noop_reweave_walks_freshness_once(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#171: freshness changes only through a write, so a re-weave that
    writes nothing needs one walk of the graph, not about two per beat.

    Counted with nw's supported walk counter, which every entry point
    (``fresh_ids``, ``fresh_equivalents``) goes through, so a second walk
    through either would show (braidio#221)."""
    import nw.freshness

    script, source = script_and_source
    first = braidio.weave_project(project, script, source=source)
    before = nw.freshness.walk_count()
    again = braidio.weave_project(project, script, source=source)
    assert again.id == first.id
    assert nw.freshness.walk_count() - before == 1


def test_after_a_voice_flip_and_back_the_status_names_the_episode_the_weave_returned(
    legacy_env_voice, project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#172: an environment voice is in no node, so after A→B→A both
    mixes read fresh. The project's current episode is the one voiced as a
    weave voices it now: the one the A re-weave returned, not the newer B cut."""
    script, source = script_and_source
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    a = braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    b = braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    again = braidio.weave_project(project, script, source=source)

    assert again.id == a.id != b.id
    assert project.current_episode().id == a.id
    assert project.genre_status()["latest_episode"]["episode_id"] == str(a.id)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    assert project.current_episode().id == b.id  # it follows the voice now


def test_the_status_after_a_voice_change_walks_freshness_once(
    legacy_env_voice, project, script_and_source, patched_synthesis, monkeypatch
):
    """Two fresh mixes make current_episode plan the voice stage per beat; it
    does so inside one freshness pass, so a status poll is one walk."""
    import nw

    script, source = script_and_source
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    braidio.weave_project(project, script, source=source)
    import nw.freshness

    before = nw.freshness.walk_count()
    project.genre_status()
    assert nw.freshness.walk_count() - before == 1


def test_a_voice_never_woven_names_the_newest_fresh_mix(
    legacy_env_voice, project, script_and_source, patched_synthesis, monkeypatch
):
    script, source = script_and_source
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    a = braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    b = braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceC")  # no mix is voiced so
    assert project.current_episode().id == b.id
    assert a.id != b.id


def test_segment_with_non_binary_exact_timings_weaves(
    project, tmp_path, monkeypatch, patched_synthesis
):
    """Real timings are not binary-exact: LRCLIB's ``3.48`` used to raise
    ``LossyTimeConversionError`` at ingest (braidio#181). The window is rounded
    to the graph's 1 ms tick, and the extraction cuts the window the graph
    *recorded*, not the raw resolved floats (sub-tick inputs make the two
    differ, so a cut from the raw floats fails here)."""
    cuts = []

    def _extract(asset, start, end, out, **kw):
        cuts.append((start, end))
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"CLIP")
        return Path(out)

    monkeypatch.setattr(braidio, "extract_padded", _extract)
    song = tmp_path / "lrclib.mp3"
    song.write_bytes(b"SONG")
    script = braidio.Script(
        title="Real timings",
        id_slug="real",
        beats=[braidio.SegmentBeat(reference="a lyric line", label="line")],
    )
    braidio.weave_project(
        project, script, source=_FakeSource(song, start_s=3.4804, end_s=7.3096)
    )
    assert cuts == [(3.48, 7.31)]


@pytest.mark.parametrize("x", [0.0005, 0.0025, 0.0055, 3.48, 22.8866])
def test_every_float_window_rounds_by_one_rule(x):
    """braidio#184/#189: the ingest's clip window, the video panels' spans and
    the importer's media refs round a float second to the tick the same way
    (lacing's ``TimeInterval.from_seconds_lossy``); two rules disagreed on
    ties such as 0.0005 before."""
    from lacing import TimeInterval

    from braidio.importing._writer import _media_ref
    from braidio.transforms._common import _RATE
    from braidio.transforms._video_panels import span_interval

    expected = TimeInterval.from_seconds_lossy(x, x + 1, rate=_RATE)
    assert span_interval(x, x + 1) == expected
    assert _media_ref("a", x, x + 1).interval == expected


# --- braidio#153: segment sources by content -------------------------------


def _source_media(project):
    import nw

    from braidio.transforms._common import TIER_SOURCE_MEDIA

    (sm,) = nw.annotations_at_tier(project.root, TIER_SOURCE_MEDIA)
    return sm


def test_by_default_a_source_node_is_written_without_a_content_id(
    project, script_and_source
):
    """The additive field is left out of the stored body unless asked for, so an
    older build (bodies forbid extra fields) still reads what this one writes."""
    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    assert "artifact_id" not in _source_media(project).body


def test_registered_sources_are_recorded_and_retrievable_by_content(
    project, script_and_source
):
    from nw.media_catalog import HostArtifactCatalog

    from braidio.transforms._common import asset_ref

    script, source = script_and_source
    braidio.transforms.ingest_script(
        project, script, source=source, register_sources=True
    )
    body = _source_media(project).body
    song = Path(body["asset_id"])
    assert body["artifact_id"] == asset_ref(song)[0]
    blob = HostArtifactCatalog(project.root).blob_path(body["artifact_id"])
    assert blob is not None and blob.read_bytes() == song.read_bytes()
    assert Path(project.root).resolve() in blob.resolve().parents
    # a second registered ingest writes nothing and registers nothing new
    rows = sorted(str(r) for r in HostArtifactCatalog(project.root).iter_rows())
    before = _source_media(project)
    braidio.transforms.ingest_script(
        project, script, source=source, register_sources=True
    )
    after = _source_media(project)
    assert after.provenance.generated_at_time == before.provenance.generated_at_time
    assert rows == sorted(str(r) for r in HostArtifactCatalog(project.root).iter_rows())


def test_a_moved_project_re_extracts_its_segment_from_the_catalog(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """The source's recorded path is gone (another machine): extraction reads the
    registered blob, and the cache key names the bytes, not the path."""
    from braidio.transforms._common import source_media_identity, source_media_path

    import nw
    from nw import TransformInputs

    script, source = script_and_source
    ing = braidio.transforms.ingest_script(
        project, script, source=source, register_sources=True
    )
    body = _source_media(project).body
    Path(body["asset_id"]).unlink()
    assert source_media_path(project.root, body).read_bytes() == b"SONG"
    assert source_media_identity(body) == body["artifact_id"]

    read = []
    monkeypatch.setattr(
        braidio,
        "extract_padded",
        lambda asset, start, end, out, **kw: (
            read.append(Path(asset).read_bytes()),
            Path(out).parent.mkdir(parents=True, exist_ok=True),
            Path(out).write_bytes(b"CLIP"),
        )[-1],
    )
    segment = nw.get_transform(braidio.transforms.SEGMENT_EXTRACTION_TRANSFORM)
    (clip,) = ing.audio_clips
    plan, skel = segment.plan(project, TransformInputs(primary=(clip,)))
    segment.execute(project, plan, skel, use_cache=False)
    assert read == [b"SONG"]
    # a second run on this machine is a cache hit under the content-keyed key
    plan2, skel2 = segment.plan(project, TransformInputs(primary=(clip,)))
    assert skel2[0].body["cache_key"] == skel[0].body["cache_key"]
    segment.execute(project, plan2, skel2)
    assert read == [b"SONG"]


def test_the_content_id_survives_a_default_reingest_and_a_moved_one(
    project, script_and_source
):
    """On, then a default re-ingest (what a connector's save_script does), then on again
    with the source file gone: one rewrite when the id is added, then nothing."""
    import nw

    from braidio.transforms._common import TIER_SOURCE_MEDIA

    script, source = script_and_source
    braidio.transforms.ingest_script(project, script, source=source)
    plain = _source_media(project)
    braidio.transforms.ingest_script(
        project, script, source=source, register_sources=True
    )
    on = _source_media(project)
    assert on.id == plain.id and "artifact_id" in on.body  # rewritten once, in place
    braidio.transforms.ingest_script(project, script, source=source)
    default = _source_media(project)
    assert default.body == on.body
    assert default.provenance.generated_at_time == on.provenance.generated_at_time
    Path(on.body["asset_id"]).unlink()  # the project moved; the catalog has the bytes
    braidio.transforms.ingest_script(
        project, script, source=source, register_sources=True
    )
    moved = _source_media(project)
    assert moved.body == on.body
    assert moved.provenance.generated_at_time == on.provenance.generated_at_time
    assert len(nw.annotations_at_tier(project.root, TIER_SOURCE_MEDIA)) == 1


def test_registering_a_missing_uncatalogued_source_is_refused_before_any_write(
    project, script_and_source
):
    import nw

    script, source = script_and_source
    Path(source._asset_path).unlink()
    with pytest.raises(FileNotFoundError, match="holds no copy"):
        braidio.transforms.ingest_script(
            project, script, source=source, register_sources=True
        )
    assert list(nw.iter_all_annotations(project.root)) == []


def test_registering_sources_needs_the_local_catalog(
    project, script_and_source, monkeypatch
):
    import nw
    import nw.media_catalog as mc

    def mismatch():
        raise mc.CatalogBackendMismatch("the host serves blobs from elsewhere")

    monkeypatch.setattr(mc, "assert_local_backend", mismatch)
    script, source = script_and_source
    with pytest.raises(RuntimeError, match="local artifact catalog"):
        braidio.transforms.ingest_script(
            project, script, source=source, register_sources=True
        )
    assert list(nw.iter_all_annotations(project.root)) == []


def test_an_unregistered_source_still_reads_and_keys_by_its_path(tmp_path):
    from braidio.transforms._common import source_media_identity, source_media_path

    song = tmp_path / "song.mp3"
    song.write_bytes(b"x")
    body = {"asset_id": str(song), "label": "s"}
    assert source_media_path(tmp_path, body) == song
    assert source_media_identity(body) == str(song)
    gone = {
        "asset_id": str(tmp_path / "gone.mp3"),
        "label": "s",
        "artifact_id": "0" * 64,
    }
    with pytest.raises(FileNotFoundError, match="gone.mp3"):
        source_media_path(tmp_path, gone)


def test_the_env_voice_of_the_first_weave_survives_an_env_flip(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#172: recorded at the first weave, so a flip re-weaves nothing."""
    script, source = script_and_source
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    first = braidio.weave_project(project, script, source=source)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    monkeypatch.setattr(braidio, "narrate", _no_synthesis)
    assert braidio.weave_project(project, script, source=source).id == first.id


def test_a_project_without_narration_is_not_re_mixed_by_an_env_change(
    project, script_and_source, patched_synthesis, monkeypatch
):
    """braidio#172: it has episodes and no narration renders, so it is not new."""
    script, source = script_and_source
    clip_only = braidio.Script(title="Clip", id_slug="clip", beats=[script.beats[1]])
    monkeypatch.delenv("BRAIDIO_TTS_VOICE", raising=False)
    first = braidio.weave_project(project, clip_only, source=source)
    for voice in ("voiceA", "voiceB"):
        monkeypatch.setenv("BRAIDIO_TTS_VOICE", voice)
        again = braidio.weave_project(project, clip_only, source=source)
        assert again.id == first.id


def _no_synthesis(*args, **kwargs):
    raise AssertionError("nothing should be synthesized")


def test_a_recorded_voice_pool_survives_a_bare_reweave(
    project, script_and_source, patched_synthesis, monkeypatch
):
    from braidio.weave_config import WeaveConfig

    script, source = script_and_source
    monkeypatch.delenv("BRAIDIO_TTS_VOICE", raising=False)
    pool = WeaveConfig(voices=("p1", "p2"))
    first = braidio.weave_project(project, script, source=source, config=pool)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    monkeypatch.setattr(braidio, "narrate", _no_synthesis)
    assert braidio.weave_project(project, script, source=source).id == first.id


def test_a_config_naming_no_voice_keeps_the_recorded_one(
    project, script_and_source, patched_synthesis, monkeypatch
):
    from braidio.weave_config import WeaveConfig

    script, source = script_and_source
    config = WeaveConfig()
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceA")
    first = braidio.weave_project(project, script, source=source, config=config)
    monkeypatch.setenv("BRAIDIO_TTS_VOICE", "voiceB")
    monkeypatch.setattr(braidio, "narrate", _no_synthesis)
    again = braidio.weave_project(project, script, source=source, config=config)
    assert again.id == first.id
