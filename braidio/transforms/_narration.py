"""``narration_render.tts`` — synthesize one narration beat to audio.

A **local-render** Transform (no fal call): ``plan`` returns a zero-call
``Plan`` + a ``narration-render/v1`` skeleton carrying a ``cache_key`` over
the audio-affecting inputs; ``execute`` synthesizes via ``braidio.narrate``
(ElevenLabs), unless an identical ``cache_key`` already has an artifact
(compare-and-skip). It derives from ``[beat, voice-assignment, weave-config]``.

A beat a person recorded is the exception (braidio#86): when the beat has a
``take-override/v1`` made against its current text
(:func:`braidio.transforms._takes.take_override_for`), the render derives from
``[beat, voice-assignment, take-override]`` instead, its ``cache_key`` is
``upload:<artifact_id>`` and ``source`` is ``"upload"``, and ``execute``
completes it from the recording: no synthesis, no spend. The weave-config is
not a parent then, because nothing it decides reaches a recording; the
voice-assignment still is, because the episode reads the speaker from it.

The skeleton's ``provenance.was_derived_from`` records exactly those inputs;
``execute`` re-resolves them from the graph (it receives no ``inputs``) and
writes the completed node through ``project.graph`` so ``nw.stale_after``
sees it.

A caller's ElevenLabs key reaches the synthesis through ``execute(secrets=)``
— nw's per-caller credential seam — as ``secrets["elevenlabs"]``, and nowhere
else: not the node, not provenance, not the ``cache_key`` (a key is not an
audio-affecting input). ``None`` falls back to the process environment
(reeleehq/braidio#58).
"""

from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from falaw import Plan
from lacing import Annotation
from nw import BaseTransform, TransformInputs, TransformResult, register_transform
from nw.transforms._provenance import derive_provenance

from braidio.bodies._domain import NARRATIVE_BEAT_V1
from braidio.bodies._render_nodes import (
    WEAVE_CONFIG_V1,
    VOICE_ASSIGNMENT_V1,
    NARRATION_RENDER_V1,
    NARRATION_SOURCE_UPLOAD,
    TAKE_OVERRIDE_V1,
    NarrationRenderBodyV1,
)
from braidio.cost import backend_cost_usd
from braidio.transforms._quote import PlannedPrices
from braidio.delivery import model_supports_speed
from braidio.render import narrate_turns, plan_beat_turns
from braidio.tts import (
    DEFAULT_MODEL_ID,
    DEFAULT_VOICE_ID,
    ElevenLabsVoice,
    voice_for,
    voice_native_break_s,
)
from braidio.weave_config import WeaveConfig
from braidio.transforms._common import (
    settle_take,
    TIER_NARRATIVE_BEAT,
    TIER_VOICE_ASSIGNMENT,
    TIER_WEAVE_CONFIG,
    TIER_NARRATION_RENDER,
    TIER_TAKE_OVERRIDE,
    beat_ordinal,
    singleton,
    graph_index,
    resolve_parents,
    require_tier,
    adopt_output,
    cached_output,
    fresh_equivalent,
    audio_artifact,
    safe_duration,
    file_url,
    elevenlabs_key,
)
from braidio.transforms._takes import take_override_for, upload_cache_key

from braidio.transforms._voice import current_voice_assignment

NAME = "narration_render.tts"


def _narration_cache_key(
    transform,
    text: str,
    voice_id: str,
    model_id: str,
    settings,
    turns=(),
    *,
    tts=None,
    language_code=None,
) -> str:
    """The output identity for one TTS render — nw's shared derivation.

    ``nw.transforms.cache_key`` folds ``impl_version`` with the same
    omit-if-default rule as the falaw salt, so keys are byte-identical to
    the hand-rolled predecessor until this transform's first real behaviour
    bump — which is then the first salt (nw#54; drift in the previous
    private ``mixing._cache`` import would have silently changed cache keys
    on PAID calls).

    ``turns`` is the paced plan (:func:`_beat_turns`): what is synthesized when
    the config paces narration. Unpaced, it is empty and adds nothing, so an
    unpaced project keeps its keys. ``tts`` (a registered backend name,
    braidio#132) is folded in only when set, by the same rule: an ElevenLabs
    project keeps its keys, and switching backends changes every one.
    """
    from nw.transforms import cache_key as transform_cache_key

    parts = [
        "narration",
        text,
        voice_id,
        model_id,
        json.dumps(settings or {}, sort_keys=True),
    ]
    if turns:
        parts.append(json.dumps([asdict(t) for t in turns], sort_keys=True))
    if tts:
        parts.append(f"tts={tts}")
    if language_code:  # same absence rule: an unset language keeps old keys
        parts.append(f"language_code={language_code}")
    return transform_cache_key(transform, *parts)


