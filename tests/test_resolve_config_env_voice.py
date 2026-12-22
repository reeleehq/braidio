"""braidio#172: an environment-resolved narration voice is recorded in the weave-config
at a project's first weave, so a later env flip cannot leave two 'current' episodes."""

import nw

from braidio.transforms import resolve_config
from braidio.tts import VOICE_ENV_VAR


class _Empty:
    root = None


def test_the_env_voice_is_recorded_before_the_first_render(monkeypatch):
    monkeypatch.setenv(VOICE_ENV_VAR, "voice-A")
    monkeypatch.setattr(nw, "annotations_at_tier", lambda root, tier: [])
    assert resolve_config(_Empty()).narration_voice == "voice-A"


def test_a_named_voice_wins_over_the_env(monkeypatch):
    monkeypatch.setenv(VOICE_ENV_VAR, "voice-A")
    monkeypatch.setattr(nw, "annotations_at_tier", lambda root, tier: [])
    assert resolve_config(_Empty(), voice_id="mine").narration_voice == "mine"


def test_a_voiced_project_is_never_rewritten(monkeypatch):
    monkeypatch.setenv(VOICE_ENV_VAR, "voice-B")
    calls = {"narration-renders": [object()], "weave-configs": []}
    monkeypatch.setattr(nw, "annotations_at_tier", lambda root, tier: calls[tier])
    resolved = resolve_config(_Empty())
    assert resolved is None or resolved.narration_voice != "voice-B"


def test_a_voiced_project_keeps_the_voice_recorded_at_its_first_weave(monkeypatch):
    """After the first render an env flip rewrites nothing: the recorded voice stays."""
    from types import SimpleNamespace

    from braidio.weave_config import WeaveConfig

    monkeypatch.setenv(VOICE_ENV_VAR, "voice-B")
    recorded = SimpleNamespace(
        body={"config": WeaveConfig(narration_voice="voice-A").to_dict()}
    )
    nodes = {"narration-renders": [object()], "weave-configs": [recorded]}
    monkeypatch.setattr(nw, "annotations_at_tier", lambda root, tier: nodes[tier])
    assert resolve_config(_Empty()).narration_voice == "voice-A"


def test_a_voice_pool_is_not_overridden_by_the_env_or_the_record(monkeypatch):
    from braidio.transforms import _with_env_voice, _with_recorded_voice
    from braidio.weave_config import WeaveConfig

    monkeypatch.setenv(VOICE_ENV_VAR, "voice-A")
    pool = WeaveConfig(voices=("p1", "p2"))
    assert _with_env_voice(pool) is pool
    assert _with_recorded_voice(pool, {"narration_voice": "voice-A"}) is pool
