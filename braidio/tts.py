"""ElevenLabs narration synthesis.

Thin wrapper over :func:`mixing.text_to_speech` (the ElevenLabs entry point,
with on-disk caching) applying a voice preset: the ``eleven_multilingual_v2``
quality model and a locked voice + settings so a whole production sounds like
one narrator.

Voice defaults to "George — Warm, Captivating Storyteller"; override with the
``BRAIDIO_TTS_VOICE`` env var (:data:`VOICE_ENV_VAR`) or the ``voice_id`` arg.

ElevenLabs is the default, not the only voice: a :data:`Speak` callable
(``speak(text, *, voice) -> (audio_bytes, format)``) is the seam any other
backend plugs into — a local model through ``voxy`` for a free preview, a test,
CI. :func:`narrator_from_speak` adapts one to :func:`narrate`'s shape, which is
what the renderers call.
"""

from __future__ import annotations

import functools
import math
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol, runtime_checkable
from types import MappingProxyType
from pathlib import Path

from mixing import text_to_speech

# "George — Warm, Captivating Storyteller" (ElevenLabs premade voice).
DEFAULT_VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"
#: The narration model. eleven_v3 rather than eleven_multilingual_v2 because
#: v2 cannot render inline [audio tags] AT ALL, and tag density is the main
#: lever on whether a read sounds alive (braidio.style.audio_tag_rate). A v2
#: default caps every production at the flat end before an author writes a
#: word. Override per-render with `delivery=`, or persist your own in
#: ~/.config/braidio/config.json — see braidio.defaults.
DEFAULT_MODEL_ID = "eleven_v3"
VOICE_ENV_VAR = "BRAIDIO_TTS_VOICE"

# Preset from research: neutral-expressive documentary narration.
DEFAULT_VOICE_SETTINGS: dict[str, float | bool] = {
    "stability": 0.5,
    "similarity_boost": 0.75,
    "style": 0.0,
    "use_speaker_boost": True,
    "speed": 0.97,
}


#: How a render's settings record names the default voice backend (no ``speak=``).
DEFAULT_TTS = "elevenlabs"

_SPACE_BEFORE_PUNCT = re.compile(r"\s+([.,!?;:])")  # what a removed tag leaves

#: A text-to-speech backend: ``speak(text, *, voice) -> (audio_bytes, format)``,
#: ``format`` being the audio's file extension (``"wav"``, ``"mp3"``). ``voice``
#: is the voice braidio resolved for the line (``None``: the backend's default).
Speak = Callable[..., tuple[bytes, str]]


def narrator_from_speak(
    speak: Speak, *, strip_tags: bool = True
) -> Callable[..., Path]:
    """A :func:`narrate`-shaped synthesizer that speaks through ``speak``.

    ``voice_id`` is handed to ``speak`` as ``voice``: braidio's resolved id for
    the line, which under the shipped formats and the default cast is an
    ElevenLabs id (pass ``voice_id=`` / ``cast=`` in the backend's vocabulary,
    or map ids inside ``speak``); ``None`` only when nothing named a voice.
    Inline ``[audio tags]`` are eleven_v3 markup, so with ``strip_tags`` (the
    default) they are removed before ``speak`` sees the text, rather than read
    aloud. The ElevenLabs-only arguments (``api_key``, ``model_id``,
    ``voice_settings``, so a paced turn's ``speed`` too) are accepted and
    ignored. Nothing is cached: every call reaches ``speak``. The file is
    written at ``out_path`` with the suffix ``speak`` reported.

    >>> import tempfile
    >>> fake = lambda text, *, voice: (text.encode(), "wav")
    >>> with tempfile.TemporaryDirectory() as d:
    ...     out = narrator_from_speak(fake)("[pause] hi", Path(d) / "a.mp3", voice_id="v")
    ...     out.suffix, out.read_bytes()
    ('.wav', b'hi')
    """
    from braidio.style import strip_audio_tags

    def _narrate(text: str, out_path: str | Path, *, voice_id=None, **_) -> Path:
        if strip_tags:
            text = _SPACE_BEFORE_PUNCT.sub(
                r"\1", " ".join(strip_audio_tags(text).split())
            )
            if not text:
                raise ValueError(
                    "a line of nothing but [audio tags] has nothing to speak"
                )
        audio, fmt = speak(text, voice=voice_id)
        ext = str(fmt or "").strip().lstrip(".")
        if not ext:
            raise ValueError(
                f"{tts_name(speak)} returned no audio format for {text[:40]!r}"
            )
        out = Path(out_path).with_suffix("." + ext)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(audio)
        return out

    return _narrate


