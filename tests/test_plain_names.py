"""Names that become file names are plain ones, and media comes from known folders.

A script's ``id_slug`` follows the rule a render's ``name`` follows, in the tools and
in :func:`braidio.render_production`; ``source.asset_path`` names media in the
caller's own workspace or in a folder the operator listed.
"""

from __future__ import annotations

import base64
import shutil
from pathlib import Path

import pytest

import braidio
from braidio.filenames import check_plain_name, file_label

needs_ffmpeg = pytest.mark.skipif(
    not shutil.which("ffmpeg"), reason="ffmpeg is not installed"
)

NOT_PLAIN = [
    "",
    "  ",
    ".",
    "..",
    " .. ",
    "a/b",
    "../a",
    "/a",
    "a\\b",
    "C:a",
    "a\x00b",
    "a\nb",
    "a" * 151,
    "é" * 80,
    "\ud800",
    7,
    None,
]
PLAIN = ["01", "ep-01", "Why the Sky Looks Blue", "été", "v1.2", "...", " 01 "]


def _speak(text, voice_id, model_id=None, voice_settings=None, **_):
    raise AssertionError("nothing may be synthesized")


def _tone(text, **_):
    from braidio.testing import _tone_wav

    return _tone_wav([(0.0, 1.0, 220.0)], 1.0), "wav"


