"""``commentary_weave``'s operations in nw's catalogue (braidio#206).

A browser host serves ``/api/genre-ops`` from ``nw.genre_ops``; these tests pin what a
host derives its gates from: the ops' names, effects and spend flags match the MCP
tools they mirror, the spends have a quote, and the ops answer like their tools.
"""

from __future__ import annotations

import subprocess
import sys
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


def test_the_api_key_is_the_hosts_never_a_clients():
    weave = _op("weave_project")
    assert "api_key" not in weave.params_schema["properties"]
    assert weave.host_params == ("api_key",)


def test_estimate_cost_answers_like_the_tool():
    from braidio.mcp import tools

    mine = _op("estimate_cost").run(None, {"script": SCRIPT, "format_id": "solo_explainer"})
    theirs = tools.estimate_cost(SCRIPT, format_id="solo_explainer")
    assert mine == theirs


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
    with pytest.raises(nw.GenreOpRefused, match="not both"):
        _op("estimate_cost").run(project, {"script": SCRIPT, "format_id": "panel", "delivery": "narration"})


def test_weave_is_quoted_and_the_host_key_reaches_the_weave(project, monkeypatch):
    quote = _op("weave_project").price(project, {"script": SCRIPT})
    assert quote.to_dict()["status"] == "quoted" and quote.to_dict()["usd"] > 0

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


def test_importing_the_ops_pulls_no_mcp_layer():
    code = (
        "import sys\n"
        "sys.modules['fastmcp'] = None\n"
        "import braidio.genre_ops, braidio.genre\n"
        "assert 'braidio.mcp' not in sys.modules\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