def tts_name(speak: Speak | None) -> str:
    """The voice backend a render used, as its settings record names it.

    ``None`` is the default backend; a callable is named ``module:qualname``,
    seeing through ``functools.partial`` (a ``name`` attribute wins).

    >>> import functools
    >>> tts_name(None)
    'elevenlabs'
    >>> tts_name(functools.partial(narrator_from_speak, strip_tags=False))
    'braidio.tts:narrator_from_speak'
    """
    if speak is None:
        return DEFAULT_TTS
    if isinstance(getattr(speak, "name", None), str):
        return speak.name
    while isinstance(speak, functools.partial):
        speak = speak.func
    name = getattr(speak, "__qualname__", None) or type(speak).__qualname__
    module = getattr(speak, "__module__", None) or type(speak).__module__
    return f"{module}:{name}"


@dataclass(frozen=True)
class TTSBackend:
    """A named voice backend: its ``speak`` (or a whole ``voice``) and what it costs.

    ``usd_per_1k_chars`` is the backend's rate: ``0.0`` for a local model,
    ``None`` (default) when unknown, which a cost report then reads as
    *unpriced* rather than free (the same rule as :mod:`braidio.cost`).
    ``voice`` is a ready :class:`VoiceBackend` (its own cache, its own one-pass
    dialogue) registered instead of a bare ``speak`` (braidio#203): exactly
    one of the two is set.
    """

    speak: Speak | None = None
    usd_per_1k_chars: float | None = None
    voice: "VoiceBackend | None" = None

    def __post_init__(self) -> None:
        if (self.speak is None) == (self.voice is None):
            raise ValueError("a backend is a speak callable or a voice, exactly one")
        rate = self.usd_per_1k_chars
        if rate is not None and not (math.isfinite(rate) and rate >= 0):
            raise ValueError(
                f"usd_per_1k_chars must be a finite rate >= 0, or None (unpriced); got {rate!r}"
            )

    def cost_usd(self, text: str) -> float | None:
        """The spend for ``text`` at this backend's rate (``None``: unpriced)."""
        return self.chars_cost_usd(len(text))

    def chars_cost_usd(self, chars: int) -> float | None:
        """The spend for ``chars`` characters at this backend's rate."""
        if self.usd_per_1k_chars is None:
            return None
        return chars / 1000 * self.usd_per_1k_chars


_TTS_BACKENDS: dict[str, TTSBackend] = {}

#: The registered voice backends by name, read-only (:func:`register_tts`,
#: :func:`unregister_tts`). A name, not a callable, is what a
#: :class:`~braidio.weave_config.WeaveConfig` records (``tts=``), so the graph
#: can persist it, fold it into a cache key, and resolve it at render time.
#: Re-registering a name keeps the renders already cached under it: the key is
#: the name, so register a *different* name for a different voice.
TTS_BACKENDS: Mapping[str, TTSBackend] = MappingProxyType(_TTS_BACKENDS)


