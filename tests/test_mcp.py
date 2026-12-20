"""Tests for the braidio MCP server (``braidio.mcp``).

Skipped entirely if the ``mcp`` extra (fastmcp + py2mcp) isn't installed. Exercises
the JSON helpers, the per-user workspace (isolation + traversal safety), the
fail-closed identity/allowlist model, and the served tools end-to-end via an
in-memory FastMCP client — including that costed tools record real cost in the
usage ledger and the error path is recorded. ElevenLabs/ffmpeg work is stubbed.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

import braidio

pytest.importorskip("fastmcp")
pytest.importorskip("py2mcp")

import braidio.mcp as bmcp  # noqa: E402
from braidio.mcp import metering  # noqa: E402
from braidio.mcp._helpers import (
    script_from_json,
    source_from_json,
    to_json,
)  # noqa: E402
from braidio.mcp.workspace import Workspace  # noqa: E402
from fastmcp import Client  # noqa: E402

_NW = pytest.mark.skipif(not braidio.HAS_NW, reason="nw layer not installed")

#: Identity of the local-dev (no-OAuth) server the served-tool tests run against.
OWNER = "owner@example.com"

#: Opaque bearer value carried by the stand-in OAuth token. Never verified — the
#: tests monkeypatch the dependency that would do the verifying.
MOCK_TOKEN_VALUE = "test-access-token"

#: OAuth client the stand-in token is issued to. fastmcp's telemetry hook reads it
#: off every verified token, so it has to be present and non-empty.
MOCK_CLIENT_ID = "test-client"

#: Scopes granted to the stand-in token. braidio authorizes on the ``email``/``sub``
#: claim, not on scopes, so an empty grant is the honest default.
MOCK_SCOPES: list[str] = []


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("BRAIDIO_DATA_HOME", str(tmp_path))
    monkeypatch.delenv("BRAIDIO_TTS_USD_PER_1K_CHARS", raising=False)


def _local_server(**kw):
    """A server in explicit local-dev mode (identity = OWNER, no OAuth)."""
    kw.setdefault("local_user", OWNER)
    return bmcp.build_server(**kw)


def _call(server, tool, args):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(tool, args)

    return asyncio.run(go())


def _mock_token(monkeypatch, email, *, client_id=MOCK_CLIENT_ID, scopes=None):
    """Install a **real** ``AccessToken`` for ``email`` as the verified caller.

    It must be the genuine type, not a duck-typed stand-in carrying only ``claims``:
    fastmcp's server plumbing reads the *whole* token off every request — its
    telemetry hook touches ``token.client_id``/``token.scopes`` (catching only
    ``RuntimeError``), and ``get_access_token`` coerces foreign objects through
    ``model_dump()``, requiring ``token``/``client_id``/``scopes``. A partial double
    therefore fails every *served* tool call with an opaque ``AttributeError`` that
    has nothing to do with the behaviour under test.
    """
    import fastmcp.server.dependencies as deps
    from fastmcp.server.auth.auth import AccessToken

    token = AccessToken(
        token=MOCK_TOKEN_VALUE,
        client_id=client_id,
        scopes=list(MOCK_SCOPES if scopes is None else scopes),
        claims={"email": email},
    )
    monkeypatch.setattr(deps, "get_access_token", lambda: token)
    return token


# --- serialization ----------------------------------------------------------


def test_to_json_coerces_path_enum_dataclass():
    from braidio import Profile, Voice

    assert to_json(Path("/a/b")) == str(Path("/a/b"))  # Path -> str (platform-agnostic)
    assert to_json(Profile.PUBLISHED) == "published"
    assert to_json(Voice(id="v", name="V", gender="f")) == {
        "id": "v",
        "name": "V",
        "gender": "f",
        "accent": "",
        "note": "",
    }


def test_to_json_pydantic_and_str_fallback():
    from pydantic import BaseModel

    class M(BaseModel):
        a: int
        b: str

    assert to_json(M(a=1, b="x")) == {"a": 1, "b": "x"}

    class Weird:
        def __repr__(self):
            return "WEIRD"

    assert to_json(Weird()) == "WEIRD"  # last-resort str()


def test_to_json_rejects_bytes():
    with pytest.raises(TypeError):
        to_json(b"audio")


def test_script_from_json_dispatches_beat_types():
    script = script_from_json(
        {
            "title": "t",
            "id_slug": "01",
            "beats": [
                {"type": "narration", "text": "hi"},
                {"type": "segment", "reference": "clip"},
                {"type": "dialogue", "turns": [["A", "x"], ["B", "y"]]},
                {"type": "scene_break", "label": "act 2"},
                {"type": "segment", "reference": "key exhibit", "spotlight": True},
            ],
        }
    )
    assert [type(b).__name__ for b in script.beats] == [
        "Narration",
        "SegmentBeat",
        "Dialogue",
        "SceneBreak",
        "SegmentBeat",
    ]
    assert script.beats[2].turns == (("A", "x"), ("B", "y"))
    assert script.beats[3].label == "act 2" and script.beats[3].marker is None
    assert script.beats[4].spotlight is True


def test_script_from_json_rejects_unknown_beat_type():
    with pytest.raises(ValueError):
        script_from_json({"title": "t", "id_slug": "01", "beats": [{"type": "song"}]})


def test_source_from_json_none_and_built():
    assert source_from_json(None) is None
    src = source_from_json(
        {
            "lines": [{"index": 0, "start_s": 0.0, "end_s": 1.0, "text": "la"}],
            "asset_path": "/tmp/song.mp3",
            "song_end_s": 12.0,
        }
    )
    assert type(src).__name__ == "TimedLineSegmentSource"
    assert src.resolve("la") is not None  # a working source over the timed line


# --- workspace --------------------------------------------------------------


def test_workspace_isolates_users(tmp_path):
    a = Workspace.for_email("a@x.com", root=tmp_path)
    b = Workspace.for_email("b@x.com", root=tmp_path)
    assert a.projects_dir != b.projects_dir
    assert a.projects_dir.parent == b.projects_dir.parent


@pytest.mark.parametrize("bad", ["../escape", "a/b", "..", "", "x\x00y"])
def test_workspace_rejects_path_traversal(tmp_path, bad):
    ws = Workspace.for_email("u@x.com", root=tmp_path)
    with pytest.raises(ValueError):
        ws.project_root(bad)
    with pytest.raises(ValueError):
        ws.render_path(bad)


@_NW
def test_workspace_open_missing_and_list(tmp_path):
    ws = Workspace.for_email("u@x.com", root=tmp_path)
    assert ws.list_projects() == []
    with pytest.raises(FileNotFoundError):
        ws.open_project("nope")
    ws.create_project("p1", title="One")
    (row,) = ws.list_projects()
    assert row["project_id"] == "p1" and row["title"] == "One"
    assert row["modified"] is not None and row["created"] is None
    assert ws.open_project("p1").root == ws.project_root("p1")


# --- identity / access (fail-closed) ----------------------------------------


def test_mock_token_is_a_real_access_token(monkeypatch):
    """The test double must satisfy fastmcp's *whole* token contract, not just ``claims``.

    Guards against re-introducing a duck-typed stand-in: this asserts the real type
    and then runs the very fastmcp hook (``get_auth_span_attributes``) that a partial
    double breaks — which is what turned every served-tool test red under fastmcp 3.1.
    """
    from fastmcp.server.auth.auth import AccessToken
    from fastmcp.server.telemetry import get_auth_span_attributes

    _mock_token(monkeypatch, "user@example.com")
    # Resolve the dependency the way fastmcp itself does — a late module-attribute
    # lookup, so the patched provider (not the import-time original) is what runs.
    from fastmcp.server.dependencies import get_access_token

    token = get_access_token()
    assert isinstance(token, AccessToken)
    assert get_auth_span_attributes()["enduser.id"] == MOCK_CLIENT_ID


def test_token_email_prefers_email_claim_lowercased(monkeypatch):
    _mock_token(monkeypatch, "USER@Example.COM")
    assert metering.token_email() == "user@example.com"


def test_current_email_raises_outside_call():
    with pytest.raises(Exception):
        metering.current_email()


def test_served_uses_token_identity(monkeypatch):
    _mock_token(monkeypatch, "user@example.com")
    ledger = {}
    server = bmcp.build_server(
        ledger=ledger, allowed={"user@example.com"}
    )  # no local_user
    _call(server, "list_formats", {})
    assert next(iter(ledger.values()))["email"] == "user@example.com"


def test_fail_closed_without_token_or_local_user():
    server = bmcp.build_server(
        ledger={}, allowed={"a@b.com"}
    )  # no local_user, no token
    with pytest.raises(Exception) as ei:
        _call(server, "list_formats", {})
    assert "authentication required" in str(ei.value)


def test_deny_by_default_when_no_allowlist(monkeypatch):
    _mock_token(monkeypatch, "user@example.com")
    server = bmcp.build_server(ledger={})  # served, allowed=None, allow_any off
    with pytest.raises(Exception) as ei:
        _call(server, "list_formats", {})
    assert "allowlist" in str(ei.value)


def test_allowlist_rejects_unauthorized_caller():
    server = _local_server(ledger={}, allowed={"someone@else.com"})  # OWNER not in set
    with pytest.raises(Exception) as ei:
        _call(server, "list_formats", {})
    assert "not authorized" in str(ei.value)


# --- served tools -----------------------------------------------------------


def test_all_tools_registered():
    server = _local_server(ledger={})

    async def names():
        async with Client(server) as c:
            return {t.name for t in await c.list_tools()}

    assert asyncio.run(names()) == set(bmcp.TOOL_NAMES)
    assert len(bmcp.COSTED_TOOLS) == 8


def test_estimate_cost_tool():
    server = _local_server(ledger={})
    r = _call(
        server,
        "estimate_cost",
        {
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "a" * 1000}],
            }
        },
    )
    assert r.structured_content["characters"] == 1000
    assert r.structured_content["usd"] == pytest.approx(0.30)


def test_free_tool_records_entry_without_cost():
    ledger = {}
    server = _local_server(ledger=ledger)
    _call(server, "list_formats", {})
    entry = next(iter(ledger.values()))
    assert entry["tool"] == "list_formats"
    assert entry["status"] == "done"
    assert entry["email"] == OWNER
    assert entry.get("cost_usd") is None  # free op


def _stub_writes(monkeypatch, fn_name):
    def _stub(*a, **kw):
        out = kw.get("out_path") or (a[1] if len(a) > 1 else None)
        if out:
            p = Path(out)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"AUDIO")
            return p
        return None

    monkeypatch.setattr(braidio, fn_name, _stub)


def test_narrate_records_real_cost(monkeypatch):
    _stub_writes(monkeypatch, "narrate")
    ledger = {}
    server = _local_server(ledger=ledger)
    r = _call(server, "narrate", {"text": "x" * 2000})
    assert r.structured_content["cost_usd"] == pytest.approx(0.60)
    assert r.structured_content["cost_basis"] == "estimate"
    entry = [e for e in ledger.values() if e["tool"] == "narrate"][0]
    assert entry["cost_usd"] == pytest.approx(0.60)  # spend reached the ledger


def test_render_dialogue_records_cost(monkeypatch):
    _stub_writes(monkeypatch, "render_dialogue")
    ledger = {}
    server = _local_server(ledger=ledger)
    r = _call(
        server, "render_dialogue", {"turns": [["A", "x" * 500], ["B", "y" * 500]]}
    )
    assert r.structured_content["cost_usd"] == pytest.approx(0.30)
    assert [e for e in ledger.values() if e["tool"] == "render_dialogue"][0][
        "cost_usd"
    ] > 0


def test_render_production_costs_the_plan_and_stays_in_workspace(monkeypatch, tmp_path):
    calls = {}

    def _stub(scr, *, out_path, **kw):
        calls.update(kw)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_production", _stub)
    ledger = {}
    server = _local_server(ledger=ledger)
    r = _call(
        server,
        "render_production",
        {
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "a" * 1000}],
            }
        },
    )
    assert r.structured_content["cost_usd"] == pytest.approx(0.30)
    assert r.structured_content["cost_basis"] == "estimate"
    # intermediates go into the workspace, not the CWD
    assert str(tmp_path) in calls["tts_dir"] and str(tmp_path) in calls["clips_dir"]


def test_render_production_requires_source_for_segments():
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "render_production",
            {
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "segment", "reference": "clip"}],
                }
            },
        )
    assert "no `source`" in str(ei.value)


def test_render_production_wires_bed_and_sting_assets(monkeypatch):
    # braidio#41: bed_asset_id/sting_asset_id resolve through the workspace (like
    # source.asset_id) into a MusicBed / MusicStructure(sting=...), never a raw path.
    import base64

    from braidio.music import MusicBed
    from braidio.structure import MusicStructure

    calls = {}

    def _stub(scr, *, out_path, **kw):
        calls.update(kw)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_production", _stub)
    server = _local_server(ledger={})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    _call(
        server,
        "render_production",
        {
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "hi"}],
            },
            "bed_asset_id": bed_id,
            "sting_asset_id": sting_id,
        },
    )
    ws = Workspace.for_email(OWNER)
    assert isinstance(calls["music_bed"], MusicBed)
    assert calls["music_bed"].asset_path == ws.asset_path(bed_id)
    assert isinstance(calls["structure"], MusicStructure)
    assert calls["structure"].sting.asset_path == ws.asset_path(sting_id)


def test_render_production_omits_bed_and_sting_by_default(monkeypatch):
    # Additive-only: no bed/sting ids means byte-identical kwargs to before #41.
    calls = {}

    def _stub(scr, *, out_path, **kw):
        calls.update(kw)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_production", _stub)
    server = _local_server(ledger={})
    _call(
        server,
        "render_production",
        {
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "hi"}],
            }
        },
    )
    assert calls["music_bed"] is None
    assert calls["structure"] is None


def test_render_format_wires_bed_and_sting_assets(monkeypatch):
    import base64

    calls = {}

    def _stub(fmt, scr, *, out_path, **kw):
        calls.update(kw)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_format", _stub)
    server = _local_server(ledger={})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    _call(
        server,
        "render_format",
        {
            "format_id": "solo_explainer",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "hi"}],
            },
            "bed_asset_id": bed_id,
            "sting_asset_id": sting_id,
        },
    )
    ws = Workspace.for_email(OWNER)
    assert calls["bed_asset"] == ws.asset_path(bed_id)
    assert calls["sting_asset"] == ws.asset_path(sting_id)


def test_render_production_rejects_empty_asset_id():
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "render_production",
            {
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "narration", "text": "hi"}],
                },
                "bed_asset_id": "",
            },
        )
    assert "empty" in str(ei.value)


def test_render_format_refuses_bed_asset_under_music_bed_none_format(monkeypatch):
    # braidio#43: a music_bed="none" format (e.g. interview_host_removed / the
    # "song_exploder" style) never renders a bed — bed_asset_id must be refused
    # BEFORE any render, and braidio.render_format must never even be called.
    import base64

    called = []
    monkeypatch.setattr(
        braidio, "render_format", lambda *a, **kw: called.append(1) or Path("x")
    )
    server = _local_server(ledger={})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "render_format",
            {
                "format_id": "interview_host_removed",
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "narration", "text": "hi"}],
                },
                "bed_asset_id": bed_id,
            },
        )
    assert "music_bed" in str(ei.value)
    assert not called


def test_render_format_reports_sting_applied_in_result(monkeypatch):
    def _stub(fmt, scr, *, out_path, **kw):
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_format", _stub)
    server = _local_server(ledger={})
    result = _call(
        server,
        "render_format",
        {
            "format_id": "deep_dive",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "scene_break"}],
            },
        },
    ).structured_content
    assert result["sting_applied"] is None  # no sting_asset_id supplied

    import base64

    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    applied = _call(
        server,
        "render_format",
        {
            "format_id": "deep_dive",
            "script": {
                "title": "t",
                "id_slug": "02",
                "beats": [{"type": "scene_break"}],
            },
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert applied["sting_applied"] is True
    assert applied["sting_ignored_reason"] is None

    ignored = _call(
        server,
        "render_format",
        {
            "format_id": "interview_host_removed",  # scene_marker default "none"
            "script": {
                "title": "t",
                "id_slug": "03",
                "beats": [{"type": "scene_break"}],
            },
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert ignored["sting_applied"] is False
    assert ignored["sting_ignored_reason"]


def test_render_format_omits_bed_and_sting_by_default(monkeypatch):
    calls = {}

    def _stub(fmt, scr, *, out_path, **kw):
        calls.update(kw)
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"EP")
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_format", _stub)
    server = _local_server(ledger={})
    _call(
        server,
        "render_format",
        {
            "format_id": "solo_explainer",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "hi"}],
            },
        },
    )
    assert calls["bed_asset"] is None
    assert calls["sting_asset"] is None


def test_metering_records_error_status(monkeypatch):
    def _boom(*a, **kw):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(braidio, "narrate", _boom)
    ledger = {}
    server = _local_server(ledger=ledger)
    with pytest.raises(Exception):
        _call(server, "narrate", {"text": "hi"})
    entry = [e for e in ledger.values() if e["tool"] == "narrate"][0]
    assert entry["status"] == "error"
    assert "kaboom" in entry["error"]


def test_ledger_refuses_when_unwritable(monkeypatch):
    class _Broken(dict):
        def __setitem__(self, k, v):
            raise OSError("disk full")

    server = _local_server(ledger=_Broken())
    with pytest.raises(Exception) as ei:
        _call(server, "list_formats", {})
    assert "ledger unavailable" in str(ei.value)


def test_unknown_pool_and_format_raise():
    server = _local_server(ledger={})
    with pytest.raises(Exception):
        _call(server, "assign_voices", {"n": 2, "pool": "nope"})


@_NW
def test_create_and_list_projects():
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    r = _call(server, "list_projects", {})
    (row,) = r.structured_content["projects"]
    assert row["project_id"] == "demo" and row["title"] == "Demo"
    # `modified` stays on the row now (the delivery seam's cross-genre union
    # sorts on it); `created` is None because project.json records no stamp.
    assert row["modified"] is not None and row["created"] is None


@_NW
def test_project_status_serves_the_genre_status_plus_full_episodes(
    monkeypatch, tmp_path
):
    from braidio.mcp.tools import _workspace

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    empty = _call(server, "project_status", {"project_id": "demo"}).structured_content
    assert empty["next_step"]["op"] == "save_script" and empty["episodes"] == []

    # weave one episode with the audio boundaries stubbed (no synthesis, no ffmpeg)
    def _write(out, tag=b"A"):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(tag)
        return Path(out)

    monkeypatch.setattr(
        braidio,
        "narrate",
        lambda text, out, *, return_cache_status=False, **kw: (
            (_write(out), False) if return_cache_status else _write(out)
        ),
    )
    monkeypatch.setattr(braidio, "weave_timeline", lambda items, out, **kw: _write(out))
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)
    proj = Workspace.for_email(OWNER).open_project("demo")
    script = braidio.Script(
        title="Demo", id_slug="demo", beats=[braidio.Narration(text="Hello.")]
    )
    episode = braidio.weave_project(proj, script)

    out = _call(server, "project_status", {"project_id": "demo"}).structured_content
    assert out["project_id"] == "demo" and out["episode_count"] == 1
    assert out["latest_episode"]["episode_id"] == str(episode.id)
    # the tool, unlike the path-free genre status, returns each full body
    (row,) = out["episodes"]
    assert row["episode_id"] == str(episode.id)
    assert row["url"].startswith("file://")

    # an edit and its revert: the revert re-weaves to the ORIGINAL episode, so
    # the status's latest_episode is that one, not the newer edited cut (#169)
    edited = braidio.Script(
        title="Demo", id_slug="demo", beats=[braidio.Narration(text="Hi there.")]
    )
    braidio.weave_project(proj, edited)
    assert braidio.weave_project(proj, script).id == episode.id
    out = _call(server, "project_status", {"project_id": "demo"}).structured_content
    assert out["episode_count"] == 2
    assert out["latest_episode"]["episode_id"] == str(episode.id)


@_NW
def test_weave_project_records_cost(monkeypatch):
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})

    episode = type(
        "Ann",
        (),
        {
            "id": "9a23da78-0a3e-4acf-a557-48bd6e519038",
            # artifact_id here is the lacing CONTENT hash — deliberately NOT
            # what resolve() accepts. The tool must hand back the annotation
            # id, the one id a download claim can be minted against
            # (braidio#32: returning only the body left callers holding an id
            # every retrieval tool refused).
            "body": {
                "url": "file:///x.mp3",
                "duration_s": 1.0,
                "artifact_id": "c" * 64,
            },
        },
    )()
    monkeypatch.setattr(
        braidio,
        "weave_project",
        lambda proj, scr, **kw: braidio.WeaveReceipt(episode, cost_usd_actual=0.3),
    )
    ledger = {}
    server2 = _local_server(ledger=ledger)
    r = _call(
        server2,
        "weave_project",
        {
            "project_id": "demo",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "n" * 1000}],
            },
        },
    )
    assert r.structured_content["cost_usd"] == pytest.approx(0.30)
    assert r.structured_content["cost_usd_actual"] == pytest.approx(0.30)
    assert r.structured_content["url"] == "file:///x.mp3"
    retrieval = r.structured_content["retrieval"]
    assert retrieval["download"] == {
        "genre": "braidio",
        "project_id": "demo",
        "artifact_id": "9a23da78-0a3e-4acf-a557-48bd6e519038",
    }
    assert "9a23da78-0a3e-4acf-a557-48bd6e519038" in retrieval["note"]
    assert "c" * 64 not in retrieval["note"]


# --- assistance + document ingestion ----------------------------------------


def test_help_tool_served():
    server = _local_server(ledger={})
    r = _call(server, "help", {})
    assert "what_is_braidio" in r.structured_content
    assert "render_COSTED" in r.structured_content["tools"]
    assert any("ingest_document" in step for step in r.structured_content["workflow"])


def test_docs_extract_text_html_and_plain():
    from braidio.mcp import _docs

    html = b"<html><body><p>Hi <b>there</b></p><script>x=1</script></body></html>"
    assert _docs.extract_text(html, "text/html") == "Hi there"
    assert _docs.extract_text(b"plain body", "text/plain") == "plain body"


@pytest.mark.parametrize(
    "bad_uri",
    [
        "ftp://example.com/x",
        "file:///etc/passwd",
        "http://localhost/x",
        "http://127.0.0.1/x",
        "http://192.168.0.1/x",
        "http://169.254.169.254/latest/meta-data",  # cloud metadata SSRF
    ],
)
def test_docs_fetch_ssrf_guard(bad_uri):
    from braidio.mcp import _docs

    with pytest.raises(ValueError):
        _docs.fetch_uri(bad_uri)  # rejected before any network call


@_NW
def test_ingest_document_requires_project_then_stores_text():
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:
        _call(server, "ingest_document", {"project_id": "p1", "text": "hello"})
    assert "create_project" in str(ei.value)

    _call(server, "create_project", {"project_id": "p1", "title": "P1"})
    r = _call(server, "ingest_document", {"project_id": "p1", "text": "A " * 100})
    assert r.structured_content["characters"] == 200
    assert r.structured_content["source"] == "inline"
    assert r.structured_content["text"].startswith("A ")


@_NW
def test_save_script_links_narration_beats():
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "p2", "title": "P2"})
    r = _call(
        server,
        "save_script",
        {
            "project_id": "p2",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "narration", "text": "hello"}],
            },
        },
    )
    beats = r.structured_content["beats"]
    assert len(beats) == 1 and beats[0]["kind"] == "narration"


# --- delivery register (braidio#1) ------------------------------------------


def test_narrate_delivery_selects_register(monkeypatch):
    captured = {}

    def _fake(text, out, **kw):
        captured.update(kw)
        return Path(out)

    monkeypatch.setattr(braidio, "narrate", _fake)
    server = _local_server(ledger={})

    _call(server, "narrate", {"text": "hi", "delivery": "conversational"})
    assert captured["model_id"] == "eleven_v3"
    assert captured["voice_settings"] == braidio.CONVERSATIONAL.voice_settings

    captured.clear()
    _call(server, "narrate", {"text": "hi"})  # default register = narration
    assert captured["model_id"] == "eleven_multilingual_v2"
    assert captured["voice_settings"] == braidio.NARRATION.voice_settings


def test_unknown_delivery_raises(monkeypatch):
    monkeypatch.setattr(braidio, "narrate", lambda *a, **k: Path("/tmp/x"))
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:
        _call(server, "narrate", {"text": "hi", "delivery": "bogus"})
    assert "unknown delivery" in str(ei.value)


# --- assets (braidio#10) ----------------------------------------------------
# Assets are per-USER (no project needed), so one-shot renders share them too.


def test_upload_asset_dedups_lists_and_gets():
    import base64

    from dol import content_hash

    server = _local_server(ledger={})  # no create_project — assets are project-less
    payload = b"FAKE-AUDIO-BYTES"
    b64 = base64.b64encode(payload).decode()
    meta = _call(
        server, "upload_asset", {"data_b64": b64, "name": "song.mp3"}
    ).structured_content
    assert meta["itemId"] == content_hash(payload)  # content-addressed
    assert meta["hash"] == meta["itemId"] and meta["size"] == len(payload)
    assert meta["mimeType"].startswith("audio/") and meta["name"] == "song.mp3"

    # identical bytes dedupe to one stored asset
    again = _call(server, "upload_asset", {"data_b64": b64}).structured_content
    assert again["itemId"] == meta["itemId"]
    listed = _call(server, "list_assets", {}).structured_content["assets"]
    assert len(listed) == 1 and listed[0]["itemId"] == meta["itemId"]
    got = _call(server, "get_asset", {"asset_id": meta["itemId"]}).structured_content
    assert got["itemId"] == meta["itemId"]


def test_upload_asset_requires_uri_or_data():
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:  # neither uri nor data_b64
        _call(server, "upload_asset", {})
    assert "uri" in str(ei.value) or "data_b64" in str(ei.value)


def test_asset_reference_resolves_to_local_path():
    import base64
    from pathlib import Path as P

    server = _local_server(ledger={})
    item_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"MEDIA").decode()}
    ).structured_content["itemId"]

    ws = Workspace.for_email(
        OWNER
    )  # the resolver weave/render use for `source.asset_id`
    path = ws.asset_path(item_id)
    assert P(path).exists() and P(path).read_bytes() == b"MEDIA"
    with pytest.raises(FileNotFoundError):
        ws.asset_path("deadbeefdeadbeef")


def test_oneshot_render_resolves_asset_id(monkeypatch):
    # A project-LESS render_production resolves source.asset_id to the uploaded file.
    import base64
    from pathlib import Path as P

    captured = {}

    def _stub(scr, *, out_path, **kw):
        captured.update(kw)
        P(out_path).parent.mkdir(parents=True, exist_ok=True)
        P(out_path).write_bytes(b"EP")
        return P(out_path)

    monkeypatch.setattr(braidio, "render_production", _stub)
    server = _local_server(ledger={})
    item_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"SONG").decode()}
    ).structured_content["itemId"]
    _call(
        server,
        "render_production",
        {
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "segment", "reference": "line-0"}],
            },
            "source": {
                "lines": [{"index": 0, "start_s": 0, "end_s": 1, "text": "hi"}],
                "asset_id": item_id,
            },
        },
    )
    src = captured["source"]  # the TimedLineSegmentSource braidio.render_production got
    assert str(src._asset) == Workspace.for_email(OWNER).asset_path(item_id)
    assert P(src._asset).read_bytes() == b"SONG"


def test_docs_rejects_disallowed_port(monkeypatch):
    from braidio.mcp import _docs

    monkeypatch.setattr(_docs, "_host_is_public", lambda h, port: True)
    with pytest.raises(ValueError, match="port"):
        _docs._validate_target("http://example.com:8080/x")
    _docs._validate_target("https://example.com/x")  # 443 default is fine


def _scripted_connector(responses, hops):
    """A graze ``connector`` seam: records the pinned address, serves canned HTTP."""
    import socket
    import threading

    def connect(address, timeout):
        hops.append(address[0])
        response = responses[len(hops) - 1]
        client, server = socket.socketpair()

        def serve():
            server.recv(65536)
            server.sendall(response)
            server.close()

        threading.Thread(target=serve, daemon=True).start()
        return client

    return connect


def test_docs_redirect_to_private_is_rejected():
    # A public URL that 302s to an internal host must be refused, and the internal
    # target must never be connected to.
    from braidio.mcp import _docs

    hops = []
    redirect = b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1/secret\r\n\r\n"
    with pytest.raises(ValueError, match="not allowed|non-public|refus"):
        _docs.fetch_uri(
            "http://public.example/start",
            resolver=lambda host, port: (
                ["93.184.216.34"] if host == "public.example" else [host]
            ),
            connector=_scripted_connector([redirect], hops),
        )
    assert hops == ["93.184.216.34"]  # never connected to the private target


def test_docs_fetch_pins_the_address_it_validated():
    # DNS rebinding: the resolver answers public the first time, internal after.
    # The connection must go to the address that was checked, with one lookup.
    from braidio.mcp import _docs

    lookups, hops = [], []

    def rebinding_resolver(host, port):
        lookups.append(host)
        return ["93.184.216.34"] if len(lookups) == 1 else ["127.0.0.1"]

    body = b"HTTP/1.1 200 OK\r\nContent-Type: Text/Plain; charset=utf-8\r\nContent-Length: 2\r\n\r\nhi"
    data, ctype = _docs.fetch_uri(
        "http://rebind.example/x",
        resolver=rebinding_resolver,
        connector=_scripted_connector([body], hops),
    )
    assert (data, ctype) == (b"hi", "text/plain")
    assert hops == ["93.184.216.34"] and len(lookups) == 1


@pytest.mark.parametrize(
    "disposition, attachment",
    [
        (b'Content-Disposition: attachment; filename="essay.md"\r\n', True),
        (b"Content-Disposition: inline\r\n", False),
        (b"", False),
    ],
)
def test_docs_fetch_reports_whether_the_body_came_as_a_download(
    disposition, attachment
):
    """braidio#166: the response, not the URL, says a body is the file."""
    from braidio.mcp import _docs

    body = (
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
        + disposition
        + b"Content-Length: 2\r\n\r\nhi"
    )
    fetched = _docs.fetch_uri(
        "http://public.example/x",
        resolver=lambda host, port: ["93.184.216.34"],
        connector=_scripted_connector([body], []),
    )
    data, ctype = fetched  # still a 2-tuple
    assert (data, ctype, _docs.is_attachment(fetched)) == (
        b"hi",
        "text/html",
        attachment,
    )


