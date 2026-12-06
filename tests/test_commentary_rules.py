"""The shared money rules (braidio#268): one copy, translated by each surface."""

from types import SimpleNamespace

import pytest

import braidio
from braidio import commentary_rules as rules


def test_a_refusal_is_a_value_error():
    assert issubclass(rules.Refused, ValueError)


@pytest.mark.parametrize("cap", [0, -1, float("nan"), float("inf"), "x", None])
def test_a_bad_spend_cap_is_refused(cap):
    with pytest.raises(rules.Refused, match="max_usd"):
        rules.spend_cap(cap)


def test_the_cap_is_bounded_by_the_wire_limit():
    assert rules.spend_cap(rules.MAX_DESIGN_USD) == rules.MAX_DESIGN_USD
    with pytest.raises(rules.Refused, match="capped"):
        rules.spend_cap(rules.MAX_DESIGN_USD + 1)


def test_unknown_names_are_refused_with_the_choices():
    with pytest.raises(rules.Refused, match="unknown format"):
        rules.format_for("nope")
    with pytest.raises(rules.Refused, match="unknown profile"):
        rules.profile_for("nope")
    with pytest.raises(rules.Refused):
        rules.delivery_for("no-such")
    assert rules.format_for(None) is None


def test_max_events_is_bounded():
    with pytest.raises(rules.Refused, match="max_events"):
        rules.sound_design_for(cap=1.0, allow_generate=False, max_events=0)


def test_a_failed_design_carries_the_cap_as_the_unknown_spend(monkeypatch):
    partial = braidio.WeaveReceipt(None, cost_usd_actual=0.1, has_unknown_costs=True)
    boom = RuntimeError("foley failed")
    boom.weave_receipt = partial

    def fail(*a, **k):
        raise boom

    pytest.importorskip("nw")
    monkeypatch.setattr(braidio.transforms, "design_project_sound", fail)
    with pytest.raises(RuntimeError) as err:
        rules.run_sound_design(object(), SimpleNamespace(), cap=0.5)
    assert err.value.weave_receipt.cost_usd_actual == 0.5


def test_a_missing_foley_or_episode_is_a_refusal_before_any_spend(monkeypatch):
    pytest.importorskip("nw")

    def no_episode(*a, **k):
        raise ValueError("no episode yet")

    monkeypatch.setattr(braidio.transforms, "design_project_sound", no_episode)
    with pytest.raises(rules.Refused, match="no episode yet"):
        rules.run_sound_design(object(), SimpleNamespace(), cap=0.5)
