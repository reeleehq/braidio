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

from contextlib import contextmanager
from typing import Optional

from nw import GenreOp, GenreOpRefused, register_genre_ops

from braidio import commentary_rules as rules
from braidio.commentary_rules import COST_NOTE  # noqa: F401 - re-exported
from braidio.jsonio import script_from_json, to_json
from braidio.rights import DEFAULT_PROFILE
from braidio.wire_limits import (  # noqa: F401 - re-exported: the tools share these
    DEFAULT_DELIVERY,
    MAX_DESIGN_EVENTS,
    MAX_DESIGN_USD,
)

COMMENTARY_WEAVE_SLUG = "commentary_weave"

#: The read op every writing op names in ``invalidates``.
STATUS_OP = "project_status"


class CommentaryOpRefused(GenreOpRefused):
    """A commentary op declined: a bad argument or a script this host cannot take."""


@contextmanager
def _refusals():
    """The shared rules' :class:`~braidio.commentary_rules.Refused` as this genre's refusal."""
    try:
        yield
    except rules.Refused as exc:
        raise CommentaryOpRefused(str(exc)) from exc


def _format(format_id: Optional[str]):
    with _refusals():
        return rules.format_for(format_id)


def _profile(profile: str):
    with _refusals():
        return rules.profile_for(profile)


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
    with _refusals():
        return rules.render_models(fmt, delivery)


def _graph_models(project, fmt) -> tuple:
    """The models the GRAPH voices with: the project's weave config, the format's cast."""
    return rules.graph_models(project, fmt)


def _cost(scr, profile: str, *, model_id: str, dialogue_model_id: str) -> dict:
    """The estimate of the beats that WILL render under ``profile`` (rate estimate)."""
    with _refusals():
        return rules.price_beats(
            scr, profile, model_id=model_id, dialogue_model_id=dialogue_model_id
        )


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

    Priced at what this project's weave bills: the model the project is voiced with
    (a voiced project keeps its first), and the ``format_id``'s cast. This weave
    takes no ``delivery``: one passed is reported in ``delivery_ignored_reason``,
    never priced. ``profile`` is the rights profile you will render with. Characters
    are exact; dollars are a rate estimate.
    """
    import braidio

    fmt = _format(format_id)
    model_id, dialogue_model_id = _render_models(fmt, delivery)
    ignored = None
    if project is not None:
        # price what this project's weave bills: its graph model (a voiced project
        # keeps its first), and the genre weave takes no delivery (braidio#276)
        model_id, ignored = rules.weave_estimate_model(
            project, fmt, delivery, delivery_applies=False
        )
    roll = braidio.estimate_cost(
        _script(script),
        model_id=model_id,
        dialogue_model_id=dialogue_model_id,
        profile=_profile(profile),
    )
    out = to_json(roll)
    out["summary"] = roll.summary
    if ignored is not None:
        out["delivery_ignored_reason"] = ignored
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
            **rules.weave_spend(receipt),
        }
    except Exception as exc:  # noqa: BLE001 - not swallowed: carry the spend, re-raise
        # the weave billed already: a failure reporting it must still meter it
        exc.weave_receipt = receipt
        raise


def _cap(max_usd) -> float:
    """``max_usd`` as a finite positive float within :data:`MAX_DESIGN_USD`."""
    with _refusals():
        return rules.spend_cap(max_usd)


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
    cap = _cap(max_usd)
    with _refusals():
        design = rules.sound_design_for(
            cap=cap, allow_generate=allow_generate, max_events=max_events
        )
        receipt = rules.run_sound_design(project, design, cap=cap)
    return rules.sound_design_result(receipt, design, cap=cap)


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