def test_docs_fetch_enforces_the_byte_cap(monkeypatch):
    from braidio.mcp import _docs

    monkeypatch.setattr(_docs, "MAX_BYTES", 10)  # braidio's own cap must reach graze

    body = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n" + b"x" * 100
    with pytest.raises(ValueError, match="limit"):
        _docs.fetch_uri(
            "http://big.example/x",
            resolver=lambda host, port: ["93.184.216.34"],
            connector=_scripted_connector([body], []),
        )


@_NW
def test_save_script_ingests_dialogue_beats_under_the_formats_cast():
    """braidio#46: the graph pipeline used to refuse a dialogue beat outright.
    It now links it, cast by the format (deep_dive's host_a / host_b), so
    weave_project can render it in one Text-to-Dialogue pass."""
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "pd", "title": "PD"})
    out = _call(
        server,
        "save_script",
        {
            "project_id": "pd",
            "format_id": "deep_dive",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [
                    {"type": "narration", "text": "one"},
                    {
                        "type": "dialogue",
                        "turns": [["host_a", "hi"], ["host_b", "hey"]],
                    },
                ],
            },
        },
    ).structured_content
    assert [b["kind"] for b in out["beats"]] == ["narration", "dialogue"]


@_NW
def test_save_script_refuses_a_dialogue_role_the_cast_lacks_before_writing():
    """A turn role the cast does not name fails in the plan, naming the roles
    the cast has — never a KeyError inside a paid render, never a half-written
    graph (braidio#46, #49)."""
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "pr", "title": "PR"})
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "save_script",
            {
                "project_id": "pr",
                "format_id": "deep_dive",
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "dialogue", "turns": [["A", "hi"]]}],
                },
            },
        )
    assert "host_a" in str(ei.value) and "['A']" in str(ei.value)


