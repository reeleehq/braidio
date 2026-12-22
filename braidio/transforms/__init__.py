"""braidio's concrete ``nw.Transform`` pipeline — registered on import.

The ``Transform`` *abstraction* lives in ``nw`` (per the federation prime
directive); this package holds braidio's concrete audio-render instances and
registers them with ``nw.transforms`` as a side effect of import. It turns the
authoring graph (narrative beats, dialogue beats, audio clips, a weave-config)
into render-provenance nodes, all written **through** ``project.graph`` so
``nw.stale_after`` drives partial re-render — one freshness engine, not
braidio's parallel standalone ``record_render`` store.

The chain (``sources → segments → weave``):

- ``beat_to_voice_assignment.default`` — narrative beat (+ weave-config) →
  ``voice-assignment/v1`` (deterministic; no synthesis).
- ``narration_render.tts`` — narrative beat (+ voice-assignment + config) →
  ``narration-render/v1`` (ElevenLabs TTS; cached by an explicit ``cache_key``),
  or, for a beat with a ``take-override/v1`` (:func:`replace_take`), the
  person's recording instead — no synthesis (braidio#86).
- ``dialogue_render.tts`` — dialogue beat (+ the singleton dialogue-cast) →
  ``dialogue-render/v1`` (ElevenLabs Text-to-Dialogue, one pass per exchange;
  cached by an explicit ``cache_key``; reeleehq/braidio#46).
- ``segment_extraction.ffmpeg`` — audio clip (+ source-media + config) →
  ``segment-extraction/v1`` (ffmpeg cut+pad; cached).
- ``weave_to_episode.default`` — all member renders, plus any scene-break
  nodes (+ config, + the production-structure and render-profile nodes when
  there are any) → one ``episode-render/v1`` (the ``projection_entrypoint`` —
  the delivered mix).

The rights :class:`~braidio.rights.Profile` is applied once, at ingest, by the
same :func:`braidio.rights.plan_production` the no-graph path runs — so a beat
the profile refuses never becomes a node, and no Transform re-decides rights.

:func:`weave_project` is the synchronous convenience driver; the Transforms
are independently registered so nw / reelee can drive them via the
``commentary_weave`` genre (see :mod:`braidio.genre`).
"""

from __future__ import annotations

from dataclasses import dataclass

from lacing import Annotation
from nw import TransformInputs
from nw.transforms import total_cost

from braidio.defaults import default_delivery as _default_delivery
from braidio.transforms._common import (
    ELEVENLABS_SECRET,
    TIER_WEAVE_CONFIG,
    TIER_PRODUCTION_STRUCTURE,
    TIER_RENDER_PROFILE,
    TIER_DIALOGUE_CAST,
    TIER_SOURCE_MEDIA,
    TIER_NARRATIVE_BEAT,
    TIER_DIALOGUE_BEAT,
    TIER_SCENE_BREAK,
    TIER_TAKE_OVERRIDE,
    TIER_TAKE_TIMING,
    TIER_AUDIO_CLIP,
    TIER_VOICE_ASSIGNMENT,
    TIER_NARRATION_RENDER,
    TIER_DIALOGUE_RENDER,
    TIER_SEGMENT_EXTRACTION,
    TIER_EPISODE_RENDER,
    TIER_STILL,
    TIER_VIDEO_PANEL,
    TIER_VIDEO_CUT,
    TIER_LABEL_TRACK,
    TIER_SOUND_DESIGN,
    TIER_SOUND_DESIGN_CONFIG,
    graph_index,
    node_ref,
)
from braidio.weave_config import WeaveConfig
from braidio.transforms._ingest import (
    ingest_script,
    IngestedScript,
    commit_sound_design_config,
)
from braidio.transforms import (  # noqa: F401
    _asset_refs,
    _voice,
    _narration,
    _dialogue,
    _segment,
    _episode,
    _video_panels,
    _video_cut,
    _sound,
)
from braidio.transforms._sound import (
    NAME as SOUND_DESIGN_TRANSFORM,
    register_sound_design,
    sound_design_of,
    sound_design_row,
)
from braidio.transforms._episode import (
    MemberSpan,
    episode_script,
    episode_timeline,
    member_spans,
)
from braidio.transforms._takes import (
    UPLOAD_CACHE_KEY_PREFIX,
    CarriedCards,
    CarriedPicks,
    TakePreview,
    apply_carried_cards,
    carry_forward_cards,
    carry_forward_picks,
    pending_takes,
    preview_take,
    remap_time,
    replace_take,
    restore_take,
    take_override_for,
)
from braidio.transforms._take_timing import take_timing, time_take
from braidio.transforms._take_trim import preview_trim, trim_take
from braidio.transforms._video_panels import (
    Pick,
    as_pick,
    mint_seed,
    panels_for_episode,
    picks_from_panels,
    placement_report,
    tracks_for_episode,
)
from braidio.transforms._video_cut import (
    content_keyed_prepare,
    frames_dir,
    panel_canvas,
    panel_footage,
    panel_source,
    panel_path,
    path_for_panel,
    path_on_canvas,
    resolve_move,
)

