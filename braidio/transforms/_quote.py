"""What a Transform that pays inside ``execute`` quotes (nw's ``BaseTransform.quote``).

A Transform whose ``plan`` is an empty ``Plan`` and whose ``execute`` calls a
provider itself would read as a known $0 to any host that prices a stage from its
Plan (braidio#278). The hook receives only the skeletons, not the project, so
``plan`` records on each skeleton's body what its price is made of (the
characters billed, the voice backend, the model) and :func:`quote_skeletons`
prices from those alone. A host may then plan in one process and quote in
another, or quote a row it saved (braidio#281).

The price is today's rate, and an upper bound: a cache hit spends nothing. A body
with no recorded characters (written before the fields existed) is ``None``,
unknown, never free.
"""

from __future__ import annotations

from typing import Iterable, Optional

from braidio.cost import billable_chars, chars_cost_usd


def quote_fields(
    text: str, *, tts: Optional[str] = None, model_id: Optional[str] = None
) -> dict:
    """The body fields a render skeleton carries so it can be priced alone.

    Their names are :data:`braidio.transforms._common.QUOTE_KEYS`, which the reuse
    comparison leaves out: they price a render and never decide one.

    >>> quote_fields("hello", model_id="m")
    {'billable_chars': 5, 'tts': None, 'model_id': 'm'}
    """
    return {"billable_chars": billable_chars(text), "tts": tts, "model_id": model_id}


def quote_skeletons(skeletons: Iterable) -> Optional[float]:
    """USD to render ``skeletons``; ``None`` as soon as one has no known price."""
    total = 0.0
    for skeleton in skeletons:
        chars = skeleton.body.get("billable_chars")
        if chars is None:
            return None
        price = chars_cost_usd(
            chars, tts=skeleton.body.get("tts"), model_id=skeleton.body.get("model_id")
        )
        if price is None:
            return None
        total += price
    return total