def register_tts(
    name: str,
    speak: Speak | None = None,
    *,
    voice: "VoiceBackend | None" = None,
    usd_per_1k_chars: float | None = None,
) -> TTSBackend:
    """Register ``speak`` as the voice backend ``name`` (replacing any before).

    ``name`` is what ``WeaveConfig(tts=name)`` selects, on either render path.
    :data:`DEFAULT_TTS` is ElevenLabs itself and cannot be taken. Register a
    :data:`Speak` callable as ``speak``, or a ready :class:`VoiceBackend`
    instance as ``voice=`` (its own cache, its own one-pass dialogue), which
    the graph path then uses whole too (braidio#203). A voice is registered
    under its own ``name``, so a render's record and its config agree.

    >>> b = register_tts("doc-tone", lambda text, *, voice: (b"", "wav"), usd_per_1k_chars=0.0)
    >>> tts_backend("doc-tone") is b, b.cost_usd("hello")
    (True, 0.0)
    >>> unregister_tts("doc-tone") is b
    True
    """
    if not name or name == DEFAULT_TTS:
        raise ValueError(f"{name!r} is not a registrable voice-backend name")
    if voice is not None:
        if isinstance(voice, type) or not isinstance(voice, VoiceBackend):
            raise TypeError(
                "voice= must be an instance implementing braidio.tts.VoiceBackend; "
                f"got {voice!r:.80}"
            )
        if voice.name != name:
            raise ValueError(
                f"register the voice under its own name {voice.name!r}, not {name!r}: "
                "the render record names the voice, the config names the backend"
            )
    backend = TTSBackend(speak=speak, voice=voice, usd_per_1k_chars=usd_per_1k_chars)
    _TTS_BACKENDS[name] = backend
    return backend


def unregister_tts(name: str) -> TTSBackend | None:
    """Remove the backend registered as ``name``; returns it, or ``None``."""
    return _TTS_BACKENDS.pop(name, None)


def tts_backend(name: str) -> TTSBackend:
    """The backend registered as ``name``; ``KeyError`` naming the registered ones."""
    try:
        return _TTS_BACKENDS[name]
    except KeyError:
        known = sorted(_TTS_BACKENDS) or "none"
        raise KeyError(
            f"no voice backend {name!r} is registered (registered: {known}); "
            "register one with braidio.tts.register_tts(name, speak)"
        ) from None


@dataclass(frozen=True)
class ElevenLabsVoice:
    """The default voice: ElevenLabs, with its on-disk cache and its one-pass
    Text-to-Dialogue (braidio#137).

    Both calls look ``braidio.narrate`` / ``braidio.render_dialogue`` up at
    call time, so the whole package has **one** place a test (or a host)
    replaces the ElevenLabs synthesis. ``return_cache_status`` is forwarded
    only when asked for, so the plain ``narrate`` shape still works as the
    replacement.
    """

    name: ClassVar[str] = DEFAULT_TTS

    def narrate(self, text, out_path, *, return_cache_status: bool = False, **kw):
        """Narrate ``text`` to ``out_path``; with ``return_cache_status`` also say whether the cache served it."""
        import braidio

        if return_cache_status:
            return braidio.narrate(text, out_path, return_cache_status=True, **kw)
        return braidio.narrate(text, out_path, **kw)

    def render_dialogue(
        self, turns, cast, *, out_path, return_cache_status: bool = False, **kw
    ):
        """Render the dialogue ``turns`` with the ``cast`` to ``out_path``."""
        import braidio

        if return_cache_status:
            return braidio.render_dialogue(
                turns, cast, out_path=out_path, return_cache_status=True, **kw
            )
        return braidio.render_dialogue(turns, cast, out_path=out_path, **kw)


@dataclass(frozen=True)
class SpeakVoice:
    """Any other voice: a :data:`Speak` callable (a registered backend, a local
    model, a test). Never cached, and with no one-pass dialogue, so a dialogue
    is spoken turn by turn (:func:`braidio.conversation.render_turns_sequential`),
    its per-turn parts removed once the exchange is assembled.
    """

    speak: Speak
    name: str

    def __post_init__(self) -> None:
        # built once: a paced beat calls narrate once per turn
        object.__setattr__(self, "_narrator", narrator_from_speak(self.speak))

    def narrate(self, text, out_path, *, return_cache_status: bool = False, **kw):
        """Narrate ``text`` to ``out_path``; with ``return_cache_status`` also say whether the cache served it."""
        path = self._narrator(text, out_path, **kw)
        return (path, False) if return_cache_status else path

    def render_dialogue(
        self, turns, cast, *, out_path, return_cache_status: bool = False, **kw
    ):
        """Render the dialogue ``turns`` with the ``cast`` to ``out_path``."""
        import shutil
        import tempfile

        from braidio.conversation import render_turns_sequential

        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        # a directory of its own, never one derived from the caller's path:
        # only what this call created is removed
        work = Path(tempfile.mkdtemp(dir=out.parent, prefix=f"{out.stem}-turns-"))
        try:
            path = render_turns_sequential(
                list(turns),
                cast,
                out_path=out_path,
                work_dir=work,
                narrate_fn=self.narrate,
                **kw,
            )
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return (path, False) if return_cache_status else path