def test_save_script_ingests_scene_break_beats():
    # braidio#39: the graph pipeline used to refuse a scene_break outright.
    # It now links it as an ordered structural boundary, so weave_project can
    # mark it with a sting (or a pause).
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "ps", "title": "PS"})
    out = _call(
        server,
        "save_script",
        {
            "project_id": "ps",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [
                    {"type": "narration", "text": "one"},
                    {"type": "scene_break", "label": "act 2"},
                    {"type": "narration", "text": "two"},
                ],
            },
        },
    ).structured_content
    assert [b["kind"] for b in out["beats"]] == [
        "narration",
        "scene_break",
        "narration",
    ]


@_NW
def test_save_script_applies_the_rights_profile(tmp_path, monkeypatch):
    """braidio#47: the graph tools had no `profile` at all, so a caller could
    link (and then render) a personal-only clip into a published episode.

    `published` now refuses the clip at ingest — it never becomes a node — and
    the tool reports what the profile decided.
    """
    import base64

    monkeypatch.setenv("BRAIDIO_DATA_HOME", str(tmp_path))
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "pr", "title": "PR"})
    item_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"SONG").decode()}
    ).structured_content["itemId"]
    args = {
        "project_id": "pr",
        "script": {
            "title": "t",
            "id_slug": "01",
            "beats": [
                {"type": "narration", "text": "one"},
                {
                    "type": "segment",
                    "reference": "the famous hook",
                    "label": "hook",
                    "rights": "owned-local",
                },
            ],
        },
        "source": {
            "lines": [
                {"index": 0, "start_s": 0, "end_s": 1, "text": "the famous hook"}
            ],
            "asset_id": item_id,
        },
    }

    published = _call(
        server, "save_script", {**args, "profile": "published"}
    ).structured_content
    assert [b["kind"] for b in published["beats"]] == ["narration"]
    assert published["dropped"] == ["hook"] and published["profile"] == "published"

    # …and the default cut is unchanged: personal still plays it.
    _call(server, "create_project", {"project_id": "pr2", "title": "PR2"})
    personal = _call(
        server, "save_script", {**args, "project_id": "pr2"}
    ).structured_content
    assert [b["kind"] for b in personal["beats"]] == ["narration", "segment"]
    assert personal["profile"] == "personal" and personal["dropped"] == []


