"""The rules a commentary production's spend runs by: one copy, two surfaces.

Two surfaces drive the same production: the MCP connector's ``braidio_*`` tools
(:mod:`braidio.mcp.tools`) and the ``commentary_weave`` genre ops
(:mod:`braidio.genre_ops`, which a browser host serves). Both price a script, validate
a sound-design cap, voice a weave with a model and meter a failed run's partial spend by
the same rules, so the rules live here (braidio#268) and each surface only translates
:class:`Refused` into its own error (``ToolError`` / ``CommentaryOpRefused``).

Import-safe: it needs neither ``fastmcp`` nor ``nw`` (the free ``estimate_cost`` tool
runs without the nw layer), and braidio's core is imported lazily in the functions.
A refusal's text is what both surfaces show a caller, so a tool pins it in its tests.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Optional

from braidio.wire_limits import DEFAULT_DELIVERY, MAX_DESIGN_EVENTS, MAX_DESIGN_USD

#: What the two spend figures of a weave mean, for whoever reads the result.
COST_NOTE = (
    "cost_usd estimates synthesizing the whole script; cost_usd_actual is what "
    "this run synthesized (0 when every take was reused)"
)


class Refused(ValueError):
    """A rule declined an argument; the message names the choices."""


def format_for(format_id: Optional[str]):
    """The :class:`~braidio.formats.Format` for ``format_id`` (``None`` = none)."""
    import braidio

    if format_id is None:
        return None
    if format_id not in braidio.FORMATS:
        raise Refused(
            f"unknown format {format_id!r}; use one of {sorted(braidio.FORMATS)}"
        )
    return braidio.FORMATS[format_id]


def profile_for(profile: str):
    """The :class:`~braidio.rights.Profile` for ``profile``, or a refusal naming the choices."""
    from braidio import Profile

    try:
        return Profile(profile)
    except ValueError:
        raise Refused(
            f"unknown profile {profile!r}; use one of {sorted(p.value for p in Profile)}"
        ) from None


def delivery_for(name: str):
    """The :class:`braidio.Delivery` a delivery/register preset ``name`` resolves to."""
    from braidio.delivery import as_delivery

    try:
        return as_delivery(name)
    except (TypeError, ValueError) as exc:
        raise Refused(str(exc)) from exc


def render_models(fmt, delivery: Optional[str] = None) -> tuple:
    """``(narration model_id, dialogue model_id)`` a one-shot render voices with.

    The named ``delivery`` when given (it wins over the format's), else the format's
    narration delivery, else :data:`~braidio.wire_limits.DEFAULT_DELIVERY`; the format's
    cast, else ``DEFAULT_CAST``. Stated once, so ``estimate_cost`` prices exactly what
    ``render_format`` / ``render_production`` will submit (braidio#175).
    """
    from braidio.conversation import DEFAULT_CAST

    if delivery is not None or fmt is None:
        narration = delivery_for(delivery if delivery is not None else DEFAULT_DELIVERY)
    else:
        narration = fmt.narration_delivery
    cast = fmt.cast if fmt is not None and fmt.cast is not None else DEFAULT_CAST
    return narration.model_id, cast.model_id


def graph_config(
    project, fmt, *, delivery: Optional[str] = None, warn: bool = True
):
    """The weave config the GRAPH voices ``project`` with (a bare one when it has none).

    A project already voiced keeps its narration model and ignores a later ``delivery``.
    """
    import braidio

    return (
        braidio.transforms.resolve_config(
            project,
            fmt,
            delivery=None if delivery is None else delivery_for(delivery),
            fallback_delivery=None,
            warn=warn,
        )
        or braidio.WeaveConfig()
    )


def delivery_ignored_reason(
    model_id: str, delivery: str, *, delivery_applies: bool = True
) -> str:
    """Why a ``delivery`` was not applied: said by the weave result and by the quote,
    one wording. A weave that takes no delivery says that, not "already voiced"."""
    if not delivery_applies:
        return (
            f"this weave takes no delivery, so {delivery!r} was not applied; "
            f"the project is priced at {model_id}"
        )
    return (
        f"this project was already voiced with {model_id}; "
        f"delivery {delivery!r} was not applied"
    )


def weave_estimate_model(
    project, fmt, delivery: Optional[str], *, delivery_applies: bool = True
) -> tuple:
    """``(narration model_id, delivery_ignored_reason or None)`` a weave of ``project``
    bills at, so a quote prices what the weave will (braidio#276).

    A project already voiced keeps the model it was first voiced with
    (:func:`graph_config`), and a weave that takes no ``delivery`` never applies one
    (``delivery_applies=False``): either way a ``delivery`` that names another model
    is reported as ignored, not priced.
    """
    model_id = graph_config(
        project,
        fmt,
        delivery=delivery if delivery_applies else None,
        warn=False,  # the quote says it, in ``delivery_ignored_reason``
    ).model_id
    # a weave that takes no delivery drops every one it is given (its voice settings
    # too), so it is reported even when the model happens to match
    ignored = delivery is not None and (
        not delivery_applies or model_id != delivery_for(delivery).model_id
    )
    return model_id, (
        delivery_ignored_reason(model_id, delivery, delivery_applies=delivery_applies)
        if ignored
        else None
    )


def graph_models(project, fmt) -> tuple:
    """The models the GRAPH voices with: the project's weave config, the format's cast."""
    from braidio.conversation import DEFAULT_CAST

    cast = fmt.cast if fmt is not None and fmt.cast is not None else DEFAULT_CAST
    return graph_config(project, fmt).model_id, cast.model_id


def price_beats(scr, profile: str, *, model_id: str, dialogue_model_id: str) -> dict:
    """The estimate of the beats that WILL render under ``profile`` (a rate estimate).

    :func:`braidio.cost.price_plan` over :func:`braidio.plan_production` (the SSOT for the
    rights projection: under ``"published"`` dropped clips cost nothing and synthesized
    substitutes are billed), at the models the render submits. Characters are exact.
    """
    import braidio
    from braidio.cost import price_plan

    roll = price_plan(
        braidio.plan_production(scr, profile_for(profile)),
        model_id=model_id,
        dialogue_model_id=dialogue_model_id,
    )
    return {
        "cost_usd": roll.usd,
        "characters": roll.characters,
        "unpriced": roll.unpriced,
        "cost_basis": "estimate",
    }


def weave_spend(receipt) -> dict:
    """What a weave actually synthesized, for the spend ledger (braidio#159).

    ``cost_usd_actual`` is what *this* run synthesized (``0.0`` on a re-run that reused
    every render), ``None`` when some stage could not be priced, so a ledger falls back
    to the estimate rather than recording an unknown spend as free. A run that fails
    part-way reports nothing here: its partial spend is on the exception
    (``exc.weave_receipt``).
    """
    return {
        "cost_usd_actual": (
            None if receipt.has_unknown_costs else round(receipt.cost_usd_actual, 6)
        ),
        "cache_hit_savings_usd": round(receipt.cache_hit_savings_usd, 6),
        "cost_note": COST_NOTE,
    }


def spend_cap(max_usd) -> float:
    """``max_usd`` as a finite positive float within :data:`MAX_DESIGN_USD` (mandatory)."""
    try:
        cap = float(max_usd)
    except (TypeError, ValueError):
        cap = float("nan")
    if not math.isfinite(cap) or cap <= 0:
        raise Refused("max_usd must be a positive number of USD")
    if cap > MAX_DESIGN_USD:
        raise Refused(f"max_usd is capped at {MAX_DESIGN_USD:g} USD per call")
    return cap


def sound_design_for(*, cap: float, allow_generate: bool, max_events: Optional[int]):
    """The :class:`~braidio.sound_design.SoundDesign` a capped call asks for."""
    from braidio.sound_design import DFLT_MAX_EVENTS, SoundDesign

    events = DFLT_MAX_EVENTS if max_events is None else int(max_events)
    if not 1 <= events <= MAX_DESIGN_EVENTS:
        raise Refused(f"max_events must be between 1 and {MAX_DESIGN_EVENTS}")
    return SoundDesign(
        max_events=events, max_usd=cap, allow_generate=bool(allow_generate)
    )


def run_sound_design(project, design, *, cap: float):
    """Design the project's sound; a failure carries the spend bound for the ledger.

    ``ValueError`` (no episode yet, a bad knob) and a missing foley are :class:`Refused`
    (before any spend). Any other failure is re-raised with its receipt's unknown spend
    raised to ``cap``: foley may have spent, and the cap is the bound to record.
    """
    import braidio

    try:
        return braidio.transforms.design_project_sound(
            project, design, return_receipt=True
        )
    except (ValueError, ModuleNotFoundError) as exc:
        raise Refused(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - re-raised: foley may have spent; the cap bounds it
        partial = getattr(exc, "weave_receipt", None)
        if partial is not None and partial.has_unknown_costs:
            exc.weave_receipt = replace(
                partial, cost_usd_actual=max(partial.cost_usd_actual, cap)
            )
        raise


def sound_design_result(receipt, design, *, cap: float) -> dict:
    """The surface-independent result of a sound design.

    foley's spend is a bound, not a reading: when the receipt cannot price it, the ledger
    records the cap (``cost_usd``) as the upper bound, never ``0.0``; a priced run
    reports ``cost_usd_actual`` too. Any failure building it carries the bound.
    """
    from braidio.transforms import sound_design_row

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