@dataclass(frozen=True)
class VoxyVoice:
    """Any voxy backend as a render's voice: Seed Speech or OpenAI through fal/aix,
    a local model, ElevenLabs on another account.

    Inline ``[audio tags]`` are not stripped here: voxy renders them in the
    engine's dialect (performed by eleven_v3/v4, turned into a natural-language
    instruction per part on Seed Speech or gpt-4o-mini-tts, removed elsewhere,
    pause tags becoming silence; ``voxy.direction``). ``instruction`` is a
    standing delivery note for instruction engines. Synthesis is cached in
    voxy's speech cache (``cache``; ``True`` = the default folder), so an
    unchanged line re-renders free and reports ``was_cached``.

    Which voice speaks a line: ``voice_map[line voice]`` when the line's voice
    (a beat's ``voice=``, a cast role's id) is mapped, else ``voice``. The
    shipped formats resolve lines to ElevenLabs ids, which mean nothing to
    another engine, so an unmapped line voice is never sent. ElevenLabs-only
    arguments (``model_id`` of the delivery, ``voice_settings``, ``api_key``,
    ``output_format``) are accepted and ignored; ``options`` are this
    engine's own (``{"language": "en"}``, ``{"speed": 1.05}``). Set the
    engine's language there: Seed Speech detects it per request and once read
    an English sentence full of numbers in Tagalog. New takes are validated
    before caching (``validate``).

    Register it under its own name and select it by that name::

        register_voxy_voice("seed-tim", backend="fal", voice="tim_en",
                            model_id="fal-ai/bytedance/seed-speech/tts/v2",
                            usd_per_1k_chars=0.03)
        render_format(fmt, script, source=None, config=fmt.weave.with_(tts="seed-tim"))
    """

    name: str
    backend: str
    voice: str | None = None
    model_id: str | None = None
    instruction: str | None = None
    voice_map: Mapping[str, str] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)
    cache: Any = True
    #: run on every new take before it is cached; ``"rate"`` (default) is
    #: ``voxy.speaking_rate_check`` (a hosted engine once returned 29 s of breath
    #: for a sentence), ``None`` disables, a callable ``(speech, text) -> problem | None``
    validate: Any = "rate"

    def _voice(self, voice_id: str | None) -> str | None:
        return self.voice_map.get(voice_id, self.voice) if voice_id else self.voice

    def narrate(
        self, text, out_path, *, voice_id=None, return_cache_status: bool = False, **_
    ):
        """Narrate ``text`` to ``out_path``; with ``return_cache_status`` also say whether the cache served it."""
        import voxy

        options = dict(self.options)
        if self.model_id:
            options["model_id"] = self.model_id
        validate = (
            voxy.speaking_rate_check if self.validate == "rate" else self.validate
        )
        speech = voxy.text_to_speech(
            text,
            self._voice(voice_id),
            backend=self.backend,
            instruction=self.instruction,
            cache=self.cache,
            validate=validate,
            **options,
        )
        out = Path(out_path).with_suffix("." + speech.format)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(speech.audio)
        return (out, speech.cached) if return_cache_status else out

    def render_dialogue(
        self, turns, cast, *, out_path, return_cache_status: bool = False, **kw
    ):
        """Render the dialogue ``turns`` with the ``cast`` to ``out_path``."""
        # no one-pass dialogue: turn by turn, exactly as SpeakVoice does
        return SpeakVoice.render_dialogue(
            self,
            turns,
            cast,
            out_path=out_path,
            return_cache_status=return_cache_status,
            **kw,
        )