@pytest.mark.parametrize(
    "tool,args",
    [
        ("plan_production", {}),
        ("render_production", {}),
        ("render_format", {"format_id": "solo_explainer"}),
    ],
)
def test_an_unknown_profile_is_a_tool_error_naming_the_choices(tool, args):
    """A bad `profile` must arrive as a ToolError listing the valid values, not
    as whatever raw ValueError `Profile()` happens to raise (braidio#47 review).
    """
    server = _local_server(ledger={})
    with pytest.raises(Exception) as ei:
        _call(
            server,
            tool,
            {
                **args,
                "script": {"title": "t", "id_slug": "01", "beats": []},
                "profile": "commercial",
            },
        )
    message = str(ei.value)
    assert "commercial" in message and "personal" in message and "published" in message


@_NW
def test_weave_project_costs_the_profile_it_was_given(monkeypatch):
    """The tool reported ``_render_cost(scr, "personal")`` whatever profile was
    asked for. Under ``published`` a dropped clip's beats must not be costed as
    if they rendered (braidio#47)."""
    captured = {}

    episode = type(
        "Ann",
        (),
        {
            "id": "9a23da78-0a3e-4acf-a557-48bd6e519038",
            "body": {"url": "file:///x.mp3"},
        },
    )()

    def _weave(proj, scr, **kw):
        captured.update(kw)
        return braidio.WeaveReceipt(episode)

    monkeypatch.setattr(braidio, "weave_project", _weave)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "wp", "title": "WP"})
    r = _call(
        server,
        "weave_project",
        {
            "project_id": "wp",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [
                    {
                        "type": "narration",
                        "text": "n" * 1000,
                        "published_text": "short",
                    }
                ],
            },
            "profile": "published",
        },
    )
    assert captured["profile"] is braidio.Profile.PUBLISHED
    # the published rewrite is what gets synthesized, so it is what gets costed
    assert r.structured_content["characters"] == len("short")


def test_save_script_records_the_format_and_sting_asset_in_the_graph():
    # braidio#39: the tool takes an asset ID (never a server path) and the graph
    # records the production's structural-music decision, so weave_project can
    # play a sting at each scene_break.
    import base64

    import nw

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "pf", "title": "PF"})
    asset = _call(
        server,
        "upload_asset",
        {"data_b64": base64.b64encode(b"STING-BYTES").decode(), "name": "hit.mp3"},
    ).structured_content
    _call(
        server,
        "save_script",
        {
            "project_id": "pf",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [
                    {"type": "narration", "text": "one"},
                    {"type": "scene_break"},
                ],
            },
            "format_id": "debate",
            "sting_asset_id": asset["itemId"],
        },
    )
    proj = bmcp.workspace.Workspace.for_email(OWNER).open_project("pf")
    (structure,) = nw.annotations_at_tier(proj.root, "production-structures")
    assert structure.body["sting_asset_id"]
    assert structure.body["sting_url"].startswith("file://")
    assert (
        structure.body["structure"]["scene_marker"]
        == braidio.FORMATS["debate"].structure.scene_marker
    )


@_NW
def test_save_script_refuses_bed_asset_under_music_bed_none_format(monkeypatch):
    # braidio#53: the graph path has the same bed_for_intensity swallow bug #43
    # fixed on the fast path — save_script must refuse bed_asset_id BEFORE
    # ingest (no beats/structure written), never silently drop it.
    import base64

    import braidio.transforms as transforms

    called = []
    monkeypatch.setattr(transforms, "ingest_script", lambda *a, **kw: called.append(1))
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "pf2", "title": "PF2"})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "save_script",
            {
                "project_id": "pf2",
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "narration", "text": "hi"}],
                },
                "format_id": "interview_host_removed",
                "bed_asset_id": bed_id,
            },
        )
    assert "music_bed" in str(ei.value)
    assert bed_id in str(ei.value)
    assert not called
    import nw

    proj = bmcp.workspace.Workspace.for_email(OWNER).open_project("pf2")
    assert nw.annotations_at_tier(proj.root, "narrative-beats") == []


@_NW
def test_weave_project_refuses_bed_asset_under_music_bed_none_format(monkeypatch):
    # Same refusal, on the render entry point: braidio.weave_project (the
    # transforms-level pipeline) must never even be called.
    import base64

    called = []
    monkeypatch.setattr(braidio, "weave_project", lambda *a, **kw: called.append(1))
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "wp2", "title": "WP2"})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    with pytest.raises(Exception) as ei:
        _call(
            server,
            "weave_project",
            {
                "project_id": "wp2",
                "script": {
                    "title": "t",
                    "id_slug": "01",
                    "beats": [{"type": "narration", "text": "hi"}],
                },
                "format_id": "interview_host_removed",
                "bed_asset_id": bed_id,
            },
        )
    assert "music_bed" in str(ei.value)
    assert bed_id in str(ei.value)
    assert not called