# Registered transform names (the genre references these).
VOICE_ASSIGNMENT_TRANSFORM = _voice.NAME
NARRATION_RENDER_TRANSFORM = _narration.NAME
DIALOGUE_RENDER_TRANSFORM = _dialogue.NAME
SEGMENT_EXTRACTION_TRANSFORM = _segment.NAME
EPISODE_TRANSFORM = _episode.NAME
# The picture track (commentary-studio plan §5): free planning, then two
# local-CPU render passes — motion (minutes), then text onto the finished
# motion (seconds) — so a label edit never re-renders a frame.
VIDEO_PANELS_TRANSFORM = _video_panels.NAME
VIDEO_CUT_RENDER_TRANSFORM = _video_cut.RENDER_NAME
VIDEO_CUT_FINISH_TRANSFORM = _video_cut.FINISH_NAME
#: Free, side-effect-free: would a planned video_cut skeleton reuse a cut on
#: disk rather than draw one? (quote a re-make before running it, reelee#480)
video_cut_reuses_existing = _video_cut.reuses_existing_cut

__all__ = [
    "SOUND_DESIGN_TRANSFORM",
    "sound_design_of",
    "sound_design_row",
    "register_sound_design",
    "format_config",
    "resolve_config",
    "ingest_script",
    "IngestedScript",
    "weave_project",
    "design_project_sound",
    "WeaveReceipt",
    "episode_timeline",
    "member_spans",
    "MemberSpan",
    "episode_script",
    "TakePreview",
    "CarriedCards",
    "CarriedPicks",
    "apply_carried_cards",
    "carry_forward_cards",
    "remap_time",
    "carry_forward_picks",
    "pending_takes",
    "preview_take",
    "replace_take",
    "restore_take",
    "take_override_for",
    "take_timing",
    "time_take",
    "preview_trim",
    "trim_take",
    "UPLOAD_CACHE_KEY_PREFIX",
    "mint_seed",
    "panels_for_episode",
    "picks_from_panels",
    "placement_report",
    "Pick",
    "as_pick",
    "tracks_for_episode",
    "panel_footage",
    "panel_path",
    "path_for_panel",
    "path_on_canvas",
    "resolve_move",
    # what a host reads the picture track with (braidio#146)
    "content_keyed_prepare",
    "frames_dir",
    "panel_canvas",
    "panel_source",
    # reading the project graph: one index, a tier's ref, and every tier name
    "graph_index",
    "node_ref",
    "TIER_WEAVE_CONFIG",
    "TIER_PRODUCTION_STRUCTURE",
    "TIER_RENDER_PROFILE",
    "TIER_DIALOGUE_CAST",
    "TIER_SOURCE_MEDIA",
    "TIER_NARRATIVE_BEAT",
    "TIER_DIALOGUE_BEAT",
    "TIER_SCENE_BREAK",
    "TIER_TAKE_OVERRIDE",
    "TIER_TAKE_TIMING",
    "TIER_AUDIO_CLIP",
    "TIER_VOICE_ASSIGNMENT",
    "TIER_NARRATION_RENDER",
    "TIER_DIALOGUE_RENDER",
    "TIER_SEGMENT_EXTRACTION",
    "TIER_EPISODE_RENDER",
    "TIER_STILL",
    "TIER_VIDEO_PANEL",
    "TIER_VIDEO_CUT",
    "TIER_LABEL_TRACK",
    "TIER_SOUND_DESIGN",
    "TIER_SOUND_DESIGN_CONFIG",
    "VOICE_ASSIGNMENT_TRANSFORM",
    "NARRATION_RENDER_TRANSFORM",
    "DIALOGUE_RENDER_TRANSFORM",
    "SEGMENT_EXTRACTION_TRANSFORM",
    "EPISODE_TRANSFORM",
    "VIDEO_PANELS_TRANSFORM",
    "VIDEO_CUT_RENDER_TRANSFORM",
    "video_cut_reuses_existing",
    "VIDEO_CUT_FINISH_TRANSFORM",
]