def register_voxy_voice(
    name: str, *, usd_per_1k_chars: float | None = None, **voice_kwargs
) -> "TTSBackend":
    """Register a :class:`VoxyVoice` as the voice backend ``name``.

    ``usd_per_1k_chars`` is the engine's rate (``None``: unpriced, which cost
    reports show as such, never as free). The rest goes to :class:`VoxyVoice`.
    """
    return register_tts(
        name,
        voice=VoxyVoice(name=name, **voice_kwargs),
        usd_per_1k_chars=usd_per_1k_chars,
    )


def voice_native_break_s(voice, model_id: str) -> float:
    """The longest SSML ``<break>`` ``voice`` renders itself on ``model_id``.

    ElevenLabs: voxy's per-model table (3 s on the v2 family, none on v3/v4).
    Any other voice: none, so every break becomes real silence between turns.

    >>> voice_native_break_s(ElevenLabsVoice(), "eleven_multilingual_v2")
    3.0
    >>> voice_native_break_s(ElevenLabsVoice(), "eleven_v4")
    0.0
    """
    if not isinstance(voice, ElevenLabsVoice):
        return 0.0
    from voxy.elevenlabs_model import ELEVENLABS_NATIVE_BREAK_S

    return ELEVENLABS_NATIVE_BREAK_S.get(model_id, 0.0)


@runtime_checkable
class VoiceBackend(Protocol):
    """What a render speaks through (braidio#137, #199): a ``name`` for the
    render record and cache keys, and the two calls, both with
    :func:`narrate`'s ``return_cache_status`` convention. A voice with no
    one-pass dialogue renders it turn by turn through its own ``narrate``
    (as :class:`SpeakVoice` does). :class:`ElevenLabsVoice` and
    :class:`SpeakVoice` are the two shipped; pass your own as ``voice=``.
    (Not :class:`braidio.multivoice.Voice`, ``braidio.Voice``: that is one
    voice of a narration pool, an ElevenLabs id and name.)
    """

    name: str

    def narrate(self, text, out_path, *, return_cache_status: bool = False, **kw):
        """Narrate ``text`` to ``out_path``; with ``return_cache_status`` also say whether the cache served it."""
        ...

    def render_dialogue(
        self, turns, cast, *, out_path, return_cache_status: bool = False, **kw
    ):
        """Render the dialogue ``turns`` with the ``cast`` to ``out_path``."""
        ...

    # Both return the file they wrote (it must exist), at ``out_path`` or with
    # its own suffix; a file elsewhere (a voice's own cache) is copied into the
    # project by the graph path.


def voice_for(
    tts: str | None = None,
    *,
    speak: Speak | None = None,
    voice: VoiceBackend | None = None,
) -> VoiceBackend:
    """The voice a render speaks with: a ready ``voice`` wins, then an explicit
    ``speak``, then the registered backend ``tts`` names, then ElevenLabs. The
    one place that choice is made, on every render path (braidio#137, #199).

    >>> voice_for().name
    'elevenlabs'
    >>> voice_for(speak=lambda text, *, voice: (b"", "wav")).name
    'braidio.tts:<lambda>'
    """
    if voice is not None:
        if speak is not None:
            raise TypeError("pass voice= or speak=, not both: they name two voices")
        if isinstance(voice, type) or not isinstance(voice, VoiceBackend):
            raise TypeError(
                "voice must be an instance implementing braidio.tts.VoiceBackend "
                "(name, narrate, render_dialogue), e.g. ElevenLabsVoice() or "
                f"SpeakVoice(speak, name=...); got {voice!r:.80}"
            )
        return voice
    if speak is not None:
        return SpeakVoice(speak=speak, name=tts_name(speak))
    if tts:
        backend = tts_backend(tts)
        if backend.voice is not None:
            return backend.voice
        return SpeakVoice(speak=backend.speak, name=tts)
    return ElevenLabsVoice()