@_NW
def test_save_script_without_a_format_never_refuses_bed_asset():
    # No format declared means no music_bed to refuse against — the guard only
    # fires when format_id resolves to a Format (mirrors render_production,
    # which has no format param at all and never refuses). A supplied sting
    # still gets reported: with no format, the fallback base structure is the
    # MusicStructure default (scene_marker="sting"), so a bare scene_break
    # DOES wire it in — sting_applied must be True, not None (braidio#53
    # review nit: the guard being skipped must not also skip reporting).
    import base64

    import nw

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "wp3", "title": "WP3"})
    bed_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"BED").decode()}
    ).structured_content["itemId"]
    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    result = _call(
        server,
        "save_script",
        {
            "project_id": "wp3",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [
                    {"type": "narration", "text": "hi"},
                    {"type": "scene_break"},
                ],
            },
            "bed_asset_id": bed_id,
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert result["sting_applied"] is True
    assert result["sting_ignored_reason"] is None
    proj = bmcp.workspace.Workspace.for_email(OWNER).open_project("wp3")
    (structure,) = nw.annotations_at_tier(proj.root, "production-structures")
    assert structure.body["bed_asset_id"] == bed_id


@_NW
def test_save_script_reports_sting_applied_in_result():
    import base64

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "st1", "title": "ST1"})
    result = _call(
        server,
        "save_script",
        {
            "project_id": "st1",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "scene_break"}],
            },
            "format_id": "deep_dive",
        },
    ).structured_content
    assert result["sting_applied"] is None  # no sting_asset_id supplied

    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    applied = _call(
        server,
        "save_script",
        {
            "project_id": "st1",
            "script": {
                "title": "t",
                "id_slug": "02",
                "beats": [{"type": "scene_break"}],
            },
            "format_id": "deep_dive",
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert applied["sting_applied"] is True
    assert applied["sting_ignored_reason"] is None

    ignored = _call(
        server,
        "save_script",
        {
            "project_id": "st1",
            "script": {
                "title": "t",
                "id_slug": "03",
                "beats": [{"type": "scene_break"}],
            },
            "format_id": "interview_host_removed",  # scene_marker default "none"
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert ignored["sting_applied"] is False
    assert ignored["sting_ignored_reason"]


@_NW
def test_weave_project_reports_sting_applied_in_result(monkeypatch):
    episode = type(
        "Ann",
        (),
        {
            "id": "9a23da78-0a3e-4acf-a557-48bd6e519038",
            "body": {"url": "file:///x.mp3"},
        },
    )()
    monkeypatch.setattr(
        braidio, "weave_project", lambda proj, scr, **kw: braidio.WeaveReceipt(episode)
    )
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "st2", "title": "ST2"})

    import base64

    sting_id = _call(
        server, "upload_asset", {"data_b64": base64.b64encode(b"STING").decode()}
    ).structured_content["itemId"]
    ignored = _call(
        server,
        "weave_project",
        {
            "project_id": "st2",
            "script": {
                "title": "t",
                "id_slug": "01",
                "beats": [{"type": "scene_break"}],
            },
            "format_id": "interview_host_removed",  # scene_marker default "none"
            "sting_asset_id": sting_id,
        },
    ).structured_content
    assert ignored["sting_applied"] is False
    assert ignored["sting_ignored_reason"]


# --- download_audio (yt-dlp via yb) + identity fallback (reelee#232) ---------


def _fake_bounded(monkeypatch, tmp_path, *, raises=None):
    """Replace ``yb.download.download_audio_bounded`` with a no-network fake.

    Returns the list of calls (kwargs) it received. The fake hands back an mp3
    alone in its own directory, as the real one does.
    """
    from yb.download import AudioDownload

    calls = []

    def _bounded(url, **kw):
        calls.append({"url": url, **kw})
        if raises is not None:
            raise raises
        work = Path(kw["download_dir"]) / "per-call"
        work.mkdir(parents=True)
        mp3 = work / "grabbed.mp3"
        mp3.write_bytes(b"ID3\x03fake-mp3-bytes")
        return AudioDownload(
            path=mp3, title="My Song", duration_s=200, notice="© respect it", info={}
        )

    monkeypatch.setattr("yb.download.download_audio_bounded", _bounded)
    return calls


def test_download_audio_stores_asset_without_network(monkeypatch, tmp_path):
    import braidio.mcp._docs as _docs
    from braidio.mcp import tools

    calls = _fake_bounded(monkeypatch, tmp_path)
    server = _local_server()
    out = _call(
        server, "download_audio", {"url": "https://example.com/song"}
    ).structured_content
    assert out["kind"] == "audio"
    assert out["name"] == "My Song"
    assert out["duration"] == 200
    assert out["source"] == "https://example.com/song"
    assert out["copyright_notice"] == "© respect it"  # yb's notice, carried
    # stored content-addressed in the library (same shape as upload_asset) + listed
    assert out["_tag"] == "ContentRef"
    listed = _call(server, "list_assets", {}).structured_content["assets"]
    assert any(a.get("name") == "My Song" and a.get("kind") == "audio" for a in listed)
    # braidio's policy inputs reach yb: its SSRF check and its env-tunable caps
    (call,) = calls
    assert call["validate_target"] is _docs._validate_target
    assert call["max_bytes"] == tools._AUDIO_MAX_BYTES
    assert call["max_duration_s"] == tools._AUDIO_MAX_DURATION_S
    assert dict(call["extra_opts"]) == {}  # no credentials provisioned here
    # the per-call directory yb handed over is gone once the store owns the bytes,
    # and only it: the shared download directory other calls use stays
    downloads = Path(call["download_dir"])
    assert downloads.is_dir() and not (downloads / "per-call").exists()
    assert call["cookies_file"] is False  # no cookie source but braidio's own


def test_download_audio_limit_refusal_is_a_tool_error(monkeypatch, tmp_path):
    from fastmcp.exceptions import ToolError
    from yb.download import AudioLimitError

    _fake_bounded(
        monkeypatch, tmp_path, raises=AudioLimitError("live streams are not supported")
    )
    with pytest.raises(ToolError, match="live streams are not supported"):
        _call(_local_server(), "download_audio", {"url": "https://example.com/live"})


def test_download_audio_removes_the_download_when_ingest_fails(monkeypatch, tmp_path):
    from braidio.mcp import tools

    calls = _fake_bounded(monkeypatch, tmp_path)

    class _Boom(RuntimeError):
        pass

    def _store():
        class _S:
            def add(self, *a, **k):
                raise _Boom("disk full")

        return _S()

    monkeypatch.setattr(tools.Workspace, "content_store", lambda self: _store())
    with pytest.raises(Exception, match="disk full"):
        _call(_local_server(), "download_audio", {"url": "https://example.com/song"})
    downloads = Path(calls[0]["download_dir"])
    assert downloads.is_dir() and not (downloads / "per-call").exists()


def test_download_audio_registered_free():
    assert "download_audio" in bmcp.FREE_TOOLS
    assert "download_audio" not in bmcp.COSTED_TOOLS


def test_download_audio_rejects_ssrf_target():
    # A server-side fetch to a loopback/metadata host must be refused (no network:
    # a literal IP is rejected by _validate_target without DNS). Matched on the
    # refusal's own words: any other ToolError would pass a bare raises().
    from fastmcp.exceptions import ToolError

    server = _local_server()
    for url in ("http://127.0.0.1:8010/api/secrets", "http://169.254.169.254/latest/"):
        with pytest.raises(ToolError, match="not allowed|non-public host"):
            _call(server, "download_audio", {"url": url})


def test_current_email_falls_back_to_token(monkeypatch):
    # reelee#232 decoupling: under a NON-braidio middleware (no braidio contextvar set),
    # current_email resolves the caller directly from the verified OAuth token — so
    # braidio's tools work under the connector's shared enlace_metering middleware.
    _mock_token(monkeypatch, "Owner@X.com")
    assert metering.current_email() == "owner@x.com"


# --- commentary_weave project-factory + tool aggregation (braidio#18) --------


def test_commentary_weave_project_factory_creates_in_caller_workspace(tmp_path):
    # The nw project-factory a host connector calls (via nw.create_genre_project) to
    # create a commentary project in the CALLER's own braidio workspace. (_isolated_home
    # already points BRAIDIO_DATA_HOME at tmp_path.)
    import nw

    assert nw.has_genre_project_factory("commentary_weave")
    info = nw.create_genre_project(
        "commentary_weave",
        "owner@example.com",
        "myshow",
        title="My Show",
        template="solo_explainer",
    )
    assert info["project_id"] == "myshow"
    assert info["genre"] == "commentary_weave"
    assert info["params"] == {"format_id": "solo_explainer"}
    # created in the caller's per-user workspace, addressable by project_id
    ws = Workspace.for_email("owner@example.com", root=tmp_path)
    proj = ws.open_project("myshow")  # raises if absent
    assert proj is not None


def test_register_tools_prefixes_and_excludes():
    from fastmcp import FastMCP

    srv = FastMCP(name="agg-test", on_duplicate="error")
    registered = bmcp.register_tools(
        srv, prefix="braidio_", exclude={"create_project", "describe_genre"}
    )
    assert "braidio_download_audio" in registered
    assert "braidio_create_project" not in registered  # excluded (host owns create)
    assert (
        "braidio_describe_genre" not in registered
    )  # excluded (host catalog covers it)
    assert all(n.startswith("braidio_") for n in registered)


def test_download_audio_passes_configured_cookies_to_ytdlp(monkeypatch, tmp_path):
    """braidio#23: the deployment's credentials reach yb, which hands them to both
    yt-dlp calls under its pinned caps (yb's own tests pin that half)."""
    import time

    from braidio.mcp import _media

    jar = tmp_path / "cookies.txt"
    jar.write_text(
        "# Netscape HTTP Cookie File\n"
        f".youtube.com\tTRUE\t/\tTRUE\t{int(time.time() + 86400)}\tLOGIN_INFO\tv\n"
    )
    monkeypatch.setenv(_media.COOKIES_FILE_ENV_VAR, str(jar))
    calls = _fake_bounded(monkeypatch, tmp_path)

    _call(_local_server(), "download_audio", {"url": "https://example.com/s"})

    assert dict(calls[0]["extra_opts"]) == {"cookiefile": str(jar)}


def test_download_audio_refuses_an_unreadable_cookie_jar_before_the_network(
    monkeypatch, tmp_path
):
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _media

    monkeypatch.setenv(_media.COOKIES_FILE_ENV_VAR, str(tmp_path / "missing.txt"))
    calls = _fake_bounded(monkeypatch, tmp_path)
    with pytest.raises(ToolError, match="missing or unreadable"):
        _call(_local_server(), "download_audio", {"url": "https://example.com/s"})
    assert calls == []  # refused before yb (and the network) was reached


def test_download_audio_surfaces_bot_gate_as_auth_error(monkeypatch, tmp_path):
    """A bot gate becomes an error naming its own fix, not a raw yt-dlp string."""
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _media

    for var in (
        _media.COOKIES_FILE_ENV_VAR,
        _media.COOKIES_FROM_BROWSER_ENV_VAR,
        _media.EXTRACTOR_ARGS_ENV_VAR,
    ):
        monkeypatch.delenv(var, raising=False)
    gate = (
        "ERROR: [youtube] x: Sign in to confirm you're not a bot. "
        "Use --cookies-from-browser or --cookies for the authentication."
    )
    # a ValueError too: yt-dlp can let one through, and it must still be classified
    for exc_type in (RuntimeError, ValueError):
        _fake_bounded(monkeypatch, tmp_path, raises=exc_type(gate))
        with pytest.raises(ToolError) as excinfo:
            _call(_local_server(), "download_audio", {"url": "https://example.com/s"})
        message = str(excinfo.value)
        assert _media.COOKIES_FILE_ENV_VAR in message
        assert "--cookies-from-browser" not in message  # no raw yt-dlp string leaks


def test_ingest_document_as_beats_returns_a_loadable_script():
    from braidio.mcp._helpers import script_from_json

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "md", "title": "MD"})
    out = _call(
        server,
        "ingest_document",
        {"project_id": "md", "text": "# Hi\n\nThere **you** are.", "as_beats": True},
    ).structured_content
    assert "text" not in out and out["truncated"] is False
    script = script_from_json(out["script"])
    assert [(b.style, b.text) for b in script.beats] == [
        ("heading", "Hi"),
        ("para", "There you are."),
    ]


def test_ingest_document_as_beats_honours_max_chars():
    from braidio.mcp._helpers import script_from_json

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "md", "title": "MD"})
    text = "# Head\n\n" + "\n\n".join(f"Paragraph number {i}." for i in range(10))
    args = {"project_id": "md", "text": text, "as_beats": True}
    out = _call(server, "ingest_document", {**args, "max_chars": 50})
    out = out.structured_content
    beats = script_from_json(out["script"]).beats
    assert out["truncated"] is True
    assert [b.text for b in beats] == [
        "Head",
        "Paragraph number 0.",
        "Paragraph number 1.",
    ]
    full = _call(server, "ingest_document", args).structured_content
    assert full["truncated"] is False and len(full["script"]["beats"]) == 11


def test_ingest_document_as_beats_refuses_html(monkeypatch):
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _docs

    monkeypatch.setattr(
        _docs, "fetch_uri", lambda uri: (b"<p>Hi</p>", "text/html; charset=utf-8")
    )
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "md", "title": "MD"})
    args = {"project_id": "md", "uri": "https://example.com/a", "as_beats": True}
    with pytest.raises(ToolError, match="as_beats"):
        _call(server, "ingest_document", args)


# --- upload_asset never stores a web page as media (braidio#144) -----------------


def test_upload_asset_fetches_a_share_link_s_download_not_its_page(monkeypatch):
    """A Google Drive ``/view`` link is a page about the file: the tool fetches
    the direct download graze resolves it to."""
    from braidio.mcp import _docs

    fetched = []
    monkeypatch.setattr(
        _docs,
        "fetch_uri",
        lambda uri: fetched.append(uri) or (b"ID3\x03\x00", "audio/mpeg"),
    )
    out = _call(
        _local_server(ledger={}),
        "upload_asset",
        {"uri": "https://drive.google.com/file/d/1AbC/view?usp=sharing"},
    ).structured_content
    assert fetched == ["https://drive.google.com/uc?export=download&id=1AbC"]
    assert out["source"] == "https://drive.google.com/file/d/1AbC/view?usp=sharing"


@pytest.mark.parametrize(
    "args",
    [
        {"uri": "https://www.dropbox.com/scl/fi/abc/song.mp3?rlkey=x&dl=1"},
        {"data_b64": b"<!DOCTYPE html><html>sign in"},
    ],
)
def test_upload_asset_refuses_a_web_page_and_stores_nothing(monkeypatch, args):
    """A private share link answers HTTP 200 with a sign-in page: refused on
    the bytes, with graze's diagnosis, before anything reaches the library."""
    import base64

    from fastmcp.exceptions import ToolError

    if "data_b64" in args:
        args = {"data_b64": base64.b64encode(args["data_b64"]).decode()}

    from braidio.mcp import _docs

    page = (b"<!DOCTYPE html><html><body>Sign in</body></html>", "text/html")
    monkeypatch.setattr(_docs, "fetch_uri", lambda uri: page)
    server = _local_server(ledger={})
    with pytest.raises(ToolError, match="anyone-with-the-link"):
        _call(server, "upload_asset", args)
    assert _call(server, "list_assets", {}).structured_content["assets"] == []