def _files(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*")}


# --- the rule ----------------------------------------------------------------


@pytest.mark.parametrize("value", NOT_PLAIN)
def test_a_name_that_is_not_plain_is_refused(value):
    with pytest.raises(ValueError, match="id_slug"):
        check_plain_name(value, what="id_slug")


@pytest.mark.parametrize("value", PLAIN)
def test_a_plain_name_is_returned_unchanged(value):
    assert check_plain_name(value, what="id_slug") == value


@pytest.mark.parametrize(
    "char", [chr(i) for i in range(0x250)] + ["\u2028", "\U0001f600"]
)
def test_no_name_passes_that_a_project_id_would_not(char):
    """braidio's core cannot import nw, so the two rules are compared here."""
    nw_paths = pytest.importorskip("nw.paths")
    for value in (char, f"a{char}b", char * 2):
        try:
            check_plain_name(value)
        except ValueError:
            continue
        assert nw_paths.check_path_segment(value.strip()) == value.strip()


@pytest.mark.parametrize(
    "value, label",
    [
        ("A", "A"),
        ("Ana_2-b", "Ana_2-b"),
        ("a/../b", "a-b"),
        ("", "x"),
        ("..", "x"),
        ("a" * 300, "a" * 40),
        ("é" * 300, "é" * 20),
    ],
)
def test_file_label(value, label):
    assert file_label(value) == label


# --- the library door --------------------------------------------------------


@pytest.mark.parametrize("slug", ["../../out", "a/b", "..", ""])
def test_render_production_refuses_a_slug_that_is_not_plain(slug, tmp_path):
    script = braidio.Script(title="t", id_slug=slug, beats=[braidio.Narration("hi")])
    with pytest.raises(ValueError, match="id_slug"):
        braidio.render_production(
            script,
            source=None,
            speak=_speak,
            out_path=tmp_path / "out" / "ep.mp3",
            tts_dir=tmp_path / "tts",
            clips_dir=tmp_path / "clips",
            episodes_dir=tmp_path / "episodes",
        )
    assert _files(tmp_path) == set()


def test_render_production_refuses_an_absolute_slug(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    script = braidio.Script(
        title="t", id_slug=str(elsewhere / "x"), beats=[braidio.Narration("hi")]
    )
    with pytest.raises(ValueError, match="id_slug"):
        braidio.render_production(
            script, source=None, speak=_speak, tts_dir=tmp_path / "tts"
        )
    assert _files(tmp_path) == set()


@needs_ffmpeg
def test_a_delivery_name_stays_inside_the_tts_dir(tmp_path):
    from dataclasses import replace

    asked = []

    class Voice(braidio.tts.SpeakVoice):
        def narrate(self, text, out_path, **kw):
            asked.append(Path(out_path))
            return super().narrate(text, out_path, **kw)

    delivery = replace(braidio.DELIVERIES["narration"], name="x/../../../y")
    braidio.render_production(
        braidio.Script(title="t", id_slug="01", beats=[braidio.Narration("hi")]),
        source=None,
        voice=Voice(_tone, "tone"),
        delivery=delivery,
        out_path=tmp_path / "ep.mp3",
        tts_dir=tmp_path / "tts",
    )
    assert [p.parent for p in asked] == [tmp_path / "tts"]


def test_a_speaker_label_stays_inside_the_work_dir(tmp_path, monkeypatch):
    from braidio import conversation

    monkeypatch.setattr(conversation, "concat_with_gaps", lambda parts, out, **_: out)
    asked = []

    def narrate_fn(text, out_path, **_):
        asked.append(Path(out_path))
        return Path(out_path)

    work = tmp_path / "work"
    role = "x/../../../Ana"
    conversation.render_turns_sequential(
        [(role, "hi")],
        braidio.ConversationCast(roles={role: "v"}),
        out_path=tmp_path / "out.mp3",
        work_dir=work,
        narrate_fn=narrate_fn,
    )
    assert [p.parent for p in asked] == [work]


def test_a_pool_voice_name_stays_inside_the_work_dir(tmp_path, monkeypatch):
    from braidio import multivoice

    monkeypatch.setattr(multivoice, "level_part", lambda raw, dst, **_: dst)
    monkeypatch.setattr(multivoice, "concatenate_audio", lambda *a, **k: None)
    asked = []

    def narrate_fn(text, out_path, **_):
        asked.append(Path(out_path))
        return Path(out_path)

    work = tmp_path / "work"
    multivoice.render_multivoice(
        ["One."],
        [multivoice.Voice(id="id", name="x/../../../Ana", gender="F")],
        out_path=tmp_path / "out.mp3",
        work_dir=work,
        narrate_fn=narrate_fn,
    )
    assert [p.parent for p in asked] == [work]


@pytest.mark.parametrize(
    "voice", ["../voices", "a/b", "a?b", "a%2fb", "..", "a b", "a\n"]
)
def test_narrate_refuses_a_voice_id_that_is_not_an_id(voice, tmp_path, monkeypatch):
    from braidio import tts

    def never(*_a, **_k):
        raise AssertionError("nothing may be synthesized")

    monkeypatch.setattr(tts, "text_to_speech", never)
    with pytest.raises(ValueError, match="voice_id"):
        braidio.narrate("hi", tmp_path / "a.mp3", voice_id=voice)


# --- the tools ---------------------------------------------------------------


@pytest.fixture
def tools(tmp_path, monkeypatch):
    pytest.importorskip("fastmcp")
    pytest.importorskip("py2mcp")
    from braidio.mcp import tools

    monkeypatch.setenv("BRAIDIO_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("BRAIDIO_MEDIA_DIRS", raising=False)
    monkeypatch.setattr(tools, "current_email", lambda: "ana@example.com")
    monkeypatch.setattr(tools, "caller_elevenlabs_key", lambda: None)
    return tools


@pytest.fixture
def rendered(monkeypatch):
    """Stand-ins for the two library renders, recording what each was given."""
    calls = []

    def production(scr, *, out_path, **kw):
        calls.append({"script": scr, "out_path": out_path, **kw})
        return Path(out_path)

    monkeypatch.setattr(braidio, "render_production", production)
    monkeypatch.setattr(
        braidio, "render_format", lambda fmt, scr, **kw: production(scr, **kw)
    )
    return calls


def _script(slug="01", *beats):
    beats = beats or ({"type": "narration", "text": "hi"},)
    return {"title": "t", "id_slug": slug, "beats": list(beats)}


def _one_shot(tools, tool, script, **kw):
    if tool == "render_format":
        return tools.render_format("solo_explainer", script, **kw)
    return tools.render_production(script, **kw)


ONE_SHOTS = ["render_production", "render_format"]


@pytest.mark.parametrize("tool", ONE_SHOTS)
@pytest.mark.parametrize("name", [None, "good"])
@pytest.mark.parametrize("slug", ["../../out", "/abs/out", "a/b", "..", "", 7])
def test_the_render_tools_refuse_a_slug_that_is_not_plain(
    tools, rendered, tool, name, slug
):
    with pytest.raises(Exception, match="id_slug"):
        _one_shot(tools, tool, _script(slug), name=name)
    assert rendered == []


@pytest.mark.parametrize("tool", ONE_SHOTS)
@pytest.mark.parametrize("slug", ["01", "Why the Sky Looks Blue"])
def test_the_render_tools_accept_a_plain_slug(tools, rendered, tool, slug):
    _one_shot(tools, tool, _script(slug), name="good")
    _one_shot(tools, tool, _script(slug))
    assert [Path(c["out_path"]).stem for c in rendered] == ["good", slug]


CLIP = {"type": "segment", "reference": "la la"}


def _source(**kw):
    return {
        "lines": [{"index": 0, "start_s": 0.0, "end_s": 1.0, "text": "la la"}],
        **kw,
    }


def _project_tool(tools, tool, **kw):
    tools.create_project("p")
    return getattr(tools, tool)("p", _script("01", CLIP), **kw)


def _with_source(tools, tool, source):
    if tool in ONE_SHOTS:
        return _one_shot(tools, tool, _script("01", CLIP), source=source, name="n")
    if not braidio.HAS_NW:
        pytest.skip("nw layer not installed")
    return _project_tool(tools, tool, source=source)


@pytest.mark.parametrize("tool", [*ONE_SHOTS, "save_script", "weave_project"])
def test_source_media_must_be_in_a_known_folder(tools, rendered, tool, tmp_path):
    media = tmp_path / "elsewhere.mp3"
    media.write_bytes(b"x")
    with pytest.raises(Exception, match="asset_path"):
        _with_source(tools, tool, _source(asset_path=str(media)))
    assert rendered == []


def _ws(email="ana@example.com"):
    from braidio.mcp.workspace import Workspace

    return Workspace.for_email(email)


def _made(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_own_media_path_takes_the_callers_own_files(tools):
    ws = _ws()
    for path in (
        ws.renders_dir / "mine.mp3",
        ws.assets_dir / "abc",
        ws.projects_dir / "p" / "data" / "episodes" / "e.mp3",
    ):
        assert ws.own_media_path(str(_made(path))) == str(path.resolve())


def test_own_media_path_refuses_everything_else(tools, tmp_path):
    ws = _ws()
    mine = _made(ws.renders_dir / "mine.mp3")
    theirs = _made(_ws("bo@example.com").renders_dir / "theirs.mp3")
    near = _made(_ws("ana@example.com.au").renders_dir / "near.mp3")
    link = ws.renders_dir / "link.mp3"
    try:
        link.symlink_to(theirs)
    except OSError:  # pragma: no cover - Windows without the privilege
        link = theirs
    refused = [
        str(theirs),
        str(near),
        str(link),
        str(mine.parent / ".." / "bo@example.com" / "theirs.mp3"),
        str(mine.parent),  # a folder
        str(_made(ws.projects_dir / "p" / "docs" / "d.txt")),
        str(_made(ws.projects_dir / "data")),
        str(mine.parent / "absent.mp3"),
        str(theirs.parent / "absent.mp3"),
        "mine.mp3",
        f"file:{mine}",
        mine.as_uri(),
        f"concat:{mine}|{theirs}",
        "https://example.com/a.mp3",
        "a\x00b",
        "",
        7,
        None,
    ]
    said = set()
    for value in refused:
        with pytest.raises(ValueError) as ei:
            ws.own_media_path(value)
        said.add(str(ei.value))
    assert len(said) == 1


def test_the_operator_can_list_media_folders(tools, rendered, tmp_path, monkeypatch):
    import os

    media = _made(tmp_path / "library" / "song.mp3")
    listed = os.pathsep.join(
        ["", "~no-such-user/x", str(tmp_path / "absent"), str(media.parent)]
    )
    monkeypatch.setenv("BRAIDIO_MEDIA_DIRS", listed)
    _with_source(tools, "render_production", _source(asset_path=str(media)))
    assert rendered[0]["source"]._asset == media.resolve()
    monkeypatch.chdir(media.parent)
    # not a folder's full path, or one that holds the workspaces: ignored
    for ignored in ("", ".", "home/..", "/", str(tmp_path), str(tmp_path / "data/x")):
        monkeypatch.setenv("BRAIDIO_MEDIA_DIRS", ignored)
        with pytest.raises(Exception, match="asset_path"):
            _with_source(tools, "render_production", _source(asset_path=str(media)))


@pytest.mark.parametrize("nothing", [{}, {"asset_path": ""}, {"asset_path": 0}])
def test_a_source_without_media_is_refused(tools, rendered, nothing):
    with pytest.raises(Exception, match="asset_id"):
        _with_source(tools, "render_production", _source(**nothing))
    assert rendered == []


def test_an_uploaded_asset_is_a_source(tools, rendered):
    asset = tools.upload_asset(data_b64=base64.b64encode(b"SONG").decode())
    _with_source(tools, "render_production", _source(asset_id=asset["itemId"]))
    assert Path(rendered[0]["source"]._asset).read_bytes() == b"SONG"


def test_an_asset_id_does_not_excuse_a_path(tools, rendered, tmp_path):
    asset = tools.upload_asset(data_b64=base64.b64encode(b"SONG").decode())
    media = _made(tmp_path / "elsewhere.mp3")
    with pytest.raises(Exception, match="asset_path"):
        _with_source(
            tools,
            "render_production",
            _source(asset_id=asset["itemId"], asset_path=str(media)),
        )


@pytest.mark.parametrize("asset_id", ["../bo@example.com/{key}", "{root}/{key}"])
def test_get_asset_reads_only_the_callers_library(tools, asset_id):
    bo = _ws("bo@example.com")
    ref = bo.content_store().add(b"BO", name="bo")
    bo.asset_meta()[ref.item_id] = {"name": "bo"}
    root = bo.root / "assets_meta" / "bo@example.com"
    with pytest.raises(Exception, match="no asset"):
        tools.get_asset(asset_id.format(key=ref.item_id, root=root))


PLAYLIST = b"#EXTM3U\n#EXTINF:2,\na.mp3\n"


@pytest.mark.parametrize("how", ["asset_path", "asset_id", "bed_asset_id"])
def test_a_stored_playlist_is_not_media(tools, rendered, how):
    ws = _ws()
    ref = ws.content_store().add(PLAYLIST, name="a")
    kw = {"source": _source(asset_id=ref.item_id)}
    if how == "asset_path":
        kw = {"source": _source(asset_path=ws.asset_path(ref.item_id))}
    elif how == "bed_asset_id":
        kw = {"bed_asset_id": ref.item_id}
    with pytest.raises(Exception, match="playlist"):
        tools.render_production(_script(), **kw)
    assert rendered == []


@pytest.mark.parametrize("name", ["a" * 200, "a\nb", "\ud800"])
def test_a_render_name_is_checked_before_anything_renders(tools, rendered, name):
    with pytest.raises(Exception, match="render name"):
        tools.render_production(_script(), name=name)
    assert rendered == []


def test_a_beat_voice_is_checked_before_anything_renders(tools, rendered):
    beats = [{"type": "narration", "text": "hi", "voice": v} for v in ("ok", "a/b")]
    with pytest.raises(Exception, match="voice_id"):
        tools.render_production(_script("01", *beats))
    assert rendered == []


def test_audio_is_media(tools):
    audio, _format = _tone("some words to say")
    assert tools.upload_asset(data_b64=base64.b64encode(audio).decode())["itemId"]


@pytest.mark.parametrize(
    "data",
    [
        b"#EXTM3U\n#EXTINF:2,\na.mp3\n",
        b"ID3\x04\x00\x00\x00\x00\x00\x00#EXTM3U\n#EXTINF:2,\na.mp3\n",
        b"ffconcat version 1.0\nfile a.mp3\n",
        b'<?xml version="1.0"?><MPD profiles="urn:mpeg:dash:profile:full:2011"/>',
        b'<MPD profiles="urn:mpeg:DASH:PROFILE:full:2011"/>',
        b'<MPD profiles="urn:3GPP:PSS:profile:DASH1"/>',
    ],
)
def test_a_playlist_is_not_media(tools, data):
    with pytest.raises(Exception, match="playlist"):
        tools.upload_asset(data_b64=base64.b64encode(data).decode())
    assert tools.list_assets() == {"assets": []}


def _open_with(door: str, path: Path, out: Path):
    import subprocess

    from braidio import music, sources, structure, video, weave

    if door == "footage length":
        return video._probe_duration(path)
    if door == "footage":
        argv = video.segment_argv(
            path, 0.0, 5, out_path=out.with_suffix(".mp4"), size=(64, 64)
        )
        return subprocess.run(argv, check=True, capture_output=True)
    if door == "duration":
        return weave.duration_s(path)
    if door == "cut":
        return weave.extract_padded(path, 0.0, 0.5, out)
    if door == "quote":
        lines = [sources.TimedLine(0, 0.0, 1.0, "some words")]
        return sources.cut_quote(path, lines, "some words", out)
    if door == "sting":
        return structure.prepare_sting(structure.Sting(str(path)), out, target_lufs=-16)
    return music.prepare_bed(music.MusicBed(str(path)), 1.0, out)


@needs_ffmpeg
@pytest.mark.parametrize(
    "door", ["duration", "cut", "quote", "sting", "bed", "footage length", "footage"]
)
def test_ffmpeg_opens_a_recording_and_not_a_list_of_files(tmp_path, door):
    import subprocess

    made = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1"]
    made += ["-f", "lavfi", "-i", "testsrc=duration=1:size=64x64", "-shortest"]
    subprocess.run([*made, str(tmp_path / "a.ts")], check=True)
    listing = _made(tmp_path / "list.m3u8")
    listing.write_text(
        "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:1,\na.ts\n#EXT-X-ENDLIST\n"
    )
    _open_with(door, tmp_path / "a.ts", tmp_path / "ok.wav")
    with pytest.raises(subprocess.CalledProcessError):
        _open_with(door, listing, tmp_path / "no.wav")