def resolve_voice_id(voice_id: str | None = None) -> str:
    """Voice id from arg → :data:`VOICE_ENV_VAR` env → default."""
    return voice_id or os.environ.get(VOICE_ENV_VAR) or DEFAULT_VOICE_ID


_VOICE_ID = re.compile(r"[A-Za-z0-9_-]+")


def check_voice_id(voice_id: str) -> str:
    """``voice_id``, refused unless it has the form of an ElevenLabs id.

    >>> check_voice_id("JBFqnCBsd6RMkjVDRZzb")
    'JBFqnCBsd6RMkjVDRZzb'
    >>> check_voice_id("George (warm)")
    Traceback (most recent call last):
        ...
    ValueError: invalid voice_id: 'George (warm)' is not an ElevenLabs voice id
    """
    if not isinstance(voice_id, str) or not _VOICE_ID.fullmatch(voice_id):
        raise ValueError(
            f"invalid voice_id: {voice_id!r} is not an ElevenLabs voice id"
        )
    return voice_id


def narrate(
    text: str,
    out_path: str | Path,
    *,
    api_key: str | None = None,
    voice_id: str | None = None,
    model_id: str = DEFAULT_MODEL_ID,
    voice_settings: dict | None = None,
    output_format: str = "mp3_44100_128",
    refresh: bool = False,
    return_cache_status: bool = False,
    language_code: str | None = None,
) -> Path | tuple[Path, bool]:
    """Synthesize ``text`` to ``out_path`` (mp3). Returns the path.

    ``language_code`` (ISO 639-1, e.g. ``"fr"``) tells the model which language
    to read in (:attr:`braidio.delivery.Delivery.language_code`); ``None`` lets
    it detect the language.

    Caching is handled by ``mixing.text_to_speech`` (keyed on text+voice+model);
    pass ``refresh=True`` to regenerate.

    ``api_key`` is an optional per-request ElevenLabs key: when given it wins
    over the environment; when ``None`` (default) resolution falls back to
    ``$ELEVENLABS_API_KEY`` (unchanged behavior). This is what lets a caller
    thread a per-user BYO key without touching the process environment.

    ``return_cache_status``: when ``True``, return ``(path, was_cached)`` where
    ``was_cached`` is ``True`` iff mixing served the audio from its on-disk cache
    (no ElevenLabs call = $0 real spend). Lets the caller attribute real cost
    (braidio#8). Default ``False`` keeps the ``Path`` return.
    """
    audio, was_cached = text_to_speech(
        text,
        check_voice_id(resolve_voice_id(voice_id)),
        api_key=api_key,
        model_id=model_id,
        output_format=output_format,
        voice_settings=voice_settings or DEFAULT_VOICE_SETTINGS,
        language_code=language_code,
        refresh=refresh,
        return_cache_status=True,
    )
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(audio)
    return (out, was_cached) if return_cache_status else out


DIALOGUE_MODEL_ID = "eleven_v3"
DIALOGUE_CACHE_ENV_KEY = "BRAIDIO_DIALOGUE_CACHE_DIR"


def _dialogue_cache_dir():
    from mixing import _cache

    return _cache.default_cache_dir("braidio-dialogue", env_key=DIALOGUE_CACHE_ENV_KEY)


def _dialogue_inputs(turns) -> list[dict]:
    """``(voice_id, text)`` pairs (or ``{"voice_id", "text"}``) → API inputs."""
    inputs = []
    for t in turns:
        if isinstance(t, (tuple, list)):
            inputs.append({"voice_id": t[0], "text": t[1]})
        else:
            inputs.append({"voice_id": t["voice_id"], "text": t["text"]})
    return inputs


def _dialogue_cache_key(
    endpoint: str, inputs, *, model_id, output_format, settings, seed
) -> str:
    """The cache key of a dialogue call: every audio-affecting parameter, and
    the endpoint (a timed take is a different value from a plain one). The
    caller's API key is deliberately absent: it does not affect the audio."""
    import json

    from mixing import _cache

    return _cache.sha256_key(
        endpoint,
        json.dumps(inputs, sort_keys=True, ensure_ascii=False),
        model_id,
        output_format,
        json.dumps(settings or {}, sort_keys=True),
        "" if seed is None else str(seed),
    )