#: What a narration render was synthesized with: the config keys a re-weave
#: must keep, or every one of those renders re-synthesizes (and re-bills).
VOICE_KEYS = ("model_id", "voice_settings", "language_code")


def format_config(fmt=None, *, config=None, voice_id=None, delivery=None):
    """The weave-config a production asks for: one rule for every writer.

    ``config`` else the format's ``weave``, carrying the narration voice —
    ``voice_id`` else ``fmt.narration_voice`` — when there is one. A format's
    ``weave`` holds the editing knobs and its ``narration_delivery`` what the
    narrator speaks with, so the format's config takes the delivery's model and
    settings: what the fast path renders with (braidio#120). An explicit
    ``config`` is used as given. Pure: :func:`resolve_config` is what applies
    it to a project.

    ``delivery`` (a :class:`~braidio.delivery.Delivery` or the name of one)
    is what the narrator speaks with when the caller names it rather than a
    format, the fast path's ``delivery=`` (braidio#182): it replaces the
    format's ``narration_delivery`` and, with neither a format nor a
    ``config``, applies to a default :class:`~braidio.weave_config.WeaveConfig`.
    With an explicit ``config`` too, the delivery's model and settings are
    applied on top of it: naming both means both.

    >>> format_config(delivery="v3-narrator").model_id
    'eleven_v3'
    >>> format_config() is None
    True
    """
    if delivery is not None:
        from braidio.delivery import as_delivery

        delivery = as_delivery(delivery)
    if delivery is None and config is None and fmt is not None:
        delivery = fmt.narration_delivery
    if delivery is not None:
        base = config if config is not None else (fmt.weave if fmt else WeaveConfig())
        config = base.with_(
            model_id=delivery.model_id,
            voice_settings=dict(delivery.voice_settings),
            language_code=delivery.language_code,
        )
    if voice_id is None and fmt is not None:
        voice_id = fmt.narration_voice
    if voice_id is not None:
        config = (config or WeaveConfig()).with_(narration_voice=voice_id)
    return config