def _speak_beat(
    text: str,
    out_path: Path,
    *,
    tts: str | None,
    turns,
    api_key,
    voice_id: str,
    model_id: str,
    settings,
    language_code: str | None = None,
) -> tuple[Path, bool]:
    """Synthesize one beat → ``(audio path, was_cached)``.

    Through :func:`braidio.tts.voice_for`: ElevenLabs (``was_cached``: mixing
    served it from disk), or the registered backend ``tts`` (never cached; its
    file carries the format it reported). Paced ``turns`` are one call each,
    concatenated into ``out_path``.
    """
    voice = voice_for(tts)
    cached: list[bool] = []

    def synthesize(turn_text, turn_path, **kwargs):
        path, hit = voice.narrate(
            turn_text, turn_path, return_cache_status=True, **kwargs
        )
        cached.append(hit)
        return path

    kwargs = dict(api_key=api_key, voice_id=voice_id, model_id=model_id)
    if language_code:
        kwargs["language_code"] = language_code
    if turns:  # paced: one call per turn, real silence between (braidio#118)
        paced = narrate_turns(
            turns,
            stem=out_path.with_suffix(""),
            voice_settings=settings,
            narrate_fn=synthesize,
            **kwargs,
        )
        # one turn and no gap is that turn's own file, in the backend's format
        final = out_path.with_suffix(Path(paced).suffix)
        shutil.move(paced, final)
        for leftover in out_path.parent.glob(f"{out_path.stem}-turn*"):
            leftover.unlink()  # per-turn parts and gaps: only the mix is a node
        return final, bool(cached) and all(cached)
    path = synthesize(text, out_path, voice_settings=settings, **kwargs)
    return settle_take(path, out_path), bool(cached) and all(cached)


def _beat_settings(beat, config: dict) -> dict:
    """The beat's own voice settings, else the config's — the fast path's rule."""
    return beat.body.get("voice_settings") or config.get("voice_settings", {})


def _beat_turns(beat, config: dict, *, model_id: str, settings: dict) -> list:
    """The beat's paced turns — ``[]`` when the config does not pace narration.

    The fast path's planner (:func:`braidio.render.plan_beat_turns`), so a
    ``segmentation_unit`` other than ``"beat"`` cuts a beat the same way on both
    paths. Seeded by the beat's script position (``beat_id`` here,
    ``PlannedBeat.from_index`` on the fast path), which a dropped beat leaves
    unchanged.
    """
    return plan_beat_turns(
        beat.body.get("text", ""),
        config=WeaveConfig.from_snapshot(config),
        supports_speed=model_supports_speed(model_id),
        settings=settings,
        seed_offset=beat_ordinal(beat),
        # by name, not by resolving the backend: a cached render must plan the
        # same turns without the backend being registered
        native_break_s=(
            0.0
            if config.get("tts")
            else voice_native_break_s(ElevenLabsVoice(), model_id)
        ),
    )


@dataclass(frozen=True)
class _RenderInputs:
    """Everything one narration render is decided by, read once from its parents."""

    text: str
    voice_id: str
    model_id: str
    settings: dict
    turns: list
    tts: str | None  # a registered voice backend, else ElevenLabs (braidio#132)
    language_code: str | None = None

    def cache_key(self, transform) -> str:
        return _narration_cache_key(
            transform,
            self.text,
            self.voice_id,
            self.model_id,
            self.settings,
            self.turns,
            tts=self.tts,
            language_code=self.language_code,
        )