def _dialogue_request(inputs, *, model_id, output_format, settings, seed) -> dict:
    kwargs = {"inputs": inputs, "model_id": model_id, "output_format": output_format}
    if settings is not None:
        kwargs["settings"] = settings
    if seed is not None:
        kwargs["seed"] = seed
    return kwargs


def _elevenlabs_client(api_key: str | None):
    from elevenlabs.client import ElevenLabs

    return ElevenLabs(
        api_key=api_key
        or os.environ.get("ELEVENLABS_API_KEY")
        or os.environ.get("ELEVEN_API_KEY")
    )


def text_to_dialogue(
    turns,
    *,
    model_id: str = DIALOGUE_MODEL_ID,
    output_format: str = "mp3_44100_128",
    settings: dict | None = None,
    seed: int | None = None,
    api_key: str | None = None,
    cache=True,
    refresh: bool = False,
    return_cache_status: bool = False,
) -> bytes | tuple[bytes, bool]:
    """Synthesize a multi-speaker exchange in ONE pass (ElevenLabs Text-to-Dialogue).

    Unlike per-line :func:`narrate`, this renders the whole conversation together
    so prosody is conditioned across turns — the key to sounding like people
    *talking to each other* rather than alternating monologues (see braidio#1 /
    ``docs/research/conversational-vs-narration-tts.md``). ``eleven_v3`` only.

    **Cached** (like :func:`narrate`/``mixing.text_to_speech``): the result is
    keyed on the SHA-256 of every parameter that affects the audio (turns,
    voices, model, settings, seed, format). A cache hit returns the *same* bytes
    instantly — no API call, deterministic master, and the basis for partial
    re-render (change one exchange → only its key changes). ``cache=True``
    (default) uses :data:`DIALOGUE_CACHE_ENV_KEY` / the default cache dir;
    ``cache=False`` disables it; a path uses that dir. ``refresh=True`` forces a
    re-render (to re-roll a v3 take). Because v3 is nondeterministic, caching a
    seedless call freezes one random take — pass a ``seed`` for reproducibility.

    Args:
        turns: ordered ``(voice_id, text)`` pairs (or ``{"voice_id", "text"}``).
            Keep each request under ~2000 chars total (API limit).
        settings: optional model settings dict (e.g. ``{"stability": 0.45}``).
        return_cache_status: when ``True``, return ``(audio, was_cached)`` where
            ``was_cached`` is ``True`` iff the bytes came from the on-disk cache
            (no ElevenLabs call = $0 real spend) — the same attribution
            :func:`narrate` offers (braidio#8). Default ``False`` keeps the
            ``bytes`` return.

    Returns: raw audio bytes in ``output_format``.
    """
    from mixing import _cache

    inputs = _dialogue_inputs(turns)
    params = dict(
        model_id=model_id, output_format=output_format, settings=settings, seed=seed
    )
    cache_dir = _cache.resolve_cache_dir(cache, default_factory=_dialogue_cache_dir)
    key = None
    if cache_dir is not None:
        key = _dialogue_cache_key("text_to_dialogue", inputs, **params)
        if not refresh:
            cached = _cache.read_cache(cache_dir, key, suffix=".audio")
            if cached is not None:
                return (cached, True) if return_cache_status else cached

    client = _elevenlabs_client(api_key)
    audio = b"".join(
        client.text_to_dialogue.convert(**_dialogue_request(inputs, **params))
    )

    if cache_dir is not None and key is not None:
        _cache.write_cache(cache_dir, key, audio, suffix=".audio")
    return (audio, False) if return_cache_status else audio


@dataclass(frozen=True)
class DialogueSegment:
    """One span of a timed dialogue take: who spoke which input, and when.

    ElevenLabs' ``VoiceSegment`` in braidio's vocabulary (seconds, from the
    start of the take). One input (turn) may span several segments.
    """

    input_index: int
    voice_id: str
    start_s: float
    end_s: float