def resolve_config(
    project,
    fmt=None,
    *,
    config=None,
    voice_id=None,
    delivery=None,
    fallback_delivery=_default_delivery,
    warn=True,
):
    """The weave-config to ingest into ``project``: :func:`format_config`, minus
    any change to what its narration was already synthesized with.

    Once a project has narration renders, a re-weave keeps the model and
    settings (:data:`VOICE_KEYS`) its weave-config records, with or without a
    format, unless the caller passes ``config=`` explicitly: changing them
    would re-synthesize, and re-bill, every narration beat (braidio#135,
    option 2). So the model and settings are fixed by a project's first
    render; ``config=`` is how to change them. Before any render (a script
    saved, not yet woven) there is nothing to re-bill, and the format's
    delivery applies. ``weave_project`` and ``save_script`` both resolve
    through here, so saving and then weaving never rewrites the config node.
    A ``delivery`` is protected exactly like a format's: it sets the model and
    settings of a project's first render, not of a later one. With no format,
    config or delivery at all, an unvoiced project gets ``fallback_delivery()``:
    by default :func:`braidio.defaults.default_delivery` (env, user config,
    package default), what the fast path renders with (braidio#191): a
    zero-argument callable, or a :class:`~braidio.delivery.Delivery` / its name,
    read when called (not at import, so patch the env, not the function). Pass
    ``None`` to keep the bare :class:`~braidio.weave_config.WeaveConfig`.
    ``warn=False`` silences the warning for a delivery that was not applied
    (a quote that reports it itself).

    The narration voice (or voice pool) is kept too, with or without
    ``config=``: a weave that names none keeps the recorded one, and before
    anything is rendered one the environment names (``BRAIDIO_TTS_VOICE``) is
    recorded if there is none (braidio#172). A project first rendered with no
    voice named anywhere records none, and still follows the environment.
    """
    import nw

    unvoiced = not nw.annotations_at_tier(project.root, "narration-renders")
    # nothing rendered at all: a segment- or dialogue-only project has episodes
    # and no narration renders, and re-recording its config would re-mix it
    unrendered = unvoiced and not nw.annotations_at_tier(
        project.root, TIER_EPISODE_RENDER
    )
    nodes = nw.annotations_at_tier(project.root, "weave-configs")
    recorded = dict(nodes[0].body.get("config", {})) if nodes else {}

    def with_voice(resolved):
        kept_voice = _with_recorded_voice(resolved, recorded)
        return _with_env_voice(kept_voice) if unrendered else kept_voice

    if unvoiced and (delivery, config, fmt) == (None, None, None) and fallback_delivery:
        # Nothing names a voice: use the fallback (by default what the fast
        # path resolves), so one script is voiced alike on both paths
        # (braidio#191). Before the first render only; it is never "named", so
        # it can neither warn nor be reported as kept.
        fallback = (
            fallback_delivery() if callable(fallback_delivery) else fallback_delivery
        )
        return with_voice(format_config(voice_id=voice_id, delivery=fallback))
    resolved = format_config(fmt, config=config, voice_id=voice_id, delivery=delivery)
    if config is not None:
        return with_voice(resolved)
    if unvoiced:
        return with_voice(resolved)
    kept = {key: recorded[key] for key in VOICE_KEYS if key in recorded}
    final = with_voice((resolved or WeaveConfig()).with_(**kept))
    if warn and delivery is not None and _voice_of(final) != _voice_of(resolved):
        import warnings

        warnings.warn(
            f"delivery {getattr(delivery, 'name', delivery)!r} was not applied: "
            "this project is already voiced, and keeping its model and settings "
            "is what stops a re-weave from re-billing every narration beat "
            "(braidio#135). Pass config= to re-voice it on purpose.",
            UserWarning,
            stacklevel=3,
        )
    return final


def _names_voice(config) -> bool:
    """Whether ``config`` says who narrates: one voice, or a pool to cast from."""
    return config is not None and bool(config.narration_voice or config.casts_voices)


def _with_recorded_voice(config, recorded: dict):
    """``config`` with the ``recorded`` weave-config's narration voice or voice
    pool, when it says nothing about voices itself.

    >>> _with_recorded_voice(None, {"narration_voice": "v1"}).narration_voice
    'v1'
    >>> _with_recorded_voice(None, {"voices": ["a", "b"]}).voices
    ('a', 'b')
    >>> _with_recorded_voice(None, {}) is None
    True
    """
    if _names_voice(config):
        return config
    past = WeaveConfig.from_snapshot(recorded)
    if not _names_voice(past):
        return config
    return (config or WeaveConfig()).with_(
        narration_voice=past.narration_voice,
        voices=tuple(past.voices),
        pool_label=past.pool_label,
        voice_seed=past.voice_seed,
    )


def _with_env_voice(config):
    """``config`` with the narration voice the environment names recorded in it,
    when it says nothing about voices itself (braidio#172).

    Only for a project with nothing rendered yet (so nothing re-bills): the voice
    then lives in the weave-config node, and flipping ``BRAIDIO_TTS_VOICE``
    later does not change it.

    >>> import os
    >>> from unittest import mock
    >>> with mock.patch.dict(os.environ, {"BRAIDIO_TTS_VOICE": "v1"}):
    ...     _with_env_voice(None).narration_voice
    'v1'
    >>> with mock.patch.dict(os.environ, {"BRAIDIO_TTS_VOICE": ""}):
    ...     _with_env_voice(None) is None
    True
    """
    import os

    from braidio.tts import VOICE_ENV_VAR

    env_voice = os.environ.get(VOICE_ENV_VAR)
    if not env_voice or _names_voice(config):
        return config
    return (config or WeaveConfig()).with_(narration_voice=env_voice)