def _render_inputs(beat, va, cfg) -> _RenderInputs:
    """The render's inputs from its beat, voice assignment and weave-config.

    ``plan`` and ``execute`` both read them here, so the cache key ``plan``
    records and the audio ``execute`` synthesizes cannot drift apart
    (braidio#120 item 4: they used to recompute voice, settings and turns
    each on their own).
    """
    config = cfg.body.get("config", {})
    model_id = config.get("model_id", DEFAULT_MODEL_ID)
    settings = _beat_settings(beat, config)
    return _RenderInputs(
        text=beat.body.get("text", ""),
        voice_id=va.body.get("voice_id") or DEFAULT_VOICE_ID,
        model_id=model_id,
        settings=settings,
        turns=_beat_turns(beat, config, model_id=model_id, settings=settings),
        tts=config.get("tts"),
        language_code=config.get("language_code"),
    )


@register_transform(NAME)
class NarrationRenderTTS(BaseTransform):
    """Narrative beat (+ voice-assignment + weave-config, or + its take-override)
    → ``narration-render/v1``."""

    name = NAME
    input_kinds = (
        NARRATIVE_BEAT_V1,
        VOICE_ASSIGNMENT_V1,
        WEAVE_CONFIG_V1,
        TAKE_OVERRIDE_V1,
    )
    output_kind = NARRATION_RENDER_V1

    def __init__(self):
        self._prices = PlannedPrices()

    def quote(self, skeletons, *, params=None):
        """What ``execute`` pays the voice provider, outside the (empty) Plan: the
        planned text's rate (unknown for a skeleton this instance did not plan,
        or a backend with no rate), and nothing for a person's recording."""
        return self._prices.total(s.id for s in skeletons)

    def plan(
        self, project, inputs: TransformInputs, *, params=None
    ) -> tuple[Plan, tuple[Annotation, ...]]:
        beat = inputs.primary[0]
        va = current_voice_assignment(project, beat)
        override = take_override_for(project, beat)
        if override is not None:
            # A person's recording speaks this beat: the key names those bytes
            # and nothing a synthesis setting decides (braidio#86).
            body = NarrationRenderBodyV1(
                cache_key=upload_cache_key(override.body["artifact_id"]),
                source=NARRATION_SOURCE_UPLOAD,
            )
            context = {VOICE_ASSIGNMENT_V1: (va,), TAKE_OVERRIDE_V1: (override,)}
            price = 0.0
        else:
            cfg = singleton(project, TIER_WEAVE_CONFIG)
            r = _render_inputs(beat, va, cfg)
            body = NarrationRenderBodyV1(cache_key=r.cache_key(self))
            price = backend_cost_usd(r.text, tts=r.tts, model_id=r.model_id)
            context = {VOICE_ASSIGNMENT_V1: (va,), WEAVE_CONFIG_V1: (cfg,)}

        full = TransformInputs(primary=(beat,), context=context)
        skeleton = Annotation(
            id=uuid.uuid4(),
            tier=TIER_NARRATION_RENDER,
            reference=beat.reference,
            body=body.model_dump(),
            body_schema_uri=NARRATION_RENDER_V1,
            provenance=derive_provenance(self, full, attributed_to="agent:braidio"),
        )
        self._prices.remember(skeleton.id, price)
        return Plan(calls=()), (skeleton,)

    def execute(
        self,
        project,
        plan: Plan,
        skeleton: tuple[Annotation, ...],
        *,
        use_cache: bool = True,
        force: bool = False,
        secrets=None,
    ) -> TransformResult:
        skel = skeleton[0]
        cache_key = skel.body["cache_key"]
        parents = resolve_parents(skel, graph_index(project))
        override = next((p for p in parents if p.tier == TIER_TAKE_OVERRIDE), None)
        if override is not None:
            return _speak_from_override(
                project, skel, override, reuse=use_cache and not force
            )
        beat = require_tier(parents, TIER_NARRATIVE_BEAT)
        va = require_tier(parents, TIER_VOICE_ASSIGNMENT)
        cfg = require_tier(parents, TIER_WEAVE_CONFIG)
        r = _render_inputs(beat, va, cfg)
        # ElevenLabs bills per character — the only real spend here. A rate ESTIMATE
        # (== live-call spend; may over-report on a lower-level mixing-cache hit that
        # braidio can't yet detect — reeleehq/braidio#8).
        cost = backend_cost_usd(r.text, tts=r.tts, model_id=r.model_id)

        if use_cache and not force:
            # Idempotent re-run: the same render over the same, still-fresh
            # inputs is the node already there.
            existing = fresh_equivalent(project, skel)
            reused = existing is not None  # an adopted node is written, not reused
            if existing is None:
                # The audio is already made under this key, but the node that
                # made it may describe parents since replaced or removed
                # (re-ingest, braidio#51): complete THIS skeleton with its
                # artifact rather than hand the episode a dangling member.
                hit = cached_output(project, TIER_NARRATION_RENDER, cache_key)
                if hit is not None:
                    existing = adopt_output(skel, hit)
                    project.graph.add_annotation(existing)
            if existing is not None:
                # No synthesis: $0 spent, and the estimate is what caching saved
                # — or, unpriced, an unknown amount: say so rather than $0.
                return TransformResult(
                    annotations=(existing,),
                    artifacts=(),
                    cost_usd_actual=0.0,
                    cache_hit_savings_usd=cost if cost is not None else 0.0,
                    has_unknown_costs=cost is None,
                    reused_ids=frozenset({existing.id}) if reused else frozenset(),
                )

        out_path = project.root / "data" / "tts" / f"{skel.id}.mp3"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # was_cached: mixing served this from its on-disk cache (no ElevenLabs call
        # = $0 real spend) even though our graph cache missed — braidio#8.
        # The caller's key, if the driver handed one in (nw's `secrets=` seam;
        # reeleehq/braidio#58) — else None, the process env. Never persisted:
        # not in the node, not in the cache_key.
        api_key = elevenlabs_key(secrets)
        out_path, was_cached = _speak_beat(
            r.text,
            out_path,
            tts=r.tts,
            turns=r.turns,
            api_key=api_key,
            voice_id=r.voice_id,
            model_id=r.model_id,
            settings=r.settings,
            language_code=r.language_code,
        )
        duration = safe_duration(out_path)
        artifact = audio_artifact(
            out_path,
            transform_name=self.name,
            derived_from=skel.provenance.was_derived_from,
            duration_s=duration,
            cost_usd=cost,
        )
        completed = skel.model_copy(
            update={
                "body": {
                    **skel.body,
                    "artifact_id": artifact.asset_id,
                    "url": file_url(out_path),
                    "duration_s": duration,
                }
            }
        )
        project.graph.add_annotation(completed)
        # A mixing-cache hit cost $0 in reality — report that as actual spend while
        # keeping the estimate on the Artifact (cost_usd) for prediction (braidio#8).
        # Unpriced is honest, not free: nw's cost fields are plain floats, so the
        # unknown rides on ``has_unknown_costs``, the flag every cost gate reads
        # to tell $0 from "we do not know".
        estimate = cost if cost is not None else 0.0
        return TransformResult(
            annotations=(completed,),
            artifacts=(artifact,),
            cost_usd_actual=0.0 if was_cached else estimate,
            cache_hit_savings_usd=estimate if was_cached else 0.0,
            has_unknown_costs=cost is None,
        )


def _speak_from_override(
    project, skel: Annotation, override: Annotation, *, reuse: bool
) -> TransformResult:
    """Complete ``skel`` from a person's recording: no synthesis, nothing spent.

    Never through ``cached_output``: the recording is this beat's alone, and
    its node is the override, not some render that happens to share a key.
    ``cache_hit_savings_usd`` stays ``0.0`` too: no synthesis was avoided by a
    cache, a person chose not to have one.
    """
    existing = fresh_equivalent(project, skel) if reuse else None
    reused = existing is not None  # a fresh node is returned untouched (nw#215)
    if existing is None:
        existing = skel.model_copy(
            update={
                "body": {
                    **skel.body,
                    "artifact_id": override.body["artifact_id"],
                    "url": override.body["url"],
                    "duration_s": float(override.body["duration_s"]),
                }
            }
        )
        project.graph.add_annotation(existing)
    return TransformResult(
        annotations=(existing,),
        artifacts=(),
        cost_usd_actual=0.0,
        cache_hit_savings_usd=0.0,
        has_unknown_costs=False,
        reused_ids=frozenset({existing.id}) if reused else frozenset(),
    )