#: The cache entry suffix of a timed take: audio and timings in ONE value, so a
#: cache hit can never pair one take's audio with another take's timings.
_TIMED_DIALOGUE_SUFFIX = ".timed.json"
_TIMED_DIALOGUE_ENDPOINT = "text_to_dialogue_with_timestamps"


def _timed_payload(response) -> dict:
    """What a timed take is cached as: its audio and voice segments, read off
    the SDK response by attribute (its JSON dump uses wire aliases that vary)."""
    return {
        "audio_base_64": response.audio_base_64,
        "voice_segments": [
            {
                "dialogue_input_index": s.dialogue_input_index,
                "voice_id": s.voice_id,
                "start_time_seconds": s.start_time_seconds,
                "end_time_seconds": s.end_time_seconds,
            }
            for s in response.voice_segments or ()
        ],
    }


def _timed_from_payload(payload: dict) -> tuple[bytes, tuple[DialogueSegment, ...]]:
    import base64

    segments = tuple(
        DialogueSegment(
            input_index=int(s["dialogue_input_index"]),
            voice_id=s["voice_id"],
            start_s=float(s["start_time_seconds"]),
            end_s=float(s["end_time_seconds"]),
        )
        for s in payload.get("voice_segments") or ()
    )
    return base64.b64decode(payload["audio_base_64"]), segments


def text_to_dialogue_with_timestamps(
    turns,
    *,
    model_id: str = DIALOGUE_MODEL_ID,
    output_format: str = "mp3_44100_128",
    settings: dict | None = None,
    seed: int | None = None,
    api_key: str | None = None,
    cache=True,
    refresh: bool = False,
    return_cache_status: bool = False,
):
    """:func:`text_to_dialogue`, plus *when* each input is spoken in the take.

    One Text-to-Dialogue pass through ElevenLabs' ``convert_with_timestamps``
    — the same cross-turn prosody as :func:`text_to_dialogue`, billed the same
    (per character of the submitted text) — returning
    ``(audio, segments)``: the take's bytes and its
    :class:`DialogueSegment`\\ s, in the API's order.

    Cached exactly like :func:`text_to_dialogue` (same parameters, same
    ``cache``/``refresh`` semantics), under its own key, with the audio and
    the timings stored as **one** entry: a cache hit returns both, with no API
    call. The caller's ``api_key`` reaches the client and nothing else — it is
    not part of the key and never written to the cache.

    ``return_cache_status=True`` returns ``(audio, segments, was_cached)``.
    """
    import json

    from mixing import _cache

    inputs = _dialogue_inputs(turns)
    params = dict(
        model_id=model_id, output_format=output_format, settings=settings, seed=seed
    )
    cache_dir = _cache.resolve_cache_dir(cache, default_factory=_dialogue_cache_dir)
    key = None
    if cache_dir is not None:
        key = _dialogue_cache_key(_TIMED_DIALOGUE_ENDPOINT, inputs, **params)
        if not refresh:
            cached = _cache.read_cache(
                cache_dir, key, suffix=_TIMED_DIALOGUE_SUFFIX, loads=json.loads
            )
            if cached is not None:
                audio, segments = _timed_from_payload(cached)
                if return_cache_status:
                    return audio, segments, True
                return audio, segments

    client = _elevenlabs_client(api_key)
    convert = getattr(client.text_to_dialogue, "convert_with_timestamps", None)
    if convert is None:
        raise RuntimeError(
            "this elevenlabs SDK has no text_to_dialogue.convert_with_timestamps, "
            "so a dialogue take cannot be timed per line; upgrade elevenlabs"
        )
    payload = _timed_payload(convert(**_dialogue_request(inputs, **params)))

    if cache_dir is not None and key is not None:
        _cache.write_cache(
            cache_dir,
            key,
            payload,
            suffix=_TIMED_DIALOGUE_SUFFIX,
            dumps=lambda v: json.dumps(v).encode(),
        )
    audio, segments = _timed_from_payload(payload)
    return (audio, segments, False) if return_cache_status else (audio, segments)