def _voice_of(config) -> dict:
    """The :data:`VOICE_KEYS` a weave-config voices narration with."""
    snapshot = config.to_dict() if config is not None else {}
    return {key: snapshot.get(key) for key in VOICE_KEYS}


def weave_project(
    project,
    script,
    *,
    config=None,
    source=None,
    fmt=None,
    structure=None,
    bed=None,
    profile=None,
    rights=None,
    cast=None,
    voice_id=None,
    delivery=None,
    fallback_delivery=_default_delivery,
    sound_design=None,
    api_key=None,
    return_receipt: bool = False,
    register_sources: bool = False,
):
    """Ingest ``script`` and run the whole commentary-weave chain, in order.

    ``register_sources`` is :func:`ingest_script`'s: record each segment source
    by content so a moved project re-extracts from its own catalog (braidio#153).

    Returns the completed ``episode-render/v1`` annotation (its body carries
    the assembled audio's ``url`` + ``artifact_id``). A thin synchronous
    projection over the registered Transforms' ``plan``/``execute`` contract —
    each ``plan`` resolves its own context (config / voice-assignment /
    source-media / production-structure / dialogue-cast) from the graph, so
    the driver only supplies the primary input. A cost-gated / async runner
    (``nw.jobs``, reelee's planner) can drive the same Transforms via the
    genre.

    ``fmt`` (a :class:`~braidio.formats.Format`) supplies the format's declared
    defaults — its ``weave`` config, its ``structure`` and its dialogue
    ``cast`` — for whichever of ``config`` / ``structure`` / ``cast`` the
    caller left out; an explicit argument always wins. Its config carries the
    format's ``narration_delivery`` model and settings, as the fast path renders
    them, until the project has narration renders: from then on a re-weave
    keeps the model and settings it was synthesized with, so it never re-bills
    by surprise, and ``config=`` is how to change them (:func:`resolve_config`,
    braidio#120). ``bed`` is the app-supplied music bed
    (:class:`~braidio.music.MusicBed`). With no format, no structure and no
    bed, this is the plain weave it always was (reeleehq/braidio#39).

    ``cast`` (a :class:`~braidio.conversation.ConversationCast`) is what the
    script's :class:`~braidio.script.Dialogue` beats are voiced with, resolved
    exactly as :func:`braidio.render.render_production` / ``render_format``
    resolve it: explicit, else the format's, else
    :data:`~braidio.conversation.DEFAULT_CAST`. It is recorded as the singleton
    ``dialogue-cast/v1`` node only when the script has a dialogue beat, and
    each ``dialogue-render/v1`` derives from it (reeleehq/braidio#46).

    ``voice_id`` is the narration voice, resolved as on the fast path: the
    beat's own voice, else ``voice_id``, else the format's ``narration_voice``,
    else the config's pool. It is recorded in the weave-config, so changing it
    re-stales (and re-bills) every narration render that did not name its own
    voice. Left unset, a project keeps the voice it recorded before, and a new
    one records the environment's, if any (reeleehq/braidio#115, #172).

    ``delivery`` (a :class:`~braidio.delivery.Delivery` or its name) is what
    the narrator speaks with when the caller names one without a format: it
    wins over the format's ``narration_delivery`` and goes through
    :func:`resolve_config` like one, so a project already voiced keeps its
    model and settings (braidio#182). Naming nothing (no ``delivery``, format
    or config) voices a project that has no narration render yet with
    ``fallback_delivery()``, by default the fast path's
    :func:`braidio.defaults.default_delivery` (braidio#191); ``None`` keeps the
    bare :class:`~braidio.weave_config.WeaveConfig`.

    ``profile`` (a :class:`~braidio.rights.Profile`) and ``rights`` (a
    :class:`~braidio.rights.RightsPolicy`) are the rights seam, and they mean
    exactly what they mean on :func:`braidio.render.render_production`: the
    script is filtered through :func:`~braidio.rights.plan_production` at
    ingest, so a segment the profile refuses is never extracted and never
    reaches the mix. ``None`` leaves the profile undeclared, which resolves to
    :data:`~braidio.rights.DEFAULT_PROFILE` — the fast path's default, and the
    behaviour every project had before (reeleehq/braidio#47).

    **Re-running on the same project is the way to change any of this.**
    :func:`ingest_script` reconciles the graph by identity (the singleton
    tiers by tier, beats by script position): an unchanged beat keeps its node
    and its render is a cache hit, a changed config / profile / structure is
    rewritten under its existing id so every render that derived from it reads
    stale through provenance, and a beat the new profile refuses is removed.
    The weave is idempotent too: a render whose inputs are unchanged and still
    fresh is reused rather than duplicated, and a re-run with nothing changed
    returns the episode already there and writes nothing. After a real change
    the previous episode stays in the graph as history, stale; the returned
    one is current (reeleehq/braidio#51).

    ``sound_design`` (a :class:`~braidio.sound_design.SoundDesign`) asks foley
    to design sound effects over the finished episode (braidio#161), through
    nw's ``narration_to_sound_design.foley`` Transform: the episode itself is
    unchanged, and the design is its own ``sound-design/v1`` node derived from
    it (the mix in falaw's content store, its credits and timeline in the
    body), on the receipt as ``sound_design`` and read back with
    :func:`sound_design_of`. Its spend is unknown, so a receipt that ran it
    says ``has_unknown_costs``. ``None`` writes nothing, and a later weave
    without it removes the design's config, so its design reads stale.

    ``api_key`` is the caller's ElevenLabs key, and means exactly what it
    means on :func:`braidio.render.render_production`: ``None`` (default)
    resolves from the process environment. It reaches the two synthesis
    Transforms through nw's ``execute(secrets=)`` seam — as
    ``{"elevenlabs": api_key}``, to those two and no other — and nothing in
    the graph: not a node, not provenance, not a ``cache_key``
    (reeleehq/braidio#58).

    ``return_receipt=True`` returns a :class:`WeaveReceipt` instead: the same
    episode plus what this run spent, summed over every stage it ran. A run
    that reused every render reports ``cost_usd_actual == 0.0`` and the spend
    it avoided as ``cache_hit_savings_usd``, so a host bills what was
    synthesized rather than re-adding :func:`braidio.estimate_cost` each run
    (braidio#147). A run that fails part-way still spent what its finished
    stages spent: the exception is re-raised unchanged, carrying that partial
    receipt as ``exc.weave_receipt`` (``episode=None``, ``has_unknown_costs``
    set, since the failed stage may have billed), so a retry's savings are
    not mistaken for the whole story. A failure before any stage ran (ingest,
    which bills nothing) carries none: read it with
    ``getattr(exc, "weave_receipt", None)``.
    """
    import nw

    if sound_design is not None:
        # before any voice is paid for; nw's Transform writes the mix itself
        sound_design.require(writes_mix=False)
    requested = format_config(fmt, config=config, voice_id=voice_id, delivery=delivery)
    config = resolve_config(
        project,
        fmt,
        config=config,
        voice_id=voice_id,
        delivery=delivery,
        fallback_delivery=fallback_delivery,
    )
    # a named delivery the re-bill protection did not apply (braidio#192)
    delivery_kept = delivery is not None and _voice_of(config) != _voice_of(requested)
    if fmt is not None:
        structure = structure if structure is not None else fmt.structure
        cast = cast if cast is not None else fmt.cast

    ing = ingest_script(
        project,
        script,
        config=config,
        source=source,
        structure=structure,
        bed=bed,
        profile=profile,
        rights=rights,
        cast=cast,
        sound_design=sound_design,
        register_sources=register_sources,
    )
    voice = nw.get_transform(VOICE_ASSIGNMENT_TRANSFORM)
    narration = nw.get_transform(NARRATION_RENDER_TRANSFORM)
    dialogue = nw.get_transform(DIALOGUE_RENDER_TRANSFORM)
    segment = nw.get_transform(SEGMENT_EXTRACTION_TRANSFORM)
    episode = nw.get_transform(EPISODE_TRANSFORM)

    # The one place the key becomes a Secrets, handed only to the Transforms
    # that spend it; the free ones (voice, segment, episode) never see it.
    secrets = nw.as_secrets({ELEVENLABS_SECRET: api_key})

    results = []

    def run(transform, *primary, secrets=None, context=None, force=False):
        results.append(
            _execute(
                transform,
                project,
                *primary,
                secrets=secrets,
                context=context,
                force=force,
            )
        )
        if not results[-1].annotations:
            raise RuntimeError(f"{transform.name} produced nothing to weave on")
        out = results[-1].annotations[0]
        return out

    render_by_authoring_id = {}
    woven = None
    # one freshness walk per write, not ~two per beat (braidio#171): nw's pass
    # serves the reuse lookups and `nw.fresh_ids` (nw#222), and nw's own write
    # paths drop it
    with nw.freshness_pass():
        try:
            for beat in ing.narration_beats:
                run(voice, beat)
                render_by_authoring_id[beat.id] = run(narration, beat, secrets=secrets)
            for beat in ing.dialogue_beats:
                render_by_authoring_id[beat.id] = run(dialogue, beat, secrets=secrets)
            for clip in ing.audio_clips:
                render_by_authoring_id[clip.id] = run(segment, clip)

            # A scene break renders no node of its own — the authoring annotation
            # IS the member, and the episode transform turns it into a sting or a
            # pause.
            members = tuple(
                auth if kind == "scene_break" else render_by_authoring_id[auth.id]
                for kind, auth in ing.ordered
            )
            woven = run(episode, *members)
            designed = (
                None
                if ing.sound_design is None
                else _design_sound(
                    run,
                    nw.get_transform(SOUND_DESIGN_TRANSFORM),
                    woven,
                    ing.sound_design,
                )
            )
            if designed is not None:  # retrievable by id, like the episode (#193)
                register_sound_design(project, designed)
        except Exception as exc:  # annotated and re-raised, never swallowed
            # the episode, when the failure came after it (the sound design)
            exc.weave_receipt = WeaveReceipt.of(woven, results, failed=True)
            raise
    if not return_receipt:
        return woven
    return WeaveReceipt.of(
        woven, results, sound_design=designed, delivery_kept=delivery_kept
    )