def test_upload_asset_refuses_a_folder_link_before_fetching(monkeypatch):
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _docs

    monkeypatch.setattr(_docs, "fetch_uri", lambda uri: pytest.fail("fetched"))
    with pytest.raises(ToolError, match="folder link"):
        _call(
            _local_server(ledger={}),
            "upload_asset",
            {"uri": "https://www.dropbox.com/scl/fo/abc/xyz?rlkey=x&dl=0"},
        )


# --- ingest_document resolves share links too (braidio#162) ----------------------


def test_ingest_document_reads_a_share_link_s_file_not_its_preview(monkeypatch):
    from braidio.mcp import _docs

    fetched = []
    monkeypatch.setattr(
        _docs,
        "fetch_uri",
        lambda uri: fetched.append(uri) or (b"The essay itself.", "text/plain"),
    )
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    out = _call(
        server,
        "ingest_document",
        {"project_id": "d", "uri": "https://drive.google.com/file/d/1AbC/view"},
    ).structured_content
    assert fetched == ["https://drive.google.com/uc?export=download&id=1AbC"]
    assert out["text"] == "The essay itself."


def test_ingest_document_refuses_a_share_host_s_sign_in_page(monkeypatch):
    """A private share link answers HTTP 200 with a page: ingesting its text
    would analyze a sign-in screen. A plain URL's HTML is still a document."""
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _docs

    page = (b"<!DOCTYPE html><html><body>Sign in</body></html>", "text/html")
    monkeypatch.setattr(_docs, "fetch_uri", lambda uri: page)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    share = "https://www.dropbox.com/scl/fi/abc/essay.pdf?rlkey=x&dl=0"
    with pytest.raises(ToolError, match="expected document bytes"):
        _call(server, "ingest_document", {"project_id": "d", "uri": share})
    plain = _call(
        server, "ingest_document", {"project_id": "d", "uri": "https://example.com/a"}
    ).structured_content
    assert "Sign in" in plain["text"]


@pytest.mark.parametrize(
    "share",
    [
        # pasted already in download form: graze does not rewrite these
        "https://www.dropbox.com/scl/fi/abc/essay.pdf?rlkey=x&dl=1",
        "https://dl.dropboxusercontent.com/s/abc/essay.pdf",
        "https://drive.google.com/uc?export=download&id=1AbC",
        "https://drive.google.com/u/0/uc?export=download&id=1AbC",
        "https://drive.usercontent.google.com/download?id=1AbC&export=download",
        "https://docs.google.com/uc?export=download&id=1AbC",
    ],
)
def test_ingest_document_refuses_a_sign_in_page_from_a_download_link(
    monkeypatch, share
):
    """braidio#166: a private link pasted already in download form is not
    rewritten, but its HTML is still the host's sign-in page."""
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _docs

    page = (b"<!DOCTYPE html><html><body>Sign in</body></html>", "text/html")
    monkeypatch.setattr(_docs, "fetch_uri", lambda uri: page)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    with pytest.raises(ToolError, match="expected document bytes"):
        _call(server, "ingest_document", {"project_id": "d", "uri": share})


@pytest.mark.parametrize(
    "body, ctype, uri, expected",
    [
        # a shared web page: its download IS html
        (
            b"<html><body><p>The essay, as a page.</p></body></html>",
            "text/html",
            "https://drive.google.com/uc?export=download&id=1AbC",
            "The essay, as a page.",
        ),
        # a README whose first bytes are markup sniffs as html too
        (
            b'<p align="center">Title</p>\n\n# The essay\n\nBody text.',
            "text/plain",
            "https://www.dropbox.com/s/a1/README.md?dl=1",
            None,
        ),
    ],
)
def test_ingest_document_reads_a_file_that_came_as_a_download(
    monkeypatch, body, ctype, uri, expected
):
    """A share host sends the file as an attachment and never its sign-in page:
    so markup in a downloaded file is the document, not the host's page."""
    from braidio.mcp import _docs

    monkeypatch.setattr(
        _docs, "fetch_uri", lambda u: _docs.Fetched(body, ctype, attachment=True)
    )
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    out = _call(
        server, "ingest_document", {"project_id": "d", "uri": uri}
    ).structured_content
    assert out["text"] == expected if expected else "Body text." in out["text"]


@pytest.mark.parametrize(
    "uri",
    [
        "https://docs.google.com/document/d/1X/pub",
        "https://docs.google.com/document/d/1X/export?format=html",
    ],
)
def test_ingest_document_reads_a_google_docs_published_page(monkeypatch, uri):
    """A Docs ``/pub`` or ``/export?format=html`` URL is not rewritten by the
    share-link resolver, so its HTML is the document, not a host's page."""
    from braidio.mcp import _docs

    fetched = []
    page = (b"<html><body><p>The published essay.</p></body></html>", "text/html")
    monkeypatch.setattr(_docs, "fetch_uri", lambda u: fetched.append(u) or page)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    out = _call(
        server, "ingest_document", {"project_id": "d", "uri": uri}
    ).structured_content
    assert fetched == [uri]
    assert out["text"] == "The published essay."


def test_ingest_document_refuses_a_zip_based_document(monkeypatch):
    """docx/epub/odt are ZIPs: never readable as text, from any URL."""
    from fastmcp.exceptions import ToolError

    from braidio.mcp import _docs

    docx = (b"PK\x03\x04\x14\x00\x06\x00word/document.xml", "application/zip")
    monkeypatch.setattr(_docs, "fetch_uri", lambda uri: docx)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "d", "title": "D"})
    with pytest.raises(ToolError, match=r"ZIP-based formats \(docx, epub, odt\)"):
        _call(
            server,
            "ingest_document",
            {"project_id": "d", "uri": "https://example.com/essay.docx"},
        )


# --- every render is priced at the model it voices with (braidio#155) ------------

_V2, _V3, _CAST = "eleven_multilingual_v2", "eleven_v3", "test-cast-model"
_THOUSAND = {
    "title": "t",
    "id_slug": "01",
    "beats": [{"type": "narration", "text": "a" * 1000}],
}
_TALK = {
    "title": "t",
    "id_slug": "01",
    "beats": [
        {"type": "narration", "text": "a" * 1000},
        {"type": "dialogue", "turns": [["A", "d" * 1000]]},
    ],
}


@pytest.fixture
def distinct_rates(monkeypatch):
    """v2, v3 and a cast's model at different confirmed rates, so the model
    each line is voiced with shows in the price."""
    from braidio.cost import MODEL_USD_PER_1K_CHARS

    monkeypatch.setitem(MODEL_USD_PER_1K_CHARS, _V2, 0.11)
    monkeypatch.setitem(MODEL_USD_PER_1K_CHARS, _V3, 0.33)
    monkeypatch.setitem(MODEL_USD_PER_1K_CHARS, _CAST, 0.77)


@pytest.fixture
def v2_cast_format(monkeypatch):
    """A registered format whose narration is the v2 default and whose cast
    voices dialogue on its own model — unlike every shipped format (all v3,
    all casting v3), so a model the tool hardcodes cannot pass for it."""
    fmt = braidio.Format(
        id="test_v2_cast",
        name="test",
        summary="v2 narration, a cast on its own model",
        cast=braidio.ConversationCast(model_id=_CAST),
    )
    monkeypatch.setitem(braidio.FORMATS, fmt.id, fmt)
    assert fmt.narration_delivery.model_id == _V2
    return fmt


def _render_stub(*args, out_path, **kw):
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_bytes(b"EP")
    return Path(out_path)


def test_render_production_is_priced_at_its_delivery_s_model(
    monkeypatch, distinct_rates
):
    monkeypatch.setattr(braidio, "render_production", _render_stub)
    server = _local_server(ledger={})
    default = _call(server, "render_production", {"script": _THOUSAND})
    v3 = _call(
        server, "render_production", {"script": _THOUSAND, "delivery": "v3-presenter"}
    )
    assert braidio.DELIVERIES["narration"].model_id == _V2  # the tool's default
    assert default.structured_content["cost_usd"] == pytest.approx(0.11)
    assert v3.structured_content["cost_usd"] == pytest.approx(0.33)


def test_render_format_is_priced_at_the_format_s_narration_model(
    monkeypatch, distinct_rates, v2_cast_format
):
    monkeypatch.setattr(braidio, "render_format", _render_stub)
    server = _local_server(ledger={})
    shipped = _call(
        server, "render_format", {"format_id": "solo_explainer", "script": _THOUSAND}
    )
    assert braidio.FORMATS["solo_explainer"].narration_delivery.model_id == _V3
    assert shipped.structured_content["cost_usd"] == pytest.approx(0.33)
    v2 = _call(
        server, "render_format", {"format_id": v2_cast_format.id, "script": _THOUSAND}
    )
    assert v2.structured_content["cost_usd"] == pytest.approx(0.11)


def test_render_format_prices_dialogue_at_the_cast_s_model(
    monkeypatch, distinct_rates, v2_cast_format
):
    # the cast's model, not the default cast's (v3) nor the narration's (v2)
    monkeypatch.setattr(braidio, "render_format", _render_stub)
    r = _call(
        _local_server(ledger={}),
        "render_format",
        {"format_id": v2_cast_format.id, "script": _TALK},
    )
    assert r.structured_content["characters"] == 2000
    assert r.structured_content["cost_usd"] == pytest.approx(0.11 + 0.77)


@_NW
def test_weave_project_is_priced_at_the_weave_config_s_model(
    monkeypatch, distinct_rates
):
    """Unwoven: the default WeaveConfig's model (v2). Once the project has
    narration renders, the model its weave-config RECORDED — which a re-weave
    keeps (resolve_config) whatever the format or default would say."""
    episode = type(
        "Ann",
        (),
        {"id": "9a23da78-0a3e-4acf-a557-48bd6e519038", "body": {"url": "file:///x"}},
    )()
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    with monkeypatch.context() as m:
        m.setattr(
            braidio,
            "weave_project",
            lambda proj, scr, **kw: braidio.WeaveReceipt(episode),
        )
        r = _call(server, "weave_project", {"project_id": "demo", "script": _THOUSAND})
    assert braidio.WeaveConfig().model_id == _V2
    assert r.structured_content["cost_usd"] == pytest.approx(0.11)

    # a real first weave, voiced with v3 (synthesis stubbed)
    def _write(out, tag=b"A"):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(tag)
        return Path(out)

    monkeypatch.setattr(
        braidio,
        "narrate",
        lambda text, out, *, return_cache_status=False, **kw: (
            (_write(out), False) if return_cache_status else _write(out)
        ),
    )
    monkeypatch.setattr(braidio, "weave_timeline", lambda items, out, **kw: _write(out))
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)
    proj = Workspace.for_email(OWNER).open_project("demo")
    braidio.weave_project(
        proj, script_from_json(_THOUSAND), config=braidio.WeaveConfig(model_id=_V3)
    )

    monkeypatch.setattr(
        braidio, "weave_project", lambda proj, scr, **kw: braidio.WeaveReceipt(episode)
    )
    r = _call(server, "weave_project", {"project_id": "demo", "script": _THOUSAND})
    assert r.structured_content["cost_usd"] == pytest.approx(0.33)


