"""Transforms that pay inside ``execute`` declare ``quote`` (braidio#278).

A Transform that plans an empty Plan and spends in ``execute`` reads as a known
$0 to a host that prices a stage from its Plan, unless it declares ``quote``.
"""

from __future__ import annotations

import nw
from nw import BaseTransform

import braidio.transforms  # noqa: F401  (registers the Transforms this test walks)

NO_PROVIDER_SPEND = {
    "beat_to_voice_assignment.default": "pure data",
    "episode_to_sound_design.foley": "its spend is the Plan's own call, priced None (unknown)",
    "segment_extraction.ffmpeg": "local ffmpeg",
    "video_cut.finish": "local ffmpeg",
    "video_cut.render": "local ffmpeg",
    "video_panels.plan": "local selection",
    "weave_to_episode.default": "local mix",
}
"""Transforms that override ``execute`` and spend no provider money outside the Plan."""


def test_every_braidio_transform_that_executes_declares_quote_or_is_known_free():
    undeclared, checked = [], []
    for name in nw.list_transforms():
        cls = type(nw.get_transform(name))
        if not cls.__module__.startswith("braidio"):
            continue
        if cls.execute is BaseTransform.execute:
            continue
        checked.append(name)
        if cls.quote is BaseTransform.quote and name not in NO_PROVIDER_SPEND:
            undeclared.append(name)
    assert {"narration_render.tts", "dialogue_render.tts"} <= set(checked)  # the walk saw them
    assert undeclared == [], (
        f"{undeclared} override execute but declare no quote: a host would price "
        "them as free. Declare quote(), or list the name in NO_PROVIDER_SPEND."
    )


def test_a_backend_with_no_rate_quotes_unknown_not_free():
    from braidio.transforms._quote import PlannedPrices

    prices = PlannedPrices()
    import uuid

    a, b = uuid.uuid4(), uuid.uuid4()
    prices.remember(a, 0.5)
    prices.remember(b, None)  # an unregistered backend: unpriced
    assert prices.total([a]) == 0.5
    assert prices.total([a, b]) is None
    assert prices.total([uuid.uuid4()]) is None  # never planned here


def test_the_memory_is_bounded():
    import uuid

    from braidio.transforms._quote import PlannedPrices

    prices = PlannedPrices(maxsize=2)
    ids = [uuid.uuid4() for _ in range(3)]
    for i in ids:
        prices.remember(i, 1.0)
    assert prices.total([ids[0]]) is None and prices.total(ids[1:]) == 2.0