def design_project_sound(project, sound_design, *, return_receipt: bool = False):
    """Sound-design the **current episode** of an already woven ``project``.

    The after-the-fact twin of ``weave_project(sound_design=...)``: no script, no
    voice synthesis (the episode is read as it is, so nothing the weave bills is
    re-run). Only the ``sound-design-config/v1`` node is written (replacing the
    one there); nw's foley Transform then designs the episode, reusing a design
    whose config has not changed. The licence intent follows the project's
    recorded rights profile (the default one when it declared none). Raises
    ``ValueError`` when the project has no episode yet. Its spend is unknown
    (``has_unknown_costs``), bounded by ``sound_design.max_usd``.

    Returns the ``sound-design/v1`` annotation, or a :class:`WeaveReceipt`
    (``episode`` = the designed episode) with ``return_receipt=True``. A failure
    carries the partial receipt as ``exc.weave_receipt``, as :func:`weave_project`.
    """
    import nw

    from braidio.rights import DEFAULT_PROFILE, Profile

    sound_design.require(writes_mix=False)
    episode = project.current_episode()
    if episode is None:
        raise ValueError(
            "design_sound: the project has no episode yet; weave it first."
        )
    stored = nw.annotations_at_tier(project.root, TIER_RENDER_PROFILE)
    profile = Profile(stored[-1].body["profile"]) if stored else DEFAULT_PROFILE
    results = []

    def run(transform, *primary, context=None, force=False):
        results.append(
            _execute(transform, project, *primary, context=context, force=force)
        )
        if not results[-1].annotations:
            raise RuntimeError(f"{transform.name} produced nothing to design on")
        return results[-1].annotations[0]

    with nw.freshness_pass():
        try:
            config = commit_sound_design_config(project, sound_design, profile=profile)
            designed = _design_sound(
                run, nw.get_transform(SOUND_DESIGN_TRANSFORM), episode, config
            )
            register_sound_design(project, designed)
        except Exception as exc:  # annotated and re-raised, never swallowed
            exc.weave_receipt = WeaveReceipt.of(episode, results, failed=True)
            raise
    if not return_receipt:
        return designed
    return WeaveReceipt.of(episode, results, sound_design=designed)