# --- the free estimate prices the render you will run (braidio#175) --------------


def _usd(server, script, **args):
    """``estimate_cost``'s dollar figure for ``script`` under ``args``."""
    r = _call(server, "estimate_cost", {"script": script, **args})
    return r.structured_content["usd"]


def test_estimate_cost_prices_the_delivery_or_format_you_will_render_with(
    distinct_rates,
):
    server = _local_server(ledger={})

    def usd(**args):
        return _usd(server, _THOUSAND, **args)

    # the default matches render_production's default delivery (v2) ...
    assert usd() == pytest.approx(0.11)
    # ... a named delivery or a format prices at its model
    assert usd(delivery="v3-presenter") == pytest.approx(0.33)
    assert usd(format_id="solo_explainer") == pytest.approx(0.33)


def test_estimate_cost_prices_the_profile_s_cut():
    script = {
        "title": "t",
        "id_slug": "01",
        "beats": [{"type": "narration", "text": "a" * 100, "published_text": "b" * 10}],
    }
    server = _local_server(ledger={})
    personal = _call(server, "estimate_cost", {"script": script}).structured_content
    published = _call(
        server, "estimate_cost", {"script": script, "profile": "published"}
    ).structured_content
    assert (personal["characters"], published["characters"]) == (100, 10)


def test_estimate_cost_prices_dialogue_at_the_format_s_cast(
    distinct_rates, v2_cast_format
):
    # narration at the format's delivery (v2), dialogue at its cast's model —
    # not the default cast's (v3), not the narration's
    server = _local_server(ledger={})
    usd = _usd(server, _TALK, format_id=v2_cast_format.id)
    assert usd == pytest.approx(0.11 + 0.77)


def test_estimate_cost_prices_a_delivery_over_a_format_s_own(
    distinct_rates, v2_cast_format
):
    """braidio#208: a delivery named WITH a format overrides the format's narration
    delivery (as the render tools apply it); the format's cast still prices dialogue."""
    server = _local_server(ledger={})
    own = v2_cast_format.narration_delivery.model_id
    format_only = _usd(server, _THOUSAND, format_id=v2_cast_format.id)
    assert format_only == pytest.approx(_usd(server, _THOUSAND, delivery=v2_cast_format.narration_delivery.name))
    differing = 0
    for name, delivery in braidio.DELIVERIES.items():
        both = _usd(server, _THOUSAND, format_id=v2_cast_format.id, delivery=name)
        # narration-only script: the delivery's model prices it, whatever the format says
        assert both == pytest.approx(_usd(server, _THOUSAND, delivery=name)), name
        differing += delivery.model_id != own and both != pytest.approx(format_only)
    assert differing, "no delivery of a different model: the override was never observable"
    # dialogue still prices at the format's cast, whichever delivery narrates
    assert braidio.DELIVERIES["v3-presenter"].model_id == _V3
    talk = _usd(server, _TALK, format_id=v2_cast_format.id, delivery="v3-presenter")
    assert talk == pytest.approx(0.33 + 0.77)  # v3 narrates, the format's cast speaks


def test_a_delivery_reaches_the_render_and_the_weave(monkeypatch, distinct_rates):
    """braidio#208: ``delivery=`` on the two costed tools is passed to the render."""
    seen = {}

    def _record(*args, out_path=None, **kw):
        seen.update(kw)
        return _render_stub(*args, out_path=out_path, **kw)

    monkeypatch.setattr(braidio, "render_format", _record)
    server = _local_server(ledger={})
    _call(
        server,
        "render_format",
        {"format_id": "solo_explainer", "script": _THOUSAND, "delivery": "v3-presenter"},
    )
    assert seen["delivery"] is braidio.DELIVERIES["v3-presenter"]
    seen.clear()
    _call(server, "render_format", {"format_id": "solo_explainer", "script": _THOUSAND})
    assert "delivery" not in seen  # omitted: today's behaviour

    # the weave: the delivery is handed to braidio.weave_project, not just priced
    woven = {}

    def _weave(proj, scr, **kw):
        woven.update(kw)
        episode = type("Ann", (), {"id": "9a23da78-0a3e-4acf-a557-48bd6e519038",
                                   "body": {"url": "file:///x"}})()
        return braidio.WeaveReceipt(episode)

    monkeypatch.setattr(braidio, "weave_project", _weave)
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    out = _call(server, "weave_project", {
        "project_id": "demo", "script": _THOUSAND, "format_id": "solo_explainer",
        "delivery": "v3-presenter",
    }).structured_content
    assert woven["delivery"] is braidio.DELIVERIES["v3-presenter"]
    assert "delivery_ignored_reason" not in out  # a fresh project takes it

    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="list_deliveries"):
        _call(
            server,
            "render_format",
            {"format_id": "solo_explainer", "script": _THOUSAND, "delivery": "nope"},
        )


@pytest.mark.parametrize(
    "arg, match",
    [
        ({"format_id": "nope"}, "unknown format"),
        ({"delivery": "nope"}, "unknown delivery"),
        ({"profile": "nope"}, "unknown profile"),
    ],
)
def test_estimate_cost_names_the_choices_for_an_unknown_value(arg, match):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match=match):
        _usd(_local_server(ledger={}), _THOUSAND, **arg)


#: A script whose cut differs by profile and that has a dialogue beat.
_PUB_TALK = {
    "title": "t",
    "id_slug": "01",
    "beats": [
        {"type": "narration", "text": "a" * 100, "published_text": "b" * 10},
        {"type": "dialogue", "turns": [["A", "d" * 1000]]},
    ],
}


@pytest.mark.parametrize("profile", ["personal", "published"])
@pytest.mark.parametrize(
    "script", [_THOUSAND, _TALK, _PUB_TALK], ids=["narration", "talk", "pub_talk"]
)
def test_estimate_cost_equals_each_one_shot_render_s_cost(
    monkeypatch, distinct_rates, v2_cast_format, script, profile
):
    """Differential: under distinct per-model rates, the estimate for the
    format / delivery / profile a render is given IS that render's cost_usd."""
    monkeypatch.setattr(braidio, "render_format", _render_stub)
    monkeypatch.setattr(braidio, "render_production", _render_stub)
    server = _local_server(ledger={})
    cases = [("render_format", {"format_id": f}) for f in braidio.FORMATS]
    cases += [("render_production", {"delivery": d}) for d in braidio.DELIVERIES]
    cases += [("render_production", {})]  # each tool's own default
    cases += [  # a delivery over a format's own (braidio#208)
        ("render_format", {"format_id": f, "delivery": d})
        for f in braidio.FORMATS
        for d in braidio.DELIVERIES
    ]
    for tool, chosen in cases:
        args = {"script": script, "profile": profile, **chosen}
        rendered = _call(server, tool, args).structured_content["cost_usd"]
        estimated = _usd(server, script, profile=profile, **chosen)
        assert estimated == pytest.approx(rendered), (tool, chosen)


@_NW
def test_estimate_cost_equals_a_first_weave_s_cost(
    monkeypatch, distinct_rates, v2_cast_format
):
    episode = type(
        "Ann",
        (),
        {"id": "9a23da78-0a3e-4acf-a557-48bd6e519038", "body": {"url": "file:///x"}},
    )()
    monkeypatch.setattr(
        braidio, "weave_project", lambda proj, scr, **kw: braidio.WeaveReceipt(episode)
    )
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    cases = [{}, *({"format_id": f} for f in braidio.FORMATS)]
    cases += [  # a delivery over a format's own (braidio#208)
        {"format_id": f, "delivery": d}
        for f in braidio.FORMATS
        for d in braidio.DELIVERIES
    ]
    for chosen in cases:
        args = {"project_id": "demo", "script": _TALK, **chosen}
        woven = _call(server, "weave_project", args).structured_content["cost_usd"]
        assert _usd(server, _TALK, **chosen) == pytest.approx(woven), chosen


# --- weave_project reports what the run synthesized (braidio#159) ----------------


@pytest.mark.skipif(not braidio.HAS_NW, reason="nw not installed")
def test_weave_project_reports_actual_spend_and_a_rerun_as_savings(monkeypatch):
    """The first weave synthesizes the narration; an unchanged re-run reuses it.
    ``cost_usd`` stays the script's estimate both times, while ``cost_usd_actual``
    (what a metering ledger reads first) is the spend, then ``0.0``."""

    def _write(out, tag=b"X"):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(tag)
        return Path(out)

    def _narrate(text, out, *, return_cache_status=False, **kw):
        return (_write(out), False) if return_cache_status else _write(out)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    monkeypatch.setattr(braidio, "weave_timeline", lambda items, out, **kw: _write(out))
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)
    ledger = {}
    server = _local_server(ledger=ledger)
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    args = {
        "project_id": "demo",
        "script": {
            "title": "t",
            "id_slug": "01",
            "beats": [{"type": "narration", "text": "n" * 1000}],
        },
    }
    first = _call(server, "weave_project", args).structured_content
    again = _call(server, "weave_project", args).structured_content

    assert first["cost_usd"] == again["cost_usd"] == pytest.approx(0.30)
    assert first["cost_usd_actual"] == pytest.approx(0.30)
    assert again["cost_usd_actual"] == 0.0
    assert again["cache_hit_savings_usd"] == pytest.approx(0.30)
    recorded = [
        e["cost_usd_actual"] for e in ledger.values() if e["tool"] == "weave_project"
    ]
    assert recorded == [pytest.approx(0.30), 0.0]


@_NW
def test_an_unpriced_weave_leaves_cost_usd_actual_unknown():
    """An unknown spend is ``None``, never ``0.0``: a ledger reading
    ``cost_usd_actual`` first then falls back to the estimate."""
    from braidio.mcp.tools import _weave_spend

    receipt = braidio.WeaveReceipt(None, cost_usd_actual=0.0, has_unknown_costs=True)
    assert _weave_spend(receipt)["cost_usd_actual"] is None


@_NW
def test_a_failed_weave_s_partial_spend_reaches_the_ledger(monkeypatch):
    """A weave can synthesize and then fail (the mix): the call errors, so its
    result carries no cost, and the retry reuses the takes at $0. The ledger's
    error path records what the failed run spent, read off the exception."""

    def _write(out, tag=b"X"):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(tag)
        return Path(out)

    def _narrate(text, out, *, return_cache_status=False, **kw):
        return (_write(out), False) if return_cache_status else _write(out)

    def _broken_mix(items, out, **kw):
        raise RuntimeError("mix failed")

    monkeypatch.setattr(braidio, "narrate", _narrate)
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)
    monkeypatch.setattr(braidio, "weave_timeline", _broken_mix)
    ledger = {}
    server = _local_server(ledger=ledger)
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    args = {
        "project_id": "demo",
        "script": {
            "title": "t",
            "id_slug": "01",
            "beats": [{"type": "narration", "text": "n" * 1000}],
        },
    }
    with pytest.raises(Exception, match="mix failed"):
        _call(server, "weave_project", args)

    (entry,) = [e for e in ledger.values() if e["tool"] == "weave_project"]
    assert entry["status"] == "error"
    assert entry["cost_usd_actual"] == pytest.approx(0.30)
    assert entry["cost_is_lower_bound"] is True


