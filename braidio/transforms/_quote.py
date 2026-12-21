"""What a Transform that pays inside ``execute`` quotes (nw's ``BaseTransform.quote``).

A Transform whose ``plan`` is an empty ``Plan`` and whose ``execute`` calls a
provider itself would read as a known $0 to any host that prices a stage from its
Plan (braidio#278). The hook receives only the skeletons, not the project, so the
price (computed in ``plan``, where the project is at hand) is remembered per
skeleton id (an upper bound: a cache hit spends nothing). A skeleton this instance did not plan has no remembered price:
``None``, unknown, never free.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Optional
from uuid import UUID

DFLT_REMEMBERED = 4096
"""How many skeleton prices one Transform keeps; the oldest are forgotten first."""


class PlannedPrices:
    """A bounded ``skeleton id -> USD (or None)`` memory, filled by ``plan``."""

    def __init__(self, maxsize: int = DFLT_REMEMBERED):
        self._maxsize = maxsize
        self._prices: "OrderedDict[UUID, Optional[float]]" = OrderedDict()

    def remember(self, skeleton_id: UUID, usd: Optional[float]) -> None:
        self._prices[skeleton_id] = usd
        self._prices.move_to_end(skeleton_id)
        while len(self._prices) > self._maxsize:
            self._prices.popitem(last=False)

    def total(self, skeleton_ids) -> Optional[float]:
        """Sum over ``skeleton_ids``; ``None`` as soon as one is unknown or unremembered."""
        total = 0.0
        for sid in skeleton_ids:
            price = self._prices.get(
                sid
            )  # one read: another thread may evict between two
            if price is None:
                return None
            total += price
        return total