@dataclass(frozen=True)
class WeaveReceipt:
    """What one :func:`weave_project` run produced and spent.

    The sums of the ``TransformResult`` of every stage the run executed.
    ``cost_usd_actual`` is the **rate estimate** of what was synthesized
    (:mod:`braidio.cost`; ``0.0`` for a stage that reused its render or hit the
    synthesis cache), not an ElevenLabs invoice. ``has_unknown_costs`` is
    ``True`` when some executed stage could not be priced (an unpriced rate,
    even on a reuse, a stage that failed, or a non-finite total), so
    ``cost_usd_actual`` is then a
    lower bound, never a reading of "free". ``episode`` is ``None`` only on
    the partial receipt a failed run attaches to its exception.
    """

    episode: Annotation | None
    cost_usd_actual: float = 0.0
    cache_hit_savings_usd: float = 0.0
    has_unknown_costs: bool = False
    #: The episode's ``sound-design/v1`` node when the run designed one
    #: (``weave_project(sound_design=...)``, braidio#161); ``None`` otherwise.
    sound_design: Annotation | None = None

    #: ``True`` when ``weave_project(delivery=...)`` named a delivery that was
    #: not applied, because the project was already voiced and keeping its
    #: model and settings is what stops a re-bill (braidio#135, #192).
    #: ``config=`` re-voices on purpose.
    delivery_kept: bool = False

    @classmethod
    def of(
        cls,
        episode,
        results,
        *,
        failed: bool = False,
        sound_design=None,
        delivery_kept: bool = False,
    ) -> "WeaveReceipt":
        """The receipt of ``episode`` over the stages' ``results``.

        ``failed``: a stage raised after these ``results``; what it spent is
        not in them, so the total is a lower bound. The totalling rule is nw's
        (``nw.transforms.total_cost``), which also reads a non-finite sum as
        unknown.
        """
        total = total_cost(results, failed=failed)
        return cls(
            episode=episode,
            cost_usd_actual=total.cost_usd_actual,
            cache_hit_savings_usd=total.cache_hit_savings_usd,
            has_unknown_costs=total.has_unknown_costs,
            sound_design=sound_design,
            delivery_kept=delivery_kept,
        )