def _weave_stubs(monkeypatch):
    """Synthesis stubbed (1000 chars of narration: an estimate of $0.30)."""

    def _write(out, tag=b"X"):
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(tag)
        return Path(out)

    def _narrate(text, out, *, return_cache_status=False, **kw):
        return (_write(out), False) if return_cache_status else _write(out)

    monkeypatch.setattr(braidio, "narrate", _narrate)
    monkeypatch.setattr(braidio, "duration_s", lambda path: 3.0)
    monkeypatch.setattr(braidio, "weave_timeline", lambda items, out, **kw: _write(out))
    return {
        "project_id": "demo",
        "script": {
            "title": "t",
            "id_slug": "01",
            "beats": [{"type": "narration", "text": "n" * 1000}],
        },
    }


@pytest.mark.skipif(not braidio.HAS_NW, reason="nw not installed")
def test_a_failure_after_the_weave_still_meters_its_spend(monkeypatch):
    """The weave finished and billed, then building the result failed: the
    error row must carry the spend, or the retry's reuse makes it free."""
    from braidio.mcp import tools

    args = _weave_stubs(monkeypatch)

    def _boom(*a, **kw):
        raise RuntimeError("retrieval claim failed")

    monkeypatch.setattr(tools, "_episode_retrieval", _boom)
    ledger = {}
    server = _local_server(ledger=ledger)
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    with pytest.raises(Exception, match="retrieval claim failed"):
        _call(server, "weave_project", args)
    (entry,) = [e for e in ledger.values() if e["tool"] == "weave_project"]
    assert entry["status"] == "error"
    assert entry["cost_usd"] == pytest.approx(0.30)


@pytest.mark.skipif(not braidio.HAS_NW, reason="nw not installed")
def test_the_deployed_metering_bills_a_weave_actual_then_partial(monkeypatch):
    """The connectors meter with enlace_metering, not braidio's local
    middleware: through it, a weave records what it synthesized, a re-run
    $0, and a weave that fails after synthesis its partial spend."""
    em = pytest.importorskip("enlace_metering.middleware")
    from enlace_metering import UsageLedger as EnlaceLedger
    from py2mcp import mk_mcp_from_refs

    from braidio.mcp import INSTRUCTIONS, TOOL_REFS

    args = _weave_stubs(monkeypatch)
    store = {}
    server = mk_mcp_from_refs(
        TOOL_REFS,
        name="t",
        instructions=INSTRUCTIONS,
        middleware=[em.MeteringMiddleware(EnlaceLedger(store), allowed={OWNER})],
    )
    _mock_token(monkeypatch, OWNER)  # production: identity from the verified token
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    _call(server, "weave_project", args)
    _call(server, "weave_project", args)
    monkeypatch.setattr(
        braidio,
        "weave_timeline",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("mix")),
    )
    failing = {
        **args,
        "script": {
            **args["script"],
            "beats": [{"type": "narration", "text": "m" * 1000}],
        },
    }
    with pytest.raises(Exception, match="mix"):
        _call(server, "weave_project", failing)
    rows = sorted(
        (e for e in store.values() if e["tool"] == "weave_project"),
        key=lambda e: e["id"],
    )
    assert [r["status"] for r in rows] == ["done", "done", "error"]
    assert [r["cost_usd"] for r in rows] == [
        pytest.approx(0.30),
        0.0,
        pytest.approx(0.30),
    ]


@_NW
def test_weave_project_tool_keeps_the_connectors_own_no_format_voice(monkeypatch):
    """braidio#191 moved the library's unnamed-delivery default; the graph tool
    pins ``fallback_delivery=None`` so a deployed connector's voice (and what
    ``estimate_cost`` quotes) does not move with it."""
    episode = type(
        "Ann",
        (),
        {"id": "9a23da78-0a3e-4acf-a557-48bd6e519038", "body": {"url": "file:///x"}},
    )()
    seen = {}

    def _weave(proj, scr, **kw):
        seen.update(kw)
        return braidio.WeaveReceipt(episode)

    monkeypatch.setattr(braidio, "weave_project", _weave)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    _call(server, "weave_project", {"project_id": "demo", "script": _THOUSAND})
    assert "fallback_delivery" in seen and seen["fallback_delivery"] is None


@_NW
def test_save_script_keeps_the_connectors_own_no_format_voice(monkeypatch):
    """braidio#191: ``save_script`` pins the same ``fallback_delivery=None`` as
    ``weave_project``, so saving then weaving leaves one weave-config node."""
    import nw

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "sw", "title": "SW"})
    script = {
        "title": "t",
        "id_slug": "01",
        "beats": [{"type": "narration", "text": "hello"}],
    }
    _call(server, "save_script", {"project_id": "sw", "script": script})
    proj = Workspace.for_email(OWNER).open_project("sw")
    before = nw.annotations_at_tier(proj.root, "weave-configs")
    assert before and before[0].body["config"].get("model_id") in (None, _V2)
    assert braidio.defaults.default_delivery().model_id == _V3  # the fallback differs


# --- design_sound (braidio#226): a separate, capped, costed tool -------------


def test_design_sound_is_costed_and_the_weave_tool_is_unchanged():
    import inspect

    from braidio.mcp import tools

    assert "design_sound" in bmcp.COSTED_TOOLS
    assert "design_sound" not in bmcp.FREE_TOOLS
    assert "sound_design" not in inspect.signature(tools.weave_project).parameters
    params = inspect.signature(tools.design_sound).parameters
    assert params["max_usd"].default is inspect.Parameter.empty  # mandatory cap
    assert params["allow_generate"].default is False


@pytest.mark.parametrize("cap", [0, -1, float("nan"), float("inf")])
def test_design_sound_refuses_a_bad_cap(cap):
    from fastmcp.exceptions import ToolError

    from braidio.mcp import tools

    with pytest.raises(ToolError, match="max_usd"):
        tools._spend_cap(cap)


@_NW
def test_design_sound_passes_the_cap_and_records_it_when_spend_is_unpriced(monkeypatch):
    seen = {}
    design_ann = type(
        "Ann",
        (),
        {
            "id": "d1",
            "body": {"artifact_id": "a" * 64, "duration_s": 2.0, "credits": {}},
        },
    )()
    episode = type("Ann", (), {"id": "9a23da78-0a3e-4acf-a557-48bd6e519038"})()

    def _design(proj, design, **kw):
        seen["design"] = design
        return braidio.WeaveReceipt(
            episode, has_unknown_costs=True, sound_design=design_ann
        )

    monkeypatch.setattr(braidio.transforms, "design_project_sound", _design)
    ledger = {}
    server = _local_server(ledger=ledger)
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    r = _call(server, "design_sound", {"project_id": "demo", "max_usd": 0.25})
    assert seen["design"].max_usd == 0.25
    assert seen["design"].allow_generate is False
    out = r.structured_content
    assert out["cost_usd"] == 0.25 and out["cost_usd_actual"] is None
    assert out["cost_basis"] == "cap"
    assert out["sound_design"]["artifact_id"] == "a" * 64
    assert out["retrieval"]["download"]["artifact_id"] == "a" * 64
    (row,) = [
        e for e in ledger.values() if e.get("tool") == "design_sound" and e["status"] == "done"
    ]
    assert row["cost_usd"] == 0.25  # the cap, never a free call


@_NW
def test_design_sound_without_a_cap_is_refused_by_the_schema():
    server = _local_server(ledger={})
    with pytest.raises(Exception):
        _call(server, "design_sound", {"project_id": "demo"})


def test_design_sound_has_a_server_side_ceiling():
    from fastmcp.exceptions import ToolError

    from braidio.mcp import tools

    assert tools._spend_cap(tools.MAX_DESIGN_USD) == tools.MAX_DESIGN_USD
    with pytest.raises(ToolError, match="capped"):
        tools._spend_cap(tools.MAX_DESIGN_USD + 1)


@_NW
def test_a_failed_design_sound_records_the_cap_as_its_spend(monkeypatch):
    """foley may bill and then fail: the metering error path reads the bound off the
    exception (braidio#268: the tool's own copy of this path had no ``replace`` in scope)."""
    partial = braidio.WeaveReceipt(None, cost_usd_actual=0.01, has_unknown_costs=True)
    boom = RuntimeError("foley failed")
    boom.weave_receipt = partial

    def _design(proj, design, **kw):
        raise boom

    monkeypatch.setattr(braidio.transforms, "design_project_sound", _design)
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    with pytest.raises(Exception):
        _call(server, "design_sound", {"project_id": "demo", "max_usd": 0.25})
    assert boom.weave_receipt.cost_usd_actual == 0.25


@_NW
@pytest.mark.parametrize(
    "args, message",
    [
        ({"max_usd": 0}, "design_sound: max_usd must be a positive number of USD"),
        ({"max_usd": 0.5, "max_events": 0}, "design_sound: max_events must be between 1 and"),
    ],
)
def test_design_sound_refusals_keep_their_wire_text(args, message):
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    with pytest.raises(Exception, match=message):
        _call(server, "design_sound", {"project_id": "demo", **args})


def test_estimate_cost_with_a_project_id_prices_what_that_weave_bills(distinct_rates):
    """braidio#276: ``project_id`` makes the quote resolve the model as the weave will.
    A fresh project takes the delivery (so the price is the delivery's, nothing
    ignored); an unknown project is a clean refusal."""
    from fastmcp.exceptions import ToolError

    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    free = _usd(server, _THOUSAND, delivery="v3-presenter")
    out = _call(
        server,
        "estimate_cost",
        {"script": _THOUSAND, "delivery": "v3-presenter", "project_id": "demo"},
    ).structured_content
    assert out["usd"] == pytest.approx(free)
    assert "delivery_ignored_reason" not in out
    with pytest.raises(ToolError):
        _call(
            server,
            "estimate_cost",
            {"script": _THOUSAND, "project_id": "no-such-project"},
        )


def test_estimate_cost_for_a_voiced_project_keeps_its_first_model(
    monkeypatch, distinct_rates
):
    """braidio#276 on the MCP surface: a project first voiced at v3 is quoted at v3
    for a later delivery=narration (v2), as its weave result says."""
    server = _local_server(ledger={})
    _call(server, "create_project", {"project_id": "demo", "title": "Demo"})
    import nw

    real = nw.annotations_at_tier

    def tier(root, name):  # the project reads as first voiced at the v3 model
        if name == "narration-renders":
            return [object()]
        if name == "weave-configs":
            return [type("N", (), {"body": {"config": {"model_id": _V3}}})()]
        return real(root, name)

    monkeypatch.setattr(nw, "annotations_at_tier", tier)
    out = _call(
        server,
        "estimate_cost",
        {"script": _THOUSAND, "delivery": "narration", "project_id": "demo"},
    ).structured_content
    assert out["usd"] == pytest.approx(_usd(server, _THOUSAND, delivery="v3-presenter"))
    assert _V3 in out["delivery_ignored_reason"]
