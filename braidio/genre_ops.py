"""The operations ``commentary_weave`` offers on its projects, registered with nw.

``nw.register_genre_ops`` is the catalogue a host serves at ``/api/genre-ops``; the
reelee studio's assistant and co-director build their tools from it, so a browser can
drive a commentary production the way the MCP connector's ``braidio_*`` tools do
(braidio#206). Each op carries its ``effect``, whether it ``spends`` (and a ``quote``
for the dollars), and ``invalidates`` (the reads it makes stale), so a host derives its
gates from the row instead of from a list of its own.

Names are the MCP tools' names and the ``spends`` ops are exactly the connector's
:data:`braidio.mcp.COSTED_TOOLS` (a test pins both), and every op calls the same core
function its tool calls (``braidio.estimate_cost``, ``transforms.ingest_script``,
``braidio.weave_project``, ``transforms.design_project_sound``). What a browser host
cannot do is name a server file, so these ops take no ``source`` / bed / sting asset:
a script with segment beats is refused here and goes through the connector.

Import-safe and fastmcp-free: the ``fn`` bodies import braidio's core lazily, and a
host's ``api_key`` is a ``host_param`` no client can send.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Optional

from nw import GenreOp, GenreOpRefused, register_genre_ops

from braidio.jsonio import script_from_json, to_json
from braidio.rights import DEFAULT_PROFILE
from braidio.wire_limits import DEFAULT_DELIVERY, MAX_DESIGN_EVENTS, MAX_DESIGN_USD

COMMENTARY_WEAVE_SLUG = "commentary_weave"

#: The read op every writing op names in ``invalidates``.
STATUS_OP = "project_status"

#: What the two spend figures of a weave mean, for whoever reads the result.
COST_NOTE = (
    "cost_usd estimates synthesizing the whole script; cost_usd_actual is what "
    "this run synthesized (0 when every take was reused)"
)


class CommentaryOpRefused(GenreOpRefused):
    """A commentary op declined: a bad argument or a script this host cannot take."""


def _format(format_id: Optional[str]):
    import braidio

    if format_id is None:
        return None
    if format_id not in braidio.FORMATS:
        raise CommentaryOpRefused(
            f"unknown format {format_id!r}; use one of {sorted(braidio.FORMATS)}"
        )
    return braidio.FORMATS[format_id]


def _profile(profile: str):
    from braidio import Profile

    try:
        return Profile(profile)
    except ValueError:
        raise CommentaryOpRefused(
            f"unknown profile {profile!r}; use one of {sorted(p.value for p in Profile)}"
        ) from None


def _script(script: dict, *, needs_no_source: bool = False):
    from braidio import SegmentBeat

    try:
        scr = script_from_json(script)
    except (KeyError, TypeError, ValueError) as exc:
        raise CommentaryOpRefused(f"not a script: {exc}") from exc
    if needs_no_source and any(isinstance(b, SegmentBeat) for b in scr.beats):
        raise CommentaryOpRefused(
            "this script has segment beats, whose source media a browser cannot "
            "provide here; use a narration/dialogue script, or the connector's tools"
        )
    return scr


def _render_models(fmt, delivery: Optional[str]) -> tuple:
    """``(narration model_id, dialogue model_id)`` a one-shot render voices with."""
    from braidio.conversation import DEFAULT_CAST
    from braidio.delivery import as_delivery

    if fmt is not None:
        narration = fmt.narration_delivery
    else:
        try:
            narration = as_delivery(
                delivery if delivery is not None else DEFAULT_DELIVERY
            )
        except (TypeError, ValueError) as exc:
            raise CommentaryOpRefused(str(exc)) from exc
    cast = fmt.cast if fmt is not None and fmt.cast is not None else DEFAULT_CAST
    return narration.model_id, cast.model_id


def _graph_models(project, fmt) -> tuple:
    """The models the GRAPH voices with: the project's weave config, the format's cast."""
    import braidio
    from braidio.conversation import DEFAULT_CAST

    config = (
        braidio.transforms.resolve_config(project, fmt, fallback_delivery=None)
        or braidio.WeaveConfig()
    )
    cast = fmt.cast if fmt is not None and fmt.cast is not None else DEFAULT_CAST
    return config.model_id, cast.model_id


def _cost(scr, profile: str, *, model_id: str, dialogue_model_id: str) -> dict:
    """The estimate of the beats that WILL render under ``profile`` (rate estimate)."""
    import braidio
    from braidio.cost import price_plan

    roll = price_plan(
        braidio.plan_production(scr, _profile(profile)),
        model_id=model_id,
        dialogue_model_id=dialogue_model_id,
    )
    return {
        "cost_usd": roll.usd,
        "characters": roll.characters,
        "unpriced": roll.unpriced,
        "cost_basis": "estimate",
    }


# -- reads -----------------------------------------------------------------------------


def project_status(project) -> dict:
    """Where this production stands: beat counts, finished episodes, the next step."""
    return to_json(project.genre_status())


def estimate_cost(
    project,
    *,
    script: dict,
    format_id: Optional[str] = None,
    delivery: Optional[str] = None,
    profile: str = DEFAULT_PROFILE.value,
) -> dict:
    """Estimate the ElevenLabs cost of a script BEFORE paying for synthesis.

    Pass the ``format_id`` or ``delivery`` (not both; default narration) and ``profile``
    you will render with. Characters are exact; dollars are a rate estimate.
    """
    import braidio

    if format_id is not None and delivery is not None:
        raise CommentaryOpRefused(
            "pass format_id or delivery, not both: a format renders with its own delivery"
        )
    model_id, dialogue_model_id = _render_models(_format(format_id), delivery)
    roll = braidio.estimate_cost(
        _script(script),
        model_id=model_id,
        dialogue_model_id=dialogue_model_id,
        profile=_profile(profile),
    )
    out = to_json(roll)
    out["summary"] = roll.summary
    return out


def plan_production(
    project, *, script: dict, profile: str = DEFAULT_PROFILE.value
) -> dict:
    """Filter a script into the beats renderable under a rights profile (a dry run)."""
    import braidio

    plan = braidio.plan_production(_script(script), _profile(profile))
    return to_json(plan)


# -- writes ----------------------------------------------------------------------------


def save_script(
    project,
    *,
    script: dict,
    format_id: Optional[str] = None,
    profile: str = DEFAULT_PROFILE.value,
) -> dict:
    """Link a script's beats into the project's graph (free authoring; weave later).

    Saving again replaces the previous script beat by beat. ``format_id`` sets the
    dialogue cast. Free: no synthesis.
    """
    import braidio

    scr = _script(script, needs_no_source=True)
    fmt = _format(format_id)
    ingested = braidio.transforms.ingest_script(
        project,
        scr,
        config=braidio.transforms.resolve_config(project, fmt, fallback_delivery=None),
        structure=fmt.structure if fmt is not None else None,
        profile=_profile(profile),
        cast=fmt.cast if fmt is not None else None,
    )
    return {
        "profile": profile,
        "beats": [{"kind": k, "id": str(a.id)} for k, a in ingested.ordered],
        "dropped": list(ingested.plan.dropped),
        "substituted": list(ingested.plan.substituted),
    }


# -- renders that spend ----------------------------------------------------------------


def _quote_weave(
    project,
    *,
    script: dict,
    format_id: Optional[str] = None,
    profile: str = DEFAULT_PROFILE.value,
):
    """The estimated USD of weaving ``script`` (``None``: unpriced, which is unknown)."""
    fmt = _format(format_id)
    model_id, dialogue_model_id = _graph_models(project, fmt)
    figures = _cost(
        _script(script, needs_no_source=True),
        profile,
        model_id=model_id,
        dialogue_model_id=dialogue_model_id,
    )
    # an unpriced figure is a lower bound: unknown, never a quote (nw reads None so)
    return None if figures["unpriced"] else figures["cost_usd"]


def weave_project(
    project,
    *,
    script: dict,
    format_id: Optional[str] = None,
    profile: str = DEFAULT_PROFILE.value,
    api_key: Optional[str],
) -> dict:
    """[COSTED] Ingest a script and run the full commentary_weave pipeline.

    Renders narration and dialogue beats. Re-running re-ingests: unchanged beats reuse
    their renders; only what changed (a beat, the format/cast, the profile) is
    re-synthesized. Bills the ElevenLabs key the host supplies (``api_key``, required
    of the host so a forgotten key cannot silently bill the server's; ``None`` says
    "the server's"). The quote prices the whole script, so a re-weave that reuses every
    take is quoted high and costs less.
    """
    import braidio

    scr = _script(script, needs_no_source=True)
    fmt = _format(format_id)
    receipt = braidio.weave_project(
        project,
        scr,
        fmt=fmt,
        fallback_delivery=None,
        structure=fmt.structure if fmt is not None else None,
        profile=_profile(profile),
        api_key=api_key,
        return_receipt=True,
    )
    try:
        body = receipt.episode.body
        model_id, dialogue_model_id = _graph_models(project, fmt)
        return {
            "episode_id": str(receipt.episode.id),
            "artifact_id": body.get("artifact_id"),
            "duration_s": body.get("duration_s"),
            "profile": profile,
            **_cost(
                scr, profile, model_id=model_id, dialogue_model_id=dialogue_model_id
            ),
            "cost_usd_actual": (
                None if receipt.has_unknown_costs else round(receipt.cost_usd_actual, 6)
            ),
            "cache_hit_savings_usd": round(receipt.cache_hit_savings_usd, 6),
            "cost_note": COST_NOTE,
        }
    except Exception as exc:  # noqa: BLE001 - not swallowed: carry the spend, re-raise
        # the weave billed already: a failure reporting it must still meter it
        exc.weave_receipt = receipt
        raise


def _cap(max_usd) -> float:
    """``max_usd`` as a finite positive float within :data:`MAX_DESIGN_USD`."""
    import math

    try:
        cap = float(max_usd)
    except (TypeError, ValueError):
        cap = float("nan")
    if not math.isfinite(cap) or cap <= 0:
        raise CommentaryOpRefused("max_usd must be a positive number of USD")
    if cap > MAX_DESIGN_USD:
        raise CommentaryOpRefused(
            f"max_usd is capped at {MAX_DESIGN_USD:g} USD per call"
        )
    return cap


def _quote_design(
    project,
    *,
    max_usd: float,
    allow_generate: bool = False,
    max_events: Optional[int] = None,
) -> float:
    """The most a sound design can spend: the caller's cap (foley's spend is unpriced)."""
    return _cap(max_usd)


def design_sound(
    project,
    *,
    max_usd: float,
    allow_generate: bool = False,
    max_events: Optional[int] = None,
) -> dict:
    """[COSTED] Add sound effects to an already woven project's current episode.

    Weave first; no voice is re-synthesized. ``max_usd`` is a required spend cap (at
    most 2 USD) and the only bound, since foley may pay for an LLM step.
    ``allow_generate`` (default off) lets it pay for generated sounds.
    """
    import braidio
    from braidio.sound_design import DFLT_MAX_EVENTS, SoundDesign
    from braidio.transforms import sound_design_row

    cap = _cap(max_usd)
    events = DFLT_MAX_EVENTS if max_events is None else int(max_events)
    if not 1 <= events <= MAX_DESIGN_EVENTS:
        raise CommentaryOpRefused(
            f"max_events must be between 1 and {MAX_DESIGN_EVENTS}"
        )
    design = SoundDesign(
        max_events=events, max_usd=cap, allow_generate=bool(allow_generate)
    )
    try:
        receipt = braidio.transforms.design_project_sound(
            project, design, return_receipt=True
        )
    except (ValueError, ModuleNotFoundError) as exc:  # no episode yet / foley absent
        raise CommentaryOpRefused(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - re-raised: foley may have spent; the cap bounds it
        partial = getattr(exc, "weave_receipt", None)
        if partial is not None and partial.has_unknown_costs:
            exc.weave_receipt = replace(
                partial, cost_usd_actual=max(partial.cost_usd_actual, cap)
            )
        raise
    try:
        row = sound_design_row(receipt.sound_design)
        priced = not receipt.has_unknown_costs
        return {
            "episode_id": str(receipt.episode.id),
            "sound_design": row,
            "settings": design.to_dict(),
            "cost_usd": cap,
            "cost_usd_actual": round(receipt.cost_usd_actual, 6) if priced else None,
            "cost_basis": "actual" if priced else "cap",
        }
    except Exception as exc:  # noqa: BLE001 - the design ran (and may have billed): carry the bound
        exc.weave_receipt = replace(receipt, cost_usd_actual=cap)
        raise


COMMENTARY_WEAVE_OPS: tuple = register_genre_ops(
    COMMENTARY_WEAVE_SLUG,
    [
        GenreOp(
            STATUS_OP,
            project_status,
            title="Show where the production stands",
            effect="read",
        ),
        GenreOp(
            "estimate_cost",
            estimate_cost,
            title="Estimate what a script costs",
            effect="read",
        ),
        GenreOp(
            "plan_production",
            plan_production,
            title="Check which beats can render under a rights profile",
            effect="read",
        ),
        GenreOp(
            "save_script",
            save_script,
            title="Save the script",
            effect="write",
            invalidates=(STATUS_OP,),
        ),
        GenreOp(
            "weave_project",
            weave_project,
            title="Weave the episode",
            effect="render",
            runs="job",
            spends=True,
            quote=_quote_weave,
            host_params=("api_key",),
            invalidates=(STATUS_OP,),
        ),
        GenreOp(
            "design_sound",
            design_sound,
            title="Add sound effects",
            effect="render",
            runs="job",
            spends=True,
            quote=_quote_design,
            invalidates=(STATUS_OP,),
        ),
    ],
)
