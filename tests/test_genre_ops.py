"""``commentary_weave``'s operations in nw's catalogue (braidio#206).

A browser host serves ``/api/genre-ops`` from ``nw.genre_ops``; these tests pin what a
host derives its gates from: the ops' names, effects and spend flags match the MCP
tools they mirror, the spends have a quote, and the ops answer like their tools.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

nw = pytest.importorskip("nw")
pytest.importorskip("lacing")

import braidio  # noqa: E402
from braidio import genre_ops  # noqa: E402

SLUG = genre_ops.COMMENTARY_WEAVE_SLUG

SCRIPT = {
    "title": "Ep",
    "id_slug": "ep",
    "beats": [
        {"type": "narration", "text": "Hello there, listener."},
        {"type": "narration", "text": "A second thought follows."},
    ],
}


@pytest.fixture()
def project(tmp_path):
    from braidio.project import create_project_at

    return create_project_at(tmp_path, "ep", title="Ep")


def _op(name):
    return nw.genre_op(SLUG, name)


def test_the_genre_registers_its_ops_with_nw():
    names = [op.name for op in nw.genre_ops(SLUG)]
    assert names == [
        "project_status", "estimate_cost", "plan_production",
        "save_script", "weave_project", "design_sound",
    ]


def test_names_and_spends_match_the_mcp_tools():
    mcp = pytest.importorskip("braidio.mcp")
    ops = {op.name: op for op in nw.genre_ops(SLUG)}
    assert set(ops) <= set(mcp.TOOL_NAMES)
    # the money boundary: an op spends exactly when its tool is costed
    assert {n for n, op in ops.items() if op.spends} == set(ops) & set(mcp.COSTED_TOOLS)
    for op in ops.values():
        assert (op.effect == "render") == op.spends
        if op.spends:
            assert op.quote is not None and op.runs == "job"
        if op.effect != "read":
            assert op.invalidates == (genre_ops.STATUS_OP,)


def test_the_api_key_is_the_hosts_never_a_clients(project):
    weave = _op("weave_project")
    assert "api_key" not in weave.params_schema["properties"]
    assert weave.host_params == ("api_key",)
    # required of the host: a forgotten key must not silently bill the server's
    with pytest.raises(TypeError):
        weave.run(project, {"script": SCRIPT}, host={})


def test_the_limits_are_one_definition_shared_with_the_tools():
    mcp_tools = pytest.importorskip("braidio.mcp.tools")
    assert mcp_tools.MAX_DESIGN_USD is genre_ops.MAX_DESIGN_USD
    assert mcp_tools.MAX_DESIGN_EVENTS is genre_ops.MAX_DESIGN_EVENTS
    assert mcp_tools._DEFAULT_DELIVERY is genre_ops.DEFAULT_DELIVERY


def test_estimate_cost_answers_like_the_tool():
    from braidio.mcp import tools

    mine = _op("estimate_cost").run(None, {"script": SCRIPT, "format_id": "solo_explainer"})
    theirs = tools.estimate_cost(SCRIPT, format_id="solo_explainer")
    assert mine == theirs
    # a delivery over a format's own prices the same through both surfaces (braidio#208)
    both = {"script": SCRIPT, "format_id": "solo_explainer", "delivery": "narration"}
    assert _op("estimate_cost").run(None, both) == tools.estimate_cost(**both)


def test_save_script_writes_the_graph_and_status_follows(project):
    before = _op("project_status").run(project, {})
    assert before["next_step"]["op"] == "save_script"
    saved = _op("save_script").run(project, {"script": SCRIPT})
    assert [b["kind"] for b in saved["beats"]] and not saved["dropped"]
    after = _op("project_status").run(project, {})
    assert after["narration_beats"] == 2
    assert after["next_step"]["op"] == "weave_project"


def test_refusals_are_the_genres_own_and_name_the_choices(project):
    segment = {"title": "t", "id_slug": "t", "beats": [{"type": "segment", "reference": "c"}]}
    with pytest.raises(genre_ops.CommentaryOpRefused, match="segment beats"):
        _op("save_script").run(project, {"script": segment})
    with pytest.raises(nw.GenreOpRefused, match="unknown format"):
        _op("save_script").run(project, {"script": SCRIPT, "format_id": "nope"})
    with pytest.raises(nw.GenreOpRefused, match="unknown profile"):
        _op("plan_production").run(project, {"script": SCRIPT, "profile": "nope"})
    with pytest.raises(nw.GenreOpRefused):
        _op("estimate_cost").run(project, {"script": SCRIPT, "delivery": "no-such"})


def test_weave_is_quoted_and_the_host_key_reaches_the_weave(project, monkeypatch):
    quote = _op("weave_project").price(project, {"script": SCRIPT})
    assert quote.to_dict()["status"] == "quoted" and quote.to_dict()["usd"] > 0
    # the figure is the one the tool reports for the same project and script
    tools = pytest.importorskip("braidio.mcp.tools")
    models = genre_ops._graph_models(project, None)
    theirs = tools._render_cost(
        genre_ops._script(SCRIPT), "personal", model_id=models[0], dialogue_model_id=models[1]
    )
    assert quote.to_dict()["usd"] == theirs["cost_usd"]

    seen = {}

    def fake_weave(proj, scr, **kw):
        seen.update(kw)
        return SimpleNamespace(
            episode=SimpleNamespace(id="e1", body={"artifact_id": "a1", "duration_s": 3.0}),
            has_unknown_costs=False,
            cost_usd_actual=0.0,
            cache_hit_savings_usd=0.0,
        )

    monkeypatch.setattr(braidio, "weave_project", fake_weave)
    out = _op("weave_project").run(project, {"script": SCRIPT}, host={"api_key": "sentinel-key"})
    assert seen["api_key"] == "sentinel-key" and seen["return_receipt"] is True
    assert out["episode_id"] == "e1" and out["cost_usd_actual"] == 0.0
    assert "sentinel-key" not in repr(out)


def test_design_sound_is_capped_and_quoted_at_its_cap(project):
    assert _op("design_sound").price(project, {"max_usd": 0.5}).to_dict() == {
        "usd": 0.5, "status": "quoted",
    }
    for bad in (0, -1, 2.5):
        with pytest.raises(nw.GenreOpRefused, match="max_usd"):
            _op("design_sound").run(project, {"max_usd": bad})
    with pytest.raises(nw.GenreOpRefused, match="max_events"):
        _op("design_sound").run(project, {"max_usd": 1.0, "max_events": 99})


@dataclass(frozen=True)
class _Receipt:  # a dataclass, as the real receipt is (the metering path ``replace``s it)
    episode: object
    sound_design: object
    has_unknown_costs: bool
    cost_usd_actual: float


def _design_receipt(*, unknown=True, spent=0.0):
    return _Receipt(SimpleNamespace(id="e1"), SimpleNamespace(), unknown, spent)


def test_design_sound_success_reports_the_cap_as_a_bound(project, monkeypatch):
    from braidio import transforms

    monkeypatch.setattr(transforms, "design_project_sound", lambda p, d, **kw: _design_receipt())
    monkeypatch.setattr(transforms, "sound_design_row", lambda sd: {"artifact_id": "a"})
    out = _op("design_sound").run(project, {"max_usd": 0.5})
    assert (out["cost_usd"], out["cost_usd_actual"], out["cost_basis"]) == (0.5, None, "cap")


def test_a_design_that_fails_midway_meters_at_least_the_cap(project, monkeypatch):
    from braidio import transforms

    def boom(p, d, **kw):
        exc = RuntimeError("foley died")
        exc.weave_receipt = _design_receipt(spent=0.1)
        raise exc

    monkeypatch.setattr(transforms, "design_project_sound", boom)
    with pytest.raises(RuntimeError) as e:
        _op("design_sound").run(project, {"max_usd": 0.5})
    assert e.value.weave_receipt.cost_usd_actual == 0.5


def test_a_weave_whose_result_fails_carries_its_receipt(project, monkeypatch):
    receipt = SimpleNamespace(episode=None, has_unknown_costs=False,
                              cost_usd_actual=0.2, cache_hit_savings_usd=0.0)
    monkeypatch.setattr(braidio, "weave_project", lambda *a, **kw: receipt)
    with pytest.raises(AttributeError) as e:  # episode is None: building the result fails
        _op("weave_project").run(project, {"script": SCRIPT}, host={"api_key": None})
    assert e.value.weave_receipt is receipt


def test_an_unpriced_script_is_an_unknown_quote_not_a_cheap_one(project, monkeypatch):
    monkeypatch.setattr(
        genre_ops, "_cost", lambda *a, **kw: {"cost_usd": 0.0, "unpriced": True}
    )
    assert _op("weave_project").price(project, {"script": SCRIPT}).to_dict()["status"] == "unknown"


def test_importing_the_ops_pulls_no_mcp_layer():
    code = (
        "import sys\n"
        "sys.modules['fastmcp'] = None\n"
        "import braidio.genre_ops, braidio.genre\n"
        "assert 'braidio.mcp' not in sys.modules\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def _real_weave_setup(monkeypatch):
    """Distinct per-model rates and a fake synth, so a real weave bills a known amount."""
    from braidio.cost import MODEL_USD_PER_1K_CHARS

    monkeypatch.setitem(MODEL_USD_PER_1K_CHARS, "eleven_multilingual_v2", 0.11)
    monkeypatch.setitem(MODEL_USD_PER_1K_CHARS, "eleven_v3", 0.33)

    def _write(out):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"x")
        return out

    def narrate(text, out, *, return_cache_status=False, **kw):
        out = _write(Path(out))
        return (out, False) if return_cache_status else out

    monkeypatch.setattr(braidio, "narrate", narrate)
    monkeypatch.setattr(braidio, "weave_timeline", lambda items, out, **kw: _write(Path(out)))
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)


_THOUSAND_CHARS = {
    "title": "t",
    "id_slug": "01",
    "beats": [{"type": "narration", "text": "a" * 1000}],
}


def test_estimate_on_a_voiced_project_equals_the_weaves_quote(project, monkeypatch):
    """braidio#276: a project first voiced at one model keeps it; the estimate is priced
    there and names the ignored delivery, as the weave op's own quote does."""
    _real_weave_setup(monkeypatch)
    from braidio.jsonio import script_from_json

    braidio.weave_project(
        project,
        script_from_json(_THOUSAND_CHARS),
        delivery=braidio.DELIVERIES["v3-presenter"],
        fallback_delivery=None,
    )
    est = genre_ops.estimate_cost(
        project, script=_THOUSAND_CHARS, delivery="narration"
    )
    assert est["usd"] == pytest.approx(0.33)  # kept v3, not the delivery's v2
    assert "eleven_v3" in est["delivery_ignored_reason"]
    # the re-weave reuses every take (so bills 0); its quote prices the whole script
    billed = genre_ops.weave_project(project, script=_THOUSAND_CHARS, api_key=None)
    assert est["usd"] == pytest.approx(billed["cost_usd"])
    # no delivery asked: nothing was ignored, same price
    plain = genre_ops.estimate_cost(project, script=_THOUSAND_CHARS)
    assert plain["usd"] == pytest.approx(0.33) and "delivery_ignored_reason" not in plain


def test_estimate_on_an_unvoiced_project_matches_the_genre_weave(project, monkeypatch):
    """The genre weave takes no delivery, so a delivery is reported, never priced."""
    _real_weave_setup(monkeypatch)
    est = genre_ops.estimate_cost(
        project, script=_THOUSAND_CHARS, format_id="solo_explainer", delivery="narration"
    )
    billed = genre_ops.weave_project(
        project, script=_THOUSAND_CHARS, format_id="solo_explainer", api_key=None
    )
    assert est["usd"] == pytest.approx(billed["cost_usd_actual"])
    assert "takes no delivery" in est["delivery_ignored_reason"]