def _design_sound(run, transform, woven, config):
    """Run nw's sound-design Transform over the episode; when its cached mix was
    pruned from falaw's content store (:class:`nw.transforms.sound_design.SoundDesignMixGone`),
    design again once with ``force=True`` instead of wedging every re-weave
    (braidio#228). That is a real re-design, so a spend of unknown size: nw
    totals it as ``has_unknown_costs`` on the receipt."""
    from nw.transforms.sound_design import SoundDesignMixGone

    context = {config.body_schema_uri: (config,)}
    try:
        return run(transform, woven, context=context)
    except SoundDesignMixGone:
        return run(transform, woven, context=context, force=True)


def _execute(transform, project, *primary, secrets=None, context=None, force=False):
    """``plan`` then ``execute`` one transform over ``primary``; its ``TransformResult``.

    ``secrets`` is offered only when there is one — the Transform's ``execute``
    then declares the keyword or it is a caller bug worth a ``TypeError``.
    ``context`` is for a Transform that reads its context from its inputs
    rather than from the graph (nw's sound design reads its config there).
    """
    inputs = TransformInputs(primary=tuple(primary), context=context or {})
    plan, skeleton = transform.plan(project, inputs)
    kwargs = {} if secrets is None else {"secrets": secrets}
    if force:
        kwargs["force"] = True
    return transform.execute(project, plan, skeleton, **kwargs)


def _run(transform, project, *primary, secrets=None):
    """``plan`` then ``execute`` one transform over ``primary``; return its output."""
    return _execute(transform, project, *primary, secrets=secrets).annotations[0]
