> built 2026-12-26 13:36 UTC from c9f20fd (main) · braidio 0.0.170. Details: build_info.json

# index.html.md

# braidio

**Weave *commentary* — solo, duo, panel, debate, interview, documentary — with source clips into a production.**

`braidio` braids the strands of a piece that talks *about* something (a song, a book, a film, an event) into one rendered production. The **talk is the spine** — a single presenter, two hosts, a panel, a narrator — and **source clips and narration bridges are the “illustration” layers** woven onto it. Audio today, with visual support to follow (it braids A/V — *braid-io*, and it sounds like *radio*).

Two things braidio gives you:

1. **Ready-made format templates** under the standard, industry names people already recognize — *Deep Dive*, *Song Exploder-style*, *Panel*, *Debate*, *Documentary VO* — each a high-quality bundle of defaults you can render in one call.
2. **Full parametrization** underneath, so any style is expressible: a `Script` of beats, cast via a `ConversationCast`, tuned by `WeaveConfig` + `Delivery`, with per-beat voice/delivery overrides.

> `braidio` was extracted from the [Hamilton lyrics-podcast](https://github.com/thorwhalen/Hamilton) (its first application) into a reusable engine. It is now live infrastructure: released on PyPI, served as a multi-tool MCP connector, and imported in production by [`reelee`](https://github.com/reeleehq/reelee). Treat a signature change here as having downstream blast radius.

## Install

```bash
pip install braidio
```

ElevenLabs credentials are needed for TTS; `ffmpeg` must be on PATH for everything else.

## The model

A production is a **`Script`** — an ordered list of **beats**:

| Beat                                          | What it is                                                                                                                                                                               |
|-----------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `Narration(text, voice?, voice_settings?, …)` | one voice reading — a narrator **or** a solo presenter. `voice` / `voice_settings` override per beat, so one timeline can carry a lively **presenter** *and* a graver **book-narrator**. |
| `Dialogue(turns=[(role, text)])`              | a multi-speaker exchange, synthesized in **one pass** (so it sounds like people *talking to each other*, not alternating monologues). A `ConversationCast` maps roles → voices.          |
| `SegmentBeat(reference)`                      | a span of source media to cut and weave in (resolved by a pluggable `SegmentSource` — quote → `[start, end]`). `spotlight=True` drops the music bed out under it.                        |
| `SceneBreak(label?)`                          | a structural boundary — “a new section starts here”. Renders as a short musical **sting** (your asset) or a beat of silence; costs nothing.                                              |

`WeaveConfig` holds every editing knob (casting, turns, pacing, clip pre/post-roll, duck, crossfades, loudness). `Delivery` presets bundle the TTS model + voice settings (e.g. `V2_PRESENTER` lively vs `V2_NARRATOR` grave). The renderer loudness-normalizes every part, tucks clips under the speech (speech stays dominant), and masters the result.

## Ready-made formats

Pick a standard format and render it — the template supplies the cast, voices, delivery and mix defaults:

```python
from braidio import DEEP_DIVE, render_format

render_format(DEEP_DIVE, script, source=my_source, out_path="episode.mp3")
```

| Preset id                | Standard name                                                       | Shape                                                                                   |
|--------------------------|---------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| `solo_explainer`         | Solo-Presenter Explainer (video/audio essay, close reading)         | one presenter + exhibits                                                                |
| `deep_dive`              | Two-Host Conversation ( *“Deep Dive”*, Switched on Pop, NotebookLM) | two hosts; one teaches, one probes                                                      |
| `interview`              | Interview (host + guest)                                            | Q→A, guest is the center                                                                |
| `interview_host_removed` | *Song Exploder*-style (host removed)                                | guest monologue; each claim illustrated by its isolated stem; full artifact at the tail |
| `panel`                  | Panel / Roundtable (Pop Culture Happy Hour)                         | moderator routes distinct voices                                                        |
| `debate`                 | Debate (Oxford-style)                                               | proposition / opposition / moderator, phased                                            |
| `documentary_vo`         | Documentary Voice-Over ( *“Voice of God”*, This American Life)      | narrator on top; interviews + clips + actuality beneath                                 |

**Narration bridges** and **source clips** are optional *illustration layers* usable with any format. The taxonomy, weaving grammar, exemplar recipes and the full template specs are in [`misc/docs/research/commentary-formats-and-styles.md`]().

*Render support note:* the cast, per-role voices, narration deliveries, loudness master, **per-clip placement** — `SegmentBeat(placement="before" | "under" | "after")`, where `under` lays the clip concurrently beneath the talk, ducked — a **music bed** (`MusicBed`, an app-supplied instrumental laid under the whole production) and the **structural music** are all applied. Structure is a `SceneBreak` beat in the Script — “a new section starts here” — which renders as a short **sting** when you pass `render_format(..., sting_asset=…)` (or a beat of silence when you don’t), and `SegmentBeat(spotlight=True)` for **fade-to-spotlight**: the bed drops out before that exhibit and resumes after it. Each format’s `structure` (`MusicStructure`) sets the defaults — whether a break stings, whether every clip is spotlit — and a beat overrides them. As with the bed, braidio ships no music: the sting is your asset. Both render paths carry this: the graph path takes the same `structure=` / `bed=` (or a `fmt=`, whose declared structure it uses) on `weave_project`, records the decision as a `production-structure/v1` node, and re-renders only the episode when you swap the sting. Calling `weave_project` again on the same project **re-ingests**: beats are matched by position, unchanged ones reuse their renders, and a changed config, structure, rights profile or dialogue cast is rewritten under its existing node so everything derived from it reads stale through provenance — the only correct way to change a profile after the first weave. Every beat type takes the graph path, `Dialogue` included: an exchange is one `dialogue-beat/v1` rendered in one Text-to-Dialogue pass, and the cast (`cast=`, else the format’s, else the default) is one `dialogue-cast/v1` node every dialogue render derives from — so recasting re-renders the exchanges and nothing else. Design history in [braidio#25](https://github.com/reeleehq/braidio/issues/25), [braidio#39](https://github.com/reeleehq/braidio/issues/39), [braidio#46](https://github.com/reeleehq/braidio/issues/46) and [braidio#51](https://github.com/reeleehq/braidio/issues/51).

## Parametrize anything

The templates are just good defaults over the primitives — compose directly for full control:

```python
from braidio import Script, Dialogue, Narration, SegmentBeat, WeaveConfig
from braidio.conversation import ConversationCast, JESSICA, CHRIS
from braidio import V2_NARRATOR, render_production

script = Script(
    title="…",
    id_slug="01",
    beats=[
        Dialogue(
            (("A", "First thing that gets me…"), ("B", "right — but isn't that…"))
        ),
        SegmentBeat("the lyric being discussed", label="hook"),
        Narration(
            "Here's how the book tells it —", voice_settings=V2_NARRATOR.voice_settings
        ),  # graver, per-beat
    ],
)
render_production(
    script,
    source=my_source,
    cast=ConversationCast(roles={"A": JESSICA, "B": CHRIS}),
    config=WeaveConfig(),
    out_path="out.mp3",
)
```

### Timed pauses and the model

A silence of any length is an SSML break in the text: `Narration('Breathe in.<break time="4s"/> And out.<break time="6s"/>')`. braidio keeps a break the voice renders itself (ElevenLabs’ v2 models, up to 3 s) and, everywhere else (`eleven_v3`, `eleven_v4`, any non-ElevenLabs voice), cuts the beat there and inserts exactly that silence. The parsing is `voxy.pauses`, shared with the rest of the fleet’s speech tools. `eleven_v4`, ElevenLabs’ current model, is the `v4-presenter` / `v4-narrator` delivery (`render_production(..., delivery="v4-narrator")`); `dataclasses.replace(braidio.V4_NARRATOR, language_code="fr")` fixes the language it reads in.

### Cost tracking

ElevenLabs TTS is braidio’s only spend (everything else is local ffmpeg). `braidio.estimate_cost(script)` previews a production’s cost before you pay for synthesis, and real renders attribute a per-character cost onto their artifacts. Dollars are a **rate estimate** — set your ElevenLabs plan’s rate for exact figures:

| Env var                        | Meaning                                                                                                                                    |
|--------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| `BRAIDIO_TTS_USD_PER_1K_CHARS` | USD per 1000 characters. Unset → a conservative default; `none` → mark spend *unpriced* (character counts still reported, dollars `None`). |
| `BRAIDIO_TTS_VOICE`            | Default ElevenLabs voice id for narration. A project records it at its first weave; later changes apply to new projects.                   |
| `ELEVENLABS_API_KEY`           | The key synthesis bills when a render is given no `api_key=`.                                                                              |

### Where each word of a take is spoken

A narration take in a woven project knows its length and nothing of its inside. `braidio.transforms.time_take(project, beat, words)` records where each word of the line is spoken: `words` is what a recogniser or forced aligner heard in the take (`{"text", "start", "end"}`), or a function of the audio’s path that returns it. The record keeps the authored words, marks the ones nobody heard with `measured=False`, keeps apart what was heard and is not in the script (`unscripted`), and changes nothing already made: no render is rewritten and the mix stays fresh. `take_timing(project, beat)` reads it back. Without a project, `braidio.time_words(text, words, duration_s=...)` is the same alignment as a plain function.

### Trim a take by its text

`braidio.transforms.trim_take(project, beat, "the line with words left out")` cuts those words from a timed take, a person’s recording or a synthesized one, with no synthesis and no spend. Weave the script with that line as the beat and the trim is heard; until then the whole take still plays, and bringing the words back brings the recording back. `preview_trim` takes the same arguments and says what would go, writing nothing. Cuts fall in the middle of the pauses around what is removed; one beside a word the recogniser never heard is refused. An “um” in that pause goes too, and `preview_trim` lists it. A trimmed synthesized take is kept as a recording is: a later change of voice does not touch it. Without a project, `braidio.plan_trim(timed_words, text, duration_s=...)` plans the same cuts.

### A conversation as addressable lines

`braidio.render_dialogue_lines(turns, cast, out_path=...)` voices a multi-speaker exchange in one Text-to-Dialogue pass (so the cross-turn prosody is kept) and returns a `DialogueTake`: the deliverable, a lossless FLAC master, and one timed `DialogueLine` per turn. `braidio.rerender_line(take, index, text=...)` re-voices one turn alone and splices it into the master (`mixing.splice`), so only that line’s characters are billed and the other lines do not degrade; `braidio.line_cost(take, index)` quotes it first. A take round-trips through `to_dict` / `from_dict`. Edits of one take must be serialized by the caller (last writer wins). The voicing is a seam: `synthesize=` takes any `LineSynthesizer`.

Every render entry point — `narrate`, `render_dialogue`, `render_production`, `render_format` and the graph driver `weave_project` — takes an explicit `api_key=` for a caller’s own ElevenLabs key; `None` (the default) resolves from the environment. On the graph path the key reaches the two synthesis transforms through nw’s `execute(secrets=)` seam and is never persisted: not in a node, provenance, a cache key or a usage ledger (reeleehq/braidio#58). The MCP server reads it from the `X-Elevenlabs-Key` request header, never from a tool argument.

### Any voice backend (`speak=`)

ElevenLabs is the default, not a requirement. `render_production` and `render_format` take `speak=`, any callable `speak(text, *, voice) -> (audio_bytes, format)`, and route every narration beat and turn through it; a dialogue beat is spoken turn by turn, since only ElevenLabs has the one-pass Text-to-Dialogue path. Formats, pacing and weaving are unchanged, so a local model (through `voxy`, say) gives a free preview of `DEEP_DIVE`, and a test or CI can render with no key at all:

```python
render_format(DEEP_DIVE, script, source=None, speak=my_local_tts)
```

`voice` is the id braidio resolved for the line (the format’s narrator, the cast’s roles), which under the shipped formats is an ElevenLabs id: pass `voice_id=` / `cast=` in your backend’s vocabulary, or map ids inside `speak`. Inline `[audio tags]` are stripped before `speak` sees the text, speed and other ElevenLabs settings are ignored, and nothing is cached. The render’s settings record names the backend under `resolved.tts`.

The graph path (`weave_project`) cannot persist a callable, so it takes a backend by **name**: register it once, then select it in the config, on either path.

```python
from braidio.tts import register_tts

register_tts("kokoro", my_local_tts, usd_per_1k_chars=0.0)  # None: unpriced
weave_project(project, script, config=WeaveConfig(tts="kokoro"))
```

The name is recorded in the weave-config and the dialogue cast and folded into the render cache keys, so switching backends re-synthesizes the spoken parts (the free nodes that also read the weave-config re-run too, served from cache), and an ElevenLabs project (no `tts`) keeps its graph and keys byte for byte. An explicit `config=` replaces a format’s `weave` entirely, so to keep a format’s knobs write `fmt.weave.with_(tts="kokoro")`. The key is the name: register a different name for a different voice, since re-registering one keeps the renders cached under it.

## What it deliberately does *not* do

braidio is a thin orchestration layer. It **delegates**:

| Concern                                                       | Owner                                                                         |
|---------------------------------------------------------------|-------------------------------------------------------------------------------|
| Content acquisition (Genius, audiobooks, news…)               | the consuming app, via `SegmentSource` adapters                               |
| Linked-artifact graph / content-addressed media               | [`lacing`](https://github.com/reeleehq/lacing)                                |
| Project workflow, provenance, plan/execute, partial re-render | [`nw`](https://github.com/reeleehq/nw)                                        |
| Video render + visual support                                 | [`reelee`](https://github.com/reeleehq/reelee) — except the stills case below |
| Pan/zoom motion over a still                                  | [`burns`](https://github.com/reeleehq/burns)                                  |
| Raw audio DSP + TTS (crop, concat, duck, loudnorm, synth)     | [`mixing`](https://github.com/reeleehq/mixing) / `falaw`                      |

braidio orchestrates these; it never reimplements the DSP or the graph.

## Video: a commentary episode you can watch

`braidio[video]` turns a rendered episode into a **Ken Burns film over still images** — the one video case that stays here rather than going to `reelee`, because reelee imports braidio and the cuts have to land on braidio’s own beat timeline. `burns` owns the motion; braidio owns only where the picture changes.

```python
import braidio
from braidio.video import plan_spans, assign_stills, render_video

path, timeline = braidio.render_format(
    fmt, script, source=src, out_path="ep.mp3", return_timeline=True
)
panels = assign_stills(plan_spans(timeline), ["a.jpg", "b.jpg", "c.jpg"])
render_video(panels, audio_path="ep.mp3", out_path="ep.mp4")
```

`plan_spans` cuts on beat boundaries — splitting a long passage so no photograph stalls on screen, merging a short beat so none flickers. Each `Span` carries the beat’s `label` and `kind`, because *which* picture belongs over a sentence needs to know what the sentence says; `assign_stills` is the mechanical default for when the images are interchangeable texture. Motion is content-aware by default, so a slow push stays on the subject. braidio fetches **no images** — supply them, as with `SegmentSource`.

Subtitles need no ASR: you authored the words and the timeline says when they play.

```python
Path("ep.srt").write_text(braidio.captions_for(script, timeline, max_chars=42))
```

`braidio.captions` is part of the core (pure, no extra dependencies).

For narration braidio did **not** render (another TTS, a hand recording) there is no timeline, so measure one: `braidio.align_script(script_or_text, words)` walks the authored text against the word times of any word-level transcript, and returns the `timeline` (for `plan_spans`) and `cues` carrying your words at the measured times, never the recogniser’s. It is free and offline.

```python
a = braidio.align_script(script, scribe_words, duration_s=mix_seconds)
Path("ep.srt").write_text(braidio.captions_from_cues(a.cues, max_chars=42))
spans = braidio.video.plan_spans(a.timeline)
```

For a production you will **reopen and re-edit** — swap a still, change a move, re-render — the picture track lives in the project graph instead: four `lacing` bodies (`still/v1`, `video-panel/v1`, `video-cut/v1`, `label-track/v1`) and three free transforms on the `commentary_weave` genre (`video_panels.plan`, `video_cut.render`, `video_cut.finish`). The episode persists its timeline, a panel pins its still to a span of the audio with an authored camera move, and a label edit re-runs the cheap text pass, not the frames. The `braidio-commentary-video` skill has the walkthrough.

### Where a commentary project lives

A `commentary_weave` project is created by braidio’s registered `nw` project factory, and **where it lands is the caller’s decision, not braidio’s** (nw#84). Called with no placement — braidio’s own connector — it goes in braidio’s per-user workspace under `BRAIDIO_DATA_HOME`, exactly as before. Called with a `projects_dir`, it is created there instead, which is how a *host* that will serve the project (reelee) puts it beside that caller’s other projects rather than under braidio’s data home, where the host’s router and lister would never find it.

`braidio.project.create_project_at(projects_dir, project_id)` is the host-placed create on its own. It is deliberately outside `braidio.mcp`, so placing a project never pulls the `[mcp]` extra. `open_or_create_project_at(projects_dir, project_id, title=...)` opens the project when it is there and creates it otherwise: what a host keeping one project per production calls each time.

`braidio.video`’s dependencies are imported inside the functions that use them, so `import braidio.video` works on a bare install and the planners stay usable — `braidio.HAS_VIDEO` reports whether the render path is available.

## Agent skills

braidio ships skills that install with it, so an agent host can use them without cloning the repo:

| Skill                      | For                                                                  |
|----------------------------|----------------------------------------------------------------------|
| `braidio`                  | authoring and rendering a commentary production (audio)              |
| `braidio-commentary-video` | the video pipeline above — panels, stills, captions, credits, rights |
```bash
ln -s "$(python -c 'import braidio; print(braidio.skills_dir())')/braidio" ~/.claude/skills/braidio
```

## Ecosystem

`braidio` is a **production kind** on top of `nw` — a reusable definition of “commentary that weaves talk with extracted media” — the way a music video is another production kind. It sits on `lacing` (graph) + `nw` (workflow / provenance) + `mixing`/`falaw` (audio/TTS), and will use `reelee` for video. The optional nw-app layer (`braidio.HAS_GRAPH` / `HAS_NW`) records render choices as provenance so a change re-renders only the affected parts.

## License

MIT


# api.html.md

# API reference

| [`braidio`](_autosummary/braidio.html.md#module-braidio)   | braidio — weave narration with extracted media segments into productions.   |
|---------------------------------------------------------------------------|-----------------------------------------------------------------------------|


# _autosummary/braidio.html.md

# braidio

braidio — weave narration with extracted media segments into productions.

Braid two kinds of strand into one production: authored **narration** (TTS —
single voice or a cycled pool) and extracted **segments** of source media (song
clips, audiobook passages, news, SFX). The result renders to an audiovisual
object.

This is the **functional core** (pure Python over files + numbers; deps:
`mixing`, `elevenlabs`, and `ffmpeg` on PATH). An optional nw-app layer
(graph bodies, transforms, provenance / partial re-render) will be added on top
and imported only when `nw` is available — `import braidio` never requires
it.

Extracted from the Hamilton lyrics-podcast; the extraction is designed in
Hamilton#18 (the epic) and Hamilton#28 (placement + naming). Those numbers are
in the *Hamilton* repo — braidio has its own #18 about something else.

### Functions

| [`prefetch`](_autosummary/braidio.html.md#braidio.prefetch)(script, \*[, source, voice, ...])         | Warm the voice's cache for `script` with `workers` concurrent requests.                                                 |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| [`skills_dir`](_autosummary/braidio.html.md#braidio.skills_dir)()                                       | Path to the agent skills that ship with braidio.                                                                        |
| [`script_from_markdown`](_autosummary/braidio.html.md#braidio.script_from_markdown)(md, \*[, voice, title, ...])  | Turn a markdown document into a [`Script`](_autosummary/braidio.html.md#braidio.Script) of narration beats.             |
| [`untagged_differences`](_autosummary/braidio.html.md#braidio.untagged_differences)(before, after)                | Where `after` differs from `before` by more than `[audio tags]`.                                                        |
| [`captions_for`](_autosummary/braidio.html.md#braidio.captions_for)(script, timeline, \*[, max_chars])    | The SRT document for `script` as laid out by `timeline`.                                                                |
| [`captions_from_cues`](_autosummary/braidio.html.md#braidio.captions_from_cues)(cues, \*[, max_chars, ...])     | An SRT document for cues timed from *measured* words (braidio#212).                                                     |
| [`align_script`](_autosummary/braidio.html.md#braidio.align_script)(script_or_text, words, \*[, ...])     | Align the authored `script_or_text` to the measured `words` of its audio.                                               |
| [`time_words`](_autosummary/braidio.html.md#braidio.time_words)(text, words, \*, duration_s[, ...])     | Time every word of the authored `text` on the audio `words` were heard in.                                              |
| [`unscripted_words`](_autosummary/braidio.html.md#braidio.unscripted_words)(text, words, \*, duration_s)      | What was heard between the words of `text` and is not in it: an "um", an ad-lib.                                        |
| [`plan_trim`](_autosummary/braidio.html.md#braidio.plan_trim)(words, text, \*, duration_s[, ...])      | Plan cutting the take `words` were timed on down to what `text` says.                                                   |
| [`cues_for`](_autosummary/braidio.html.md#braidio.cues_for)(script, timeline, \*[, max_chars])        | Subtitle cues for `script` as laid out by `timeline`.                                                                   |
| [`format_srt`](_autosummary/braidio.html.md#braidio.format_srt)(cues)                                   | Render `cues` as an SRT document.                                                                                       |
| [`narration_segments`](_autosummary/braidio.html.md#braidio.narration_segments)(script)                         | All narration (default text) of a script, as sentence-level segments.                                                   |
| [`plan_production`](_autosummary/braidio.html.md#braidio.plan_production)(script, profile, \*[, ...])        | Filter `script` into the beats renderable under `profile`.                                                              |
| [`clip_plays_under`](_autosummary/braidio.html.md#braidio.clip_plays_under)(profile, rights[, publishable])   | Whether a segment with `rights` plays as audio under `profile`.                                                         |
| [`rights_are_publishable`](_autosummary/braidio.html.md#braidio.rights_are_publishable)(rights[, publishable])      | The publishable test at the level of a bare `rights` string.                                                            |
| [`find_verbatim_text`](_autosummary/braidio.html.md#braidio.find_verbatim_text)(text, forbidden, \*[, ...])     | Forbidden lines that appear (near-)verbatim in `text`.                                                                  |
| [`content_violations`](_autosummary/braidio.html.md#braidio.content_violations)(plan, forbidden, \*[, ...])     | Rights violations in a *published* plan (empty list = clean).                                                           |
| [`segment_is_publishable`](_autosummary/braidio.html.md#braidio.segment_is_publishable)(beat[, publishable])        | Whether `beat`'s audio may play in the published cut.                                                                   |
| [`render_production`](_autosummary/braidio.html.md#braidio.render_production)(script, \*, source[, ...])       | Render `script` under `profile` → a single audio file.                                                                  |
| [`find_segment`](_autosummary/braidio.html.md#braidio.find_segment)(lines, quote, \*[, max_span, ...])    | Best contiguous run of timed lines matching `quote`, or `None`.                                                         |
| [`load_timing`](_autosummary/braidio.html.md#braidio.load_timing)(path)                                  | Load a `{lines: [{index,start_s,end_s,text}]}` JSON into <br/><br/>```<br/>`<br/>```<br/><br/>TimedLine\`s.             |
| [`cut_quote`](_autosummary/braidio.html.md#braidio.cut_quote)(audio_path, lines, quote, out_path, \*)  | Resolve `quote` → segment and cut it from `audio_path` (pad + fades).                                                   |
| [`narrate`](_autosummary/braidio.html.md#braidio.narrate)(text, out_path, \*[, api_key, ...])        | Synthesize `text` to `out_path` (mp3).                                                                                  |
| [`resolve_voice_id`](_autosummary/braidio.html.md#braidio.resolve_voice_id)([voice_id])                       | Voice id from arg → `VOICE_ENV_VAR` env → default.                                                                      |
| [`estimate_cost`](_autosummary/braidio.html.md#braidio.estimate_cost)(source, \*[, model_id, ...])         | Estimate ElevenLabs spend for a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) or a raw string.        |
| [`tts_cost_usd`](_autosummary/braidio.html.md#braidio.tts_cost_usd)(text, \*[, model_id])                 | Estimated USD to synthesize `text`; `0.0` for empty, `None` if unpriced.                                                |
| [`billable_chars`](_autosummary/braidio.html.md#braidio.billable_chars)(text)                               | Characters ElevenLabs bills for `text` (the whole submitted string).                                                    |
| [`usd_per_1k_chars`](_autosummary/braidio.html.md#braidio.usd_per_1k_chars)([model_id])                       | Resolved USD-per-1000-characters rate (most specific source first).                                                     |
| [`strip_markup`](_autosummary/braidio.html.md#braidio.strip_markup)(text)                                 | `text` with its markup replaced by spaces.                                                                              |
| [`split_segments`](_autosummary/braidio.html.md#braidio.split_segments)(text)                               | Split narration into sentence-level segments (markup removed).                                                          |
| [`assign_voices`](_autosummary/braidio.html.md#braidio.assign_voices)(n, pool, \*[, seed, avoid_repeats])  | Assign a voice to each of `n` turns — random, seeded, no immediate repeats (so it isn't a rigid round-robin).           |
| [`group_turns`](_autosummary/braidio.html.md#braidio.group_turns)(segments, \*[, min_turn, ...])         | Group consecutive segments into *turns* of `min_turn..max_turn` segments.                                               |
| [`render_multivoice`](_autosummary/braidio.html.md#braidio.render_multivoice)(segments, pool, \*, out_path)    | Render `segments` cycling `pool` → `out_path`.                                                                          |
| [`bed_for_intensity`](_autosummary/braidio.html.md#braidio.bed_for_intensity)(asset_path, intensity, ...)      | Build a [`MusicBed`](_autosummary/braidio.html.md#braidio.MusicBed) at the gain for a Format `music_bed` intensity.       |
| [`render_format`](_autosummary/braidio.html.md#braidio.render_format)(fmt, script, \*, source[, ...])      | Render `script` under `fmt`'s defaults; `overrides` win over them.                                                      |
| [`describe_asset_application`](_autosummary/braidio.html.md#braidio.describe_asset_application)(fmt, script, \*[, ...]) | Which of the supplied `bed_asset` / `sting_asset` this format will actually render, and why not otherwise (braidio#43). |
| [`compose_narration`](_autosummary/braidio.html.md#braidio.compose_narration)(segments, config, \*, out_path)  | Render `segments` under `config` → `out_path`.                                                                          |
| [`extract_padded`](_autosummary/braidio.html.md#braidio.extract_padded)(asset_path, start_s, end_s, ...)    | Extract `[start_s-pre_roll, end_s+post_roll]` with in/out fades.                                                        |
| [`weave_timeline`](_autosummary/braidio.html.md#braidio.weave_timeline)(items, out_path, \*[, ...])         | Place items on a timeline and mix.                                                                                      |
| [`layout_starts`](_autosummary/braidio.html.md#braidio.layout_starts)(kinds, durs, \*, ...)                | Start offset (s) of each part (all sequential).                                                                         |
| [`duration_s`](_autosummary/braidio.html.md#braidio.duration_s)(path)                                   | The media duration in seconds, read with `ffprobe`.                                                                     |
| [`build_timeline`](_autosummary/braidio.html.md#braidio.build_timeline)(\*, kinds, durations[, ...])        | Assemble a [`TimelineBreakdown`](_autosummary/braidio.html.md#braidio.TimelineBreakdown) from per-beat render data (pure).         |
| [`render_settings`](_autosummary/braidio.html.md#braidio.render_settings)(\*, config, crossfade_s, ...)      | The record of *how* a production was rendered, as plain JSON types.                                                     |
| [`clean_ocr`](_autosummary/braidio.html.md#braidio.clean_ocr)(text, \*[, collapse_whitespace])         | Normalize OCR/PDF-extracted text for clean narration.                                                                   |
| [`strip_speaker_labels`](_autosummary/braidio.html.md#braidio.strip_speaker_labels)(text)                         | Remove a leading speaker-label prefix (e.g. `"Chris: "`) if present.                                                    |
| [`config_path`](_autosummary/braidio.html.md#braidio.config_path)()                                      | Where the user's persisted defaults live (the file need not exist).                                                     |
| [`default_delivery`](_autosummary/braidio.html.md#braidio.default_delivery)([explicit])                       | Resolve the delivery to render with.                                                                                    |
| [`default_voice_id`](_autosummary/braidio.html.md#braidio.default_voice_id)([explicit])                       | Resolve the narration voice id, or `None` to let the caller decide.                                                     |
| [`default_voice_settings`](_autosummary/braidio.html.md#braidio.default_voice_settings)()                           | The resolved delivery's voice settings, as a fresh dict.                                                                |
| [`describe_defaults`](_autosummary/braidio.html.md#braidio.describe_defaults)()                                | What is in force, and where each part came from.                                                                        |
| [`user_config`](_autosummary/braidio.html.md#braidio.user_config)()                                      | The user's persisted defaults, or `{}`.                                                                                 |
| [`audit_platitudes`](_autosummary/braidio.html.md#braidio.audit_platitudes)(text)                             | Return every [`Finding`](_autosummary/braidio.html.md#braidio.Finding) in `text`, in document order.                     |
| [`audit_expressiveness`](_autosummary/braidio.html.md#braidio.audit_expressiveness)(text)                         | Human-readable complaints about a script's written-in performance.                                                      |
| [`audio_tag_rate`](_autosummary/braidio.html.md#braidio.audio_tag_rate)(text, \*[, per])                    | Inline audio tags per `per` words — the expressiveness dial.                                                            |
| [`audio_tags`](_autosummary/braidio.html.md#braidio.audio_tags)(text)                                   | Every inline `[audio tag]` in `text`, in order.                                                                         |
| [`platitude_rate`](_autosummary/braidio.html.md#braidio.platitude_rate)(text, \*[, per])                    | Flagged hits per `per` words (default 1000).                                                                            |

### Classes

| [`WeaveKind`](_autosummary/braidio.html.md#braidio.WeaveKind)(\*values)                               | A braidio production kind.                                                                                         |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`PrefetchReport`](_autosummary/braidio.html.md#braidio.PrefetchReport)(requests, fetched, cached[, ...])  | What [`prefetch()`](_autosummary/braidio.html.md#braidio.prefetch) did.                                              |
| [`TagMismatch`](_autosummary/braidio.html.md#braidio.TagMismatch)(index, before, after)                 | A beat whose text changed by more than audio tags.                                                                 |
| [`Cue`](_autosummary/braidio.html.md#braidio.Cue)(start_s, end_s, text)                         | One subtitle: `[start_s, end_s)` and the text shown.                                                               |
| [`Alignment`](_autosummary/braidio.html.md#braidio.Alignment)(timeline, cues, unmatched, ...)         | What [`align_script()`](_autosummary/braidio.html.md#braidio.align_script) measured.                                     |
| [`TimedWord`](_autosummary/braidio.html.md#braidio.TimedWord)(text, start_s, end_s[, measured])       | One authored word and where it is spoken in its audio, in seconds.                                                 |
| [`TextTrim`](_autosummary/braidio.html.md#braidio.TextTrim)(cuts, removed, words[, unscripted])      | What a trim takes out of a take, and what is left.                                                                 |
| [`Script`](_autosummary/braidio.html.md#braidio.Script)(title, id_slug[, beats])                   | An ordered production script.                                                                                      |
| [`Narration`](_autosummary/braidio.html.md#braidio.Narration)(text[, style, published_text, ...])     | A spoken narration beat (authored, synthesized by TTS).                                                            |
| [`SegmentBeat`](_autosummary/braidio.html.md#braidio.SegmentBeat)(reference[, label, rights, ...])      | A span of source media to weave in, addressed by an opaque `reference`.                                            |
| [`Dialogue`](_autosummary/braidio.html.md#braidio.Dialogue)(turns[, label])                          | A multi-speaker commentary exchange (the conversational register).                                                 |
| [`SceneBreak`](_autosummary/braidio.html.md#braidio.SceneBreak)([label, marker])                       | A structural boundary between sections — the "new scene" beat.                                                     |
| [`Sting`](_autosummary/braidio.html.md#braidio.Sting)(asset_path[, gain_db, max_len_s, ...])      | A short musical marker played at a scene break.                                                                    |
| [`MusicStructure`](_autosummary/braidio.html.md#braidio.MusicStructure)([sting, scene_marker, ...])        | How a production marks its structure with music — the render seam.                                                 |
| [`Profile`](_autosummary/braidio.html.md#braidio.Profile)(\*values)                                 | Which projection of the production we render.                                                                      |
| [`RightsPolicy`](_autosummary/braidio.html.md#braidio.RightsPolicy)([forbidden_texts, ...])              | Injected rights configuration for the published profile.                                                           |
| [`RenderPlan`](_autosummary/braidio.html.md#braidio.RenderPlan)(profile[, beats, dropped, ...])        | What a render will do under a rights profile: the planned beats and what was dropped or substituted.               |
| [`PlannedBeat`](_autosummary/braidio.html.md#braidio.PlannedBeat)(kind, content, from_index[, ...])     | A beat resolved for a profile — what the renderer actually plays.                                                  |
| [`SoundDesign`](_autosummary/braidio.html.md#braidio.SoundDesign)([max_events, master, max_usd, ...])   | Sound design is on, with these knobs (foley's defaults throughout).                                                |
| [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource)(\*args, \*\*kwargs)                 | Resolve an opaque `reference` to a [`ResolvedSegment`](_autosummary/braidio.html.md#braidio.ResolvedSegment) (or None).     |
| [`ResolvedSegment`](_autosummary/braidio.html.md#braidio.ResolvedSegment)(asset_path, start_s, end_s)       | A cuttable span of a source asset — what a [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) returns. |
| [`Segment`](_autosummary/braidio.html.md#braidio.Segment)(start_s, end_s, score, line_start, ...)   | A resolved window for a reference, with the matched line span.                                                     |
| [`TimedLine`](_autosummary/braidio.html.md#braidio.TimedLine)(index, start_s, end_s, text)            | A source line with a `[start_s, end_s)` window (end may be None = tail).                                           |
| [`NamespacedSegmentSource`](_autosummary/braidio.html.md#braidio.NamespacedSegmentSource)(sources, \*[, sep, ...])  | A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) that routes prefixed references to sub-sources.   |
| [`SpanSource`](_autosummary/braidio.html.md#braidio.SpanSource)(assets)                                | A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) for explicit spans: `"<asset>@<start>-<end>"`.    |
| [`TimedLineSegmentSource`](_autosummary/braidio.html.md#braidio.TimedLineSegmentSource)(\*, lines, asset_path)     | A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) over time-aligned lines + one source asset.       |
| [`CostRollup`](_autosummary/braidio.html.md#braidio.CostRollup)(characters, usd, unpriced[, lines])    | A production's estimated TTS spend, exact on characters, honest on dollars.                                        |
| [`CostLine`](_autosummary/braidio.html.md#braidio.CostLine)(label, kind, characters, usd, model_id)  | One billable line of an estimate (a narration beat or a dialogue beat).                                            |
| [`Delivery`](_autosummary/braidio.html.md#braidio.Delivery)(name, model_id[, voice_settings, ...])   | A named narration delivery: which model + voice settings to synthesize with.                                       |
| [`Voice`](_autosummary/braidio.html.md#braidio.Voice)(id, name, gender[, accent, note])           | A pooled narration voice.                                                                                          |
| [`WeaveConfig`](_autosummary/braidio.html.md#braidio.WeaveConfig)([voices, pool_label, ...])            | All editing choices for a narration+segment weave.                                                                 |
| [`MusicBed`](_autosummary/braidio.html.md#braidio.MusicBed)(asset_path[, gain_db, fade_in_s, ...])   | An instrumental underscore spanning the production, mixed under the talk.                                          |
| [`Format`](_autosummary/braidio.html.md#braidio.Format)(id, name, summary[, aka, cast, ...])       | A named commentary-format preset: a bundle of high-quality defaults.                                               |
| [`TimelineItem`](_autosummary/braidio.html.md#braidio.TimelineItem)(kind, path[, placement, ...])        | One part on the weave timeline.                                                                                    |
| [`BeatSpan`](_autosummary/braidio.html.md#braidio.BeatSpan)(index, kind[, label, source_start, ...]) | One beat's place on the timeline.                                                                                  |
| [`TimelineBreakdown`](_autosummary/braidio.html.md#braidio.TimelineBreakdown)([beats, title, settings])       | The ordered beats of a production, with per-kind totals and an HTML view.                                          |
| [`Finding`](_autosummary/braidio.html.md#braidio.Finding)(pattern, match, start)                    | One flagged platitude.                                                                                             |

### Exceptions

| [`RightsViolation`](_autosummary/braidio.html.md#braidio.RightsViolation)   | A render would play source audio the profile it claims forbids.   |
|--------------------------------------------------------------------|-------------------------------------------------------------------|

### *class* braidio.Alignment(timeline, cues, unmatched, matched, total)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`align_script()`](_autosummary/braidio.html.md#braidio.align_script) measured.

`timeline`: one sequential beat per unit, contiguous from 0 to the end of
the audio (a beat is its text plus the silence after it, the first also
holds the lead-in), so `plan_spans` and `captions` take it as they take a
render’s. `cues`: caption cues carrying the authored text at measured
times, never overlapping. `unmatched`: the chunks no heard word matched,
whose times were interpolated. `matched` / `total`: authored tokens a
heard word matched, over all of them: gate on `matched / total` before
trusting the times of audio you are unsure belongs to this text.

### *class* braidio.BeatSpan(index, kind, label='', source_start=None, source_end=None, duration=0.0, start=0.0, placement=None, turns=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One beat’s place on the timeline.

#### *property* end *: [float](https://docs.python.org/3/builtins/functions.html#float)*

The end time in seconds (`start + duration`).

### *class* braidio.CostLine(label, kind, characters, usd, model_id)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One billable line of an estimate (a narration beat or a dialogue beat).

Named to echo `falaw.CostLine` (a line within a rollup) rather than
`falaw.CostEstimate` (which means a per-call price spec) — so the vocabulary
is consistent across the federation.

### *class* braidio.CostRollup(characters, usd, unpriced, lines=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A production’s estimated TTS spend, exact on characters, honest on dollars.

`usd` is the sum of the *priced* lines; `unpriced` is `True` when some
billable text had no configured rate (so `usd` is a lower bound). No billable
lines (e.g. an all-segment script) gives `characters=0, usd=0.0,
unpriced=False`. Named `CostRollup` to match `falaw.CostRollup`.

#### *classmethod* from_lines(lines)

The rollup of `lines`: exact characters, honest dollars.

`usd` sums the priced lines; billable text with no rate makes it a
lower bound (`unpriced`), and only when nothing at all is priced does
it become `None`. No billable text is a genuine `0.0`.

```pycon
>>> CostRollup.from_lines([]).usd
0.0
```

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

#### *property* summary *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

One-line human summary (handy for a CLI/MCP preview).

### *class* braidio.Cue(start_s, end_s, text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One subtitle: `[start_s, end_s)` and the text shown.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`).

### *class* braidio.Delivery(name, model_id, voice_settings=dict(), supports_audio_tags=False, supports_speed=True, note='', language_code=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named narration delivery: which model + voice settings to synthesize with.

#### language_code *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

ISO 639-1 language the model is told to read in (`"fr"`, `"en"`), or
`None` to let it detect the language. Passed to ElevenLabs as
`language_code`, which also enforces that language’s text normalisation
(numbers, dates). Set it with `dataclasses.replace(V4_PRESENTER,
language_code="fr")`.

#### supports_speed *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= True*

Whether the model honors `voice_settings["speed"]`. **False for eleven
v3**, which has no speed control at all (“Speed is not available for the
Eleven v3 model”), so sending one there is undefined. The paced narration
path ([`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing)) reads this: on a speedless model it plans no
speed and varies tempo through real inter-turn silence, punctuation and
audio tags instead.

### *class* braidio.Dialogue(turns, label='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A multi-speaker commentary exchange (the conversational register).

`turns` is an ordered tuple of `(role, text)` pairs (roles like
`"A"`/`"B"` map to voices via a [`ConversationCast`](_autosummary/braidio.conversation.html.md#braidio.conversation.ConversationCast)
at render time). Rendered in ONE pass via Text-to-Dialogue so it sounds like
people talking to each other. This is our own commentary → always publishable
(its text is still scanned for forbidden verbatim quotes in the published cut).

### *class* braidio.Finding(pattern, match, start)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One flagged platitude.

### *class* braidio.Format(id, name, summary, aka=(), cast=None, narration_voice=None, narration_delivery=Delivery(name='v2-presenter', model_id='eleven_multilingual_v2', voice_settings={'stability': 0.35, 'similarity_boost': 0.75, 'style': 0.35, 'use_speaker_boost': True, 'speed': 0.98}, supports_audio_tags=False, supports_speed=True, note='Host/presenter commentary — lively (== v2-tuned), for the spine voice.', language_code=None), weave=WeaveConfig(), structure=MusicStructure(), roles=dict(), clip_placement='before', music_bed='light', scripting='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named commentary-format preset: a bundle of high-quality defaults.

Rendered fields drive [`render_format()`](_autosummary/braidio.html.md#braidio.render_format) → [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production).
Authoring fields document how to write a `Script` for this format;
`clip_placement` is the recommended per-beat default and `music_bed` the
bed intensity applied when a `bed_asset` is supplied.

#### render(script, `*`, source, out_path=None, profile=Profile.PERSONAL, \*\*overrides)

Render `script` with this format’s defaults (see [`render_format()`](_autosummary/braidio.html.md#braidio.render_format)).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### *class* braidio.MusicBed(asset_path, gain_db=-22.0, fade_in_s=1.5, fade_out_s=2.0, lead_in_s=2.0, start_s=0.0, loop=True, spotlight_fade_s=0.6)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An instrumental underscore spanning the production, mixed under the talk.

`asset_path` is an app-supplied instrumental. `gain_db` sets how far under
the voice it sits; `lead_in_s` posts the bed *after* speech onset so its
entrance feels motivated; `start_s` is the in-point into the asset;
`loop` repeats the asset to cover a timeline longer than it.
`spotlight_fade_s` is how fast the bed drops out before a spotlit exhibit
(it resumes after the exhibit over `fade_in_s`).

### *class* braidio.MusicStructure(sting=None, scene_marker='sting', spotlight_clips=False, pause_s=0.8)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

How a production marks its structure with music — the render seam.

`scene_marker` is the default for a [`SceneBreak`](_autosummary/braidio.script.html.md#braidio.script.SceneBreak)
whose `marker` is `None` (`"sting"` / `"none"`). `spotlight_clips`
is the default for a [`SegmentBeat`](_autosummary/braidio.script.html.md#braidio.script.SegmentBeat) whose
`spotlight` is `None` — `True` drops the bed under every exhibit.
`sting` is the production’s sting asset; with none supplied a
`"sting"`-marked break falls back to `pause_s` of silence.

The all-defaults value is inert for a script with no scene breaks and no
spotlight-marked clips: a format that declares no structure renders exactly
as it did without this layer.

#### marker_for(beat)

The marker a scene break renders with (its override, else the default).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### marker_of(marker)

The marker a break with this per-beat override renders with.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### plays_sting(beat)

Whether `beat` plays the sting (marked `"sting"` *and* one is supplied).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### plays_sting_of(marker)

Whether this per-beat marker plays the sting (and one is supplied).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### spotlight_for(beat)

Whether `beat` is spotlit (its override, else the format default).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### spotlight_of(spotlight)

Whether this per-beat override is spotlit (`None` = the format default).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *class* braidio.NamespacedSegmentSource(sources, `*`, sep=':', default=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) that routes prefixed references to sub-sources.

A production that cuts between *several* recordings of the same work — two
takes of one song, a studio master and a live version, an audiobook read in
two languages — hits a wall: `render_production(..., source=...)` takes one
[`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource), and a reference like a lyric line matches equally
well in every recording. Which asset a quote should come from is a
*production* decision, not something a token matcher can infer.

This routes on an explicit prefix, so the script says which recording it
means:

```default
source = NamespacedSegmentSource(
    {
        "1966": TimedLineSegmentSource(lines=studio, asset_path="studio.mp3"),
        "1981": TimedLineSegmentSource(lines=live, asset_path="live.mp3"),
    }
)
SegmentBeat("1981: and in the naked light I saw")  # → the live master
```

* **Parameters:**
  * **sources** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource)]) – Namespace → sub-source. Namespaces are matched
    case-insensitively and with surrounding whitespace stripped.
  * **sep** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Separator between the namespace and the reference body.
  * **default** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Namespace used for an *unprefixed* reference. `None` (the
    default) makes an unprefixed reference an error.
* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – on an unknown namespace, or an unprefixed reference with no
      `default`. This is deliberate: silently falling through to the
      wrong recording would ship one performance under commentary that
      describes another — the failure a listener cannot detect and the
      author cannot see in a diff.

#### *property* namespaces *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

The namespaces this source routes, in insertion order.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### split(reference)

Split `reference` into `(namespace, body)`, applying the default.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* braidio.Narration(text, style=None, published_text=None, lead_gap_s=0.0, voice=None, voice_settings=None, written=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A spoken narration beat (authored, synthesized by TTS).

`published_text` is an optional rights-safe rewrite the published profile
uses when the default `text` quotes forbidden (e.g. copyrighted) content;
leave it `None` when the narration is already clean.

`written` is the text as authored, when `text` has been respelled for the
voice (`BDUF` → `bee-duff`): `text` is what the voice receives,
`written` is what a viewer should read, so captions show it (braidio#237).
`None` means the two are the same.

`lead_gap_s` prepends a beat of silence — breathing room before a
register change (e.g. a book-read entering after a conversation), so it
doesn’t feel glued to the previous speaker.

`voice` and `voice_settings` are per-beat overrides so one timeline can
carry contrasting roles — e.g. a lively *presenter* and a graver *book
narrator* (different voice, and/or a different delivery preset’s
`voice_settings`). Both fall back to the render’s production-level defaults
when `None`.

### *class* braidio.PlannedBeat(kind, content, from_index, note='', turns=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A beat resolved for a profile — what the renderer actually plays.

`kind` is `"narration"` (synthesize `content`), `"clip"` (resolve
`content` as a segment reference and cut audio), `"dialogue"` (synthesize
`turns`) or `"scene_break"` (a structural boundary — no content; the
renderer marks it with music). `from_index` points at the source beat;
`note` records any substitution/drop reasoning.

### *class* braidio.PrefetchReport(requests, fetched, cached, failed=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`prefetch()`](_autosummary/braidio.html.md#braidio.prefetch) did. `failed` maps a request’s text to its last error;
those requests are simply made again, sequentially, by the render.

### *class* braidio.Profile(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

Which projection of the production we render.

### *class* braidio.RenderPlan(profile, beats=list(), dropped=list(), substituted=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a render will do under a rights profile: the planned beats and what was dropped or substituted.

### *class* braidio.ResolvedSegment(asset_path, start_s, end_s, score=1.0, matched_text='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A cuttable span of a source asset — what a [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) returns.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`, rounded to ms).

### *class* braidio.RightsPolicy(forbidden_texts=<function RightsPolicy.<lambda>>, publishable_clip_rights=frozenset({'public-domain'}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Injected rights configuration for the published profile.

`forbidden_texts` yields the strings that must not appear verbatim in
published narration (e.g. copyrighted lyric lines). `publishable_clip_rights`
is the set of segment `rights` values allowed in the published cut.

### *exception* braidio.RightsViolation

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A render would play source audio the profile it claims forbids.

Raised where a rights decision is *verified* rather than made — today by the
graph path’s episode transform, which checks the members it is about to
weave against the profile it is about to stamp on them. A `ValueError`
subclass so existing callers keep catching it, typed so a caller that cares
can tell a rights refusal from a malformed input.

### *class* braidio.SceneBreak(label='', marker=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A structural boundary between sections — the “new scene” beat.

Audio has no visual white space, so a boundary has to be *heard*: the
renderer marks it with a sting (a short musical marker) when the production
supplies one and the resolved `marker` is `"sting"`, and otherwise with
a beat of silence. This is the beat the format templates’ structure — a
debate’s open / rebuttal / close, a panel’s rounds, a documentary’s acts —
is expressed with; the talk on either side is unchanged.

`marker` overrides the format default per break (`None` = defer to
`braidio.structure.MusicStructure.scene_marker`). `label` names the
section that starts here (e.g. `"rebuttal"`) for the timeline breakdown.
A scene break synthesizes nothing, so it costs nothing.

### *class* braidio.Script(title, id_slug, beats=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An ordered production script.

### *class* braidio.Segment(start_s, end_s, score, line_start, line_end, matched_text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A resolved window for a reference, with the matched line span.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`, rounded to ms).

### *class* braidio.SegmentBeat(reference, label='', rights='owned-local', published_substitute=None, placement='before', spotlight=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A span of source media to weave in, addressed by an opaque `reference`.

The renderer resolves `reference` → `[start,end)` via a
[`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) and cuts it. `rights` (e.g.
`owned-local` / `copyrighted` / `public-domain`) drives the render
profile; `published_substitute` is a transformative narration the
published profile swaps in when the segment’s audio can’t be used.

`placement` is how the clip sits against the talk (the weaving grammar):
`"before"` (default) and `"after"` play the clip **clean** in its own
slot — the set-up→clip and clip→payoff patterns, distinguished by where you
order the beat relative to the talk. `"under"` plays the clip
**concurrently beneath the following talk beat**, ducked by `duck_db` —
the “host talks over the clip” technique (place the clip *immediately before*
the talk it should sit under).

`spotlight` is the fade-to-spotlight override: `True` drops the music
bed out before this clip so it lands in silence rather than competing with
underscore (the bed resumes after it); `False` keeps the bed under it.
`None` (default) defers to the format’s
`braidio.structure.MusicStructure.spotlight_clips`. Without a music
bed the flag is inert.

### *class* braidio.SegmentSource(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Resolve an opaque `reference` to a [`ResolvedSegment`](_autosummary/braidio.html.md#braidio.ResolvedSegment) (or None).

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* braidio.SoundDesign(max_events=6, master='podcast', max_usd=None, allow_generate=True, designer=None, writer=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Sound design is on, with these knobs (foley’s defaults throughout).

`max_events` caps the sounds per *sentence*; `master` is foley’s
delivery target (it always masters the woven mix, and `"podcast"` is
-16 LUFS / -1 dBTP, braidio’s own default); `max_usd` caps what one run
may spend (`None`: foley’s default cap); `allow_generate=False` is
retrieval only, with no paid generation fallback (offline and CI renders).
The licence intent is not a knob here: it follows the render’s rights
profile ([`commercial_ok()`](_autosummary/braidio.html.md#braidio.SoundDesign.commercial_ok)). `designer` is the strategy that does the
work, called like `foley.score()` (default: foley itself), and
`writer` the one that writes its mix, `(weave, path) -> None` (default:
soundfile then ffmpeg to MP3); neither is part of the record, and both are
fast-path only (the graph runs nw’s foley Transform, which records them).

#### *static* commercial_ok(profile)

foley’s licence intent for `profile`: a published production admits
only commercially-licensed sounds; a personal one also non-commercial.

```pycon
>>> SoundDesign.commercial_ok(Profile.PUBLISHED), SoundDesign.commercial_ok(Profile.PERSONAL)
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### missing_dependencies(`*`, writes_mix=True)

What this design needs and this environment lacks, by import name:
`foley` unless a `designer` replaces it, and, when braidio writes
the mix itself (`writes_mix`, the fast path) with no `writer`,
`soundfile`. Checked **before** a render spends anything, so a
missing extra fails at the door rather than after every voice is billed.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### require(`*`, writes_mix=True)

Raise `ModuleNotFoundError` naming the extra when
[`missing_dependencies()`](_autosummary/braidio.html.md#braidio.SoundDesign.missing_dependencies) is not empty.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### to_config(profile)

The graph’s `sound-design-config/v1` body (nw’s schema) for a
production rendered under `profile`: these knobs, switched on, with
the licence intent the profile implies.

```pycon
>>> SoundDesign(max_events=2).to_config(Profile.PERSONAL)["commercial_ok"]
False
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### to_dict()

Plain JSON, for a render’s settings record.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* braidio.SpanSource(assets)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) for explicit spans: `"<asset>@<start>-<end>"`.

For a caller that already knows which file and which seconds to cut (times
checked beforehand, say) and so needs no matcher:

```default
source = SpanSource({"ep1": "ep1.mp3", "ep2": "ep2.mp3"})
SegmentBeat("ep1@412.5-448.0")
```

The reference is a string, not an id into a mapping, on purpose: references
are persisted in a weave project, and a self-describing one still means the
same cut when the project is reloaded by a process that built its
`SpanSource` differently. Only the asset *name* is looked up.

An unknown asset, or a span that is malformed or empty (`end <= start`,
negative or non-numeric times), resolves to `None` — the caller’s
unresolved-reference handling reports it.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* braidio.Sting(asset_path, gain_db=-6.0, max_len_s=3.0, fade_out_s=0.5, gap_after_s=0.3)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A short musical marker played at a scene break.

`asset_path` is an app-supplied sound (a hit, a riser, a few notes of the
theme). It is trimmed to `max_len_s` with a `fade_out_s` tail, levelled
to the production’s loudness target, sat `gain_db` under the voice, and
followed by `gap_after_s` of breathing room before the talk resumes.

### *class* braidio.TagMismatch(index, before, after)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A beat whose text changed by more than audio tags.

`index` is the narration beat’s position; `-1` means the non-narration
beats (segments, dialogue, scene breaks) differ, with their counts as
`before`/`after`.

### *class* braidio.TextTrim(cuts, removed, words, unscripted=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a trim takes out of a take, and what is left.

`cuts` are the spans of the take’s audio that go, in seconds, in order.
`removed` is everything said in them, timed on the take as it was; `words` are the
remaining words, spelled as the new text spells them and timed on the shorter take,
and `unscripted` what is still heard between those.

#### *property* removed_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

How much shorter the take becomes, in seconds.

### *class* braidio.TimedLine(index, start_s, end_s, text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A source line with a `[start_s, end_s)` window (end may be None = tail).

### *class* braidio.TimedLineSegmentSource(`*`, lines, asset_path, song_end_s=None, min_score=0.5)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) over time-aligned lines + one source asset.

Binds the generic [`find_segment()`](_autosummary/braidio.html.md#braidio.find_segment) matcher to a concrete asset so the
weave engine can `resolve(reference) -> ResolvedSegment`.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* braidio.TimedWord(text, start_s, end_s, measured=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One authored word and where it is spoken in its audio, in seconds.

`measured` is `False` when the recogniser heard nothing that matches the word:
its times are then spread between its neighbours’, good enough to place a picture
and not to cut on.

### *class* braidio.TimelineBreakdown(beats=tuple(), title='', settings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The ordered beats of a production, with per-kind totals and an HTML view.

`settings` is the **render record**: the settings that actually produced
these timings (see [`render_settings()`](_autosummary/braidio.html.md#braidio.render_settings)), or `None` for a breakdown
built by hand. It exists because a render stopped being reproducible from
the script alone the moment `WeaveConfig.segmentation_unit` became a real
switch (braidio#63): the same script now renders to different durations
under different pacing knobs, so a persisted breakdown whose settings are
unknown cannot be re-derived, and any downstream data keyed to its timings
(panel cues, captions) silently stops matching a later re-render. Recording
the settings next to the timings closes that hole on the no-graph fast path,
where the nw/lacing provenance layer is not in play at all.

It is always plain JSON types, so a consumer that already persists the
breakdown gets the record for free.

#### *property* duration *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Total timeline length (s) — the max beat end, accounting for overlaps.

#### *classmethod* from_dict(d)

Rebuild a breakdown from [`to_dict()`](_autosummary/braidio.html.md#braidio.TimelineBreakdown.to_dict) output (the persisted form).

`totals` and `duration` are derived, so they are recomputed rather
than read back — the beats are the record.

```pycon
>>> tl = build_timeline(kinds=["narration", "clip"], durations=[4.0, 2.0],
...                     labels=["a", "b"], source_spans=[None, (1.0, 3.0)])
>>> TimelineBreakdown.from_dict(tl.to_dict()) == tl
True
```

* **Return type:**
  [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown)

#### shares()

Fraction of spoken+clip time per `kind` (sums to 1).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### to_dict()

The timeline as a JSON-serialisable dict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### to_html(title=None, subtitle='')

A self-contained HTML view: totals bar, walking-order timeline, table.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### totals()

Seconds spent per `kind` (insertion-ordered by first appearance).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### *class* braidio.TimelineItem(kind, path, placement='sequential', duck_db=0.0, spotlight=False, speaker=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One part on the weave timeline.

`placement` `"sequential"` (default — narration, and clean `before` /
`after` clips) lays the part in its own slot. `"under"` overlays the part
beneath the *following* sequential part (it does not consume its own slot),
attenuated by `duck_db` — a ducked underlay (a clip talked over, or later a
music bed).

`spotlight` marks the part the music bed drops out for (fade-to-spotlight):
the bed is silent over this part’s span and resumes after it. Inert without
a bed.

### *class* braidio.Voice(id, name, gender, accent='', note='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A pooled narration voice.

### *class* braidio.WeaveConfig(voices=('JBFqnCBsd6RMkjVDRZzb', ), pool_label='single', voice_seed=7, avoid_immediate_repeat=True, narration_voice=None, tts=None, model_id='eleven_multilingual_v2', voice_settings=<factory>, language_code=None, segmentation_unit='beat', min_turn=2, max_turn=4, speed_base=1.0, speed_jitter=0.04, crossfade_s=0.12, gap_turn_s=0.0, overlap_turn_s=0.0, overlap_jitter=0.3, overlap_duck_db=0.0, clip_pre_roll_s=0.4, clip_post_roll_s=0.3, clip_fade_in_s=0.5, clip_fade_out_s=0.8, clip_min_len_s=2.2, clip_edge_overlap_s=0.5, duck_db=-15.0, target_lufs=-16.0, true_peak_dbtp=-1.0, sample_rate=44100)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

All editing choices for a narration+segment weave. Frozen + serializable.

#### cast_voice(ordinal, `*`, override=None)

The voice beat `ordinal` speaks with: `override`, else the
production’s `narration_voice`, else the pool pick.

`None` means “the renderer’s default voice”. One definition for both
render paths, so a script is cast (and so interrupts) the same on each.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* casts_voices *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether `voices` is a real casting choice, not the inert default.

The default single voice means “whatever the renderer’s default is” (the
env override included), so it must not pin a voice onto a beat.

#### *classmethod* from_snapshot(snapshot)

Rebuild a config from a serialized one ([`to_dict()`](_autosummary/braidio.html.md#braidio.WeaveConfig.to_dict)).

A knob the snapshot omits takes the default (one written before the
knob existed); a key that is not a field is ignored.

* **Return type:**
  [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)

#### *property* is_multivoice *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether more than one voice is configured.

#### *property* paces_narration *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether a render cuts each narration beat into separately-spoken turns.

`False` (the default, `segmentation_unit="beat"`) is one TTS call per
beat — no intra-beat gaps, no per-turn speed, so `gap_turn_s` and
`speed_jitter` do nothing on the [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production)
path. Opt in by setting `segmentation_unit` to a smaller unit.

```pycon
>>> WeaveConfig().paces_narration
False
>>> WeaveConfig(segmentation_unit="sentence").paces_narration
True
```

#### to_dict()

Stable serialization for a `render-config` provenance node (#26).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### turn_overlap()

The speaker-interruption knobs as the value the weave consumes.

Its `seed` is `voice_seed`: one seed fixes casting and interruptions.

* **Return type:**
  [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap)

#### with_(\*\*changes)

Return a copy with fields overridden (e.g. `cfg.with_(min_turn=1)`).

* **Return type:**
  [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)

### *class* braidio.WeaveKind(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

A braidio production kind. `COMMENTARY_WEAVE` = narration woven with
extracted media segments (audio now, video later).

### braidio.align_script(script_or_text, words, \*, duration_s=None, unit='paragraph', max_chars=84, normalize=<function tokens>, title='')

Align the authored `script_or_text` to the measured `words` of its audio.

* **Parameters:**
  * **script_or_text** ([`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) (its narration and
    dialogue beats; segment beats are other audio and are skipped) or
    plain text, paragraphs separated by a blank line. `[tags]` and
    `<break/>` markup is not spoken and is dropped.
  * **words** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – `{"text" (or "word"), "start", "end"}` mappings in playback
    order, times in seconds on the audio’s own clock. Entries whose
    `type` is `spacing` / `audio_event` are ignored. For audio
    made in several tracks, offset each track’s words and concatenate.
  * **duration_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – length of the audio; the last beat runs to it. Default: the
    end of the last cue.
  * **unit** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"paragraph"` (a timeline beat per paragraph) or `"beat"` (one
    per script beat; for plain text, the whole text).
  * **max_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – longest caption cue, cut at whitespace.
  * **normalize** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – text to comparable tokens, see `tokens()`.
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the timeline’s title.
* **Return type:**
  [`Alignment`](_autosummary/braidio.align.html.md#braidio.align.Alignment)
* **Returns:**
  An [`Alignment`](_autosummary/braidio.html.md#braidio.Alignment).
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `unit` unknown; no text or no usable words; `words` out
      of order (an un-offset track) or running well past `duration_s`; or no
      authored word matched a heard one (wrong audio, or `normalize`
      drops everything).

### braidio.assign_voices(n, pool, `*`, seed=0, avoid_repeats=True)

Assign a voice to each of `n` turns — random, seeded, no immediate
repeats (so it isn’t a rigid round-robin).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice)]

### braidio.audio_tag_rate(text, `*`, per=100)

Inline audio tags per `per` words — the expressiveness dial.

Only meaningful on a delivery whose model renders tags at all
(`braidio.delivery.Delivery.supports_audio_tags`); on
`eleven_multilingual_v2` the tags are inert text and this number is a lie.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.audio_tags(text)

Every inline `[audio tag]` in `text`, in order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.audit_expressiveness(text)

Human-readable complaints about a script’s written-in performance.

Returns an empty list when the script sits in the target band. This is the
gate [`audit_platitudes()`](_autosummary/braidio.html.md#braidio.audit_platitudes) is not: platitudes catch recycled *phrases*,
this catches a script that will be read flatly however good the words are.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.audit_platitudes(text)

Return every [`Finding`](_autosummary/braidio.html.md#braidio.Finding) in `text`, in document order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](_autosummary/braidio.style.html.md#braidio.style.Finding)]

### braidio.bed_for_intensity(asset_path, intensity, \*\*overrides)

Build a [`MusicBed`](_autosummary/braidio.html.md#braidio.MusicBed) at the gain for a Format `music_bed` intensity.

Returns `None` for `"none"` (or an unknown intensity), so callers can do
`bed = bed_for_intensity(asset, fmt.music_bed)` and skip when falsy.

* **Return type:**
  [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.billable_chars(text)

Characters ElevenLabs bills for `text` (the whole submitted string).

ElevenLabs charges for everything sent — including `eleven_v3` audio tags
like `[excited]` — so this is just `len(text)`. A named function keeps the
billing definition in one place if it ever needs to change.

```pycon
>>> billable_chars("hello")
5
>>> billable_chars(None)
0
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### braidio.build_timeline(`*`, kinds, durations, placements=None, labels=None, source_spans=None, clip_edge_overlap_s=0.5, narration_crossfade_s=0.12, title='', settings=None, speakers=None, overlap=None, turns=None)

Assemble a [`TimelineBreakdown`](_autosummary/braidio.html.md#braidio.TimelineBreakdown) from per-beat render data (pure).

`kinds` are the aggregation labels (any string; `"clip"` is the only one
the layout treats specially — as an overlapping segment). `placements` is
the per-beat `"sequential"`/`"under"` used by the weave; offsets are
computed with the same [`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed) the renderer uses.

`speakers` (one voice id per beat, `None` for a clip/sting) and `overlap`
place a change of speaker as an interruption — pass what the render passed.

`turns` (one tuple per beat) carries each beat’s measured :class:

```
`
```

TurnSpan\`s.

`settings` is the optional render record ([`render_settings()`](_autosummary/braidio.html.md#braidio.render_settings)) — what
produced these durations. It stays optional so building a timeline by hand
(tests, a hand-cut episode, the captions/video doctests) needs nothing
extra; a real render always passes one.

* **Return type:**
  [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown)

### braidio.captions_for(script, timeline, `*`, max_chars=0)

The SRT document for `script` as laid out by `timeline`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.captions_from_cues(cues, `*`, max_chars=42, hold_s=0.6, gap_s=0.05)

An SRT document for cues timed from *measured* words (braidio#212).

Each cue’s text is wrapped to *lines* of at most `max_chars` (not to be
confused with [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script)’s `max_chars`, the longest
*cue*) and held
`hold_s` past its last word, never into the next cue (`gap_s` before it).
Cues timed by [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script) are speech-tight, so
unlike [`captions_for()`](_autosummary/braidio.html.md#braidio.captions_for) they get this hold.

```pycon
>>> print(captions_from_cues([Cue(0.0, 1.0, "Hi there."), Cue(1.2, 2.0, "Bye.")]))
1
00:00:00,000 --> 00:00:01,150
Hi there.

2
00:00:01,200 --> 00:00:02,600
Bye.
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.clean_ocr(text, `*`, collapse_whitespace=True)

Normalize OCR/PDF-extracted text for clean narration.

Expands ligatures, removes soft-hyphens (used at scan line-breaks), turns a
doubled hyphen `--` into an em-dash (so TTS phrases it as a pause), and
(by default) collapses runs of whitespace to single spaces.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.clip_plays_under(profile, rights, publishable=frozenset({'public-domain'}))

Whether a segment with `rights` plays as audio under `profile`.

The whole clip-routing rule, in one place: `PERSONAL` plays everything,
`PUBLISHED` plays only publishable rights. [`plan_production()`](_autosummary/braidio.html.md#braidio.plan_production) asks it
when it filters a script, and the graph’s episode transform re-asks it at
weave time to verify that the members it inherited still match the profile
the production now declares — one rule, asked twice, never copied.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### braidio.compose_narration(segments, config, `*`, out_path, api_key=None, work_dir='data/tts/compose')

Render `segments` under `config` → `out_path`.

Single-voice and multi-voice go through the same turn-based path (a single
voice is just a one-voice pool). Returns the `(voice, turn_text)`
assignment for reporting / provenance.

`api_key` is an optional per-request ElevenLabs key threaded to
[`braidio.multivoice.render_multivoice()`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.render_multivoice) (and thence every synthesized
turn); `None` (default) keeps the `$ELEVENLABS_API_KEY` fallback.

Note `config.segmentation_unit` is **not** read here: this function is
handed `segments` already cut, so the unit was chosen upstream (usually
[`braidio.script.narration_segments()`](_autosummary/braidio.script.html.md#braidio.script.narration_segments)). It is the
[`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production) path that cuts a beat itself, and
there the field is the switch that turns pacing on — see
[`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### braidio.config_path()

Where the user’s persisted defaults live (the file need not exist).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.content_violations(plan, forbidden, `*`, min_words=5)

Rights violations in a *published* plan (empty list = clean).

Fails if any planned beat plays non-publishable segment audio, or any
narration beat contains forbidden verbatim text.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.cues_for(script, timeline, `*`, max_chars=0)

Subtitle cues for `script` as laid out by `timeline`.

Beats are matched by index, so a timeline built from the same script lines up
even when some beats were dropped by a rights profile (a dropped beat simply
has no span and contributes no cue).

Cues never overlap. That matters because the weave *crossfades* consecutive
beats, so a beat’s `start` sits slightly before the previous beat’s end;
left alone that produces subtitles that fight each other. Each cue is clamped
to begin where the previous one finished.

* **Parameters:**
  * **script** – the [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) that was rendered.
  * **timeline** – the [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) from
    `render_production(..., return_timeline=True)`.
  * **max_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – if > 0, split sentences longer than this at whitespace, so no
    single cue overflows a player’s two lines. 0 leaves sentences whole.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Cue`](_autosummary/braidio.captions.html.md#braidio.captions.Cue)]
* **Returns:**
  Cues in playback order.

### braidio.cut_quote(audio_path, lines, quote, out_path, `*`, pad_pre_s=0.15, pad_post_s=0.35, fade_s=0.04, min_score=0.5, song_end_s=None)

Resolve `quote` → segment and cut it from `audio_path` (pad + fades).

Convenience combining [`find_segment()`](_autosummary/braidio.html.md#braidio.find_segment) + an ffmpeg cut. Returns the
resolved [`Segment`](_autosummary/braidio.html.md#braidio.Segment) (raises `LookupError` if unmatched). New code
should prefer a [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource) + [`braidio.weave.extract_padded()`](_autosummary/braidio.weave.html.md#braidio.weave.extract_padded).

* **Return type:**
  [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment)

### braidio.default_delivery(explicit=None)

Resolve the delivery to render with.

* **Parameters:**
  **explicit** ([`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – a [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery), or the name of one
  (see `braidio.delivery.DELIVERIES`). Wins over everything.
* **Return type:**
  [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)

### Examples

```pycon
>>> default_delivery(V3_PRESENTER) is V3_PRESENTER
True
>>> default_delivery("v3-narrator").name
'v3-narrator'
```

### braidio.default_voice_id(explicit=None)

Resolve the narration voice id, or `None` to let the caller decide.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.default_voice_settings()

The resolved delivery’s voice settings, as a fresh dict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### braidio.describe_asset_application(fmt, script, `*`, bed_asset=None, sting_asset=None)

Which of the supplied `bed_asset` / `sting_asset` this format will
actually render, and why not otherwise (braidio#43).

Pure and pre-render — safe to call before paying for anything. A key stays
`None` when its asset wasn’t supplied. `bed_asset`’s fate is fixed by
`fmt.music_bed` alone: `"none"` never renders a bed, and
[`render_format()`](_autosummary/braidio.html.md#braidio.render_format) refuses `bed_asset` there rather than spend on one
that would be dropped, so `bed_applied` is `False` only via that refusal
path, never in a result you got back from a successful render.
`sting_asset`’s fate additionally depends on `script`: a scene break’s
marker can override the format’s default, so a sting can still legitimately
go unused in one script and play in another under the same format — that
case is reported here, not refused.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### braidio.describe_defaults()

What is in force, and where each part came from.

Worth printing when a render does not sound the way somebody expected: the
commonest cause is a config file they forgot they wrote.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.duration_s(path)

The media duration in seconds, read with `ffprobe`.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.estimate_cost(source, `*`, model_id=None, dialogue_model_id=None, profile=None)

Estimate ElevenLabs spend for a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) or a raw string.

Free/local work (segment extraction, weaving) contributes nothing. The returned
[`CostRollup`](_autosummary/braidio.html.md#braidio.CostRollup) reports exact characters and an honest dollar sum (a lower
bound when some text is unpriced; see [`usd_per_1k_chars()`](_autosummary/braidio.html.md#braidio.usd_per_1k_chars)).

`model_id` is the model the narration will be voiced with (default
[`DEFAULT_MODEL_ID`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_MODEL_ID)) and `dialogue_model_id` the one
its dialogue beats are (default `DIALOGUE_MODEL_ID`,
what the default cast uses); each rate resolves like any other
([`usd_per_1k_chars()`](_autosummary/braidio.html.md#braidio.usd_per_1k_chars)), so a model with no confirmed rate of its own
gets the general rate, never another model’s. A script is priced through
[`braidio.plan_production()`](_autosummary/braidio.html.md#braidio.plan_production) under `profile` (a [`Profile`](_autosummary/braidio.html.md#braidio.Profile)
or its value, e.g. `"published"`; default [`DEFAULT_PROFILE`](_autosummary/braidio.rights.html.md#braidio.rights.DEFAULT_PROFILE),
which plays every beat), so the estimate is of what renders: under
`"published"` a dropped clip costs nothing and a `published_text` or
`published_substitute` is billed in its beat’s place. A beat of a type
the planner does not know raises `TypeError` (from `plan_production`)
rather than being skipped, so an estimate is never silently short.

```pycon
>>> from braidio import Script, Narration, SegmentBeat
>>> s = Script(title="x", id_slug="01", beats=[
...     Narration(text="a" * 500), SegmentBeat(reference="clip:1")])
>>> estimate_cost(s).characters  # only the narration counts; the clip is free
500
```

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

### braidio.extract_padded(asset_path, start_s, end_s, out_path, `*`, pre_roll_s=0.4, post_roll_s=0.3, fade_in_s=0.5, fade_out_s=0.8, min_len_s=2.2)

Extract `[start_s-pre_roll, end_s+post_roll]` with in/out fades.

The target words sit in the middle; the padded, faded head/tail are the
parts that overlap (tuck under) neighbouring narration in the weave.

Two guards keep **short** clips from sounding like they just swell in and
out (no steady body):

- the tail is extended so the clip is at least `min_len_s` long, giving the
  fade somewhere to breathe;
- the fades are **adaptive** — capped to a fraction of the clip so they never
  swallow it (a 1.5 s clip gets ~0.3 s fades, not 0.5 s + 0.8 s).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.find_segment(lines, quote, `*`, max_span=12, min_score=0.5, song_end_s=None)

Best contiguous run of timed lines matching `quote`, or `None`.

Scores every run `lines[i..j]` (up to `max_span` lines) by token F1
against the reference’s tokens and returns the highest-scoring run clearing
`min_score`. Handles single-line, sub-line, and multi-line references.

* **Return type:**
  [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.find_verbatim_text(text, forbidden, `*`, min_words=5)

Forbidden lines that appear (near-)verbatim in `text`.

A line counts as leaked if `text` shares a run of `min_words` consecutive
words with it (case-insensitive, word-level). Single words and short common
phrases don’t trip it — only substantial verbatim quoting.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.format_srt(cues)

Render `cues` as an SRT document.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.group_turns(segments, `*`, min_turn=1, max_turn=1, seed=0)

Group consecutive segments into *turns* of `min_turn..max_turn` segments.

A turn is what one voice speaks before the next takes over. Bigger turns =
each speaker talks longer (fewer switches). Each turn’s segments are joined
into one utterance so prosody is continuous within a speaker. Turn sizes are
seeded-random within the range.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.layout_starts(kinds, durs, `*`, clip_edge_overlap_s, narration_crossfade_s)

Start offset (s) of each part (all sequential). Thin wrapper over
`layout_placed()` — kept for callers that don’t use placement.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.load_timing(path)

Load a `{lines: [{index,start_s,end_s,text}]}` JSON into 

```
`
```

TimedLine\`s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimedLine`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLine)]

### braidio.narrate(text, out_path, `*`, api_key=None, voice_id=None, model_id='eleven_v3', voice_settings=None, output_format='mp3_44100_128', refresh=False, return_cache_status=False, language_code=None)

Synthesize `text` to `out_path` (mp3). Returns the path.

`language_code` (ISO 639-1, e.g. `"fr"`) tells the model which language
to read in ([`braidio.delivery.Delivery.language_code`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery.language_code)); `None` lets
it detect the language.

Caching is handled by `mixing.text_to_speech` (keyed on text+voice+model);
pass `refresh=True` to regenerate.

`api_key` is an optional per-request ElevenLabs key: when given it wins
over the environment; when `None` (default) resolution falls back to
`$ELEVENLABS_API_KEY` (unchanged behavior). This is what lets a caller
thread a per-user BYO key without touching the process environment.

`return_cache_status`: when `True`, return `(path, was_cached)` where
`was_cached` is `True` iff mixing served the audio from its on-disk cache
(no ElevenLabs call = $0 real spend). Lets the caller attribute real cost
(braidio#8). Default `False` keeps the `Path` return.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### braidio.narration_segments(script)

All narration (default text) of a script, as sentence-level segments.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.plan_production(script, profile, `*`, publishable_clip_rights=frozenset({'public-domain'}))

Filter `script` into the beats renderable under `profile`.

`profile` may be its value (`"published"`): it is coerced here, the one
door every render and estimate plans through, because the rules below
compare by identity and a string would plan half a published cut.

* **Return type:**
  [`RenderPlan`](_autosummary/braidio.rights.html.md#braidio.rights.RenderPlan)

### braidio.plan_trim(words, text, \*, duration_s, unscripted=(), normalize=<function tokens>)

Plan cutting the take `words` were timed on down to what `text` says.

`text` is the take’s text with words left out, in the same order. Punctuation and
capitals may change with them; a word may not (a symbol alone, “&”, is no word). When
a phrase was said twice and one is left out (“I went, I went home”), the earlier is
cut: a false start gives way to what was meant. `duration_s` is the take’s length,
and `unscripted` what else was heard in it
([`braidio.align.unscripted_words()`](_autosummary/braidio.align.html.md#braidio.align.unscripted_words)).

```pycon
>>> said = [TimedWord("Well,", 0.2, 0.5), TimedWord("nobody", 0.9, 1.3), TimedWord("came.", 1.4, 1.8)]
>>> trim = plan_trim(said, "Nobody came.", duration_s=2.0)
>>> trim.cuts, [(w.text, round(w.start_s, 3)) for w in trim.words]
(((0.0, 0.7),), [('Nobody', 0.2), ('came.', 0.7)])
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `text` says a word the take does not (in that order), or leaves none
      out; or a cut would fall beside a word that was never heard, whose times are
      only a guess.
* **Return type:**
  [`TextTrim`](_autosummary/braidio.take_trim.html.md#braidio.take_trim.TextTrim)

### braidio.platitude_rate(text, `*`, per=1000)

Flagged hits per `per` words (default 1000). 0.0 for empty text.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.prefetch(script, \*, source=None, voice=None, workers=8, retries=5, backoff_s=2.0, sleep=<built-in function sleep>, \*\*render_kwargs)

Warm the voice’s cache for `script` with `workers` concurrent requests.

`render_kwargs` are the arguments you will give the render
([`braidio.render_production()`](_autosummary/braidio.html.md#braidio.render_production): `config`, `delivery`, `cast`,
`profile`, `voice_id`…). The voice is the one the render will pick
(`voice=`, else `config.tts`). A failed request is retried `retries`
times with `backoff_s * attempt` seconds between tries, then reported.

* **Return type:**
  [`PrefetchReport`](_autosummary/braidio.html.md#braidio.PrefetchReport)

### braidio.render_format(fmt, script, `*`, source, out_path=None, profile=Profile.PERSONAL, bed_asset=None, sting_asset=None, \*\*overrides)

Render `script` under `fmt`’s defaults; `overrides` win over them.

Wires the format’s `cast` / `narration_voice` / `narration_delivery` /
`weave` / `structure` into [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production). Any
beat may still override voice/settings per-beat (e.g. a graver book-narrator
inside an otherwise lively presenter piece — pass `V2_NARRATOR.voice_settings`
on that `Narration` beat).

`bed_asset` (a path to an app-supplied instrumental) adds a music bed at the
gain implied by `fmt.music_bed`; pass `music_bed=MusicBed(...)` in
`overrides` for full control. A format whose `music_bed` is `"none"`
(e.g. `SONG_EXPLODER`) never renders a bed at all, so `bed_asset` there
raises `ValueError` *before* any rendering — the caller would otherwise pay
for a bed the format silently drops (braidio#43) — unless `overrides`
itself supplies `music_bed=`, which always wins and makes the refusal moot.
`sting_asset` (a path to an app-supplied short marker) is what a
`SceneBreak` plays under the format’s `structure`; pass
`structure=MusicStructure(...)` in `overrides` for full control. Unlike
the bed, a format’s `scene_marker` is only the *default* — an individual
`SceneBreak.marker` override can still play the sting even under a
`"none"` default — so a sting that ends up unused is not refused, only
reported (see [`describe_asset_application()`](_autosummary/braidio.html.md#braidio.describe_asset_application)).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.render_multivoice(segments, pool, `*`, out_path, api_key=None, work_dir='data/tts/multivoice', seed=7, min_turn=2, max_turn=4, avoid_immediate_repeat=True, model_id='eleven_multilingual_v2', base_settings=None, speed_base=1.0, speed_jitter=0.04, crossfade_s=0.1, gap_s=0.0, target_lufs=-16.0, narrate_fn=None)

Render `segments` cycling `pool` → `out_path`.

Segments are first grouped into *turns* of `min_turn..max_turn` segments
(bigger = each voice talks longer). One voice per turn, no immediate repeat,
with a jittered speed even within a speaker. `gap_s` inserts silence
between turns (0 = none). Returns `[(voice, turn_text), …]` for reporting.

`api_key` is an optional per-request ElevenLabs key threaded to every
[`braidio.tts.narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate) call; `None` (default) keeps the
`$ELEVENLABS_API_KEY` fallback. `narrate_fn` is the per-turn
synthesizer (default: the ElevenLabs voice, [`braidio.tts.voice_for()`](_autosummary/braidio.tts.html.md#braidio.tts.voice_for),
so replacing `braidio.narrate` reaches this path too, braidio#199).

#### NOTE
overlapping/interrupting speakers and clip ducking are separate,
upcoming parameters (tracked as issues) — this renders turns sequentially.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### braidio.render_production(script, `*`, source, api_key=None, speak=None, config=None, profile=Profile.PERSONAL, rights=None, delivery=None, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), out_path=None, voice_id=None, crossfade_s=0.12, normalize=True, music_bed=None, structure=None, end_fade_s=0.35, end_silence_s=0.7, return_timeline=False, sound_design=None, voice=None, tts_dir='data/tts', clips_dir='data/clips', episodes_dir='data/episodes')

Render `script` under `profile` → a single audio file. Returns the path.

With `return_timeline=True` returns `(path, TimelineBreakdown)` instead —
the render records what it spent time on (per-beat kind, source interval,
duration, and offset) rather than leaving it to be reconstructed afterward,
plus, in `TimelineBreakdown.settings`, the settings that produced those
timings (see [`braidio.timeline.render_settings()`](_autosummary/braidio.timeline.html.md#braidio.timeline.render_settings)). Recording them is
what keeps a render reproducible: the pacing knobs below mean one script has
many possible cuts, so a persisted breakdown has to say which one it is.

Segment beats are resolved through `source` (a [`SegmentSource`](_autosummary/braidio.html.md#braidio.SegmentSource)).
When `config` has `clip_edge_overlap_s > 0`, a clip is `placement="under"`,
or a `music_bed` is given, the parts are woven on a timeline; otherwise they
are concatenated. `rights` (if given) sets which segment rights are
publishable. `music_bed` lays an instrumental underscore under the whole
production (see [`braidio.music.MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed)).

`structure` (a [`braidio.structure.MusicStructure`](_autosummary/braidio.structure.html.md#braidio.structure.MusicStructure)) is how the
production marks its structure with music: a scene-break beat plays its
`sting` (or a pause when there is none / the break is marked `"none"`),
and a spotlit segment beat drops the bed out for its duration. `None`
uses the inert defaults — no sting asset, no clip spotlit by default — so a
script without scene breaks or spotlight flags renders exactly as before.

**Pacing inside a narration beat** is a `config` choice. By default
(`WeaveConfig.segmentation_unit == "beat"`) a beat is one TTS call — one
prosodic arc, no silence anywhere in it. Set a smaller
`segmentation_unit` and the beat is cut into turns of
`min_turn..max_turn` units, each synthesized separately with a jittered
`speed_base ± speed_jitter` (where the model has a speed knob) and
followed by `gap_turn_s` scaled to how strongly the boundary closes —
see [`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing). Those four knobs do **nothing** here at the
default unit, which is the historical behavior kept byte-identical.

`api_key` is an optional per-request ElevenLabs key threaded to every
synthesized beat — both narration ([`braidio.tts.narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)) and dialogue
([`braidio.conversation.render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue)). When `None` (default) each
synthesizer falls back to `$ELEVENLABS_API_KEY` (unchanged behavior); an
explicit key lets a caller (e.g. a per-user BYO-key request) override the
environment without mutating it. Segment beats never call ElevenLabs, so the
key does not touch them.

`speak` swaps the voice backend (a [`braidio.tts.Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak), e.g. a local
model through `voxy`): every narration beat and turn is spoken through it,
and a dialogue beat is spoken turn by turn (only ElevenLabs has the one-pass
Text-to-Dialogue path). Formats, pacing and weaving are unchanged. It is
handed the voice ids this render resolves (the format’s, the cast’s), so
pass `voice_id=` / `cast=` in its vocabulary, or map them inside it.
`None` (default) is the ElevenLabs path, exactly as before, unless
`config.tts` names a registered backend ([`braidio.tts.register_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts)),
which is how the graph path selects one too; an explicit `speak` wins.
`voice` (a [`braidio.tts.VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend)) wins over both: a whole strategy,
for a backend with its own cache or its own one-pass dialogue
(braidio#199).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`object`](https://docs.python.org/3/builtins/functions.html#object)]

### braidio.render_settings(`*`, config, crossfade_s, clip_edge_overlap_s, target_lufs, duck_db, delivery=None, profile=None, normalize=True, tts='elevenlabs')

The record of *how* a production was rendered, as plain JSON types.

Why it exists: since braidio#63 the pacing knobs are real, so two renders of
one script can differ by minutes — and until this, nothing on disk said which
settings produced which file. This is the cheap, no-graph answer: the
renderer hands it to the [`TimelineBreakdown`](_autosummary/braidio.html.md#braidio.TimelineBreakdown) it already returns, so a
consumer that persists the breakdown persists the settings with it.

The whole resolved [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) goes in under
`"weave"` rather than a hand-picked subset — adding a knob then keeps the
record correct for free, where a curated list would quietly drift.
`"resolved"` carries the values the render *actually used*, which are not
always the config’s: a caller may pass no config at all (`"weave"` is then
`None`, and the pacing knobs were never consulted — each beat was one TTS
call), the concat path resolves its crossfade from either the config or the
`crossfade_s` argument, and `normalize` is a render argument rather than
a weave choice.

```pycon
>>> from braidio.delivery import V2_TUNED
>>> from braidio.weave_config import WeaveConfig
>>> rec = render_settings(
...     config=WeaveConfig(segmentation_unit="sentence", gap_turn_s=0.28),
...     crossfade_s=0.12, clip_edge_overlap_s=0.5,
...     target_lufs=-16.0, duck_db=-15.0,
...     delivery=V2_TUNED, profile="published",
... )
>>> rec["weave"]["gap_turn_s"], rec["resolved"]["paces_narration"]
(0.28, True)
>>> rec["delivery"]["model_id"], rec["profile"]
('eleven_multilingual_v2', 'published')
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### braidio.resolve_voice_id(voice_id=None)

Voice id from arg → `VOICE_ENV_VAR` env → default.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.rights_are_publishable(rights, publishable=frozenset({'public-domain'}))

The publishable test at the level of a bare `rights` string.

The graph records rights on nodes, not on `SegmentBeat`s, so the check
has to be askable without a beat in hand — but it must stay the *same*
check. [`segment_is_publishable()`](_autosummary/braidio.html.md#braidio.segment_is_publishable) is this function with a beat
unwrapped, never a parallel rule.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### braidio.script_from_markdown(md, `*`, voice=None, title=None, id_slug=None, gaps=mappingproxy({'title': 0.0, 'heading': 1.3, 'para': 0.35, 'list_item': 0.2, 'quote': 0.5, 'footnote': 1.0}), respell=None, footnotes='end', footnote_lead_in='A footnote.', images='drop')

Turn a markdown document into a [`Script`](_autosummary/braidio.html.md#braidio.Script) of narration beats.

One beat per paragraph, heading, list item or quote paragraph.
`Narration.style` carries the kind (`title`/`heading`/`para`/
`list_item`/`quote`/`footnote`), so the timeline reports headings and
footnotes separately, and `lead_gap_s` comes from `gaps[kind]` (a partial
`gaps` is merged over `DEFAULT_GAPS`).

- Front matter `title`/`subtitle` become a title beat (`title=` and the
  first heading, as plain text, are the fallbacks for the script’s name).
- `images`: `"drop"` (default) or `"caption"` (read the alt text inline).
- `footnotes`: `"end"` (default; each read after the body, in reference
  order, behind `footnote_lead_in`) or `"drop"`. Markers are always removed.
- `respell` maps text as written to text as spoken (`{"BDUF": "B-DUF"}`),
  applied to the beats only; the source markdown is untouched.
- Links keep their text; URLs are never read (autolinks and bare URLs are
  dropped); emphasis and code markers are stripped; HTML, code blocks, tables
  and rules are not read; entities are decoded.

Needs `markdown-it-py` + `mdit-py-plugins` (`braidio[markdown]`).

* **Return type:**
  [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script)

### braidio.segment_is_publishable(beat, publishable=frozenset({'public-domain'}))

Whether `beat`’s audio may play in the published cut.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### braidio.skills_dir()

Path to the agent skills that ship with braidio.

They install with the package, so an agent host can be pointed at them
without cloning the repo:

```default
ln -s "$(python -c 'import braidio; print(braidio.skills_dir())')/braidio" \
      ~/.claude/skills/braidio
```

### braidio.split_segments(text)

Split narration into sentence-level segments (markup removed).

Splits on sentence-final `.?!` (not the `…` used for in-thought pacing),
so connected clauses stay with one speaker.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.strip_markup(text)

`text` with its markup replaced by spaces.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.strip_speaker_labels(text)

Remove a leading speaker-label prefix (e.g. `"Chris: "`) if present.

Only strips a single leading `Word:` / `Host:` style label so it isn’t
read aloud; leaves colons that are part of the sentence untouched.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.time_words(text, words, \*, duration_s, normalize=<function tokens>, min_matched=0.5)

Time every word of the authored `text` on the audio `words` were heard in.

`words` and `normalize` are as in [`align_script()`](_autosummary/braidio.html.md#braidio.align_script); `duration_s` is the
audio’s length. The words are those of `authored_words()`; they come in order,
never overlap, and stay inside the audio. A word is what stands between spaces, so a
language written without them is not timed word by word.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> for w in time_words("[softly] I did — ask!", heard, duration_s=1.0):
...     print(w.text, w.start_s, w.end_s, w.measured)
I 0.1 0.2 True
did — 0.2 0.6 False
ask! 0.6 0.9 True
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no words in `text` or none heard; heard words out of order, ending
      well before they start, or well outside the audio; or fewer than
      `min_matched` of the authored words were heard (0 to 1; likely the wrong
      audio).
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](_autosummary/braidio.align.html.md#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### braidio.tts_cost_usd(text, `*`, model_id=None)

Estimated USD to synthesize `text`; `0.0` for empty, `None` if unpriced.

Empty text is genuinely free (`0.0`) regardless of the rate; non-empty text
is `None` only when [`usd_per_1k_chars()`](_autosummary/braidio.html.md#braidio.usd_per_1k_chars) is unpriced.

```pycon
>>> tts_cost_usd("")
0.0
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.unscripted_words(text, words, \*, duration_s, normalize=<function tokens>)

What was heard between the words of `text` and is not in it: an “um”, an ad-lib.

The arguments are those of [`time_words()`](_autosummary/braidio.html.md#braidio.time_words), whose words these fall between. A pause
with one of these in it is no pause, so a cut has to know of them. A word heard *in
place of* a scripted one (“nineteen” for “19”) is that word, not one of these.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2}, {"text": "um", "start": 0.3, "end": 0.5},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> [w.text for w in unscripted_words("I ask", heard, duration_s=1)]
['um']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](_autosummary/braidio.align.html.md#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### braidio.untagged_differences(before, after)

Where `after` differs from `before` by more than `[audio tags]`.

Compares narration beat by beat (whitespace-insensitive, added tags ignored;
a bracket token already in `before` must survive). A different narration
count is reported as one mismatch at the first unmatched index; a different
count of non-narration beats as one mismatch at index `-1`. Empty list ⇒
tagging changed nothing but tags.

```pycon
>>> a = Script("t", "t", [Narration("Hello there.")])
>>> b = Script("t", "t", [Narration("[warmly] Hello there.")])
>>> untagged_differences(a, b)
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TagMismatch`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.TagMismatch)]

### braidio.usd_per_1k_chars(model_id=None)

Resolved USD-per-1000-characters rate (most specific source first).

Resolution: a confirmed per-model rate in `MODEL_USD_PER_1K_CHARS` →
the env override `RATE_ENV_VAR` → `DEFAULT_USD_PER_1K_CHARS`.
Returns `None` (*unpriced*, not free) when the env override is explicitly
disabled (one of `_UNPRICED_SENTINELS`) or is not a finite, non-negative
number — a bad rate must never silently become a dishonest negative/NaN spend.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.user_config()

The user’s persisted defaults, or `{}`.

A missing file is normal. A malformed one warns *once* per path and is then
treated as absent.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### braidio.weave_timeline(items, out_path, `*`, clip_edge_overlap_s=0.5, narration_crossfade_s=0.12, target_lufs=-16.0, true_peak=-1.0, sample_rate=44100, bed=None, overlap=None, voice_out_path=None, bed_out_path=None)

Place items on a timeline and mix. Clips overlap neighbours by
`clip_edge_overlap_s` (their faded edges tuck under narration); narration
parts butt-join with a small crossfade. Returns `out_path`.

`bed` (a [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed)) lays an instrumental underscore
under the whole production: it’s rendered to cover the timeline, attenuated,
and mixed in posted by `bed.lead_in_s`. Items marked `spotlight` open a
gap in it (the bed is rendered as the regions around them — see
[`braidio.music.bed_regions()`](_autosummary/braidio.music.html.md#braidio.music.bed_regions)); with none marked the bed is the single
whole-span file. Falls back to a plain concat feel when
`clip_edge_overlap_s == 0` and there’s nothing to overlay.

`overlap` (a `TurnOverlap`, e.g. `WeaveConfig.turn_overlap()`)
lays a change of speaker as an interruption and, with `duck_db`, lowers
the outgoing voice’s talked-over tail (see `layout_placed()`).

The mix is mastered with one measured gain to `target_lufs` (LUFS) and a
true-peak limit at `true_peak` (dBTP), so it keeps its own dynamics: a
quiet passage stays quiet relative to its loud neighbours.

With a `bed`, two stems of the same layout can be written in the same call
(braidio#227), each sample-aligned with `out` from time 0:
`voice_out_path` gets the mix without the bed, mastered like `out` (what
a sound designer should listen to: a bed in the “voice” reads as speech to
an aligner), and `bed_out_path` gets the bed alone, at the level it has
against that voice stem (the voice stem’s mastering gain applied; without a
voice stem, the bed as it is in the mix before mastering), so
`lay_bed(voice_stem, bed_stem)` gives the mix’s balance back. Without a bed
neither is written: `out` already is the voice. A bed stem is written
lossless (FLAC); a bed that peaks above full scale at that level is clipped
there, where the mix’s limiter would have held it.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### Modules

| [`align`](_autosummary/braidio.align.html.md#module-braidio.align)                       | Time an authored script on narration braidio did not render (braidio#212).                                 |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| [`captions`](_autosummary/braidio.captions.html.md#module-braidio.captions)                 | Subtitles for a rendered production, built from the script it was rendered from.                           |
| [`commentary_rules`](_autosummary/braidio.commentary_rules.html.md#module-braidio.commentary_rules) | The rules a commentary production's spend runs by: one copy, two surfaces.                                 |
| [`compose`](_autosummary/braidio.compose.html.md#module-braidio.compose)                   | Config-driven narration composition (#20) — the reusable entrypoint.                                       |
| [`conversation`](_autosummary/braidio.conversation.html.md#module-braidio.conversation)         | Conversational register: render an exchange as people *talking to each other*.                             |
| [`cost`](_autosummary/braidio.cost.html.md#module-braidio.cost)                         | Cost model for braidio's paid operations (ElevenLabs TTS).                                                 |
| [`defaults`](_autosummary/braidio.defaults.html.md#module-braidio.defaults)                 | User-overridable, persisted defaults for how braidio renders a voice.                                      |
| [`delivery`](_autosummary/braidio.delivery.html.md#module-braidio.delivery)                 | Narration *delivery* presets — model + voice settings (issue #10, expressiveness).                         |
| [`dialogue_lines`](_autosummary/braidio.dialogue_lines.html.md#module-braidio.dialogue_lines)     | Addressable dialogue lines (braidio#145): one take, every turn re-voiceable.                               |
| [`filenames`](_autosummary/braidio.filenames.html.md#module-braidio.filenames)               | Names that become file names: the one rule for what a plain name is.                                       |
| [`formats`](_autosummary/braidio.formats.html.md#module-braidio.formats)                   | Ready-made **format templates** — high-quality presets under standard names.                               |
| [`jsonio`](_autosummary/braidio.jsonio.html.md#module-braidio.jsonio)                     | JSON (de)serialization helpers for braidio's wire surfaces (MCP tools, genre ops).                         |
| [`kinds`](_autosummary/braidio.kinds.html.md#module-braidio.kinds)                       | Production kinds braidio defines.                                                                          |
| [`leveling`](_autosummary/braidio.leveling.html.md#module-braidio.leveling)                 | Level one spoken part to a loudness target with a single measured gain.                                    |
| [`markdown_script`](_autosummary/braidio.markdown_script.html.md#module-braidio.markdown_script)   | Markdown → narration beats, for reading a written document aloud.                                          |
| [`media_input`](_autosummary/braidio.media_input.html.md#module-braidio.media_input)           | How braidio hands a media file to ffmpeg or ffprobe: as sound or video, nothing else.                      |
| [`multivoice`](_autosummary/braidio.multivoice.html.md#module-braidio.multivoice)             | Multi-voice narration: cycle a pool of voices across segments (issue #10).                                 |
| [`music`](_autosummary/braidio.music.html.md#module-braidio.music)                       | Music bed — an instrumental underscore laid under the whole production, ducked.                            |
| [`pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing)                     | Intra-beat narration pacing — how one narration beat becomes spoken *turns*.                               |
| [`relevance`](_autosummary/braidio.relevance.html.md#module-braidio.relevance)               | How well a still relates to the words spoken over it — the scorer seam.                                    |
| [`render`](_autosummary/braidio.render.html.md#module-braidio.render)                     | Render a [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) into an audio file. |
| [`rights`](_autosummary/braidio.rights.html.md#module-braidio.rights)                     | Render profiles: enforce personal-vs-published rights as data.                                             |
| [`script`](_autosummary/braidio.script.html.md#module-braidio.script)                     | Composition model — the ordered beats a render walks.                                                      |
| [`sound_design`](_autosummary/braidio.sound_design.html.md#module-braidio.sound_design)         | Sound design for a rendered production: foley chooses and places the effects (braidio#161).                |
| [`sources`](_autosummary/braidio.sources.html.md#module-braidio.sources)                   | Segment sources: resolve a *reference* to a cuttable `[start, end]` window.                                |
| [`structure`](_autosummary/braidio.structure.html.md#module-braidio.structure)               | Structural music — stings at scene breaks, fade-to-spotlight on exhibits.                                  |
| [`style`](_autosummary/braidio.style.html.md#module-braidio.style)                       | Style audit — flag the recycled rhetorical tics in commentary text.                                        |
| [`take_trim`](_autosummary/braidio.take_trim.html.md#module-braidio.take_trim)               | Trim by text: which words leave a take, and where its audio is cut (braidio#86).                           |
| [`testing`](_autosummary/braidio.testing.html.md#module-braidio.testing)                   | Test helpers for hosts that build on braidio, importable without pytest (braidio#229).                     |
| [`textprep`](_autosummary/braidio.textprep.html.md#module-braidio.textprep)                 | Text preparation for scripts — clean OCR'd source, tidy authored lines.                                    |
| [`timeline`](_autosummary/braidio.timeline.html.md#module-braidio.timeline)                 | Timeline breakdown — what a production spends its time on, and in what order.                              |
| [`tts`](_autosummary/braidio.tts.html.md#module-braidio.tts)                           | ElevenLabs narration synthesis.                                                                            |
| [`video`](_autosummary/braidio.video.html.md#module-braidio.video)                       | Turn a rendered production into a Ken Burns film over still images.                                        |
| [`voice_library`](_autosummary/braidio.voice_library.html.md#module-braidio.voice_library)       | Voice-pool sourcing and curation from the ElevenLabs shared Voice Library.                                 |
| [`weave`](_autosummary/braidio.weave.html.md#module-braidio.weave)                       | Weave narration + audio clips on a timeline (#21) — the reusable mix engine.                               |
| [`weave_config`](_autosummary/braidio.weave_config.html.md#module-braidio.weave_config)         | WeaveConfig — every editing choice for weaving narration + segments (#20).                                 |
| [`wire_limits`](_autosummary/braidio.wire_limits.html.md#module-braidio.wire_limits)           | Constants the MCP tools and the genre ops both enforce: one definition each.                               |


# _autosummary/braidio.align.html.md

# braidio.align

Time an authored script on narration braidio did not render (braidio#212).

[`captions_for()`](_autosummary/braidio.captions.html.md#braidio.captions.captions_for) and [`plan_spans()`](_autosummary/braidio.video.html.md#braidio.video.plan_spans) both
need the [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) of braidio’s *own* render.
Narration made elsewhere has none: a long script voiced track by track through
another TTS, or a recording somebody made by hand. This module builds that
timeline from the audio’s **measured word times** (any word-level transcript of
it: ElevenLabs Scribe, Whisper, a forced aligner), while the words that appear in
a caption stay the **authored** ones. Only the *times* are measured; a recogniser
that heard “mate” for «Matte.» never reaches a subtitle.

The entry point for a whole script is [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script); [`time_words()`](_autosummary/braidio.align.html.md#braidio.align.time_words) times
one text word by word (one take of one beat):

```default
alignment = align_script(script_or_text, words)
alignment.timeline          # plugs into braidio.video.plan_spans
captions_from_cues(alignment.cues)   # the SRT
```

Free, offline and pure; the word alignment is `mixing.transcript`’s
(stdlib only), imported when a script is aligned.

Seams (keyword-only, each defaulting to the strongest built-in):

- `normalize`: how a text is reduced to comparable tokens (default: lowercase,
  accents folded, letters and digits of any alphabet).
- `unit`: what a timeline beat is, one per `"paragraph"` or one per `"beat"`.
- `max_chars`: the longest caption *cue* before it is cut at whitespace (the
  SRT’s line width is [`captions_from_cues()`](_autosummary/braidio.captions.html.md#braidio.captions.captions_from_cues)’s own
  `max_chars`).

A dialogue beat is timed as its turns’ text, one unit per turn; the speaker labels
are not spoken, so they appear in no cue (unlike [`cues_for()`](_autosummary/braidio.captions.html.md#braidio.captions.cues_for)).

The word alignment (authored tokens against timed words) is the fleet’s shared one,
`mixing.transcript.align_words` (braidio#250); this module keeps the chunk
ownership and where a chunk nothing matched is placed.

### Examples

```pycon
>>> words = [
...     {"text": "Hello", "start": 0.5, "end": 0.9},
...     {"text": "there.", "start": 0.9, "end": 1.4},
...     {"text": "Goodbye", "start": 3.0, "end": 3.4},
... ]
>>> a = align_script("Hello there.\n\nGoodbye.", words, duration_s=4.0)
>>> [(c.text, c.start_s, c.end_s) for c in a.cues]
[('Hello there.', 0.5, 1.4), ('Goodbye.', 3.0, 3.4)]
>>> [(b.start, b.duration) for b in a.timeline.beats]
[(0.0, 3.0), (3.0, 1.0)]
>>> a.unmatched, a.matched, a.total
((), 3, 3)
```

### Functions

| [`align_script`](_autosummary/braidio.align.html.md#braidio.align.align_script)(script_or_text, words, \*[, ...])   | Align the authored `script_or_text` to the measured `words` of its audio.        |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`authored_words`](_autosummary/braidio.align.html.md#braidio.align.authored_words)(text, \*[, normalize])            | The words of an authored `text` as they are timed, each with its punctuation.    |
| [`time_words`](_autosummary/braidio.align.html.md#braidio.align.time_words)(text, words, \*, duration_s[, ...])   | Time every word of the authored `text` on the audio `words` were heard in.       |
| [`tokens`](_autosummary/braidio.align.html.md#braidio.align.tokens)(text)                                     | Comparable tokens of `text`: lowercase, accents folded, letters and digits.      |
| [`unscripted_words`](_autosummary/braidio.align.html.md#braidio.align.unscripted_words)(text, words, \*, duration_s)    | What was heard between the words of `text` and is not in it: an "um", an ad-lib. |

### Classes

| [`Alignment`](_autosummary/braidio.align.html.md#braidio.align.Alignment)(timeline, cues, unmatched, ...)   | What [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script) measured.   |
|----------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`TimedWord`](_autosummary/braidio.align.html.md#braidio.align.TimedWord)(text, start_s, end_s[, measured]) | One authored word and where it is spoken in its audio, in seconds.               |

### *class* braidio.align.Alignment(timeline, cues, unmatched, matched, total)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script) measured.

`timeline`: one sequential beat per unit, contiguous from 0 to the end of
the audio (a beat is its text plus the silence after it, the first also
holds the lead-in), so `plan_spans` and `captions` take it as they take a
render’s. `cues`: caption cues carrying the authored text at measured
times, never overlapping. `unmatched`: the chunks no heard word matched,
whose times were interpolated. `matched` / `total`: authored tokens a
heard word matched, over all of them: gate on `matched / total` before
trusting the times of audio you are unsure belongs to this text.

### *class* braidio.align.TimedWord(text, start_s, end_s, measured=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One authored word and where it is spoken in its audio, in seconds.

`measured` is `False` when the recogniser heard nothing that matches the word:
its times are then spread between its neighbours’, good enough to place a picture
and not to cut on.

### braidio.align.align_script(script_or_text, words, \*, duration_s=None, unit='paragraph', max_chars=84, normalize=<function tokens>, title='')

Align the authored `script_or_text` to the measured `words` of its audio.

* **Parameters:**
  * **script_or_text** ([`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – a [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) (its narration and
    dialogue beats; segment beats are other audio and are skipped) or
    plain text, paragraphs separated by a blank line. `[tags]` and
    `<break/>` markup is not spoken and is dropped.
  * **words** ([`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]) – `{"text" (or "word"), "start", "end"}` mappings in playback
    order, times in seconds on the audio’s own clock. Entries whose
    `type` is `spacing` / `audio_event` are ignored. For audio
    made in several tracks, offset each track’s words and concatenate.
  * **duration_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – length of the audio; the last beat runs to it. Default: the
    end of the last cue.
  * **unit** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"paragraph"` (a timeline beat per paragraph) or `"beat"` (one
    per script beat; for plain text, the whole text).
  * **max_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – longest caption cue, cut at whitespace.
  * **normalize** ([`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – text to comparable tokens, see [`tokens()`](_autosummary/braidio.align.html.md#braidio.align.tokens).
  * **title** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the timeline’s title.
* **Return type:**
  [`Alignment`](_autosummary/braidio.align.html.md#braidio.align.Alignment)
* **Returns:**
  An [`Alignment`](_autosummary/braidio.align.html.md#braidio.align.Alignment).
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `unit` unknown; no text or no usable words; `words` out
      of order (an un-offset track) or running well past `duration_s`; or no
      authored word matched a heard one (wrong audio, or `normalize`
      drops everything).

### braidio.align.authored_words(text, \*, normalize=<function tokens>)

The words of an authored `text` as they are timed, each with its punctuation.

`[tags]` and `<break/>` markup is not spoken, so it is no word, and a mark standing
alone (”—”) stays with the word before it (the first word, when it opens the text).

```pycon
>>> authored_words("[softly] — I did — ask!")
['— I', 'did —', 'ask!']
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `text` has no word to speak.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.align.time_words(text, words, \*, duration_s, normalize=<function tokens>, min_matched=0.5)

Time every word of the authored `text` on the audio `words` were heard in.

`words` and `normalize` are as in [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script); `duration_s` is the
audio’s length. The words are those of [`authored_words()`](_autosummary/braidio.align.html.md#braidio.align.authored_words); they come in order,
never overlap, and stay inside the audio. A word is what stands between spaces, so a
language written without them is not timed word by word.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> for w in time_words("[softly] I did — ask!", heard, duration_s=1.0):
...     print(w.text, w.start_s, w.end_s, w.measured)
I 0.1 0.2 True
did — 0.2 0.6 False
ask! 0.6 0.9 True
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – no words in `text` or none heard; heard words out of order, ending
      well before they start, or well outside the audio; or fewer than
      `min_matched` of the authored words were heard (0 to 1; likely the wrong
      audio).
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](_autosummary/braidio.align.html.md#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### braidio.align.tokens(text)

Comparable tokens of `text`: lowercase, accents folded, letters and digits.

```pycon
>>> tokens("Été, déjà-vu 2!")
['ete', 'deja', 'vu', '2']
>>> tokens("Привет, мир")
['привет', 'мир']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.align.unscripted_words(text, words, \*, duration_s, normalize=<function tokens>)

What was heard between the words of `text` and is not in it: an “um”, an ad-lib.

The arguments are those of [`time_words()`](_autosummary/braidio.align.html.md#braidio.align.time_words), whose words these fall between. A pause
with one of these in it is no pause, so a cut has to know of them. A word heard *in
place of* a scripted one (“nineteen” for “19”) is that word, not one of these.

```pycon
>>> heard = [{"text": "I", "start": 0.1, "end": 0.2}, {"text": "um", "start": 0.3, "end": 0.5},
...          {"text": "ask", "start": 0.6, "end": 0.9}]
>>> [w.text for w in unscripted_words("I ask", heard, duration_s=1)]
['um']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`TimedWord`](_autosummary/braidio.align.html.md#braidio.align.TimedWord), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]


# _autosummary/braidio.captions.html.md

# braidio.captions

Subtitles for a rendered production, built from the script it was rendered from.

A braidio render is one of the rare cases where the caption track needs no speech
recognition: the narration text is *authored*, and
[`render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production) will hand back a
[`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) saying exactly when each beat plays.
Transcribing the mix back into text would pay an ASR pass to recover something
that was never lost – and do it worse (a measured pass on braidio’s own output
turned “purse sets up hurts” into “Perse sets up herts”).

So [`captions_for()`](_autosummary/braidio.captions.html.md#braidio.captions.captions_for) joins the two: beat text from the `Script`, beat timing
from the `TimelineBreakdown`. Narration and dialogue beats are split into
sentence-sized cues timed *within* their beat in proportion to length; a
`SegmentBeat` becomes one cue carrying its reference, marked as lyric/quote.

Pure and dependency-free – part of the functional core, importable with nothing
installed beyond braidio itself.

### Examples

```pycon
>>> from braidio.script import Narration, Script
>>> from braidio.timeline import build_timeline
>>> script = Script(title="t", id_slug="01", beats=[Narration("One. Two.")])
>>> tl = build_timeline(kinds=["narration"], durations=[4.0])
>>> print(captions_for(script, tl))
1
00:00:00,000 --> 00:00:02,000
One.

2
00:00:02,000 --> 00:00:04,000
Two.
```

### Functions

| [`captions_for`](_autosummary/braidio.captions.html.md#braidio.captions.captions_for)(script, timeline, \*[, max_chars])   | The SRT document for `script` as laid out by `timeline`.            |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------|
| [`captions_from_cues`](_autosummary/braidio.captions.html.md#braidio.captions.captions_from_cues)(cues, \*[, max_chars, ...])    | An SRT document for cues timed from *measured* words (braidio#212). |
| [`cues_for`](_autosummary/braidio.captions.html.md#braidio.captions.cues_for)(script, timeline, \*[, max_chars])       | Subtitle cues for `script` as laid out by `timeline`.               |
| [`format_srt`](_autosummary/braidio.captions.html.md#braidio.captions.format_srt)(cues)                                  | Render `cues` as an SRT document.                                   |

### Classes

| [`Cue`](_autosummary/braidio.captions.html.md#braidio.captions.Cue)(start_s, end_s, text)   | One subtitle: `[start_s, end_s)` and the text shown.   |
|------------------------------------------------------------------------------|--------------------------------------------------------|

### *class* braidio.captions.Cue(start_s, end_s, text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One subtitle: `[start_s, end_s)` and the text shown.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`).

### braidio.captions.captions_for(script, timeline, `*`, max_chars=0)

The SRT document for `script` as laid out by `timeline`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.captions.captions_from_cues(cues, `*`, max_chars=42, hold_s=0.6, gap_s=0.05)

An SRT document for cues timed from *measured* words (braidio#212).

Each cue’s text is wrapped to *lines* of at most `max_chars` (not to be
confused with [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script)’s `max_chars`, the longest
*cue*) and held
`hold_s` past its last word, never into the next cue (`gap_s` before it).
Cues timed by [`align_script()`](_autosummary/braidio.align.html.md#braidio.align.align_script) are speech-tight, so
unlike [`captions_for()`](_autosummary/braidio.captions.html.md#braidio.captions.captions_for) they get this hold.

```pycon
>>> print(captions_from_cues([Cue(0.0, 1.0, "Hi there."), Cue(1.2, 2.0, "Bye.")]))
1
00:00:00,000 --> 00:00:01,150
Hi there.

2
00:00:01,200 --> 00:00:02,600
Bye.
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.captions.cues_for(script, timeline, `*`, max_chars=0)

Subtitle cues for `script` as laid out by `timeline`.

Beats are matched by index, so a timeline built from the same script lines up
even when some beats were dropped by a rights profile (a dropped beat simply
has no span and contributes no cue).

Cues never overlap. That matters because the weave *crossfades* consecutive
beats, so a beat’s `start` sits slightly before the previous beat’s end;
left alone that produces subtitles that fight each other. Each cue is clamped
to begin where the previous one finished.

* **Parameters:**
  * **script** – the [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) that was rendered.
  * **timeline** – the [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) from
    `render_production(..., return_timeline=True)`.
  * **max_chars** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – if > 0, split sentences longer than this at whitespace, so no
    single cue overflows a player’s two lines. 0 leaves sentences whole.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Cue`](_autosummary/braidio.captions.html.md#braidio.captions.Cue)]
* **Returns:**
  Cues in playback order.

### braidio.captions.format_srt(cues)

Render `cues` as an SRT document.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.commentary_rules.html.md

# braidio.commentary_rules

The rules a commentary production’s spend runs by: one copy, two surfaces.

Two surfaces drive the same production: the MCP connector’s `braidio_*` tools
(`braidio.mcp.tools`) and the `commentary_weave` genre ops
(`braidio.genre_ops`, which a browser host serves). Both price a script, validate
a sound-design cap, voice a weave with a model and meter a failed run’s partial spend by
the same rules, so the rules live here (braidio#268) and each surface only translates
[`Refused`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.Refused) into its own error (`ToolError` / `CommentaryOpRefused`).

Import-safe: it needs neither `fastmcp` nor `nw` (the free `estimate_cost` tool
runs without the nw layer), and braidio’s core is imported lazily in the functions.
A refusal’s text is what both surfaces show a caller, so a tool pins it in its tests.

### Module Attributes

| [`COST_NOTE`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.COST_NOTE)   | What the two spend figures of a weave mean, for whoever reads the result.   |
|--------------------------------------------------------------|-----------------------------------------------------------------------------|

### Functions

| [`delivery_for`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.delivery_for)(name)                               | The [`braidio.Delivery`](_autosummary/braidio.html.md#braidio.Delivery) a delivery/register preset `name` resolves to.       |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`delivery_ignored_reason`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.delivery_ignored_reason)(model_id, delivery, \*)  | Why a `delivery` was not applied: said by the weave result and by the quote, one wording.                                                   |
| [`format_for`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.format_for)(format_id)                            | The [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format) for `format_id` (`None` = none).                         |
| [`graph_config`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.graph_config)(project, fmt, \*[, delivery, warn]) | The weave config the GRAPH voices `project` with (a bare one when it has none).                                                             |
| [`graph_models`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.graph_models)(project, fmt)                       | The models the GRAPH voices with: the project's weave config, the format's cast.                                                            |
| [`price_beats`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.price_beats)(scr, profile, \*, model_id, ...)     | The estimate of the beats that WILL render under `profile` (a rate estimate).                                                               |
| [`profile_for`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.profile_for)(profile)                             | The [`Profile`](_autosummary/braidio.rights.html.md#braidio.rights.Profile) for `profile`, or a refusal naming the choices.         |
| [`render_models`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.render_models)(fmt[, delivery])                   | `(narration model_id, dialogue model_id)` a one-shot render voices with.                                                                    |
| [`run_sound_design`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.run_sound_design)(project, design, \*, cap)       | Design the project's sound; a failure carries the spend bound for the ledger.                                                               |
| [`sound_design_for`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.sound_design_for)(\*, cap, allow_generate, ...)   | The [`SoundDesign`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign) a capped call asks for.                   |
| [`sound_design_result`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.sound_design_result)(receipt, design, \*, cap)    | The surface-independent result of a sound design.                                                                                           |
| [`spend_cap`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.spend_cap)(max_usd)                               | `max_usd` as a finite positive float within `MAX_DESIGN_USD` (mandatory).                                                                   |
| [`weave_estimate_model`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.weave_estimate_model)(project, fmt, delivery, \*) | `(narration model_id, delivery_ignored_reason or None)` a weave of `project` bills at, so a quote prices what the weave will (braidio#276). |
| [`weave_spend`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.weave_spend)(receipt)                             | What a weave actually synthesized, for the spend ledger (braidio#159).                                                                      |

### Exceptions

| [`Refused`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.Refused)   | A rule declined an argument; the message names the choices.   |
|------------------------------------------------------------|---------------------------------------------------------------|

### braidio.commentary_rules.COST_NOTE *= 'cost_usd estimates synthesizing the whole script; cost_usd_actual is what this run synthesized (0 when every take was reused)'*

What the two spend figures of a weave mean, for whoever reads the result.

### *exception* braidio.commentary_rules.Refused

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A rule declined an argument; the message names the choices.

### braidio.commentary_rules.delivery_for(name)

The [`braidio.Delivery`](_autosummary/braidio.html.md#braidio.Delivery) a delivery/register preset `name` resolves to.

### braidio.commentary_rules.delivery_ignored_reason(model_id, delivery, `*`, delivery_applies=True)

Why a `delivery` was not applied: said by the weave result and by the quote,
one wording. A weave that takes no delivery says that, not “already voiced”.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.commentary_rules.format_for(format_id)

The [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format) for `format_id` (`None` = none).

### braidio.commentary_rules.graph_config(project, fmt, `*`, delivery=None, warn=True)

The weave config the GRAPH voices `project` with (a bare one when it has none).

A project already voiced keeps its narration model and ignores a later `delivery`.

### braidio.commentary_rules.graph_models(project, fmt)

The models the GRAPH voices with: the project’s weave config, the format’s cast.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.price_beats(scr, profile, `*`, model_id, dialogue_model_id)

The estimate of the beats that WILL render under `profile` (a rate estimate).

[`braidio.cost.price_plan()`](_autosummary/braidio.cost.html.md#braidio.cost.price_plan) over [`braidio.plan_production()`](_autosummary/braidio.html.md#braidio.plan_production) (the SSOT for the
rights projection: under `"published"` dropped clips cost nothing and synthesized
substitutes are billed), at the models the render submits. Characters are exact.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.commentary_rules.profile_for(profile)

The [`Profile`](_autosummary/braidio.rights.html.md#braidio.rights.Profile) for `profile`, or a refusal naming the choices.

### braidio.commentary_rules.render_models(fmt, delivery=None)

`(narration model_id, dialogue model_id)` a one-shot render voices with.

The named `delivery` when given (it wins over the format’s), else the format’s
narration delivery, else [`DEFAULT_DELIVERY`](_autosummary/braidio.wire_limits.html.md#braidio.wire_limits.DEFAULT_DELIVERY); the format’s
cast, else `DEFAULT_CAST`. Stated once, so `estimate_cost` prices exactly what
`render_format` / `render_production` will submit (braidio#175).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.run_sound_design(project, design, `*`, cap)

Design the project’s sound; a failure carries the spend bound for the ledger.

`ValueError` (no episode yet, a bad knob) and a missing foley are [`Refused`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.Refused)
(before any spend). Any other failure is re-raised with its receipt’s unknown spend
raised to `cap`: foley may have spent, and the cap is the bound to record.

### braidio.commentary_rules.sound_design_for(`*`, cap, allow_generate, max_events)

The [`SoundDesign`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign) a capped call asks for.

### braidio.commentary_rules.sound_design_result(receipt, design, `*`, cap)

The surface-independent result of a sound design.

foley’s spend is a bound, not a reading: when the receipt cannot price it, the ledger
records the cap (`cost_usd`) as the upper bound, never `0.0`; a priced run
reports `cost_usd_actual` too. Any failure building it carries the bound.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.commentary_rules.spend_cap(max_usd)

`max_usd` as a finite positive float within `MAX_DESIGN_USD` (mandatory).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.commentary_rules.weave_estimate_model(project, fmt, delivery, `*`, delivery_applies=True)

`(narration model_id, delivery_ignored_reason or None)` a weave of `project`
bills at, so a quote prices what the weave will (braidio#276).

A project already voiced keeps the model it was first voiced with
([`graph_config()`](_autosummary/braidio.commentary_rules.html.md#braidio.commentary_rules.graph_config)), and a weave that takes no `delivery` never applies one
(`delivery_applies=False`): either way a `delivery` that names another model
is reported as ignored, not priced.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### braidio.commentary_rules.weave_spend(receipt)

What a weave actually synthesized, for the spend ledger (braidio#159).

`cost_usd_actual` is what *this* run synthesized (`0.0` on a re-run that reused
every render), `None` when some stage could not be priced, so a ledger falls back
to the estimate rather than recording an unknown spend as free. A run that fails
part-way reports nothing here: its partial spend is on the exception
(`exc.weave_receipt`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/braidio.compose.html.md

# braidio.compose

Config-driven narration composition (#20) — the reusable entrypoint.

Turn a list of narration segments + a `WeaveConfig` into audio. Dispatches
single-voice and multi-voice uniformly (single = a pool of one), reading *every*
knob from the config. This is the seed of the reusable weave engine (#18/#19):
it has no Hamilton-specifics — it takes plain text segments and a config.

Clip weaving (padded extraction + ducking) is composed separately (#21); this
module renders the narration track.

### Functions

| [`compose_narration`](_autosummary/braidio.compose.html.md#braidio.compose.compose_narration)(segments, config, \*, out_path)   | Render `segments` under `config` → `out_path`.   |
|------------------------------------------------------------------------------------------------------|--------------------------------------------------|

### braidio.compose.compose_narration(segments, config, `*`, out_path, api_key=None, work_dir='data/tts/compose')

Render `segments` under `config` → `out_path`.

Single-voice and multi-voice go through the same turn-based path (a single
voice is just a one-voice pool). Returns the `(voice, turn_text)`
assignment for reporting / provenance.

`api_key` is an optional per-request ElevenLabs key threaded to
[`braidio.multivoice.render_multivoice()`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.render_multivoice) (and thence every synthesized
turn); `None` (default) keeps the `$ELEVENLABS_API_KEY` fallback.

Note `config.segmentation_unit` is **not** read here: this function is
handed `segments` already cut, so the unit was chosen upstream (usually
[`braidio.script.narration_segments()`](_autosummary/braidio.script.html.md#braidio.script.narration_segments)). It is the
[`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production) path that cuts a beat itself, and
there the field is the switch that turns pacing on — see
[`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]


# _autosummary/braidio.conversation.html.md

# braidio.conversation

Conversational register: render an exchange as people *talking to each other*.

The second delivery register beside narration (braidio#1). A
[`ConversationCast`](_autosummary/braidio.conversation.html.md#braidio.conversation.ConversationCast) maps role labels (`"A"`/`"B"`) to contrasting
**conversational** ElevenLabs voices. [`render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue) synthesizes the
whole exchange in **one pass** via [`braidio.tts.text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue) (eleven_v3)
so prosody is conditioned across turns — the key to not sounding narrated.
[`render_turns_sequential()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_turns_sequential) is the per-line baseline (each turn synthesized
alone, then concatenated) used for A/B comparison.

Casting note: use conversational-labelled voices, not narrator voices; loosen
settings so v3 audio tags fire. The scripted exchange itself must carry the
disfluency (backchannels, interruptions, fragments) — the model won’t invent it.

### Functions

| [`concat_with_gaps`](_autosummary/braidio.conversation.html.md#braidio.conversation.concat_with_gaps)(parts, out, \*, gap_s[, ...])   | Concatenate audio parts with `gap_s` seconds of silence between them.                               |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| [`render_dialogue`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue)(turns[, cast, api_key, ...])     | One-pass render of `turns` (`[(role, text), …]`) via Text-to-Dialogue.                              |
| [`render_turns_sequential`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_turns_sequential)(turns[, cast, ...])      | Per-line baseline: synthesize each turn alone (its role's voice) and concatenate with `gap_s` gaps. |

### Classes

| [`ConversationCast`](_autosummary/braidio.conversation.html.md#braidio.conversation.ConversationCast)([roles, model_id, settings])   | Role → voice mapping + model/settings for a conversational exchange.   |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|

### *class* braidio.conversation.ConversationCast(roles=<factory>, model_id='eleven_v3', settings=<factory>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Role → voice mapping + model/settings for a conversational exchange.

Default cast: **Jessica** (playful/bright, F) + **Chris** (charming/
down-to-earth, M) — snappier than the “relaxed” voices. `stability=0.45`
is the research sweet spot for a lively but coherent read (never 1.0/Robust,
which mutes v3 tags; ~0.1 is too unstable). See braidio#1 + the pacing doc.

### braidio.conversation.concat_with_gaps(parts, out, `*`, gap_s, sample_rate=44100)

Concatenate audio parts with `gap_s` seconds of silence between them.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.conversation.render_dialogue(turns, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), `*`, api_key=None, out_path, output_format='mp3_44100_128', seed=None, cache=True, refresh=False, tighten_gaps_s=0.6, return_cache_status=False)

One-pass render of `turns` (`[(role, text), …]`) via Text-to-Dialogue.

Cached by default (see [`braidio.tts.text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue)): an unchanged
exchange renders instantly on re-run. `refresh=True` re-rolls the take.

`api_key` is an optional per-request ElevenLabs key threaded to
[`braidio.tts.text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue); `None` (default) keeps the
`$ELEVENLABS_API_KEY` fallback.

`tighten_gaps_s` (>0) applies the “R-tight” pass: ffmpeg trims only the
over-long dead gaps (silences ≥ this many seconds) that make v3 dialogue
feel draggy, while leaving natural short pauses. Set 0 to keep the raw take.

`return_cache_status`: when `True`, return `(path, was_cached)` where
`was_cached` is `True` iff the take came from the on-disk cache (no
ElevenLabs call = $0 real spend) — what lets the graph path attribute real
cost (braidio#8). Default `False` keeps the `Path` return.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### braidio.conversation.render_turns_sequential(turns, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), `*`, api_key=None, out_path, work_dir='data/tts/conversation', voice_settings=None, gap_s=0.25, narrate_fn=None)

Per-line baseline: synthesize each turn alone (its role’s voice) and
concatenate with `gap_s` gaps. Prosody is NOT shared across turns — this is
what tends to sound like alternating monologues (the thing to beat).

`api_key` is threaded to [`braidio.tts.narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate); `None` (default)
keeps the `$ELEVENLABS_API_KEY` fallback. `narrate_fn` is the per-turn
synthesizer (default: the ElevenLabs voice, [`braidio.tts.voice_for()`](_autosummary/braidio.tts.html.md#braidio.tts.voice_for),
so replacing `braidio.narrate` reaches it, braidio#199): a renderer given another
TTS backend ([`braidio.tts.narrator_from_speak()`](_autosummary/braidio.tts.html.md#braidio.tts.narrator_from_speak)) renders dialogue here,
since only ElevenLabs has the one-pass path.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)


# _autosummary/braidio.cost.html.md

# braidio.cost

Cost model for braidio’s paid operations (ElevenLabs TTS).

braidio’s only spend is ElevenLabs synthesis — [`braidio.narrate()`](_autosummary/braidio.html.md#braidio.narrate) /
`braidio.text_to_dialogue()` and the renderers built on them — billed by
ElevenLabs **per character** of submitted text. Everything else (ffmpeg
extraction, weaving, loudness normalization) is local and free.

This module turns text into a USD figure so renders can attribute a cost onto
`lacing.Artifact.cost_usd` and a free [`estimate_cost()`](_autosummary/braidio.cost.html.md#braidio.cost.estimate_cost) can preview a whole
[`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) before any synthesis is paid for.

**The figure is an ESTIMATE**, priced at a configurable per-1000-character rate
(env [`RATE_ENV_VAR`](_autosummary/braidio.cost.html.md#braidio.cost.RATE_ENV_VAR), the per-model [`MODEL_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.MODEL_USD_PER_1K_CHARS) table, or
[`DEFAULT_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.DEFAULT_USD_PER_1K_CHARS)). It equals what ElevenLabs bills for a *live*
synthesis at that rate — not the provider’s exact invoice. braidio does not yet
see the lower-level `mixing` on-disk cache, so a render served from that cache
still reports its rate estimate rather than `$0` (a safe over-estimate for a
spend ledger; see reeleehq/braidio#8 to make it exact).

This differs from `falaw` (which has no default rate and returns `None`
whenever a real price is unknown): braidio deliberately supplies a *default* so a
ledger has a number out of the box — while still returning `None` (*unpriced*,
never a fake `0.0` for real text) when the rate is explicitly disabled or
invalid. Characters are always counted exactly, so a dollar figure can be
recomputed if the rate changes.

### Module Attributes

| [`RATE_ENV_VAR`](_autosummary/braidio.cost.html.md#braidio.cost.RATE_ENV_VAR)             | Env var overriding the USD-per-1000-characters rate (global default for models not in [`MODEL_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.MODEL_USD_PER_1K_CHARS)).   |
|---------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DEFAULT_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.DEFAULT_USD_PER_1K_CHARS) | Default USD per 1000 characters when nothing else is configured.                                                                                                  |
| [`MODEL_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.MODEL_USD_PER_1K_CHARS)   | Confirmed per-model rate overrides (USD per 1000 chars).                                                                                                          |

### Functions

| [`backend_cost_usd`](_autosummary/braidio.cost.html.md#braidio.cost.backend_cost_usd)(text, \*, tts[, model_id])   | Estimated USD for `text` on the voice backend that speaks it.                                                                                                               |
|------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`billable_chars`](_autosummary/braidio.cost.html.md#braidio.cost.billable_chars)(text)                          | Characters ElevenLabs bills for `text` (the whole submitted string).                                                                                                        |
| [`chars_cost_usd`](_autosummary/braidio.cost.html.md#braidio.cost.chars_cost_usd)(chars, \*, tts[, model_id])    | [`backend_cost_usd()`](_autosummary/braidio.cost.html.md#braidio.cost.backend_cost_usd) for a character count, when the text is not at hand (a render skeleton records the count, braidio#281). |
| [`estimate_cost`](_autosummary/braidio.cost.html.md#braidio.cost.estimate_cost)(source, \*[, model_id, ...])    | Estimate ElevenLabs spend for a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) or a raw string.                                             |
| [`price_plan`](_autosummary/braidio.cost.html.md#braidio.cost.price_plan)(plan, \*[, model_id, ...])         | The estimated spend of a [`RenderPlan`](_autosummary/braidio.rights.html.md#braidio.rights.RenderPlan) — the one pricer.                                            |
| [`tts_cost_usd`](_autosummary/braidio.cost.html.md#braidio.cost.tts_cost_usd)(text, \*[, model_id])            | Estimated USD to synthesize `text`; `0.0` for empty, `None` if unpriced.                                                                                                    |
| [`usd_per_1k_chars`](_autosummary/braidio.cost.html.md#braidio.cost.usd_per_1k_chars)([model_id])                  | Resolved USD-per-1000-characters rate (most specific source first).                                                                                                         |

### Classes

| [`CostLine`](_autosummary/braidio.cost.html.md#braidio.cost.CostLine)(label, kind, characters, usd, model_id)   | One billable line of an estimate (a narration beat or a dialogue beat).     |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)(characters, usd, unpriced[, lines])     | A production's estimated TTS spend, exact on characters, honest on dollars. |

### *class* braidio.cost.CostLine(label, kind, characters, usd, model_id)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One billable line of an estimate (a narration beat or a dialogue beat).

Named to echo `falaw.CostLine` (a line within a rollup) rather than
`falaw.CostEstimate` (which means a per-call price spec) — so the vocabulary
is consistent across the federation.

### *class* braidio.cost.CostRollup(characters, usd, unpriced, lines=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A production’s estimated TTS spend, exact on characters, honest on dollars.

`usd` is the sum of the *priced* lines; `unpriced` is `True` when some
billable text had no configured rate (so `usd` is a lower bound). No billable
lines (e.g. an all-segment script) gives `characters=0, usd=0.0,
unpriced=False`. Named `CostRollup` to match `falaw.CostRollup`.

#### *classmethod* from_lines(lines)

The rollup of `lines`: exact characters, honest dollars.

`usd` sums the priced lines; billable text with no rate makes it a
lower bound (`unpriced`), and only when nothing at all is priced does
it become `None`. No billable text is a genuine `0.0`.

```pycon
>>> CostRollup.from_lines([]).usd
0.0
```

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

#### *property* summary *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

One-line human summary (handy for a CLI/MCP preview).

### braidio.cost.DEFAULT_USD_PER_1K_CHARS *: [float](https://docs.python.org/3/builtins/functions.html#float)* *= 0.3*

Default USD per 1000 characters when nothing else is configured. Approximate:
ElevenLabs bills per credit and the $/credit depends on your plan, so set
[`RATE_ENV_VAR`](_autosummary/braidio.cost.html.md#braidio.cost.RATE_ENV_VAR) to your plan’s real rate. Kept slightly conservative so a
budget over- rather than under-estimates spend.

### braidio.cost.MODEL_USD_PER_1K_CHARS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= {}*

Confirmed per-model rate overrides (USD per 1000 chars). A model listed here
is priced at its own rate — winning over the env override and the default —
because a confirmed price is more accurate than a global guess. Empty until
ElevenLabs per-model rates are confirmed (e.g. `eleven_v3` dialogue vs
`eleven_multilingual_v2`).

### braidio.cost.RATE_ENV_VAR *= 'BRAIDIO_TTS_USD_PER_1K_CHARS'*

Env var overriding the USD-per-1000-characters rate (global default for models
not in [`MODEL_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.MODEL_USD_PER_1K_CHARS)). Set it to your ElevenLabs plan’s real
rate for exact ledgers; set it to `none` to mark spend as *unpriced*.

### braidio.cost.backend_cost_usd(text, `*`, tts, model_id=None)

Estimated USD for `text` on the voice backend that speaks it.

`tts=None` is ElevenLabs ([`tts_cost_usd()`](_autosummary/braidio.cost.html.md#braidio.cost.tts_cost_usd)); a registered backend
([`braidio.tts.register_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts)) prices at its own rate. A name that is
not registered (a runner serving cached renders need not register it)
is unpriced, `None`, never an error and never `0.0`.

```pycon
>>> backend_cost_usd("", tts="anything")
0.0
>>> backend_cost_usd("hi", tts="not-registered") is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.cost.billable_chars(text)

Characters ElevenLabs bills for `text` (the whole submitted string).

ElevenLabs charges for everything sent — including `eleven_v3` audio tags
like `[excited]` — so this is just `len(text)`. A named function keeps the
billing definition in one place if it ever needs to change.

```pycon
>>> billable_chars("hello")
5
>>> billable_chars(None)
0
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### braidio.cost.chars_cost_usd(chars, `*`, tts, model_id=None)

[`backend_cost_usd()`](_autosummary/braidio.cost.html.md#braidio.cost.backend_cost_usd) for a character count, when the text is not at hand
(a render skeleton records the count, braidio#281).

```pycon
>>> chars_cost_usd(0, tts="not-registered")
0.0
>>> chars_cost_usd(5, tts=None) == tts_cost_usd("hello")
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.cost.estimate_cost(source, `*`, model_id=None, dialogue_model_id=None, profile=None)

Estimate ElevenLabs spend for a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) or a raw string.

Free/local work (segment extraction, weaving) contributes nothing. The returned
[`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup) reports exact characters and an honest dollar sum (a lower
bound when some text is unpriced; see [`usd_per_1k_chars()`](_autosummary/braidio.cost.html.md#braidio.cost.usd_per_1k_chars)).

`model_id` is the model the narration will be voiced with (default
[`DEFAULT_MODEL_ID`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_MODEL_ID)) and `dialogue_model_id` the one
its dialogue beats are (default `DIALOGUE_MODEL_ID`,
what the default cast uses); each rate resolves like any other
([`usd_per_1k_chars()`](_autosummary/braidio.cost.html.md#braidio.cost.usd_per_1k_chars)), so a model with no confirmed rate of its own
gets the general rate, never another model’s. A script is priced through
[`braidio.plan_production()`](_autosummary/braidio.html.md#braidio.plan_production) under `profile` (a [`Profile`](_autosummary/braidio.html.md#braidio.Profile)
or its value, e.g. `"published"`; default [`DEFAULT_PROFILE`](_autosummary/braidio.rights.html.md#braidio.rights.DEFAULT_PROFILE),
which plays every beat), so the estimate is of what renders: under
`"published"` a dropped clip costs nothing and a `published_text` or
`published_substitute` is billed in its beat’s place. A beat of a type
the planner does not know raises `TypeError` (from `plan_production`)
rather than being skipped, so an estimate is never silently short.

```pycon
>>> from braidio import Script, Narration, SegmentBeat
>>> s = Script(title="x", id_slug="01", beats=[
...     Narration(text="a" * 500), SegmentBeat(reference="clip:1")])
>>> estimate_cost(s).characters  # only the narration counts; the clip is free
500
```

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

### braidio.cost.price_plan(plan, `*`, model_id=None, dialogue_model_id=None, script=None)

The estimated spend of a [`RenderPlan`](_autosummary/braidio.rights.html.md#braidio.rights.RenderPlan) — the one pricer.

[`estimate_cost()`](_autosummary/braidio.cost.html.md#braidio.cost.estimate_cost) and every render’s spend report are this function
over [`braidio.plan_production()`](_autosummary/braidio.html.md#braidio.plan_production)’s output, each with the models it
renders with. Narration is priced at `model_id` and dialogue at
`dialogue_model_id` (`None` = [`DEFAULT_MODEL_ID`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_MODEL_ID) /
`DIALOGUE_MODEL_ID`, resolved at call time); clips and scene breaks are
local work, free, and contribute no line. Pricing the plan rather than the
raw script is what makes a `published` cut honest: dropped clips cost
nothing and synthesized substitutes are billed. `script` (the one
planned) only lends a dialogue line its label.

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

### braidio.cost.tts_cost_usd(text, `*`, model_id=None)

Estimated USD to synthesize `text`; `0.0` for empty, `None` if unpriced.

Empty text is genuinely free (`0.0`) regardless of the rate; non-empty text
is `None` only when [`usd_per_1k_chars()`](_autosummary/braidio.cost.html.md#braidio.cost.usd_per_1k_chars) is unpriced.

```pycon
>>> tts_cost_usd("")
0.0
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.cost.usd_per_1k_chars(model_id=None)

Resolved USD-per-1000-characters rate (most specific source first).

Resolution: a confirmed per-model rate in [`MODEL_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.MODEL_USD_PER_1K_CHARS) →
the env override [`RATE_ENV_VAR`](_autosummary/braidio.cost.html.md#braidio.cost.RATE_ENV_VAR) → [`DEFAULT_USD_PER_1K_CHARS`](_autosummary/braidio.cost.html.md#braidio.cost.DEFAULT_USD_PER_1K_CHARS).
Returns `None` (*unpriced*, not free) when the env override is explicitly
disabled (one of `_UNPRICED_SENTINELS`) or is not a finite, non-negative
number — a bad rate must never silently become a dishonest negative/NaN spend.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]


# _autosummary/braidio.defaults.html.md

# braidio.defaults

User-overridable, persisted defaults for how braidio renders a voice.

**Why this module exists.** The package default used to be
`eleven_multilingual_v2`, a model that cannot render inline `[audio tags]`
*at all*. Since tag density is the main lever on whether a read sounds alive
(measured: plain text 70.8 Hz of pitch range, densely tagged 124.4 Hz, while
`stability` across its whole range moves it only 85 -> 72 Hz), the old default
capped every production at the flat end before an author had written a word. One
listener’s verdict on such a render was “somniferous”.

So the package default is now the expressive one. But a default nobody can
change is just a different imposition, hence the resolution order:

> explicit argument  >  environment variable  >  user config file  >  package default

The config file is JSON at `$BRAIDIO_CONFIG`, else
`$XDG_CONFIG_HOME/braidio/config.json`, else `~/.config/braidio/config.json`:

```json
{
  "delivery": "v3-presenter",
  "voice_id": "iP95p4xoKVk53GoZ742B",
  "voice_settings": {"stability": 0.0, "use_speaker_boost": true}
}
```

Every key is optional; what you leave out keeps the package default. Nothing
here touches the network, and a malformed file is reported once and then ignored
rather than taking a render down with it.

### Module Attributes

| [`PACKAGE_DEFAULT_DELIVERY`](_autosummary/braidio.defaults.html.md#braidio.defaults.PACKAGE_DEFAULT_DELIVERY)   | What braidio uses when nothing else says otherwise.   |
|-----------------------------------------------------------------------------|-------------------------------------------------------|

### Functions

| [`config_path`](_autosummary/braidio.defaults.html.md#braidio.defaults.config_path)()                | Where the user's persisted defaults live (the file need not exist).   |
|-------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`user_config`](_autosummary/braidio.defaults.html.md#braidio.defaults.user_config)()                | The user's persisted defaults, or `{}`.                               |
| [`default_delivery`](_autosummary/braidio.defaults.html.md#braidio.defaults.default_delivery)([explicit]) | Resolve the delivery to render with.                                  |
| [`default_voice_id`](_autosummary/braidio.defaults.html.md#braidio.defaults.default_voice_id)([explicit]) | Resolve the narration voice id, or `None` to let the caller decide.   |
| [`default_voice_settings`](_autosummary/braidio.defaults.html.md#braidio.defaults.default_voice_settings)()     | The resolved delivery's voice settings, as a fresh dict.              |
| [`describe_defaults`](_autosummary/braidio.defaults.html.md#braidio.defaults.describe_defaults)()          | What is in force, and where each part came from.                      |

### braidio.defaults.PACKAGE_DEFAULT_DELIVERY *: [Delivery](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)* *= Delivery(name='v3-presenter', model_id='eleven_v3', voice_settings={'stability': 0.0, 'use_speaker_boost': True}, supports_audio_tags=True, supports_speed=False, note='Host/presenter commentary on v3 -- the expressive end. The narration-spine default (solo_explainer). Colour comes from tag density in the script; this setting just gets out of its way.', language_code=None)*

What braidio uses when nothing else says otherwise. `eleven_v3` so inline
`[audio tags]` fire, at the expressive end of `stability`.

### braidio.defaults.config_path()

Where the user’s persisted defaults live (the file need not exist).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.defaults.default_delivery(explicit=None)

Resolve the delivery to render with.

* **Parameters:**
  **explicit** ([`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – a [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery), or the name of one
  (see `braidio.delivery.DELIVERIES`). Wins over everything.
* **Return type:**
  [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)

### Examples

```pycon
>>> default_delivery(V3_PRESENTER) is V3_PRESENTER
True
>>> default_delivery("v3-narrator").name
'v3-narrator'
```

### braidio.defaults.default_voice_id(explicit=None)

Resolve the narration voice id, or `None` to let the caller decide.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.defaults.default_voice_settings()

The resolved delivery’s voice settings, as a fresh dict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### braidio.defaults.describe_defaults()

What is in force, and where each part came from.

Worth printing when a render does not sound the way somebody expected: the
commonest cause is a config file they forgot they wrote.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.defaults.user_config()

The user’s persisted defaults, or `{}`.

A missing file is normal. A malformed one warns *once* per path and is then
treated as absent.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]


# _autosummary/braidio.delivery.html.md

# braidio.delivery

Narration *delivery* presets — model + voice settings (issue #10, expressiveness).

A [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery) bundles the ElevenLabs `model_id` and `voice_settings`
that shape how expressive vs flat a narration reads. The renderer takes one so
we can A/B the same script under different deliveries and pick what has the most
relief without editing the script.

Presets here are a starting point tuned from `docs/research/expressive-tts-
narration.md`; refine as we learn what sounds best. The key monotony levers:
lower `stability` and raise `style` add variation (at some cost in
consistency); `eleven_v3` adds inline audio tags for real expressive control.

### Module Attributes

| [`SPEEDLESS_MODELS`](_autosummary/braidio.delivery.html.md#braidio.delivery.SPEEDLESS_MODELS)   | Models that ignore `voice_settings["speed"]` (eleven v3 and v4 have no speed control: "Style and Speed sliders are not available" on v4).   |
|---------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`as_delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.as_delivery)(delivery)          | `delivery` as a [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery): one passes through, a name is looked up in `DELIVERIES`.   |
|---------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| [`model_supports_speed`](_autosummary/braidio.delivery.html.md#braidio.delivery.model_supports_speed)(model_id) | Whether `model_id` honors `voice_settings["speed"]`.                                                                                  |

### Classes

| [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)(name, model_id[, voice_settings, ...])   | A named narration delivery: which model + voice settings to synthesize with.   |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|

### *class* braidio.delivery.Delivery(name, model_id, voice_settings=dict(), supports_audio_tags=False, supports_speed=True, note='', language_code=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named narration delivery: which model + voice settings to synthesize with.

#### language_code *: [str](https://docs.python.org/3/builtins/stdtypes.html#str) | [None](https://docs.python.org/3/builtins/constants.html#None)* *= None*

ISO 639-1 language the model is told to read in (`"fr"`, `"en"`), or
`None` to let it detect the language. Passed to ElevenLabs as
`language_code`, which also enforces that language’s text normalisation
(numbers, dates). Set it with `dataclasses.replace(V4_PRESENTER,
language_code="fr")`.

#### supports_speed *: [bool](https://docs.python.org/3/builtins/functions.html#bool)* *= True*

Whether the model honors `voice_settings["speed"]`. **False for eleven
v3**, which has no speed control at all (“Speed is not available for the
Eleven v3 model”), so sending one there is undefined. The paced narration
path ([`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing)) reads this: on a speedless model it plans no
speed and varies tempo through real inter-turn silence, punctuation and
audio tags instead.

### braidio.delivery.SPEEDLESS_MODELS *= frozenset({'eleven_v3', 'eleven_v4', 'eleven_v4_turbo'})*

Models that ignore `voice_settings["speed"]` (eleven v3 and v4 have no speed
control: “Style and Speed sliders are not available” on v4).

### braidio.delivery.as_delivery(delivery)

`delivery` as a [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery): one passes through, a name is looked
up in `DELIVERIES`. Strict: an unknown name raises `ValueError`
naming the known ones, anything else `TypeError`. (The env and user
config defaults are read leniently by [`braidio.defaults.default_delivery()`](_autosummary/braidio.defaults.html.md#braidio.defaults.default_delivery);
an explicit argument never is: a silent fallback would voice, and bill, a
whole production with a delivery nobody asked for.)

```pycon
>>> as_delivery("v3-narrator").model_id
'eleven_v3'
>>> as_delivery("v9")
Traceback (most recent call last):
    ...
ValueError: unknown delivery 'v9'; use one of [...]
```

* **Return type:**
  [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)

### braidio.delivery.model_supports_speed(model_id)

Whether `model_id` honors `voice_settings["speed"]`.

```pycon
>>> model_supports_speed("eleven_v3"), model_supports_speed("eleven_multilingual_v2")
(False, True)
>>> model_supports_speed("eleven_v4")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/braidio.dialogue_lines.html.md

# braidio.dialogue_lines

Addressable dialogue lines (braidio#145): one take, every turn re-voiceable.

[`render_dialogue_lines()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.render_dialogue_lines) is [`braidio.conversation.render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue)’s
one Text-to-Dialogue pass, timed: it returns a [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake) whose
[`DialogueLine`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueLine)s say where each turn sits in the take.
[`rerender_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line) re-synthesizes ONE turn and splices it in, leaving every
other line’s audio (and its cross-turn prosody) untouched and unbilled.
[`line_cost()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.line_cost) quotes a line before it is rendered.

Three choices keep a take editable many times over:

- **A lossless master.** Beside the deliverable (`take.path`, in the take’s
  `output_format`) sits a FLAC master (`take.master`). Splices operate on
  the master; the deliverable is re-encoded from it after each edit. So an
  unedited line is always ONE lossy generation from the master, however many
  edits came before, instead of one more generation per edit.
- **Content-checked takes.** A take records the master’s SHA-256. A take whose
  master has since changed (another edit wrote over it in place) is refused
  with [`StaleTakeError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.StaleTakeError), before any spend, rather than cut at offsets
  that no longer describe the file.
- **Cuts in the pauses, with fades.** A re-rendered line replaces the take from
  the middle of the pause before it to the middle of the pause after it (the
  file’s edges for the first and last line), and brings the same amount of its
  own lead-in and decay along, so neither the old line’s tail nor the new
  line’s is lost. Each join gets mixing’s join fade, out and in.

### Module Attributes

| [`MASTER_SUFFIX`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.MASTER_SUFFIX)   | `take.mp3` -> `take.mp3.master.flac`.   |
|------------------------------------------------------------------|-----------------------------------------|

### Functions

| [`line_cost`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.line_cost)(take, index, \*[, text])                 | What re-rendering line `index` (as `text`, default its own) would cost.                                                        |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`render_dialogue_lines`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.render_dialogue_lines)(turns[, cast, ...])          | [`render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue), as addressable lines. |
| [`rerender_line`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line)(take, index, \*[, text, ...])        | Re-voice line `index` of `take` and splice it in; the others stay.                                                             |
| [`synthesize_line`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.synthesize_line)(voice_id, text, \*, model_id, ...) | The default [`LineSynthesizer`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.LineSynthesizer): a single-input timed Text-to-Dialogue call.      |

### Classes

| [`DialogueLine`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueLine)(index, role, text, offset_s, ...)   | One turn of a [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake): who says what, and where it sits.   |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------|
| [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake)(path, lines, master, master_sha256) | A rendered exchange whose turns are addressable lines.                                                           |
| [`LineSynthesizer`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.LineSynthesizer)(\*args, \*\*kwargs)              | Voices ONE line: `(audio, segments, was_cached)`.                                                                |

### Exceptions

| [`DialogueTimingError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTimingError)   | A timed take came back without the timings a line needs.      |
|------------------------------------------------------------------------|---------------------------------------------------------------|
| [`StaleTakeError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.StaleTakeError)        | A take's master no longer holds the audio the take describes. |

### *class* braidio.dialogue_lines.DialogueLine(index, role, text, offset_s, duration_s)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One turn of a [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake): who says what, and where it sits.

`offset_s`/`duration_s` are seconds into the take. They span the
turn’s voice segments (earliest start to latest end), so the pause
*between* two turns belongs to neither line.

#### *property* end_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Where the line ends in the take.

### *class* braidio.dialogue_lines.DialogueTake(path, lines, master, master_sha256, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), output_format='mp3_44100_128')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A rendered exchange whose turns are addressable lines.

`path` is the deliverable (in `output_format`); `master` the lossless
FLAC every splice operates on, and `master_sha256` its content hash, so
a take whose master has changed since is refused instead of mis-cut.
`lines` are the turns in order, timed (`turns` is their `(role, text)`
view); `cast` and `output_format` are what [`rerender_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line) needs to
re-voice one.

A take is checked when built: one line per turn, indexed `0..n-1` in
order, each with its turn’s role and text, every role in the cast, and the
lines in time order without overlap.

[`to_dict()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake.to_dict)/[`from_dict()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake.from_dict) round-trip it through JSON, so a host can
store a take and re-render a line of it in a later request. A stored dict
is data the host wrote: `from_dict` checks its consistency, NOT where
`path` and `master` point. A host that keeps takes for several users
must check both against its own root before trusting them, since
[`rerender_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line) writes to them.

#### *classmethod* from_dict(d)

The take [`to_dict()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake.to_dict) recorded; raises `ValueError` if inconsistent.

* **Return type:**
  [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake)

#### to_dict()

A JSON-able record of the take (no secret ever lives on a take).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### *property* turns *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)], ...]*

what was sent to the dialogue endpoint.

* **Type:**
  `(role, text)` per line

### *exception* braidio.dialogue_lines.DialogueTimingError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A timed take came back without the timings a line needs.

### *class* braidio.dialogue_lines.LineSynthesizer(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Voices ONE line: `(audio, segments, was_cached)`.

`audio` is in `output_format`; `segments` must time input `0` (the
line) in it; `was_cached` says whether no paid call was made. A
synthesizer without native timings returns one segment spanning its
voiced audio.

### braidio.dialogue_lines.MASTER_SUFFIX *= '.master.flac'*

`take.mp3` ->
`take.mp3.master.flac`.

* **Type:**
  The lossless master’s name beside the deliverable

### *exception* braidio.dialogue_lines.StaleTakeError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

A take’s master no longer holds the audio the take describes.

### braidio.dialogue_lines.line_cost(take, index, `*`, text=None)

What re-rendering line `index` (as `text`, default its own) would cost.

Free and offline: a [`rerender_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line) submits that one line’s text and
nothing else, priced at the cast’s model like any other estimate
([`braidio.cost.tts_cost_usd()`](_autosummary/braidio.cost.html.md#braidio.cost.tts_cost_usd); `usd` is `None` when unpriced).

* **Return type:**
  [`CostRollup`](_autosummary/braidio.cost.html.md#braidio.cost.CostRollup)

### braidio.dialogue_lines.render_dialogue_lines(turns, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), `*`, out_path, api_key=None, output_format='mp3_44100_128', seed=None, cache=True, refresh=False, return_cache_status=False)

[`render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue), as addressable lines.

ONE Text-to-Dialogue pass ([`braidio.tts.text_to_dialogue_with_timestamps()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue_with_timestamps)),
so the cross-turn prosody of `render_dialogue` is kept, and each turn’s
place in the take comes from the API’s own voice segments (turns timed as
overlapping are split at the overlap’s midpoint; see [`DialogueLine`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueLine)).
Returns a [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake); [`rerender_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.rerender_line) re-voices one of its
lines.

`out_path` gets the API’s audio as is; beside it, the lossless master
(`MASTER_SUFFIX`) later edits splice. Unlike `render_dialogue` there is
**no R-tight pass**: trimming the dead gaps would move every line after the
first trim away from the timings the API reported.

Billing, caching and the key are `render_dialogue`’s: the whole
exchange’s characters, once; a cache hit (audio *and* timings, stored
together) costs $0 and makes no API call, and `return_cache_status=True`
returns `(take, was_cached)` to say which. `api_key` reaches the
ElevenLabs client only — not the cache key, not the take. An empty turn,
an unknown role or an unspliceable `output_format` is refused before any
spend; a response lacking some turn’s timings raises
[`DialogueTimingError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTimingError) naming them (re-roll with `refresh=True`).

* **Return type:**
  [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### braidio.dialogue_lines.rerender_line(take, index, \*, text=None, api_key=None, out_path=None, seed=None, cache=True, refresh=False, return_cache_status=False, synthesize=<function synthesize_line>)

Re-voice line `index` of `take` and splice it in; the others stay.

The line (`text`, default its current text — put eleven_v3 `[audio
tags]` in it to change the delivery) is voiced ALONE by `synthesize`
(default [`synthesize_line()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.synthesize_line): a single-input timed Text-to-Dialogue
call with its role’s voice and the cast’s model and settings). Only its
characters are billed ([`line_cost()`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.line_cost) quotes them first).

The take is cut from the middle of the pause before the line to the
middle of the pause after it (the file’s edges for the first and last
line), and the new voice goes in with as much of its own lead-in and
decay as the cut removed, so the pauses keep their length and every later
line moves by the change in the line’s duration. Joins are faded
(mixing’s join fade). The splice runs on the lossless master; the
deliverable is then encoded once from it in the take’s `output_format`.

Refused before any spend: empty text, a role the cast lacks, an
unspliceable format, and a stale take ([`StaleTakeError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.StaleTakeError): its master
has changed since, typically because an in-place edit returned a newer
take — use that one). A response without timings for the line raises
[`DialogueTimingError`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTimingError); it is cached, so re-roll with
`refresh=True`.

Cached like any dialogue call: re-rendering the same text with the same
`seed` is a $0 cache hit, so pass `refresh=True` (or a new `seed`)
to re-roll a line. `return_cache_status=True` returns
`(take, was_cached)`.

Written to `out_path` (default: over `take.path`, in place) with its
master beside it. Returns the new [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake); `take` itself
is a value and is not changed, but after an in-place edit it is stale.

* **Return type:**
  [`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`DialogueTake`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.DialogueTake), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### braidio.dialogue_lines.synthesize_line(voice_id, text, `*`, model_id, settings, seed, output_format, api_key, cache, refresh)

The default [`LineSynthesizer`](_autosummary/braidio.dialogue_lines.html.md#braidio.dialogue_lines.LineSynthesizer): a single-input timed Text-to-Dialogue call.

Same voice, model and settings as the take, so the line matches it; billed
for this line’s characters only, and cached like any dialogue call.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`DialogueSegment`](_autosummary/braidio.tts.html.md#braidio.tts.DialogueSegment)], [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]


# _autosummary/braidio.filenames.html.md

# braidio.filenames

Names that become file names: the one rule for what a plain name is.

A script’s `id_slug`, a speaker’s role and a voice’s name all end up in the names
of the files a render writes. [`check_plain_name()`](_autosummary/braidio.filenames.html.md#braidio.filenames.check_plain_name) refuses a name that is not a
single file name (for a name its author chose and can change); [`file_label()`](_autosummary/braidio.filenames.html.md#braidio.filenames.file_label)
turns any text into one (for a label that only decorates a numbered file).

The rule is `nw.paths.check_path_segment`’s, which the project ids and render names
follow, plus a length and no control characters. It is stated again here because
braidio’s functional core runs without `nw`; `tests/test_plain_names.py` compares
the two.

### Module Attributes

| [`MAX_NAME_BYTES`](_autosummary/braidio.filenames.html.md#braidio.filenames.MAX_NAME_BYTES)   | a file name holds 255, and a render adds the profile, the delivery and the part's number to it.   |
|-------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|

### Functions

| [`check_plain_name`](_autosummary/braidio.filenames.html.md#braidio.filenames.check_plain_name)(value, \*[, what])   | `value`, refused unless it is a plain file name: some text, not `.` or `..`, with no `/`, `\`, `:` or control character, of at most [`MAX_NAME_BYTES`](_autosummary/braidio.filenames.html.md#braidio.filenames.MAX_NAME_BYTES).   |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`file_label`](_autosummary/braidio.filenames.html.md#braidio.filenames.file_label)(value)                     | `value` as a piece of a file name: every other run of characters is a `-`.                                                                                                                             |

### braidio.filenames.MAX_NAME_BYTES *= 150*

a file name holds 255, and a render adds
the profile, the delivery and the part’s number to it.

* **Type:**
  The longest plain name, in UTF-8 bytes

### braidio.filenames.check_plain_name(value, `*`, what='name')

`value`, refused unless it is a plain file name: some text, not `.` or
`..`, with no `/`, `\`, `:` or control character, of at most
[`MAX_NAME_BYTES`](_autosummary/braidio.filenames.html.md#braidio.filenames.MAX_NAME_BYTES). Returned unchanged.

```pycon
>>> check_plain_name("ep-01", what="id_slug")
'ep-01'
>>> check_plain_name("season 1/ep 1", what="id_slug")
Traceback (most recent call last):
    ...
ValueError: invalid id_slug: 'season 1/ep 1' is not a plain file name (no '/', '\\' or ':')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.filenames.file_label(value)

`value` as a piece of a file name: every other run of characters is a `-`.

```pycon
>>> file_label("Ana"), file_label("Host / Guest"), file_label("?")
('Ana', 'Host-Guest', 'x')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.formats.html.md

# braidio.formats

Ready-made **format templates** — high-quality presets under standard names.

braidio parametrizes *any* commentary style (a [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) of
`Narration` / `Dialogue` / `SegmentBeat` beats, cast via
[`ConversationCast`](_autosummary/braidio.conversation.html.md#braidio.conversation.ConversationCast), tuned by
[`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) and [`Delivery`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery)).
This module ships the *ready-made* end of that: a small set of named
[`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format) presets that bundle good defaults for the recurring, industry-named
ways people comment on an artifact — so `render_format(DEEP_DIVE, script, …)`
just works, and advanced users still compose the primitives directly.

The taxonomy + recipes are in
`misc/docs/research/commentary-formats-and-styles.md`. The organizing rule:
**the talk is the spine; narration bridges and source clips are optional
“illustration” layers** attached to it.

What a [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format) drives at render time: the dialogue **cast**
(role→voice), the **narration voice + delivery**, the **clip weave/duck +
loudness** (`WeaveConfig`), and the **structural music**
([`MusicStructure`](_autosummary/braidio.structure.html.md#braidio.structure.MusicStructure)) — whether a
`SceneBreak` beat plays a sting, and whether the bed drops out under exhibits
(fade-to-spotlight). Per-clip placement renders too — set it on each
`SegmentBeat(placement=…)`; `Format.clip_placement` is the recommended
*default* for the format. Music is app-supplied: a **music bed** renders when you
pass a `bed_asset` to [`render_format()`](_autosummary/braidio.formats.html.md#braidio.formats.render_format) (the format’s `music_bed`
*intensity* picks the gain) and scene **stings** play when you pass a
`sting_asset` (without one a scene break is a beat of silence). Fields tagged
 *(authoring)* — `roles`, `scripting` — are conventions for whoever writes
(or generates) the `Script`. Preset ids mirror the standard names so a UI can
label them (“Deep Dive”, “Song Exploder-style”). The structural-music design
history is braidio#25.

### Functions

| [`describe_asset_application`](_autosummary/braidio.formats.html.md#braidio.formats.describe_asset_application)(fmt, script, \*[, ...])   | Which of the supplied `bed_asset` / `sting_asset` this format will actually render, and why not otherwise (braidio#43).           |
|-------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|
| [`render_format`](_autosummary/braidio.formats.html.md#braidio.formats.render_format)(fmt, script, \*, source[, ...])        | Render `script` under `fmt`'s defaults; `overrides` win over them.                                                                |
| [`sting_would_play`](_autosummary/braidio.formats.html.md#braidio.formats.sting_would_play)(structure, script, sting_asset)     | Whether some `SceneBreak` in `script` resolves to marker `"sting"` under `structure` once `sting_asset` is wired in as the sting. |

### Classes

| [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format)(id, name, summary[, aka, cast, ...])   | A named commentary-format preset: a bundle of high-quality defaults.   |
|------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|

### *class* braidio.formats.Format(id, name, summary, aka=(), cast=None, narration_voice=None, narration_delivery=Delivery(name='v2-presenter', model_id='eleven_multilingual_v2', voice_settings={'stability': 0.35, 'similarity_boost': 0.75, 'style': 0.35, 'use_speaker_boost': True, 'speed': 0.98}, supports_audio_tags=False, supports_speed=True, note='Host/presenter commentary — lively (== v2-tuned), for the spine voice.', language_code=None), weave=WeaveConfig(), structure=MusicStructure(), roles=dict(), clip_placement='before', music_bed='light', scripting='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named commentary-format preset: a bundle of high-quality defaults.

Rendered fields drive [`render_format()`](_autosummary/braidio.formats.html.md#braidio.formats.render_format) → [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production).
Authoring fields document how to write a `Script` for this format;
`clip_placement` is the recommended per-beat default and `music_bed` the
bed intensity applied when a `bed_asset` is supplied.

#### render(script, `*`, source, out_path=None, profile=Profile.PERSONAL, \*\*overrides)

Render `script` with this format’s defaults (see [`render_format()`](_autosummary/braidio.formats.html.md#braidio.formats.render_format)).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.formats.describe_asset_application(fmt, script, `*`, bed_asset=None, sting_asset=None)

Which of the supplied `bed_asset` / `sting_asset` this format will
actually render, and why not otherwise (braidio#43).

Pure and pre-render — safe to call before paying for anything. A key stays
`None` when its asset wasn’t supplied. `bed_asset`’s fate is fixed by
`fmt.music_bed` alone: `"none"` never renders a bed, and
[`render_format()`](_autosummary/braidio.formats.html.md#braidio.formats.render_format) refuses `bed_asset` there rather than spend on one
that would be dropped, so `bed_applied` is `False` only via that refusal
path, never in a result you got back from a successful render.
`sting_asset`’s fate additionally depends on `script`: a scene break’s
marker can override the format’s default, so a sting can still legitimately
go unused in one script and play in another under the same format — that
case is reported here, not refused.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)]

### braidio.formats.render_format(fmt, script, `*`, source, out_path=None, profile=Profile.PERSONAL, bed_asset=None, sting_asset=None, \*\*overrides)

Render `script` under `fmt`’s defaults; `overrides` win over them.

Wires the format’s `cast` / `narration_voice` / `narration_delivery` /
`weave` / `structure` into [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production). Any
beat may still override voice/settings per-beat (e.g. a graver book-narrator
inside an otherwise lively presenter piece — pass `V2_NARRATOR.voice_settings`
on that `Narration` beat).

`bed_asset` (a path to an app-supplied instrumental) adds a music bed at the
gain implied by `fmt.music_bed`; pass `music_bed=MusicBed(...)` in
`overrides` for full control. A format whose `music_bed` is `"none"`
(e.g. `SONG_EXPLODER`) never renders a bed at all, so `bed_asset` there
raises `ValueError` *before* any rendering — the caller would otherwise pay
for a bed the format silently drops (braidio#43) — unless `overrides`
itself supplies `music_bed=`, which always wins and makes the refusal moot.
`sting_asset` (a path to an app-supplied short marker) is what a
`SceneBreak` plays under the format’s `structure`; pass
`structure=MusicStructure(...)` in `overrides` for full control. Unlike
the bed, a format’s `scene_marker` is only the *default* — an individual
`SceneBreak.marker` override can still play the sting even under a
`"none"` default — so a sting that ends up unused is not refused, only
reported (see [`describe_asset_application()`](_autosummary/braidio.formats.html.md#braidio.formats.describe_asset_application)).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.formats.sting_would_play(structure, script, sting_asset)

Whether some `SceneBreak` in `script` resolves to marker `"sting"`
under `structure` once `sting_asset` is wired in as the sting.

Takes a bare `MusicStructure` (not a [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format)) so callers with
no format at all — e.g. the graph path’s `_graph_structure` with no
`format_id` — can still ask against the ad hoc default structure they
build in that case (braidio#53).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/braidio.jsonio.html.md

# braidio.jsonio

JSON (de)serialization helpers for braidio’s wire surfaces (MCP tools, genre ops).

Fastmcp-free on purpose: `braidio.genre_ops` runs inside a host that never installs
the MCP extra. `braidio.mcp._helpers` re-exports this module for the tools.

MCP tools speak plain JSON, but braidio returns rich Python: frozen dataclasses,
`pathlib.Path`, `str`-enums, pydantic `lacing.Annotation`s, `UUID`s.
[`to_json()`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.to_json) coerces any of those to a JSON-friendly structure (recursing into
dataclasses so nested `Path`/enum values are coerced too — which
`dataclasses.asdict` would not do), and [`script_from_json()`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.script_from_json) /
[`source_from_json()`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.source_from_json) build braidio’s frozen input types from a JSON envelope.

### Functions

| [`script_from_json`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.script_from_json)(payload)   | Build a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) from a JSON envelope.                                 |
|------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| [`script_to_json`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.script_to_json)(script)      | The inverse of [`script_from_json()`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.script_from_json): a Script as its JSON envelope.                           |
| [`source_from_json`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.source_from_json)(payload)   | Build a [`braidio.TimedLineSegmentSource`](_autosummary/braidio.html.md#braidio.TimedLineSegmentSource) from JSON, or `None`. |
| [`to_json`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.to_json)(obj)                | Recursively coerce a braidio return value into JSON-friendly data.                                                                           |

### braidio.jsonio.script_from_json(payload)

Build a [`braidio.Script`](_autosummary/braidio.html.md#braidio.Script) from a JSON envelope.

Each beat dispatches on a `"type"` discriminator: `"narration"` →
`Narration`, `"segment"` → `SegmentBeat`, `"dialogue"` →
`Dialogue` (its `turns` are normalized to a tuple of `(role, text)`
tuples), `"scene_break"` → `SceneBreak`. Extra keys per beat are
passed through to the dataclass, so an unknown key raises a clear
`TypeError` rather than being silently dropped.

### braidio.jsonio.script_to_json(script)

The inverse of [`script_from_json()`](_autosummary/braidio.jsonio.html.md#braidio.jsonio.script_from_json): a Script as its JSON envelope.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.jsonio.source_from_json(payload)

Build a [`braidio.TimedLineSegmentSource`](_autosummary/braidio.html.md#braidio.TimedLineSegmentSource) from JSON, or `None`.

`payload` carries `lines` (`[{index,start_s,end_s,text}]`) and an
`asset_path` (a server-local media file), plus optional `song_end_s` /
`min_score`. `None`/empty → `None` (a script with no segment beats needs
no source).

### braidio.jsonio.to_json(obj)

Recursively coerce a braidio return value into JSON-friendly data.

Handles dataclasses (recursed field-by-field), `Path`/`UUID` → `str`,
`Enum` → `.value`, pydantic models → `model_dump(mode="json")`, and
mappings/sequences. `bytes` raise — audio bytes must be written to the
workspace and referenced by path, never embedded in a JSON tool result.

Note the single-segment path: a multi-segment one would render with the host’s
separator (`a/b` on POSIX, `a\b` on Windows) and make this doctest fail on
one platform or the other. `PurePosixPath` would not do either – it is not a
`Path`, so it would fall through to the last-resort branch instead of the
`Path` one this is meant to document.

```pycon
>>> from pathlib import Path
>>> to_json({"p": Path("beats.json"), "xs": (1, 2)})
{'p': 'beats.json', 'xs': [1, 2]}
```

* **Return type:**
  [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)


# _autosummary/braidio.kinds.html.md

# braidio.kinds

Production kinds braidio defines. Pure (no optional deps).

### Classes

| [`WeaveKind`](_autosummary/braidio.kinds.html.md#braidio.kinds.WeaveKind)(\*values)   | A braidio production kind.   |
|------------------------------------------------------------------------|------------------------------|

### *class* braidio.kinds.WeaveKind(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

A braidio production kind. `COMMENTARY_WEAVE` = narration woven with
extracted media segments (audio now, video later).


# _autosummary/braidio.leveling.html.md

# braidio.leveling

Level one spoken part to a loudness target with a single measured gain.

Every narration take, dialogue exchange and source clip is levelled before it
is woven, so a quiet clip sits beside a loud take. ffmpeg’s one-pass
`loudnorm` would do that *dynamically*: it rides the gain through the part,
flattening a voice’s own dynamics (a whisper, an emphasis) and pumping quiet
passages. [`level_part()`](_autosummary/braidio.leveling.html.md#braidio.leveling.level_part) instead measures the part once and applies one
gain, then a true-peak limiter holds the ceiling. All of that is
`mixing.loudness.level_file()` (the fleet’s one loudness component,
streaming); this module only names braidio’s defaults for a spoken part.

### Module Attributes

| [`DEFAULT_TARGET_LUFS`](_autosummary/braidio.leveling.html.md#braidio.leveling.DEFAULT_TARGET_LUFS)   | Integrated loudness a spoken part is levelled to, in LUFS.                                                           |
|------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| [`DEFAULT_TRUE_PEAK_DB`](_autosummary/braidio.leveling.html.md#braidio.leveling.DEFAULT_TRUE_PEAK_DB)  | True-peak ceiling of a levelled part, in dBTP.                                                                       |
| [`OUTPUT_SAMPLE_RATE`](_autosummary/braidio.leveling.html.md#braidio.leveling.OUTPUT_SAMPLE_RATE)    | Sample rate every levelled part is written at, so the weave concatenates parts of one rate whatever each source was. |

### Functions

| [`level_part`](_autosummary/braidio.leveling.html.md#braidio.leveling.level_part)(src, dst, \*[, target_lufs, ...])   | Write `src` to `dst` at `target_lufs` with one gain, true-peak limited.   |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|

### braidio.leveling.DEFAULT_TARGET_LUFS *= -16.0*

Integrated loudness a spoken part is levelled to, in LUFS.

### braidio.leveling.DEFAULT_TRUE_PEAK_DB *= -1.5*

True-peak ceiling of a levelled part, in dBTP.

### braidio.leveling.OUTPUT_SAMPLE_RATE *= 44100*

Sample rate every levelled part is written at, so the weave concatenates
parts of one rate whatever each source was.

### braidio.leveling.level_part(src, dst, `*`, target_lufs=-16.0, true_peak_db=-1.5, sample_rate=44100)

Write `src` to `dst` at `target_lufs` with one gain, true-peak limited.

`mixing.loudness.level_file()`: one gain measured over the whole part
(so it keeps its own dynamics; silence gets none), applied in float, then
a true-peak limiter at `true_peak_db`. `dst` is written at
`sample_rate`, in the format its suffix names; the resample happens as
the part is decoded, so the ceiling holds at the rate written.

Bounds worth knowing:

- The gain is capped at `mixing.loudness.MAX_GAIN_DB` (with a warning):
  a part far below the target comes out quieter than it, rather than as
  amplified noise (`loudnorm` would have pulled it all the way up).
- A lossy `dst` (mp3) can read a few tenths of a dB over the ceiling. A
  levelled part is an intermediate: the final master limits again.
- Memory is bounded by the decode chunk, not the part’s length.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)


# _autosummary/braidio.markdown_script.html.md

# braidio.markdown_script

Markdown → narration beats, for reading a written document aloud.

`ingest_document` returns plain text and no structure; reading an essay aloud
needs the structure (a title beat, longer pauses at headings, footnotes read at the
end) and the *speakable* text (no URLs, no emphasis markers, no image syntax). This
module owns that conversion so a read-aloud is one call:

```pycon
>>> script = script_from_markdown("---\ntitle: On Pace\n---\n# Part one\n\nSee [this](http://x.y) **now**.")
>>> [(b.style, b.text) for b in script.beats]
[('title', 'On Pace.'), ('heading', 'Part one'), ('para', 'See this now.')]
```

Parsing is delegated to `markdown-it-py` (CommonMark, plus the footnote and
front-matter plugins of `mdit-py-plugins`), an optional dependency
(`pip install 'braidio[markdown]'`) imported only when a document is converted,
so `import braidio` never needs it. This module only maps the token stream to
beats.

Tagging (`[pause]`, `[dryly]`) stays the author’s job: the beats are plain
text an agent can tag, and [`untagged_differences()`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.untagged_differences) verifies that tagging
changed nothing but tags. The conversion is pure — no network, no TTS, no cost.

### Module Attributes

| [`DEFAULT_GAPS`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.DEFAULT_GAPS)             | Seconds of silence before each kind of beat (`Narration.lead_gap_s`).         |
|---------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`DEFAULT_FOOTNOTE_LEAD_IN`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.DEFAULT_FOOTNOTE_LEAD_IN) | Spoken before each footnote (they are read at the end, out of their context). |
| [`MARKDOWN_EXTRA`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.MARKDOWN_EXTRA)           | The pip extra that carries the parser.                                        |

### Functions

| [`script_from_markdown`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.script_from_markdown)(md, \*[, voice, title, ...])   | Turn a markdown document into a `Script` of narration beats.     |
|------------------------------------------------------------------------------------------------------|------------------------------------------------------------------|
| [`untagged_differences`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.untagged_differences)(before, after)                 | Where `after` differs from `before` by more than `[audio tags]`. |

### Classes

| [`TagMismatch`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.TagMismatch)(index, before, after)   | A beat whose text changed by more than audio tags.   |
|--------------------------------------------------------------------------------------|------------------------------------------------------|

### braidio.markdown_script.DEFAULT_FOOTNOTE_LEAD_IN *= 'A footnote.'*

Spoken before each footnote (they are read at the end, out of their context).

### braidio.markdown_script.DEFAULT_GAPS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [float](https://docs.python.org/3/builtins/functions.html#float)]* *= mappingproxy({'title': 0.0, 'heading': 1.3, 'para': 0.35, 'list_item': 0.2, 'quote': 0.5, 'footnote': 1.0})*

Seconds of silence before each kind of beat (`Narration.lead_gap_s`). Headings
breathe; the title starts the file; footnotes are set apart from the body.
Read-only: a partial `gaps=` is merged over it, never mutates it.

### braidio.markdown_script.MARKDOWN_EXTRA *= 'braidio[markdown]'*

The pip extra that carries the parser.

### *class* braidio.markdown_script.TagMismatch(index, before, after)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A beat whose text changed by more than audio tags.

`index` is the narration beat’s position; `-1` means the non-narration
beats (segments, dialogue, scene breaks) differ, with their counts as
`before`/`after`.

### braidio.markdown_script.script_from_markdown(md, `*`, voice=None, title=None, id_slug=None, gaps=mappingproxy({'title': 0.0, 'heading': 1.3, 'para': 0.35, 'list_item': 0.2, 'quote': 0.5, 'footnote': 1.0}), respell=None, footnotes='end', footnote_lead_in='A footnote.', images='drop')

Turn a markdown document into a `Script` of narration beats.

One beat per paragraph, heading, list item or quote paragraph.
`Narration.style` carries the kind (`title`/`heading`/`para`/
`list_item`/`quote`/`footnote`), so the timeline reports headings and
footnotes separately, and `lead_gap_s` comes from `gaps[kind]` (a partial
`gaps` is merged over [`DEFAULT_GAPS`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.DEFAULT_GAPS)).

- Front matter `title`/`subtitle` become a title beat (`title=` and the
  first heading, as plain text, are the fallbacks for the script’s name).
- `images`: `"drop"` (default) or `"caption"` (read the alt text inline).
- `footnotes`: `"end"` (default; each read after the body, in reference
  order, behind `footnote_lead_in`) or `"drop"`. Markers are always removed.
- `respell` maps text as written to text as spoken (`{"BDUF": "B-DUF"}`),
  applied to the beats only; the source markdown is untouched.
- Links keep their text; URLs are never read (autolinks and bare URLs are
  dropped); emphasis and code markers are stripped; HTML, code blocks, tables
  and rules are not read; entities are decoded.

Needs `markdown-it-py` + `mdit-py-plugins` (`braidio[markdown]`).

* **Return type:**
  [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script)

### braidio.markdown_script.untagged_differences(before, after)

Where `after` differs from `before` by more than `[audio tags]`.

Compares narration beat by beat (whitespace-insensitive, added tags ignored;
a bracket token already in `before` must survive). A different narration
count is reported as one mismatch at the first unmatched index; a different
count of non-narration beats as one mismatch at index `-1`. Empty list ⇒
tagging changed nothing but tags.

```pycon
>>> a = Script("t", "t", [Narration("Hello there.")])
>>> b = Script("t", "t", [Narration("[warmly] Hello there.")])
>>> untagged_differences(a, b)
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TagMismatch`](_autosummary/braidio.markdown_script.html.md#braidio.markdown_script.TagMismatch)]


# _autosummary/braidio.media_input.html.md

# braidio.media_input

How braidio hands a media file to ffmpeg or ffprobe: as sound or video, nothing else.

ffmpeg finds a file’s format from its content, and some formats (HLS, ffmpeg’s concat
script, DASH) are lists of other files. A source, a bed or a sting is one recording, so
[`media_input()`](_autosummary/braidio.media_input.html.md#braidio.media_input.media_input) names the formats a recording comes in and ffmpeg refuses the rest.

### Module Attributes

| [`MEDIA_FORMATS`](_autosummary/braidio.media_input.html.md#braidio.media_input.MEDIA_FORMATS)   | containers of sound or video.   |
|------------------------------------------------------------------|---------------------------------|

### Functions

| [`media_input`](_autosummary/braidio.media_input.html.md#braidio.media_input.media_input)(path)   | The ffmpeg (or ffprobe) arguments that open `path` as one recording.   |
|----------------------------------------------------------------------|------------------------------------------------------------------------|

### braidio.media_input.MEDIA_FORMATS *= 'aac,ac3,aiff,amr,amrnb,amrwb,ape,asf,au,avi,caf,dsf,dts,dv,eac3,flac,flv,gif,ivf,loas,matroska,mlp,mov,mp3,mpc,mpc8,mpeg,mpegts,mxf,nut,ogg,rm,tak,truehd,tta,voc,w64,wav,webm,wv,yuv4mpegpipe'*

containers of sound or video.
`yb.download.bounded.MEDIA_FORMATS` is this list without the two that hold no
sound (`ivf`, `yuv4mpegpipe`): change both.

* **Type:**
  ffmpeg’s names of the formats a recording comes in

### braidio.media_input.media_input(path)

The ffmpeg (or ffprobe) arguments that open `path` as one recording.

```pycon
>>> media_input("talk.mp3")[-2:]
['-i', 'talk.mp3']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/braidio.multivoice.html.md

# braidio.multivoice

Multi-voice narration: cycle a pool of voices across segments (issue #10).

When one voice reads flat, variety across voices is a stronger lever than any
single-voice setting. This renders narration by splitting it into segments
(sentences) and assigning each a voice drawn from a pool — randomly (seeded, so
it’s reproducible) and avoiding immediate repeats so it doesn’t feel like a
rigid round-robin. Speed is jittered slightly per segment, even within one
speaker, to break regularity.

Two curated pools of **premade** ElevenLabs voices (all production quality,
deliberately less familiar than “George”, 2M/2F in `POOL_4`, wider in
`POOL_MANY`). For a truly large “many people / interviews” pool, the
shared Voice Library (thousands) can be tapped, but quality varies there, so
those need curation — the premade pools below are the safe default.

### Functions

| [`assign_voices`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.assign_voices)(n, pool, \*[, seed, avoid_repeats])   | Assign a voice to each of `n` turns — random, seeded, no immediate repeats (so it isn't a rigid round-robin).   |
|------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------|
| [`group_turns`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.group_turns)(segments, \*[, min_turn, ...])          | Group consecutive segments into *turns* of `min_turn..max_turn` segments.                                       |
| [`render_multivoice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.render_multivoice)(segments, pool, \*, out_path)     | Render `segments` cycling `pool` → `out_path`.                                                                  |
| [`split_segments`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.split_segments)(text)                                | Split narration into sentence-level segments (markup removed).                                                  |
| [`strip_markup`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.strip_markup)(text)                                  | `text` with its markup replaced by spaces.                                                                      |

### Classes

| [`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice)(id, name, gender[, accent, note])   | A pooled narration voice.   |
|--------------------------------------------------------------------------------------------|-----------------------------|

### *class* braidio.multivoice.Voice(id, name, gender, accent='', note='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A pooled narration voice.

### braidio.multivoice.assign_voices(n, pool, `*`, seed=0, avoid_repeats=True)

Assign a voice to each of `n` turns — random, seeded, no immediate
repeats (so it isn’t a rigid round-robin).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice)]

### braidio.multivoice.group_turns(segments, `*`, min_turn=1, max_turn=1, seed=0)

Group consecutive segments into *turns* of `min_turn..max_turn` segments.

A turn is what one voice speaks before the next takes over. Bigger turns =
each speaker talks longer (fewer switches). Each turn’s segments are joined
into one utterance so prosody is continuous within a speaker. Turn sizes are
seeded-random within the range.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.multivoice.render_multivoice(segments, pool, `*`, out_path, api_key=None, work_dir='data/tts/multivoice', seed=7, min_turn=2, max_turn=4, avoid_immediate_repeat=True, model_id='eleven_multilingual_v2', base_settings=None, speed_base=1.0, speed_jitter=0.04, crossfade_s=0.1, gap_s=0.0, target_lufs=-16.0, narrate_fn=None)

Render `segments` cycling `pool` → `out_path`.

Segments are first grouped into *turns* of `min_turn..max_turn` segments
(bigger = each voice talks longer). One voice per turn, no immediate repeat,
with a jittered speed even within a speaker. `gap_s` inserts silence
between turns (0 = none). Returns `[(voice, turn_text), …]` for reporting.

`api_key` is an optional per-request ElevenLabs key threaded to every
[`braidio.tts.narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate) call; `None` (default) keeps the
`$ELEVENLABS_API_KEY` fallback. `narrate_fn` is the per-turn
synthesizer (default: the ElevenLabs voice, [`braidio.tts.voice_for()`](_autosummary/braidio.tts.html.md#braidio.tts.voice_for),
so replacing `braidio.narrate` reaches this path too, braidio#199).

#### NOTE
overlapping/interrupting speakers and clip ducking are separate,
upcoming parameters (tracked as issues) — this renders turns sequentially.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### braidio.multivoice.split_segments(text)

Split narration into sentence-level segments (markup removed).

Splits on sentence-final `.?!` (not the `…` used for in-thought pacing),
so connected clauses stay with one speaker.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.multivoice.strip_markup(text)

`text` with its markup replaced by spaces.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.music.html.md

# braidio.music

Music bed — an instrumental underscore laid under the whole production, ducked.

The bed is the spanning generalization of a per-clip `under` placement: instead
of one clip beneath one talk beat, an app-supplied **instrumental** asset runs
beneath the entire timeline at reduced gain, entering after speech onset and
fading at the ends (the conventions from
`docs/research/commentary-formats-and-styles.md`: bed 10–15 dB under voice,
~1.5s fade-in, *posted* after the start; beds must be instrumental).

braidio ships **no music** — the caller supplies the asset (a licensed/owned
instrumental). A [`Format`](_autosummary/braidio.formats.html.md#braidio.formats.Format)’s `music_bed` *intensity*
(continuous / light / sparse / none) picks a sensible gain via
`BED_GAIN_BY_INTENSITY`; `render_format()` builds the bed for you when
given a `bed_asset`.

**Fade-to-spotlight** ([`braidio.structure`](_autosummary/braidio.structure.html.md#module-braidio.structure)) is expressed here as bed
*regions*: [`bed_regions()`](_autosummary/braidio.music.html.md#braidio.music.bed_regions) cuts the bed’s span into the stretches around the
spotlit windows, each with its own fades, and [`prepare_bed_regions()`](_autosummary/braidio.music.html.md#braidio.music.prepare_bed_regions) renders
them so the weave mixes each in at its own start. With no spotlit window the bed
is one region rendered by [`prepare_bed()`](_autosummary/braidio.music.html.md#braidio.music.prepare_bed) — the unchanged single-file path.

### Functions

| [`bed_for_intensity`](_autosummary/braidio.music.html.md#braidio.music.bed_for_intensity)(asset_path, intensity, ...)   | Build a [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed) at the gain for a Format `music_bed` intensity.   |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------|
| [`bed_regions`](_autosummary/braidio.music.html.md#braidio.music.bed_regions)(bed, total_s, spotlights)           | Cut the bed's span `[lead_in_s, total_s]` around the `spotlights`.                                                  |
| [`prepare_bed`](_autosummary/braidio.music.html.md#braidio.music.prepare_bed)(bed, target_s, out_path, \*[, ...]) | Render `bed` to a ready-to-mix underscore of length `target_s - lead_in_s`.                                         |
| [`prepare_bed_regions`](_autosummary/braidio.music.html.md#braidio.music.prepare_bed_regions)(bed, regions, out_dir, ...) | Render each [`BedRegion`](_autosummary/braidio.music.html.md#braidio.music.BedRegion) to `out_dir/<stem>-<k>.mp3`.                 |

### Classes

| [`BedRegion`](_autosummary/braidio.music.html.md#braidio.music.BedRegion)(start_s, end_s, fade_in_s, fade_out_s)   | One stretch of the timeline the bed plays over, with its own fades.       |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed)(asset_path[, gain_db, fade_in_s, ...])    | An instrumental underscore spanning the production, mixed under the talk. |

### *class* braidio.music.BedRegion(start_s, end_s, fade_in_s, fade_out_s)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One stretch of the timeline the bed plays over, with its own fades.

`start_s` / `end_s` are timeline offsets (the bed’s own `lead_in_s` is
already applied). The bed keeps its place in the asset across a gap: a
region seeks into the asset to where the music *would* have been.

#### *property* length_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`).

### *class* braidio.music.MusicBed(asset_path, gain_db=-22.0, fade_in_s=1.5, fade_out_s=2.0, lead_in_s=2.0, start_s=0.0, loop=True, spotlight_fade_s=0.6)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An instrumental underscore spanning the production, mixed under the talk.

`asset_path` is an app-supplied instrumental. `gain_db` sets how far under
the voice it sits; `lead_in_s` posts the bed *after* speech onset so its
entrance feels motivated; `start_s` is the in-point into the asset;
`loop` repeats the asset to cover a timeline longer than it.
`spotlight_fade_s` is how fast the bed drops out before a spotlit exhibit
(it resumes after the exhibit over `fade_in_s`).

### braidio.music.bed_for_intensity(asset_path, intensity, \*\*overrides)

Build a [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed) at the gain for a Format `music_bed` intensity.

Returns `None` for `"none"` (or an unknown intensity), so callers can do
`bed = bed_for_intensity(asset, fmt.music_bed)` and skip when falsy.

* **Return type:**
  [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.music.bed_regions(bed, total_s, spotlights)

Cut the bed’s span `[lead_in_s, total_s]` around the `spotlights`.

Pure function. Each spotlight `(start, end)` (timeline seconds) opens a
gap: the bed fades *out* over `bed.spotlight_fade_s` to be silent by
`start`, and fades back *in* over `bed.fade_in_s` from `end`. The first
region keeps the bed’s own fade-in and the last its fade-out; a region that
would be empty (a spotlight at the very top, two spotlights back to back) is
dropped. With no spotlights the result is the single whole-span region.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`BedRegion`](_autosummary/braidio.music.html.md#braidio.music.BedRegion)]

### braidio.music.prepare_bed(bed, target_s, out_path, `*`, sample_rate=44100)

Render `bed` to a ready-to-mix underscore of length `target_s - lead_in_s`.

Seeks to `bed.start_s` (looping if needed), trims to the covered length, and
bakes in fades + `gain_db` + stereo. The caller mixes the result delayed by
`bed.lead_in_s`. Returns `out_path`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.music.prepare_bed_regions(bed, regions, out_dir, `*`, stem, sample_rate=44100)

Render each [`BedRegion`](_autosummary/braidio.music.html.md#braidio.music.BedRegion) to `out_dir/<stem>-<k>.mp3`.

Returns `[(path, start_s), …]` — the caller mixes each file in delayed by
its `start_s`. A region seeks into the asset to where the bed would have
been had it played through (so the music resumes in place after a
spotlight), wrapping around the asset’s length when the bed loops. A
non-looping bed that has already run out by a region’s start has nothing
to play there: that region is dropped (seeking past the end would yield an
empty file the mix can’t open).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`float`](https://docs.python.org/3/builtins/functions.html#float)]]


# _autosummary/braidio.pacing.html.md

# braidio.pacing

Intra-beat narration pacing — how one narration beat becomes spoken *turns*.

A narration beat used to be exactly one TTS call: one prosodic arc, one speed,
and no silence anywhere inside it. That is the mechanical read — a human varies
tempo within a paragraph and pauses *proportionally to how strongly a boundary
closes* (a paragraph break is not a comma).

This module is the pure, deterministic planner for that. It takes the beat’s
text and the pacing knobs off a [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) and
returns a list of [`NarrationTurn`](_autosummary/braidio.pacing.html.md#braidio.pacing.NarrationTurn) — what to synthesize, how fast, and how
much silence to leave after it. No audio, no API, no I/O: the renderer
([`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production)) executes the plan.

Two research findings drive the design
(`misc/docs/research/notebooklm-and-conversational-pacing.md`):

- **Boundary-proportional pauses.** Punctuation is the engine’s pause
  instruction, and a pause is only human when the boundary that earns it is
  strong. [`BOUNDARIES`](_autosummary/braidio.pacing.html.md#braidio.pacing.BOUNDARIES) is that table.
- **Final lengthening.** The robotic signature is *pause without lengthening* —
  a clipped last word followed by dead air. So each boundary carries a
  `speed_scale` as well as a `gap_scale`, and they stay correlated.

The `unit="beat"` plan is empty by construction: that is the historical
one-call-per-beat behavior, and it is the default, so nothing paces unless a
`WeaveConfig` asks for it.

```pycon
>>> turns = plan_turns("One. Two. Three.", unit="sentence", min_turn=1, max_turn=1)
>>> [t.text for t in turns]
['One.', 'Two.', 'Three.']
>>> plan_turns("One. Two.", unit="beat")
[]
```

### Module Attributes

| [`SEGMENTATION_UNITS`](_autosummary/braidio.pacing.html.md#braidio.pacing.SEGMENTATION_UNITS)   | How a beat's text is cut into the units a turn is built from.                                                                               |
|-----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`SPEED_RANGE`](_autosummary/braidio.pacing.html.md#braidio.pacing.SPEED_RANGE)          | ElevenLabs clamps `voice_settings.speed` to this range in practice; a jittered speed outside it is silently useless, so the planner clamps. |
| [`BOUNDARIES`](_autosummary/braidio.pacing.html.md#braidio.pacing.BOUNDARIES)           | The boundary table.                                                                                                                         |

### Functions

| [`classify_boundary`](_autosummary/braidio.pacing.html.md#braidio.pacing.classify_boundary)(text)                     | Name the boundary implied by `text`'s trailing punctuation.           |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`plan_turns`](_autosummary/braidio.pacing.html.md#braidio.pacing.plan_turns)(text, \*[, unit, min_turn, ...]) | Plan how to speak one narration beat.                                 |
| [`planned_gap_total_s`](_autosummary/braidio.pacing.html.md#braidio.pacing.planned_gap_total_s)(turns)                  | Total silence a plan inserts inside the beat (for reporting / tests). |
| [`split_paragraphs`](_autosummary/braidio.pacing.html.md#braidio.pacing.split_paragraphs)(text)                      | Split `text` on blank lines, collapsing runs of spaces within each.   |
| [`split_units`](_autosummary/braidio.pacing.html.md#braidio.pacing.split_units)(text, \*[, unit])               | Cut `text` into `unit`-sized pieces, grouped by paragraph.            |

### Classes

| [`Boundary`](_autosummary/braidio.pacing.html.md#braidio.pacing.Boundary)(name, gap_scale, speed_scale)         | How strongly a unit's trailing punctuation closes.            |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------|
| [`NarrationTurn`](_autosummary/braidio.pacing.html.md#braidio.pacing.NarrationTurn)(text[, gap_after_s, speed, ...]) | One synthesizable chunk of a narration beat, with its pacing. |

### braidio.pacing.BOUNDARIES *: [Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Boundary](_autosummary/braidio.pacing.html.md#braidio.pacing.Boundary)]* *= {'clause': Boundary(name='clause', gap_scale=0.5, speed_scale=0.99), 'ellipsis': Boundary(name='ellipsis', gap_scale=1.4, speed_scale=0.97), 'flowing': Boundary(name='flowing', gap_scale=0.35, speed_scale=1.0), 'none': Boundary(name='none', gap_scale=0.25, speed_scale=1.0), 'paragraph': Boundary(name='paragraph', gap_scale=2.2, speed_scale=0.96), 'sentence': Boundary(name='sentence', gap_scale=1.0, speed_scale=0.98)}*

The boundary table. Scales are relative to `"sentence"` (== the configured
`gap_turn_s`), from the punctuation→break-strength table in
`misc/docs/research/notebooklm-and-conversational-pacing.md`.

### *class* braidio.pacing.Boundary(name, gap_scale, speed_scale)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

How strongly a unit’s trailing punctuation closes.

`gap_scale` multiplies the base gap (`WeaveConfig.gap_turn_s`) and
`speed_scale` multiplies the turn’s speed — *final lengthening*, the thing
that keeps a pause from sounding like a dropout. The two are deliberately
correlated: a stronger boundary gets both a longer silence and a slower
approach to it.

### *class* braidio.pacing.NarrationTurn(text, gap_after_s=0.0, speed=None, boundary='sentence')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One synthesizable chunk of a narration beat, with its pacing.

`speed` is `None` when the delivery’s model has no speed control (eleven
v3) — the renderer then leaves `voice_settings["speed"]` alone rather than
sending a parameter the model is documented not to honor.

### braidio.pacing.SEGMENTATION_UNITS *= ('beat', 'paragraph', 'sentence', 'clause')*

How a beat’s text is cut into the units a turn is built from. `"beat"`
means “don’t cut at all” — one TTS call per beat, the historical behavior.

### braidio.pacing.SPEED_RANGE *= (0.7, 1.2)*

ElevenLabs clamps `voice_settings.speed` to this range in practice; a
jittered speed outside it is silently useless, so the planner clamps.

### braidio.pacing.classify_boundary(text)

Name the boundary implied by `text`’s trailing punctuation.

```pycon
>>> classify_boundary("So that's the charge sheet.")
'sentence'
>>> classify_boundary('He said "no," and left,')
'clause'
>>> classify_boundary("and then —")
'flowing'
>>> classify_boundary("well…")
'ellipsis'
>>> classify_boundary("no punctuation here")
'none'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.pacing.plan_turns(text, `*`, unit='sentence', min_turn=1, max_turn=3, seed=7, gap_s=0.0, speed_base=1.0, speed_jitter=0.0, gap_scale_cap_s=3.0)

Plan how to speak one narration beat. Pure and deterministic in `seed`.

Returns `[]` for `unit="beat"` (and for empty text) — the caller’s signal
to keep the historical single-call path, byte for byte. Otherwise each
returned [`NarrationTurn`](_autosummary/braidio.pacing.html.md#braidio.pacing.NarrationTurn) is one TTS call, with the silence to append
after it and the speed to read it at.

`gap_s` is the *sentence-boundary* gap; every other boundary scales off it
via [`BOUNDARIES`](_autosummary/braidio.pacing.html.md#braidio.pacing.BOUNDARIES), capped at `gap_scale_cap_s` (long silences read as
a dropout, and the engines are unstable past ~3 s). The final turn of the
beat never gets a trailing gap — the beat boundary belongs to the renderer’s
crossfade and to the next beat’s `Narration.lead_gap_s`.

`speed_base=None` plans no speed at all (eleven v3, which has no speed
control); a float centers a per-turn jitter of `±speed_jitter` on it,
scaled by the boundary’s final lengthening and clamped to [`SPEED_RANGE`](_autosummary/braidio.pacing.html.md#braidio.pacing.SPEED_RANGE).

```pycon
>>> turns = plan_turns("One. Two. Three. Four.", min_turn=2, max_turn=2, gap_s=0.3)
>>> [(t.text, t.gap_after_s) for t in turns]
[('One. Two.', 0.3), ('Three. Four.', 0.0)]
>>> plan_turns("A.\n\nB.", gap_s=0.2)[0].gap_after_s  # paragraph > sentence
0.44
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`NarrationTurn`](_autosummary/braidio.pacing.html.md#braidio.pacing.NarrationTurn)]

### braidio.pacing.planned_gap_total_s(turns)

Total silence a plan inserts inside the beat (for reporting / tests).

```pycon
>>> planned_gap_total_s(plan_turns("A. B. C.", min_turn=1, max_turn=1, gap_s=0.3))
0.6
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.pacing.split_paragraphs(text)

Split `text` on blank lines, collapsing runs of spaces within each.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.pacing.split_units(text, `*`, unit='sentence')

Cut `text` into `unit`-sized pieces, grouped by paragraph.

Returns a list of paragraphs, each a list of units, so a caller can keep
turns from straddling a paragraph break (which would swallow the strongest
pause in the beat). `unit="beat"` returns one paragraph of one unit.

```pycon
>>> split_units("A one. A two.\n\nB one.", unit="sentence")
[['A one.', 'A two.'], ['B one.']]
>>> split_units("Yes, really. No.", unit="clause")
[['Yes,', 'really.', 'No.']]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]


# _autosummary/braidio.relevance.html.md

# braidio.relevance

How well a still relates to the words spoken over it — the scorer seam.

A picture track used to be placed with no recorded reason and no check, so an
off-topic still could not be explained, caught or tuned (reeleehq/braidio#85:
a Dylan portrait over a sentence that no longer mentioned Dylan, a Beach Boys
frame under a tag naming a different concert). `video_panels.plan` now scores
every placement against its `anchor_text` through a **scorer**, and this
module is where scorers live.

A scorer has the shape of `illustration`’s reranking `Scorer` —
`(query, items) -> scores` — with the anchor text as the query and still
*bodies* (plain dicts) as the items, one score in `[0, 1]` per still. Batch
by design, so a model-backed scorer (illustration’s SigLIP rerank, its VLM
judge) embeds the text once per span, not once per candidate.

The default, [`lexical_relevance()`](_autosummary/braidio.relevance.html.md#braidio.relevance.lexical_relevance), needs nothing installed: the share of a
still’s naming words (`subject`, `title`, `key`) that the anchor text
actually says. It is deliberately literal — it cannot see that a studio console
suits “Tom Wilson booked a rhythm section” — so a low score means *the words do
not name this picture*, which is the question a disclaimer or a decorative role
has to answer, not a verdict that the picture is bad.

### Examples

```pycon
>>> dylan = {"key": "dylan-1965", "subject": "Bob Dylan, 1965"}
>>> said = "the same day as the sessions for Bob Dylan's Like a Rolling Stone"
>>> round(lexical_relevance(said, [dylan])[0], 2)
0.67
>>> lexical_relevance("overdubbed electric guitar onto the tape", [dylan])
[0.0]
>>> resolve_scorer("lexical") is lexical_relevance
True
```

### Module Attributes

| [`RelevanceScorer`](_autosummary/braidio.relevance.html.md#braidio.relevance.RelevanceScorer)   | `(anchor_text, still_bodies) -> one score in [0, 1] per still`.   |
|--------------------------------------------------------------------|-------------------------------------------------------------------|
| [`RELEVANCE_SCORERS`](_autosummary/braidio.relevance.html.md#braidio.relevance.RELEVANCE_SCORERS) | Registered scorers by id.                                         |

### Functions

| [`lexical_relevance`](_autosummary/braidio.relevance.html.md#braidio.relevance.lexical_relevance)(anchor_text, stills)   | Per still: the best share of a naming field's words that `anchor_text` says.   |
|-------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| [`register_relevance_scorer`](_autosummary/braidio.relevance.html.md#braidio.relevance.register_relevance_scorer)(name, scorer)  | Make `scorer` addressable by `name` (e.g. an illustration rerank adapter).     |
| [`resolve_scorer`](_autosummary/braidio.relevance.html.md#braidio.relevance.resolve_scorer)(spec)                     | A scorer from a registered name, a callable, or `None` (the default).          |
| [`scorer_id`](_autosummary/braidio.relevance.html.md#braidio.relevance.scorer_id)(spec)                          | The id a panel records for `spec`: its registered name, else its qualname.     |

### braidio.relevance.RELEVANCE_SCORERS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Callable](https://docs.python.org/3/library/typing.html#typing.Callable)[[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Sequence](https://docs.python.org/3/library/typing.html#typing.Sequence)[[Mapping](https://docs.python.org/3/library/typing.html#typing.Mapping)]], [Sequence](https://docs.python.org/3/library/typing.html#typing.Sequence)[[float](https://docs.python.org/3/builtins/functions.html#float)]]]* *= {'lexical': <function lexical_relevance>}*

Registered scorers by id. The id is what a panel records in `scorer`.

### braidio.relevance.RelevanceScorer

`(anchor_text, still_bodies) -> one score in [0, 1] per still`.

alias of `Callable`[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### braidio.relevance.lexical_relevance(anchor_text, stills)

Per still: the best share of a naming field’s words that `anchor_text` says.

The maximum over `NAMING_FIELDS`, so a long Commons title does not
dilute a short, exact subject.

```pycon
>>> beach = {"key": "central-park-decay",
...          "subject": "The Beach Boys in Central Park, 1971",
...          "title": "Beach Boys Good Vibrations from Central Park 1971"}
>>> lexical_relevance("half a million people all getting the joke", [beach])
[0.0]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.relevance.register_relevance_scorer(name, scorer)

Make `scorer` addressable by `name` (e.g. an illustration rerank adapter).

```pycon
>>> register_relevance_scorer("lexical", lexical_relevance)  # idempotent
```

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.relevance.resolve_scorer(spec)

A scorer from a registered name, a callable, or `None` (the default).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]], [`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### braidio.relevance.scorer_id(spec)

The id a panel records for `spec`: its registered name, else its qualname.

```pycon
>>> scorer_id(None), scorer_id(lexical_relevance)
('lexical', 'lexical')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.render.html.md

# braidio.render

Render a [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) into an audio file.

Walks the beats (filtered by the rights [`Profile`](_autosummary/braidio.rights.html.md#braidio.rights.Profile)):
narration beats are synthesized ([`braidio.tts`](_autosummary/braidio.tts.html.md#module-braidio.tts)) — as one call, or as paced
turns when the [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) asks for a smaller
`segmentation_unit` ([`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing)); segment beats are resolved
via a [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) and extracted (padded + faded);
scene breaks become a sting or a pause ([`braidio.structure`](_autosummary/braidio.structure.html.md#module-braidio.structure)). Every spoken
or clipped part is loudness-normalized, then either woven on a timeline (clips
tuck under narration — [`braidio.weave.weave_timeline()`](_autosummary/braidio.weave.html.md#braidio.weave.weave_timeline)) when a
[`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) enables it, or concatenated.

This is the no-graph fast path; the same core is reused by the nw-app
transforms (which add provenance + partial re-render).

### Functions

| [`narrate_turns`](_autosummary/braidio.render.html.md#braidio.render.narrate_turns)(turns, \*, stem, api_key, ...)   | Synthesize a paced narration beat: one TTS call per turn, real silence between.   |
|-------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------|
| [`plan_beat_turns`](_autosummary/braidio.render.html.md#braidio.render.plan_beat_turns)(text, \*, config, ...[, ...])  | Plan one narration beat's turns, or `[]` for the unpaced single call.             |
| [`render_production`](_autosummary/braidio.render.html.md#braidio.render.render_production)(script, \*, source[, ...])   | Render `script` under `profile` → a single audio file.                            |

### braidio.render.narrate_turns(turns, `*`, stem, api_key, voice_id, model_id, voice_settings, narrate_fn=None, spans_out=None, \*\*synth_kwargs)

Synthesize a paced narration beat: one TTS call per turn, real silence between.

A turn with no text is silence only (a beat that opens on an SSML break):
it is prepended to the next spoken turn. `synth_kwargs` (e.g.
`language_code`) go to every synthesis call.

This is the point of [`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing) — within one beat the tempo now
varies (a fresh prosodic arc per turn, a per-turn speed where the model has
one) and the silence between turns is proportional to how strongly the
boundary closes, instead of one flat arc with nothing inside it.

`narrate_fn` is the synthesis call (default: the ElevenLabs voice,
[`braidio.tts.voice_for()`](_autosummary/braidio.tts.html.md#braidio.tts.voice_for)); a caller that wants the cache status, or
another voice, passes its own.

`spans_out`, when given, is extended with one `TurnSpan` per spoken turn:
where its words sit in the returned file, measured from the synthesized
audio (the planned silences are added, not guessed at).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.render.plan_beat_turns(text, `*`, config, supports_speed, settings, seed_offset, native_break_s=0.0)

Plan one narration beat’s turns, or `[]` for the unpaced single call.

**Explicit pauses.** SSML breaks in the text (`<break time="6s"/>`,
`voxy.pauses`) are honoured on every model: a break of at most
`native_break_s` (what the voice renders itself: 3 s on ElevenLabs’ v2
family, none on v3/v4 or a non-ElevenLabs voice) stays in the text, and at
any other the beat is cut into turns with exactly that silence after the
turn before it (`boundary="break"`, never capped). A pause-free beat is
planned exactly as before.

The speed each turn is jittered around is the beat’s own `speed` setting
when it sets one (so a grave `v2-narrator`’s 0.94 survives being paced),
falling back to `WeaveConfig.speed_base`. A model with no speed control
(eleven v3 — [`braidio.delivery.Delivery.supports_speed`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery.supports_speed),
[`braidio.delivery.model_supports_speed()`](_autosummary/braidio.delivery.html.md#braidio.delivery.model_supports_speed)) plans none.

Shared by the fast path and the graph’s `narration_render.tts`, which is
what keeps their per-beat durations (and so their timelines) equal.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`NarrationTurn`](_autosummary/braidio.pacing.html.md#braidio.pacing.NarrationTurn)]

### braidio.render.render_production(script, `*`, source, api_key=None, speak=None, config=None, profile=Profile.PERSONAL, rights=None, delivery=None, cast=ConversationCast(roles={'A': 'cgSgspJ2msm6clMCkdW9', 'B': 'iP95p4xoKVk53GoZ742B'}, model_id='eleven_v3', settings={'stability': 0.45}), out_path=None, voice_id=None, crossfade_s=0.12, normalize=True, music_bed=None, structure=None, end_fade_s=0.35, end_silence_s=0.7, return_timeline=False, sound_design=None, voice=None, tts_dir='data/tts', clips_dir='data/clips', episodes_dir='data/episodes')

Render `script` under `profile` → a single audio file. Returns the path.

With `return_timeline=True` returns `(path, TimelineBreakdown)` instead —
the render records what it spent time on (per-beat kind, source interval,
duration, and offset) rather than leaving it to be reconstructed afterward,
plus, in `TimelineBreakdown.settings`, the settings that produced those
timings (see [`braidio.timeline.render_settings()`](_autosummary/braidio.timeline.html.md#braidio.timeline.render_settings)). Recording them is
what keeps a render reproducible: the pacing knobs below mean one script has
many possible cuts, so a persisted breakdown has to say which one it is.

Segment beats are resolved through `source` (a `SegmentSource`).
When `config` has `clip_edge_overlap_s > 0`, a clip is `placement="under"`,
or a `music_bed` is given, the parts are woven on a timeline; otherwise they
are concatenated. `rights` (if given) sets which segment rights are
publishable. `music_bed` lays an instrumental underscore under the whole
production (see [`braidio.music.MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed)).

`structure` (a [`braidio.structure.MusicStructure`](_autosummary/braidio.structure.html.md#braidio.structure.MusicStructure)) is how the
production marks its structure with music: a scene-break beat plays its
`sting` (or a pause when there is none / the break is marked `"none"`),
and a spotlit segment beat drops the bed out for its duration. `None`
uses the inert defaults — no sting asset, no clip spotlit by default — so a
script without scene breaks or spotlight flags renders exactly as before.

**Pacing inside a narration beat** is a `config` choice. By default
(`WeaveConfig.segmentation_unit == "beat"`) a beat is one TTS call — one
prosodic arc, no silence anywhere in it. Set a smaller
`segmentation_unit` and the beat is cut into turns of
`min_turn..max_turn` units, each synthesized separately with a jittered
`speed_base ± speed_jitter` (where the model has a speed knob) and
followed by `gap_turn_s` scaled to how strongly the boundary closes —
see [`braidio.pacing`](_autosummary/braidio.pacing.html.md#module-braidio.pacing). Those four knobs do **nothing** here at the
default unit, which is the historical behavior kept byte-identical.

`api_key` is an optional per-request ElevenLabs key threaded to every
synthesized beat — both narration ([`braidio.tts.narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)) and dialogue
([`braidio.conversation.render_dialogue()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_dialogue)). When `None` (default) each
synthesizer falls back to `$ELEVENLABS_API_KEY` (unchanged behavior); an
explicit key lets a caller (e.g. a per-user BYO-key request) override the
environment without mutating it. Segment beats never call ElevenLabs, so the
key does not touch them.

`speak` swaps the voice backend (a [`braidio.tts.Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak), e.g. a local
model through `voxy`): every narration beat and turn is spoken through it,
and a dialogue beat is spoken turn by turn (only ElevenLabs has the one-pass
Text-to-Dialogue path). Formats, pacing and weaving are unchanged. It is
handed the voice ids this render resolves (the format’s, the cast’s), so
pass `voice_id=` / `cast=` in its vocabulary, or map them inside it.
`None` (default) is the ElevenLabs path, exactly as before, unless
`config.tts` names a registered backend ([`braidio.tts.register_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts)),
which is how the graph path selects one too; an explicit `speak` wins.
`voice` (a [`braidio.tts.VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend)) wins over both: a whole strategy,
for a backend with its own cache or its own one-pass dialogue
(braidio#199).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`object`](https://docs.python.org/3/builtins/functions.html#object)]


# _autosummary/braidio.rights.html.md

# braidio.rights

Render profiles: enforce personal-vs-published rights as data.

Rights are encoded on the beats (`SegmentBeat.rights`, and — mechanically —
the presence of forbidden verbatim text in narration) and a **render profile**
filters the script into the beats that may actually render:

- `PERSONAL`  — include everything, including owned/copyrighted segment audio.
- `PUBLISHED` — exclude any non-publishable segment audio and any beat
  carrying forbidden verbatim text; keep original narration, publishable
  segments, and short transformative substitutes.

The rule is enforced *mechanically*: [`plan_production()`](_autosummary/braidio.rights.html.md#braidio.rights.plan_production) routes beats by
their `rights` flag, and [`find_verbatim_text()`](_autosummary/braidio.rights.html.md#braidio.rights.find_verbatim_text) / [`content_violations()`](_autosummary/braidio.rights.html.md#braidio.rights.content_violations)
scan the resulting published beats against a **caller-supplied** set of
forbidden texts (via [`RightsPolicy`](_autosummary/braidio.rights.html.md#braidio.rights.RightsPolicy)) — so a leak is a test failure, not a
judgment call. braidio owns the scanner + profile filter; the consumer injects
*what* is forbidden (e.g. Hamilton injects the song’s lyric lines).

Not legal advice.

### Module Attributes

| [`DEFAULT_PROFILE`](_autosummary/braidio.rights.html.md#braidio.rights.DEFAULT_PROFILE)   | The profile a render uses when the caller declares none — the permissive one, so a production that never mentions rights renders everything it was given.   |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`clip_plays_under`](_autosummary/braidio.rights.html.md#braidio.rights.clip_plays_under)(profile, rights[, publishable])   | Whether a segment with `rights` plays as audio under `profile`.   |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------|
| [`content_violations`](_autosummary/braidio.rights.html.md#braidio.rights.content_violations)(plan, forbidden, \*[, ...])     | Rights violations in a *published* plan (empty list = clean).     |
| [`find_verbatim_text`](_autosummary/braidio.rights.html.md#braidio.rights.find_verbatim_text)(text, forbidden, \*[, ...])     | Forbidden lines that appear (near-)verbatim in `text`.            |
| [`plan_production`](_autosummary/braidio.rights.html.md#braidio.rights.plan_production)(script, profile, \*[, ...])        | Filter `script` into the beats renderable under `profile`.        |
| [`rights_are_publishable`](_autosummary/braidio.rights.html.md#braidio.rights.rights_are_publishable)(rights[, publishable])      | The publishable test at the level of a bare `rights` string.      |
| [`segment_is_publishable`](_autosummary/braidio.rights.html.md#braidio.rights.segment_is_publishable)(beat[, publishable])        | Whether `beat`'s audio may play in the published cut.             |

### Classes

| [`PlannedBeat`](_autosummary/braidio.rights.html.md#braidio.rights.PlannedBeat)(kind, content, from_index[, ...])   | A beat resolved for a profile — what the renderer actually plays.                                    |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|
| [`Profile`](_autosummary/braidio.rights.html.md#braidio.rights.Profile)(\*values)                               | Which projection of the production we render.                                                        |
| [`RenderPlan`](_autosummary/braidio.rights.html.md#braidio.rights.RenderPlan)(profile[, beats, dropped, ...])      | What a render will do under a rights profile: the planned beats and what was dropped or substituted. |
| [`RightsPolicy`](_autosummary/braidio.rights.html.md#braidio.rights.RightsPolicy)([forbidden_texts, ...])            | Injected rights configuration for the published profile.                                             |

### Exceptions

| [`RightsViolation`](_autosummary/braidio.rights.html.md#braidio.rights.RightsViolation)   | A render would play source audio the profile it claims forbids.   |
|--------------------------------------------------------------------|-------------------------------------------------------------------|

### braidio.rights.DEFAULT_PROFILE *: [Profile](_autosummary/braidio.rights.html.md#braidio.rights.Profile)* *= Profile.PERSONAL*

The profile a render uses when the caller declares none — the permissive
one, so a production that never mentions rights renders everything it was
given. **Every** entry point resolves its default from here (the no-graph
fast path [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production) /
[`braidio.formats.render_format()`](_autosummary/braidio.formats.html.md#braidio.formats.render_format), the graph path
`braidio.transforms.weave_project()`, and the MCP tools), so the two
render paths cannot drift into disagreeing about what “unspecified” means.

### *class* braidio.rights.PlannedBeat(kind, content, from_index, note='', turns=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A beat resolved for a profile — what the renderer actually plays.

`kind` is `"narration"` (synthesize `content`), `"clip"` (resolve
`content` as a segment reference and cut audio), `"dialogue"` (synthesize
`turns`) or `"scene_break"` (a structural boundary — no content; the
renderer marks it with music). `from_index` points at the source beat;
`note` records any substitution/drop reasoning.

### *class* braidio.rights.Profile(\*values)

Bases: [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Enum`](https://docs.python.org/3/library/enum.html#enum.Enum)

Which projection of the production we render.

### *class* braidio.rights.RenderPlan(profile, beats=list(), dropped=list(), substituted=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a render will do under a rights profile: the planned beats and what was dropped or substituted.

### *class* braidio.rights.RightsPolicy(forbidden_texts=<function RightsPolicy.<lambda>>, publishable_clip_rights=frozenset({'public-domain'}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Injected rights configuration for the published profile.

`forbidden_texts` yields the strings that must not appear verbatim in
published narration (e.g. copyrighted lyric lines). `publishable_clip_rights`
is the set of segment `rights` values allowed in the published cut.

### *exception* braidio.rights.RightsViolation

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A render would play source audio the profile it claims forbids.

Raised where a rights decision is *verified* rather than made — today by the
graph path’s episode transform, which checks the members it is about to
weave against the profile it is about to stamp on them. A `ValueError`
subclass so existing callers keep catching it, typed so a caller that cares
can tell a rights refusal from a malformed input.

### braidio.rights.clip_plays_under(profile, rights, publishable=frozenset({'public-domain'}))

Whether a segment with `rights` plays as audio under `profile`.

The whole clip-routing rule, in one place: `PERSONAL` plays everything,
`PUBLISHED` plays only publishable rights. [`plan_production()`](_autosummary/braidio.rights.html.md#braidio.rights.plan_production) asks it
when it filters a script, and the graph’s episode transform re-asks it at
weave time to verify that the members it inherited still match the profile
the production now declares — one rule, asked twice, never copied.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### braidio.rights.content_violations(plan, forbidden, `*`, min_words=5)

Rights violations in a *published* plan (empty list = clean).

Fails if any planned beat plays non-publishable segment audio, or any
narration beat contains forbidden verbatim text.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.rights.find_verbatim_text(text, forbidden, `*`, min_words=5)

Forbidden lines that appear (near-)verbatim in `text`.

A line counts as leaked if `text` shares a run of `min_words` consecutive
words with it (case-insensitive, word-level). Single words and short common
phrases don’t trip it — only substantial verbatim quoting.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.rights.plan_production(script, profile, `*`, publishable_clip_rights=frozenset({'public-domain'}))

Filter `script` into the beats renderable under `profile`.

`profile` may be its value (`"published"`): it is coerced here, the one
door every render and estimate plans through, because the rules below
compare by identity and a string would plan half a published cut.

* **Return type:**
  [`RenderPlan`](_autosummary/braidio.rights.html.md#braidio.rights.RenderPlan)

### braidio.rights.rights_are_publishable(rights, publishable=frozenset({'public-domain'}))

The publishable test at the level of a bare `rights` string.

The graph records rights on nodes, not on `SegmentBeat`s, so the check
has to be askable without a beat in hand — but it must stay the *same*
check. [`segment_is_publishable()`](_autosummary/braidio.rights.html.md#braidio.rights.segment_is_publishable) is this function with a beat
unwrapped, never a parallel rule.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### braidio.rights.segment_is_publishable(beat, publishable=frozenset({'public-domain'}))

Whether `beat`’s audio may play in the published cut.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/braidio.script.html.md

# braidio.script

Composition model — the ordered beats a render walks.

A [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script) is an ordered list of beats: a [`Narration`](_autosummary/braidio.script.html.md#braidio.script.Narration) (spoken,
synthesized), a [`Dialogue`](_autosummary/braidio.script.html.md#braidio.script.Dialogue) (a multi-voice exchange), a [`SegmentBeat`](_autosummary/braidio.script.html.md#braidio.script.SegmentBeat)
(a *reference* to a span of source media to resolve and weave in), or a
[`SceneBreak`](_autosummary/braidio.script.html.md#braidio.script.SceneBreak) (a structural boundary — “new section” — that the renderer
marks with music, see [`braidio.structure`](_autosummary/braidio.structure.html.md#module-braidio.structure)). This is the generic,
media-agnostic projection a renderer consumes; how a reference maps to audio is a
[`braidio.sources.SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) concern, and what the beats are backed by
(lyrics, a graph, hand-authoring) is the consumer’s concern.

### Functions

| [`narration_segments`](_autosummary/braidio.script.html.md#braidio.script.narration_segments)(script)   | All narration (default text) of a script, as sentence-level segments.   |
|-------------------------------------------------------------------------------|-------------------------------------------------------------------------|

### Classes

| [`Dialogue`](_autosummary/braidio.script.html.md#braidio.script.Dialogue)(turns[, label])                      | A multi-speaker commentary exchange (the conversational register).      |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`Narration`](_autosummary/braidio.script.html.md#braidio.script.Narration)(text[, style, published_text, ...]) | A spoken narration beat (authored, synthesized by TTS).                 |
| [`SceneBreak`](_autosummary/braidio.script.html.md#braidio.script.SceneBreak)([label, marker])                   | A structural boundary between sections — the "new scene" beat.          |
| [`Script`](_autosummary/braidio.script.html.md#braidio.script.Script)(title, id_slug[, beats])               | An ordered production script.                                           |
| [`SegmentBeat`](_autosummary/braidio.script.html.md#braidio.script.SegmentBeat)(reference[, label, rights, ...])  | A span of source media to weave in, addressed by an opaque `reference`. |

### *class* braidio.script.Dialogue(turns, label='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A multi-speaker commentary exchange (the conversational register).

`turns` is an ordered tuple of `(role, text)` pairs (roles like
`"A"`/`"B"` map to voices via a [`ConversationCast`](_autosummary/braidio.conversation.html.md#braidio.conversation.ConversationCast)
at render time). Rendered in ONE pass via Text-to-Dialogue so it sounds like
people talking to each other. This is our own commentary → always publishable
(its text is still scanned for forbidden verbatim quotes in the published cut).

### *class* braidio.script.Narration(text, style=None, published_text=None, lead_gap_s=0.0, voice=None, voice_settings=None, written=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A spoken narration beat (authored, synthesized by TTS).

`published_text` is an optional rights-safe rewrite the published profile
uses when the default `text` quotes forbidden (e.g. copyrighted) content;
leave it `None` when the narration is already clean.

`written` is the text as authored, when `text` has been respelled for the
voice (`BDUF` → `bee-duff`): `text` is what the voice receives,
`written` is what a viewer should read, so captions show it (braidio#237).
`None` means the two are the same.

`lead_gap_s` prepends a beat of silence — breathing room before a
register change (e.g. a book-read entering after a conversation), so it
doesn’t feel glued to the previous speaker.

`voice` and `voice_settings` are per-beat overrides so one timeline can
carry contrasting roles — e.g. a lively *presenter* and a graver *book
narrator* (different voice, and/or a different delivery preset’s
`voice_settings`). Both fall back to the render’s production-level defaults
when `None`.

### *class* braidio.script.SceneBreak(label='', marker=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A structural boundary between sections — the “new scene” beat.

Audio has no visual white space, so a boundary has to be *heard*: the
renderer marks it with a sting (a short musical marker) when the production
supplies one and the resolved `marker` is `"sting"`, and otherwise with
a beat of silence. This is the beat the format templates’ structure — a
debate’s open / rebuttal / close, a panel’s rounds, a documentary’s acts —
is expressed with; the talk on either side is unchanged.

`marker` overrides the format default per break (`None` = defer to
`braidio.structure.MusicStructure.scene_marker`). `label` names the
section that starts here (e.g. `"rebuttal"`) for the timeline breakdown.
A scene break synthesizes nothing, so it costs nothing.

### *class* braidio.script.Script(title, id_slug, beats=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An ordered production script.

### *class* braidio.script.SegmentBeat(reference, label='', rights='owned-local', published_substitute=None, placement='before', spotlight=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A span of source media to weave in, addressed by an opaque `reference`.

The renderer resolves `reference` → `[start,end)` via a
[`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) and cuts it. `rights` (e.g.
`owned-local` / `copyrighted` / `public-domain`) drives the render
profile; `published_substitute` is a transformative narration the
published profile swaps in when the segment’s audio can’t be used.

`placement` is how the clip sits against the talk (the weaving grammar):
`"before"` (default) and `"after"` play the clip **clean** in its own
slot — the set-up→clip and clip→payoff patterns, distinguished by where you
order the beat relative to the talk. `"under"` plays the clip
**concurrently beneath the following talk beat**, ducked by `duck_db` —
the “host talks over the clip” technique (place the clip *immediately before*
the talk it should sit under).

`spotlight` is the fade-to-spotlight override: `True` drops the music
bed out before this clip so it lands in silence rather than competing with
underscore (the bed resumes after it); `False` keeps the bed under it.
`None` (default) defers to the format’s
`braidio.structure.MusicStructure.spotlight_clips`. Without a music
bed the flag is inert.

### braidio.script.narration_segments(script)

All narration (default text) of a script, as sentence-level segments.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/braidio.sound_design.html.md

# braidio.sound_design

Sound design for a rendered production: foley chooses and places the effects (braidio#161).

braidio designs no sound of its own beyond the caller’s music bed and the
structural stings. Sound effects are `foley`’s job: `foley.score()` reads
the narration text, picks sounds under its fail-closed licence gate, aligns
them to the spoken words in the rendered audio, weaves them in and masters the
mix. This module is the one adapter from a braidio render to that call:

- [`SoundDesign`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign) is the switch and its knobs. Its *absence* is “off”: a
  render that is not given one is byte-for-byte what it was before.
- [`talk_segments()`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.talk_segments) turns the render’s talk spans (where each spoken beat
  sits on the episode, and what it says) into foley’s segments: one per
  sentence, each with an estimated start, so foley’s per-segment `max_events`
  cap is per sentence (the taste ceiling) and its aligner searches the right
  stretch of audio rather than the whole file. Clips and stings contribute no
  segment, so no effect is anchored to a song excerpt.
- [`score_mix()`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.score_mix) runs the designer over the mix and writes the result.

foley is the optional `braidio[sound]` extra, imported only when a design
runs. The designer is a seam (`SoundDesign(designer=...)`), so a host can
bring its own and the tests run without foley.

```pycon
>>> talk_segments([TalkSpan(start_s=2.0, duration_s=4.0, text="Rain fell. Door shut.")])
(['Rain fell.', 'Door shut.'], [2.0, 4.0])
```

### Module Attributes

| [`SOUND_EXTRA`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SOUND_EXTRA)          | The extra that installs the default designer.                                                                                             |
|-----------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_MAX_EVENTS`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.DFLT_MAX_EVENTS)      | foley's defaults, named so a render record can say what was asked for.                                                                    |
| [`SOUND_SIDECAR_SUFFIX`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SOUND_SIDECAR_SUFFIX) | what was designed, and the credits that must ship with it (`episode.mp3` → `episode.sound.json`).                                         |
| [`COST_UNKNOWN`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.COST_UNKNOWN)         | foley reports no spend yet (reeleehq/foley#280), though it may pay for an LLM rung or a generated sound, capped by `SoundDesign.max_usd`. |
| [`Designer`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.Designer)             | `foley.score`'s signature (segments, then keyword options).                                                                               |

### Functions

| [`level_change_db`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.level_change_db)(before, after)                    | How much louder `after` is than `before` (integrated loudness, dB); `0.0` when either is silent, so a silent voice moves no bed.                                                            |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`master_levels`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.master_levels)(master, \*[, default_lufs, ...])    | `(target LUFS, true-peak ceiling dBTP)` of a designer's delivery profile (`"podcast"`, `"streaming"`.                                                                                       |
| [`score_mix`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.score_mix)(audio, spans, \*, design, profile, ...) | Sound-design the mix at `audio` and write the result to `out_path`.                                                                                                                         |
| [`spoken_of`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.spoken_of)(beat)                                   | What a script beat says aloud: a narration's text, a dialogue's turns, `""` for anything else (a clip's words are the source's; a scene break says nothing).                                |
| [`spoken_text`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.spoken_text)(text)                                 | `text` without its audio tags, whitespace collapsed.                                                                                                                                        |
| [`talk_segments`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.talk_segments)(spans)                              | foley's `(segments, segment_starts)` for the talk on a timeline.                                                                                                                            |
| [`talk_spans`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.talk_spans)(beats, texts)                          | The spoken [`TalkSpan`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.TalkSpan) of a timeline: its beat spans (anything with `start` and `duration`) zipped with what each says, silent ones left out. |

### Classes

| [`ScoredMix`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.ScoredMix)(path[, timeline, credits, ...])       | What a sound-design pass made: the mix, and what must ship with it.                                  |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|
| [`SoundDesign`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign)([max_events, master, max_usd, ...]) | Sound design is on, with these knobs (foley's defaults throughout).                                  |
| [`TalkSpan`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.TalkSpan)(start_s, duration_s, text)             | One spoken beat on the episode timeline: where it starts, how long it lasts, and what is said in it. |

### braidio.sound_design.COST_UNKNOWN *= {'cost_basis': 'unknown', 'cost_usd': None}*

foley reports no spend yet
(reeleehq/foley#280), though it may pay for an LLM rung or a generated
sound, capped by `SoundDesign.max_usd`. Unknown, never `0.0`.

* **Type:**
  What a design run spent is not known

### braidio.sound_design.DFLT_MAX_EVENTS *= 6*

foley’s defaults, named so a render record can say what was asked for.

### braidio.sound_design.Designer

`foley.score`’s signature (segments, then keyword options).

* **Type:**
  The designer

alias of `Callable`[[…], [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### braidio.sound_design.SOUND_EXTRA *= 'sound'*

The extra that installs the default designer.

### braidio.sound_design.SOUND_SIDECAR_SUFFIX *= '.sound.json'*

what was designed, and the credits that must
ship with it (`episode.mp3` → `episode.sound.json`).

* **Type:**
  Beside a sound-designed episode

### *class* braidio.sound_design.ScoredMix(path, timeline=dict(), credits=dict(), captions_vtt='', notes=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a sound-design pass made: the mix, and what must ship with it.

`credits` must be published with the episode (licences of the sounds
used); `timeline` is foley’s editable sound-design timeline; `captions_vtt`
are SDH captions (sound cues only, no speech).

#### to_dict()

Plain JSON (everything but the path); foley’s numpy scalars become
Python numbers, so the record survives `json.dumps` as is.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* braidio.sound_design.SoundDesign(max_events=6, master='podcast', max_usd=None, allow_generate=True, designer=None, writer=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Sound design is on, with these knobs (foley’s defaults throughout).

`max_events` caps the sounds per *sentence*; `master` is foley’s
delivery target (it always masters the woven mix, and `"podcast"` is
-16 LUFS / -1 dBTP, braidio’s own default); `max_usd` caps what one run
may spend (`None`: foley’s default cap); `allow_generate=False` is
retrieval only, with no paid generation fallback (offline and CI renders).
The licence intent is not a knob here: it follows the render’s rights
profile ([`commercial_ok()`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign.commercial_ok)). `designer` is the strategy that does the
work, called like `foley.score()` (default: foley itself), and
`writer` the one that writes its mix, `(weave, path) -> None` (default:
soundfile then ffmpeg to MP3); neither is part of the record, and both are
fast-path only (the graph runs nw’s foley Transform, which records them).

#### *static* commercial_ok(profile)

foley’s licence intent for `profile`: a published production admits
only commercially-licensed sounds; a personal one also non-commercial.

```pycon
>>> SoundDesign.commercial_ok(Profile.PUBLISHED), SoundDesign.commercial_ok(Profile.PERSONAL)
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### missing_dependencies(`*`, writes_mix=True)

What this design needs and this environment lacks, by import name:
`foley` unless a `designer` replaces it, and, when braidio writes
the mix itself (`writes_mix`, the fast path) with no `writer`,
`soundfile`. Checked **before** a render spends anything, so a
missing extra fails at the door rather than after every voice is billed.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### require(`*`, writes_mix=True)

Raise `ModuleNotFoundError` naming the extra when
[`missing_dependencies()`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.SoundDesign.missing_dependencies) is not empty.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### to_config(profile)

The graph’s `sound-design-config/v1` body (nw’s schema) for a
production rendered under `profile`: these knobs, switched on, with
the licence intent the profile implies.

```pycon
>>> SoundDesign(max_events=2).to_config(Profile.PERSONAL)["commercial_ok"]
False
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### to_dict()

Plain JSON, for a render’s settings record.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### *class* braidio.sound_design.TalkSpan(start_s, duration_s, text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One spoken beat on the episode timeline: where it starts, how long it
lasts, and what is said in it.

### braidio.sound_design.level_change_db(before, after)

How much louder `after` is than `before` (integrated loudness, dB);
`0.0` when either is silent, so a silent voice moves no bed.

What a designer’s mastering did to the voice it was handed: the gain a bed
stem laid back under the design needs to keep the episode’s balance
([`braidio.weave.lay_bed()`](_autosummary/braidio.weave.html.md#braidio.weave.lay_bed), braidio#227).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.sound_design.master_levels(master, `*`, default_lufs=-16.0, default_peak=-1.0)

`(target LUFS, true-peak ceiling dBTP)` of a designer’s delivery profile
(`"podcast"`, `"streaming"`… or a foley `MasterProfile`), for a mix
re-mastered after the design (a bed laid back under it, braidio#262), so it
lands where the design asked. Read through `foley.resolve_master`; when
foley is not installed (a host’s own designer) or does not know the name,
the defaults (the render’s own level).

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.sound_design.score_mix(audio, spans, `*`, design, profile, out_path)

Sound-design the mix at `audio` and write the result to `out_path`.

`spans` is the talk on the mix’s timeline ([`talk_segments()`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.talk_segments)). The
design’s `designer` (default `foley.score()`) is called with foley’s
keywords; its `writer` writes the `weave` result (default: an MP3
through ffmpeg). `out_path` may be `audio` itself: the mix is fully
read before anything is written.

Raises `ValueError` when there is no talk to design for, rather than
hand foley nothing and report an undesigned mix as designed.

* **Return type:**
  [`ScoredMix`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.ScoredMix)

### braidio.sound_design.spoken_of(beat)

What a script beat says aloud: a narration’s text, a dialogue’s turns,
`""` for anything else (a clip’s words are the source’s; a scene break
says nothing).

```pycon
>>> from braidio.script import Dialogue, Narration
>>> spoken_of(Narration("Hi.")), spoken_of(Dialogue(turns=[("a", "Yes."), ("b", "No.")]))
('Hi.', 'Yes. No.')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.sound_design.spoken_text(text)

`text` without its audio tags, whitespace collapsed.

```pycon
>>> spoken_text("[dryly] Well. [pause] That went  well.")
'Well. That went well.'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.sound_design.talk_segments(spans)

foley’s `(segments, segment_starts)` for the talk on a timeline.

Each span’s sentences start where the span starts, then advance in
proportion to the characters spoken before them. That is an estimate (the
beat’s start is exact, the sentence’s is not), and it only has to put
foley’s aligner in the right stretch of audio.

foley needs every worded segment to start strictly after the previous one.
The weave crossfades consecutive beats, so a beat can start before the
previous one ends: each span’s sentences are therefore spread over its
*window*, from its start to the next span’s start (or its own end when
that comes first), never over its full duration.

```pycon
>>> talk_segments([TalkSpan(0.0, 3.0, "One. Two two two."), TalkSpan(5.0, 1.0, "")])
(['One.', 'Two two two.'], [0.0, 0.75])
```

A long beat whose short last sentence would land after the crossfaded next
beat’s start stays inside its window:

```pycon
>>> talk_segments([TalkSpan(0.0, 12.0, "x" * 98 + ". No."), TalkSpan(11.88, 2.0, "Next.")])[1]
[0.0, 11.531, 11.88]
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### braidio.sound_design.talk_spans(beats, texts)

The spoken [`TalkSpan`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.TalkSpan) of a timeline: its beat spans (anything with
`start` and `duration`) zipped with what each says, silent ones left out.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TalkSpan`](_autosummary/braidio.sound_design.html.md#braidio.sound_design.TalkSpan)]


# _autosummary/braidio.sources.html.md

# braidio.sources

Segment sources: resolve a *reference* to a cuttable `[start, end]` window.

A production weaves in extracted segments of source media. *How* a reference
(a lyric quote, an audiobook passage, a news phrase, an SFX cue) maps to a
concrete `[start, end]` span of a source asset is pluggable via the
[`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) protocol — the weave engine never needs to know it is
lyrics.

This module ships three generic implementations. [`TimedLineSegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLineSegmentSource),
a token-F1 matcher over time-aligned lines ([`TimedLine`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLine)). It answers a
reference by the best contiguous run of lines — handling exact, sub-line, and
multi-line references. Consumers bind it to their own timed lines + asset (e.g.
Hamilton binds LRCLIB line timings + owned song audio). And
[`NamespacedSegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.NamespacedSegmentSource) routes a *prefixed* reference to one of several
sub-sources, which is how a production that cuts between two recordings of the
same work says which recording a given quote should come from. And
[`SpanSource`](_autosummary/braidio.sources.html.md#braidio.sources.SpanSource), for a caller that already knows each excerpt’s file and
times: the reference itself is `"<asset>@<start>-<end>"`.

Also provides the lower-level resolver ([`find_segment()`](_autosummary/braidio.sources.html.md#braidio.sources.find_segment), [`load_timing()`](_autosummary/braidio.sources.html.md#braidio.sources.load_timing))
and the resolve-and-cut convenience ([`cut_quote()`](_autosummary/braidio.sources.html.md#braidio.sources.cut_quote)) used directly by the
Hamilton pilot; new code should prefer the [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) protocol +
[`braidio.weave.extract_padded()`](_autosummary/braidio.weave.html.md#braidio.weave.extract_padded).

### Functions

| [`cut_quote`](_autosummary/braidio.sources.html.md#braidio.sources.cut_quote)(audio_path, lines, quote, out_path, \*)   | Resolve `quote` → segment and cut it from `audio_path` (pad + fades).                                       |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|
| [`find_segment`](_autosummary/braidio.sources.html.md#braidio.sources.find_segment)(lines, quote, \*[, max_span, ...])     | Best contiguous run of timed lines matching `quote`, or `None`.                                             |
| [`load_timing`](_autosummary/braidio.sources.html.md#braidio.sources.load_timing)(path)                                   | Load a `{lines: [{index,start_s,end_s,text}]}` JSON into <br/><br/>```<br/>`<br/>```<br/><br/>TimedLine\`s. |

### Classes

| [`NamespacedSegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.NamespacedSegmentSource)(sources, \*[, sep, ...])   | A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) that routes prefixed references to sub-sources.   |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment)(asset_path, start_s, end_s)        | A cuttable span of a source asset — what a [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) returns. |
| [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment)(start_s, end_s, score, line_start, ...)    | A resolved window for a reference, with the matched line span.                                                     |
| [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource)(\*args, \*\*kwargs)                  | Resolve an opaque `reference` to a [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) (or None).     |
| [`SpanSource`](_autosummary/braidio.sources.html.md#braidio.sources.SpanSource)(assets)                                 | A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) for explicit spans: `"<asset>@<start>-<end>"`.    |
| [`TimedLine`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLine)(index, start_s, end_s, text)             | A source line with a `[start_s, end_s)` window (end may be None = tail).                                           |
| [`TimedLineSegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLineSegmentSource)(\*, lines, asset_path)      | A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) over time-aligned lines + one source asset.       |

### *class* braidio.sources.NamespacedSegmentSource(sources, `*`, sep=':', default=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) that routes prefixed references to sub-sources.

A production that cuts between *several* recordings of the same work — two
takes of one song, a studio master and a live version, an audiobook read in
two languages — hits a wall: `render_production(..., source=...)` takes one
[`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource), and a reference like a lyric line matches equally
well in every recording. Which asset a quote should come from is a
*production* decision, not something a token matcher can infer.

This routes on an explicit prefix, so the script says which recording it
means:

```default
source = NamespacedSegmentSource(
    {
        "1966": TimedLineSegmentSource(lines=studio, asset_path="studio.mp3"),
        "1981": TimedLineSegmentSource(lines=live, asset_path="live.mp3"),
    }
)
SegmentBeat("1981: and in the naked light I saw")  # → the live master
```

* **Parameters:**
  * **sources** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource)]) – Namespace → sub-source. Namespaces are matched
    case-insensitively and with surrounding whitespace stripped.
  * **sep** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Separator between the namespace and the reference body.
  * **default** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Namespace used for an *unprefixed* reference. `None` (the
    default) makes an unprefixed reference an error.
* **Raises:**
  [**KeyError**](https://docs.python.org/3/builtins/exceptions.html#KeyError) – on an unknown namespace, or an unprefixed reference with no
      `default`. This is deliberate: silently falling through to the
      wrong recording would ship one performance under commentary that
      describes another — the failure a listener cannot detect and the
      author cannot see in a diff.

#### *property* namespaces *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

The namespaces this source routes, in insertion order.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### split(reference)

Split `reference` into `(namespace, body)`, applying the default.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### *class* braidio.sources.ResolvedSegment(asset_path, start_s, end_s, score=1.0, matched_text='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A cuttable span of a source asset — what a [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) returns.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`, rounded to ms).

### *class* braidio.sources.Segment(start_s, end_s, score, line_start, line_end, matched_text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A resolved window for a reference, with the matched line span.

#### *property* duration_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end_s - start_s`, rounded to ms).

### *class* braidio.sources.SegmentSource(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

Resolve an opaque `reference` to a [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) (or None).

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* braidio.sources.SpanSource(assets)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) for explicit spans: `"<asset>@<start>-<end>"`.

For a caller that already knows which file and which seconds to cut (times
checked beforehand, say) and so needs no matcher:

```default
source = SpanSource({"ep1": "ep1.mp3", "ep2": "ep2.mp3"})
SegmentBeat("ep1@412.5-448.0")
```

The reference is a string, not an id into a mapping, on purpose: references
are persisted in a weave project, and a self-describing one still means the
same cut when the project is reloaded by a process that built its
`SpanSource` differently. Only the asset *name* is looked up.

An unknown asset, or a span that is malformed or empty (`end <= start`,
negative or non-numeric times), resolves to `None` — the caller’s
unresolved-reference handling reports it.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### *class* braidio.sources.TimedLine(index, start_s, end_s, text)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A source line with a `[start_s, end_s)` window (end may be None = tail).

### *class* braidio.sources.TimedLineSegmentSource(`*`, lines, asset_path, song_end_s=None, min_score=0.5)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) over time-aligned lines + one source asset.

Binds the generic [`find_segment()`](_autosummary/braidio.sources.html.md#braidio.sources.find_segment) matcher to a concrete asset so the
weave engine can `resolve(reference) -> ResolvedSegment`.

#### resolve(reference)

Resolve `reference` to a segment, or `None` when it names nothing known.

* **Return type:**
  [`ResolvedSegment`](_autosummary/braidio.sources.html.md#braidio.sources.ResolvedSegment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.sources.cut_quote(audio_path, lines, quote, out_path, `*`, pad_pre_s=0.15, pad_post_s=0.35, fade_s=0.04, min_score=0.5, song_end_s=None)

Resolve `quote` → segment and cut it from `audio_path` (pad + fades).

Convenience combining [`find_segment()`](_autosummary/braidio.sources.html.md#braidio.sources.find_segment) + an ffmpeg cut. Returns the
resolved [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment) (raises `LookupError` if unmatched). New code
should prefer a [`SegmentSource`](_autosummary/braidio.sources.html.md#braidio.sources.SegmentSource) + [`braidio.weave.extract_padded()`](_autosummary/braidio.weave.html.md#braidio.weave.extract_padded).

* **Return type:**
  [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment)

### braidio.sources.find_segment(lines, quote, `*`, max_span=12, min_score=0.5, song_end_s=None)

Best contiguous run of timed lines matching `quote`, or `None`.

Scores every run `lines[i..j]` (up to `max_span` lines) by token F1
against the reference’s tokens and returns the highest-scoring run clearing
`min_score`. Handles single-line, sub-line, and multi-line references.

* **Return type:**
  [`Segment`](_autosummary/braidio.sources.html.md#braidio.sources.Segment) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.sources.load_timing(path)

Load a `{lines: [{index,start_s,end_s,text}]}` JSON into 

```
`
```

TimedLine\`s.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`TimedLine`](_autosummary/braidio.sources.html.md#braidio.sources.TimedLine)]


# _autosummary/braidio.structure.html.md

# braidio.structure

Structural music — stings at scene breaks, fade-to-spotlight on exhibits.

The music bed ([`braidio.music`](_autosummary/braidio.music.html.md#module-braidio.music)) is the *continuous* music layer. This module
is the *structural* one: the cues that tell a listener where they are, because
audio has no visual white space (`misc/docs/research/commentary-formats-and-
styles.md`, “Music as structure”):

- a **sting** — a short musical marker — at a [`SceneBreak`](_autosummary/braidio.script.html.md#braidio.script.SceneBreak)
  (“new section”);
- **fade-to-spotlight** — the bed drops *out* before a key exhibit so the clip
  lands in silence instead of competing with underscore, and resumes after it.

Both are driven by a [`MusicStructure`](_autosummary/braidio.structure.html.md#braidio.structure.MusicStructure): the format’s defaults
(`scene_marker`, `spotlight_clips`) plus the production’s [`Sting`](_autosummary/braidio.structure.html.md#braidio.structure.Sting)
asset. It is the single seam [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production) takes
(`structure=`); `None` means “no structure” and reproduces the plain weave
exactly. A beat overrides the defaults with `SceneBreak.marker` /
`SegmentBeat.spotlight`.

braidio ships **no music**: like the bed, the sting is an app-supplied asset
(`render_format(..., sting_asset=…)`). A scene break with no sting to play is
still audible — as `MusicStructure.pause_s` of silence — so the structure
is never silently lost.

### Functions

| [`prepare_pause`](_autosummary/braidio.structure.html.md#braidio.structure.prepare_pause)(seconds, out_path, \*[, ...])     | Render `seconds` of stereo silence — a scene break with no sting to play.   |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`prepare_sting`](_autosummary/braidio.structure.html.md#braidio.structure.prepare_sting)(sting, out_path, \*, target_lufs) | Render `sting` to a ready-to-place part: trimmed, faded, levelled, padded.  |

### Classes

| [`MusicStructure`](_autosummary/braidio.structure.html.md#braidio.structure.MusicStructure)([sting, scene_marker, ...])   | How a production marks its structure with music — the render seam.   |
|-----------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`Sting`](_autosummary/braidio.structure.html.md#braidio.structure.Sting)(asset_path[, gain_db, max_len_s, ...]) | A short musical marker played at a scene break.                      |

### *class* braidio.structure.MusicStructure(sting=None, scene_marker='sting', spotlight_clips=False, pause_s=0.8)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

How a production marks its structure with music — the render seam.

`scene_marker` is the default for a [`SceneBreak`](_autosummary/braidio.script.html.md#braidio.script.SceneBreak)
whose `marker` is `None` (`"sting"` / `"none"`). `spotlight_clips`
is the default for a [`SegmentBeat`](_autosummary/braidio.script.html.md#braidio.script.SegmentBeat) whose
`spotlight` is `None` — `True` drops the bed under every exhibit.
`sting` is the production’s sting asset; with none supplied a
`"sting"`-marked break falls back to `pause_s` of silence.

The all-defaults value is inert for a script with no scene breaks and no
spotlight-marked clips: a format that declares no structure renders exactly
as it did without this layer.

#### marker_for(beat)

The marker a scene break renders with (its override, else the default).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### marker_of(marker)

The marker a break with this per-beat override renders with.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### plays_sting(beat)

Whether `beat` plays the sting (marked `"sting"` *and* one is supplied).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### plays_sting_of(marker)

Whether this per-beat marker plays the sting (and one is supplied).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### spotlight_for(beat)

Whether `beat` is spotlit (its override, else the format default).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### spotlight_of(spotlight)

Whether this per-beat override is spotlit (`None` = the format default).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### *class* braidio.structure.Sting(asset_path, gain_db=-6.0, max_len_s=3.0, fade_out_s=0.5, gap_after_s=0.3)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A short musical marker played at a scene break.

`asset_path` is an app-supplied sound (a hit, a riser, a few notes of the
theme). It is trimmed to `max_len_s` with a `fade_out_s` tail, levelled
to the production’s loudness target, sat `gain_db` under the voice, and
followed by `gap_after_s` of breathing room before the talk resumes.

### braidio.structure.prepare_pause(seconds, out_path, `*`, sample_rate=44100)

Render `seconds` of stereo silence — a scene break with no sting to play.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.structure.prepare_sting(sting, out_path, `*`, target_lufs, sample_rate=44100)

Render `sting` to a ready-to-place part: trimmed, faded, levelled, padded.

The result is already at production level (`target_lufs + sting.gain_db`),
so the caller places it as-is rather than normalizing it again. The level is
one measured gain with a true-peak limit applied last, so the ceiling holds
whatever `gain_db` is ([`braidio.leveling.level_part()`](_autosummary/braidio.leveling.html.md#braidio.leveling.level_part), as every
spoken part gets), not a gain ridden through the sting. Returns `out_path`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)


# _autosummary/braidio.style.html.md

# braidio.style

Style audit — flag the recycled rhetorical tics in commentary text.

The companion, in code, to `misc/docs/style/anti-platitude-checklist.md`: scan
authored commentary for the empty structural platitudes a writing model falls
back on, so a production can self-check (and measure) instead of eyeballing.

> from braidio.style import audit_platitudes, platitude_rate
> findings = audit_platitudes(commentary_text)   # [{pattern, match, start}, …]
> rate = platitude_rate(commentary_text)          # flagged hits per 1000 words

Not every match is a crime — the guide says these moves are fine *sparingly*; the
value is the RATE and which patterns dominate. Chiasmus (“the X that did Y is the
X that does Z”) isn’t reliably regex-detectable and is intentionally omitted.

### Module Attributes

| [`PLATITUDE_PATTERNS`](_autosummary/braidio.style.html.md#braidio.style.PLATITUDE_PATTERNS)   | name → compiled pattern for the detectable overused moves.   |
|-----------------------------------------------------------------------|--------------------------------------------------------------|
| [`TAG_RATE_FLOOR`](_autosummary/braidio.style.html.md#braidio.style.TAG_RATE_FLOOR)       | Tags per 100 words.                                          |

### Functions

| [`audio_tag_rate`](_autosummary/braidio.style.html.md#braidio.style.audio_tag_rate)(text, \*[, per])   | Inline audio tags per `per` words — the expressiveness dial.                                        |
|------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| [`audio_tags`](_autosummary/braidio.style.html.md#braidio.style.audio_tags)(text)                  | Every inline `[audio tag]` in `text`, in order.                                                     |
| [`audit_expressiveness`](_autosummary/braidio.style.html.md#braidio.style.audit_expressiveness)(text)        | Human-readable complaints about a script's written-in performance.                                  |
| [`audit_platitudes`](_autosummary/braidio.style.html.md#braidio.style.audit_platitudes)(text)            | Return every [`Finding`](_autosummary/braidio.style.html.md#braidio.style.Finding) in `text`, in document order. |
| [`platitude_rate`](_autosummary/braidio.style.html.md#braidio.style.platitude_rate)(text, \*[, per])   | Flagged hits per `per` words (default 1000).                                                        |
| [`strip_audio_tags`](_autosummary/braidio.style.html.md#braidio.style.strip_audio_tags)(text)            | `text` with every inline `[audio tag]` removed (tags only; spacing kept).                           |

### Classes

| [`Finding`](_autosummary/braidio.style.html.md#braidio.style.Finding)(pattern, match, start)   | One flagged platitude.   |
|-----------------------------------------------------------------------------------|--------------------------|

### *class* braidio.style.Finding(pattern, match, start)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One flagged platitude.

### braidio.style.PLATITUDE_PATTERNS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Pattern](https://docs.python.org/3/library/re.html#re.Pattern)]* *= {'director-cue': re.compile('\\\\b(?:listen to|notice|watch|catch)\\\\s+(?:how|what|the)\\\\b', re.IGNORECASE), 'heres-the': re.compile("\\\\bhere'?s the\\\\b", re.IGNORECASE), 'machinery-naming': re.compile('\\\\bthe (?:turn|tell|button|trick|move|thesis)\\\\b', re.IGNORECASE), 'negation-just': re.compile("\\\\bisn'?t just\\\\b", re.IGNORECASE), 'reduction': re.compile("\\\\b(?:that'?s the whole|the whole \\\\w+ in|in (?:two|three|four|five|six|seven|eight|nine|ten|\\\\d+) words)\\\\b", re.IGNORECASE)}*

name → compiled pattern for the detectable overused moves.

### braidio.style.TAG_RATE_FLOOR *= 1.5*

Tags per 100 words. Below the floor a v3 read goes flat; above the ceiling it
starts performing every clause and reads as camp. Derived from the measured
table above plus the “kitsch” complaint on a real episode.

### braidio.style.audio_tag_rate(text, `*`, per=100)

Inline audio tags per `per` words — the expressiveness dial.

Only meaningful on a delivery whose model renders tags at all
(`braidio.delivery.Delivery.supports_audio_tags`); on
`eleven_multilingual_v2` the tags are inert text and this number is a lie.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.style.audio_tags(text)

Every inline `[audio tag]` in `text`, in order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.style.audit_expressiveness(text)

Human-readable complaints about a script’s written-in performance.

Returns an empty list when the script sits in the target band. This is the
gate [`audit_platitudes()`](_autosummary/braidio.style.html.md#braidio.style.audit_platitudes) is not: platitudes catch recycled *phrases*,
this catches a script that will be read flatly however good the words are.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.style.audit_platitudes(text)

Return every [`Finding`](_autosummary/braidio.style.html.md#braidio.style.Finding) in `text`, in document order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Finding`](_autosummary/braidio.style.html.md#braidio.style.Finding)]

### braidio.style.platitude_rate(text, `*`, per=1000)

Flagged hits per `per` words (default 1000). 0.0 for empty text.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.style.strip_audio_tags(text)

`text` with every inline `[audio tag]` removed (tags only; spacing kept).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.take_trim.html.md

# braidio.take_trim

Trim by text: which words leave a take, and where its audio is cut (braidio#86).

An aside, a false start, a closing line that fell flat: what a person wants to change is
the **words**, and the cut should follow. [`plan_trim()`](_autosummary/braidio.take_trim.html.md#braidio.take_trim.plan_trim) takes a take’s timed words
([`braidio.align.time_words()`](_autosummary/braidio.align.html.md#braidio.align.time_words)) and the text with words left out, and says which spans
of the audio go and where every remaining word is then spoken. It is pure: no audio is
read. In a woven project `braidio.transforms.trim_take()` cuts by it.

Each cut is made in the middle of the pause on either side of what is removed, never on a
word’s edge (an aligner’s edges are a few hundredths of a second off), so half of each
pause is left and the join breathes about as the speaker did. An “um” beside the words
that go is in no script and goes with them.

### Functions

| [`plan_trim`](_autosummary/braidio.take_trim.html.md#braidio.take_trim.plan_trim)(words, text, \*, duration_s[, ...])   | Plan cutting the take `words` were timed on down to what `text` says.   |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|

### Classes

| [`TextTrim`](_autosummary/braidio.take_trim.html.md#braidio.take_trim.TextTrim)(cuts, removed, words[, unscripted])   | What a trim takes out of a take, and what is left.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* braidio.take_trim.TextTrim(cuts, removed, words, unscripted=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a trim takes out of a take, and what is left.

`cuts` are the spans of the take’s audio that go, in seconds, in order.
`removed` is everything said in them, timed on the take as it was; `words` are the
remaining words, spelled as the new text spells them and timed on the shorter take,
and `unscripted` what is still heard between those.

#### *property* removed_s *: [float](https://docs.python.org/3/builtins/functions.html#float)*

How much shorter the take becomes, in seconds.

### braidio.take_trim.plan_trim(words, text, \*, duration_s, unscripted=(), normalize=<function tokens>)

Plan cutting the take `words` were timed on down to what `text` says.

`text` is the take’s text with words left out, in the same order. Punctuation and
capitals may change with them; a word may not (a symbol alone, “&”, is no word). When
a phrase was said twice and one is left out (“I went, I went home”), the earlier is
cut: a false start gives way to what was meant. `duration_s` is the take’s length,
and `unscripted` what else was heard in it
([`braidio.align.unscripted_words()`](_autosummary/braidio.align.html.md#braidio.align.unscripted_words)).

```pycon
>>> said = [TimedWord("Well,", 0.2, 0.5), TimedWord("nobody", 0.9, 1.3), TimedWord("came.", 1.4, 1.8)]
>>> trim = plan_trim(said, "Nobody came.", duration_s=2.0)
>>> trim.cuts, [(w.text, round(w.start_s, 3)) for w in trim.words]
(((0.0, 0.7),), [('Nobody', 0.2), ('came.', 0.7)])
```

* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – `text` says a word the take does not (in that order), or leaves none
      out; or a cut would fall beside a word that was never heard, whose times are
      only a guess.
* **Return type:**
  [`TextTrim`](_autosummary/braidio.take_trim.html.md#braidio.take_trim.TextTrim)


# _autosummary/braidio.testing.html.md

# braidio.testing

Test helpers for hosts that build on braidio, importable without pytest (braidio#229).

[`timed_dialogue_stand_in()`](_autosummary/braidio.testing.html.md#braidio.testing.timed_dialogue_stand_in) replaces the one paid call under
`braidio.render_dialogue_lines()` and `braidio.rerender_line()`, so a host
can test its own code offline with braidio’s real take, master and splice running
(ffmpeg is still needed for those):

```default
fake, calls = braidio.testing.timed_dialogue_stand_in()
monkeypatch.setattr("braidio.dialogue_lines.text_to_dialogue_with_timestamps", fake)
```

### Module Attributes

| [`SECONDS_PER_CHAR`](_autosummary/braidio.testing.html.md#braidio.testing.SECONDS_PER_CHAR)   | Seconds of speech per character, the pause around and between turns, the sample rate, the tone amplitude, and the base pitch and pitch step per voice.   |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`timed_dialogue_stand_in`](_autosummary/braidio.testing.html.md#braidio.testing.timed_dialogue_stand_in)()   | A stand-in for braidio's ONE paid dialogue call: `(fake, calls)`.   |
|------------------------------------------------------------------------------|---------------------------------------------------------------------|

### braidio.testing.SECONDS_PER_CHAR *= 0.01*

Seconds of speech per character, the pause around and between turns, the
sample rate, the tone amplitude, and the base pitch and pitch step per voice.

### braidio.testing.timed_dialogue_stand_in()

A stand-in for braidio’s ONE paid dialogue call: `(fake, calls)`.

`fake` has the signature of [`braidio.tts.text_to_dialogue_with_timestamps()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue_with_timestamps)
and answers with a sine tone per input (one pitch per voice, 10 ms per
character, 0.2 s pauses) as WAV, plus the
[`DialogueSegment`](_autosummary/braidio.tts.html.md#braidio.tts.DialogueSegment)s that time each input. Each call is
appended to `calls` as `{"inputs": [(voice_id, text), ...], "refresh": bool}`.

```pycon
>>> fake, calls = timed_dialogue_stand_in()
>>> audio, segments = fake([("v", "hello")])
>>> [(s.input_index, s.voice_id) for s in segments], calls[0]["inputs"]
([(0, 'v')], [('v', 'hello')])
```


# _autosummary/braidio.textprep.html.md

# braidio.textprep

Text preparation for scripts — clean OCR’d source, tidy authored lines.

Small, reusable helpers a commentary production reaches for repeatedly:

- [`clean_ocr()`](_autosummary/braidio.textprep.html.md#braidio.textprep.clean_ocr) — normalize text extracted from PDFs/scans (ligatures,
  soft-hyphens, doubled hyphens, whitespace) so a TTS voice reads it cleanly.
- [`strip_speaker_labels()`](_autosummary/braidio.textprep.html.md#braidio.textprep.strip_speaker_labels) — drop a leaked `"Host: "` / `"Chris: "`
  prefix that a writing model sometimes prepends and that would otherwise be
  read aloud.

These were duplicated in ad-hoc rendering scripts; they belong here so any
consumer (Hamilton and the next app) shares one implementation.

### Module Attributes

| [`LIGATURES`](_autosummary/braidio.textprep.html.md#braidio.textprep.LIGATURES)   | Latin ligatures that OCR emits as single code points.   |
|--------------------------------------------------------------|---------------------------------------------------------|

### Functions

| [`clean_ocr`](_autosummary/braidio.textprep.html.md#braidio.textprep.clean_ocr)(text, \*[, collapse_whitespace])   | Normalize OCR/PDF-extracted text for clean narration.                |
|-----------------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| [`strip_speaker_labels`](_autosummary/braidio.textprep.html.md#braidio.textprep.strip_speaker_labels)(text)                   | Remove a leading speaker-label prefix (e.g. `"Chris: "`) if present. |

### braidio.textprep.LIGATURES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', 'ﬅ': 'ft', 'ﬆ': 'st'}*

Latin ligatures that OCR emits as single code points.

### braidio.textprep.clean_ocr(text, `*`, collapse_whitespace=True)

Normalize OCR/PDF-extracted text for clean narration.

Expands ligatures, removes soft-hyphens (used at scan line-breaks), turns a
doubled hyphen `--` into an em-dash (so TTS phrases it as a pause), and
(by default) collapses runs of whitespace to single spaces.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.textprep.strip_speaker_labels(text)

Remove a leading speaker-label prefix (e.g. `"Chris: "`) if present.

Only strips a single leading `Word:` / `Host:` style label so it isn’t
read aloud; leaves colons that are part of the sentence untouched.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.timeline.html.md

# braidio.timeline

Timeline breakdown — what a production spends its time on, and in what order.

A rendered production is a walk of beats; this module turns that walk into a
queryable object: for each beat, its **kind**, **source interval** (for clips),
**rendered duration**, and **offset on the episode timeline** — plus per-kind
**totals** and a self-contained **HTML view**. It’s built on the same layout math
([`braidio.weave.layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed)) the renderer uses, so the offsets match the
actual mix.

Get one straight from the renderer:

```default
out, tl = render_production(script, source=src, return_timeline=True)
tl.totals()          # {"clip": 78.6, "book-passage": 346.4, "narration": 616.5}
tl.shares()          # same, as fractions
open("anatomy.html", "w").write(tl.to_html("Episode anatomy"))
```

or build one from raw render data with [`build_timeline()`](_autosummary/braidio.timeline.html.md#braidio.timeline.build_timeline). This is the
first-class, reusable form of what used to be reconstructed by ad-hoc scripts
(braidio#3): the render now *records* its timeline instead of anyone probing the
output after the fact.

### Functions

| [`build_timeline`](_autosummary/braidio.timeline.html.md#braidio.timeline.build_timeline)(\*, kinds, durations[, ...])   | Assemble a [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) from per-beat render data (pure).   |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`render_settings`](_autosummary/braidio.timeline.html.md#braidio.timeline.render_settings)(\*, config, crossfade_s, ...) | The record of *how* a production was rendered, as plain JSON types.                                               |

### Classes

| [`BeatSpan`](_autosummary/braidio.timeline.html.md#braidio.timeline.BeatSpan)(index, kind[, label, source_start, ...])   | One beat's place on the timeline.                                                |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown)([beats, title, settings])         | The ordered beats of a production, with per-kind totals and an HTML view.        |
| [`TurnSpan`](_autosummary/braidio.timeline.html.md#braidio.timeline.TurnSpan)(text, start, end)                          | When one spoken turn of a narration beat is heard, relative to the beat's start. |

### *class* braidio.timeline.BeatSpan(index, kind, label='', source_start=None, source_end=None, duration=0.0, start=0.0, placement=None, turns=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One beat’s place on the timeline.

#### *property* end *: [float](https://docs.python.org/3/builtins/functions.html#float)*

The end time in seconds (`start + duration`).

### *class* braidio.timeline.TimelineBreakdown(beats=tuple(), title='', settings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The ordered beats of a production, with per-kind totals and an HTML view.

`settings` is the **render record**: the settings that actually produced
these timings (see [`render_settings()`](_autosummary/braidio.timeline.html.md#braidio.timeline.render_settings)), or `None` for a breakdown
built by hand. It exists because a render stopped being reproducible from
the script alone the moment `WeaveConfig.segmentation_unit` became a real
switch (braidio#63): the same script now renders to different durations
under different pacing knobs, so a persisted breakdown whose settings are
unknown cannot be re-derived, and any downstream data keyed to its timings
(panel cues, captions) silently stops matching a later re-render. Recording
the settings next to the timings closes that hole on the no-graph fast path,
where the nw/lacing provenance layer is not in play at all.

It is always plain JSON types, so a consumer that already persists the
breakdown gets the record for free.

#### *property* duration *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Total timeline length (s) — the max beat end, accounting for overlaps.

#### *classmethod* from_dict(d)

Rebuild a breakdown from [`to_dict()`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown.to_dict) output (the persisted form).

`totals` and `duration` are derived, so they are recomputed rather
than read back — the beats are the record.

```pycon
>>> tl = build_timeline(kinds=["narration", "clip"], durations=[4.0, 2.0],
...                     labels=["a", "b"], source_spans=[None, (1.0, 3.0)])
>>> TimelineBreakdown.from_dict(tl.to_dict()) == tl
True
```

* **Return type:**
  [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown)

#### shares()

Fraction of spoken+clip time per `kind` (sums to 1).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

#### to_dict()

The timeline as a JSON-serialisable dict.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### to_html(title=None, subtitle='')

A self-contained HTML view: totals bar, walking-order timeline, table.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### totals()

Seconds spent per `kind` (insertion-ordered by first appearance).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### *class* braidio.timeline.TurnSpan(text, start, end)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

When one spoken turn of a narration beat is heard, relative to the beat’s start.

Recorded by a render that synthesizes the beat turn by turn
(`WeaveConfig.segmentation_unit != "beat"`), where the time is *measured*
from each synthesized file rather than estimated (braidio#232).

### braidio.timeline.build_timeline(`*`, kinds, durations, placements=None, labels=None, source_spans=None, clip_edge_overlap_s=0.5, narration_crossfade_s=0.12, title='', settings=None, speakers=None, overlap=None, turns=None)

Assemble a [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) from per-beat render data (pure).

`kinds` are the aggregation labels (any string; `"clip"` is the only one
the layout treats specially — as an overlapping segment). `placements` is
the per-beat `"sequential"`/`"under"` used by the weave; offsets are
computed with the same [`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed) the renderer uses.

`speakers` (one voice id per beat, `None` for a clip/sting) and `overlap`
place a change of speaker as an interruption — pass what the render passed.

`turns` (one tuple per beat) carries each beat’s measured :class:

```
`
```

TurnSpan\`s.

`settings` is the optional render record ([`render_settings()`](_autosummary/braidio.timeline.html.md#braidio.timeline.render_settings)) — what
produced these durations. It stays optional so building a timeline by hand
(tests, a hand-cut episode, the captions/video doctests) needs nothing
extra; a real render always passes one.

* **Return type:**
  [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown)

### braidio.timeline.render_settings(`*`, config, crossfade_s, clip_edge_overlap_s, target_lufs, duck_db, delivery=None, profile=None, normalize=True, tts='elevenlabs')

The record of *how* a production was rendered, as plain JSON types.

Why it exists: since braidio#63 the pacing knobs are real, so two renders of
one script can differ by minutes — and until this, nothing on disk said which
settings produced which file. This is the cheap, no-graph answer: the
renderer hands it to the [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown) it already returns, so a
consumer that persists the breakdown persists the settings with it.

The whole resolved [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) goes in under
`"weave"` rather than a hand-picked subset — adding a knob then keeps the
record correct for free, where a curated list would quietly drift.
`"resolved"` carries the values the render *actually used*, which are not
always the config’s: a caller may pass no config at all (`"weave"` is then
`None`, and the pacing knobs were never consulted — each beat was one TTS
call), the concat path resolves its crossfade from either the config or the
`crossfade_s` argument, and `normalize` is a render argument rather than
a weave choice.

```pycon
>>> from braidio.delivery import V2_TUNED
>>> from braidio.weave_config import WeaveConfig
>>> rec = render_settings(
...     config=WeaveConfig(segmentation_unit="sentence", gap_turn_s=0.28),
...     crossfade_s=0.12, clip_edge_overlap_s=0.5,
...     target_lufs=-16.0, duck_db=-15.0,
...     delivery=V2_TUNED, profile="published",
... )
>>> rec["weave"]["gap_turn_s"], rec["resolved"]["paces_narration"]
(0.28, True)
>>> rec["delivery"]["model_id"], rec["profile"]
('eleven_multilingual_v2', 'published')
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]


# _autosummary/braidio.tts.html.md

# braidio.tts

ElevenLabs narration synthesis.

Thin wrapper over `mixing.text_to_speech()` (the ElevenLabs entry point,
with on-disk caching) applying a voice preset: the `eleven_multilingual_v2`
quality model and a locked voice + settings so a whole production sounds like
one narrator.

Voice defaults to “George — Warm, Captivating Storyteller”; override with the
`BRAIDIO_TTS_VOICE` env var (`VOICE_ENV_VAR`) or the `voice_id` arg.

ElevenLabs is the default, not the only voice: a [`Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak) callable
(`speak(text, *, voice) -> (audio_bytes, format)`) is the seam any other
backend plugs into — a local model through `voxy` for a free preview, a test,
CI. [`narrator_from_speak()`](_autosummary/braidio.tts.html.md#braidio.tts.narrator_from_speak) adapts one to [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)’s shape, which is
what the renderers call.

### Module Attributes

| [`DEFAULT_MODEL_ID`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_MODEL_ID)   | The narration model.                                                                                                                                                                   |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DEFAULT_TTS`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_TTS)        | How a render's settings record names the default voice backend (no `speak=`).                                                                                                          |
| [`Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak)              | `speak(text, *, voice) -> (audio_bytes, format)`, `format` being the audio's file extension (`"wav"`, `"mp3"`).                                                                        |
| [`TTS_BACKENDS`](_autosummary/braidio.tts.html.md#braidio.tts.TTS_BACKENDS)       | The registered voice backends by name, read-only ([`register_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts), [`unregister_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.unregister_tts)). |

### Functions

| [`check_voice_id`](_autosummary/braidio.tts.html.md#braidio.tts.check_voice_id)(voice_id)                           | `voice_id`, refused unless it has the form of an ElevenLabs id.                                                                           |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|
| [`narrate`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)(text, out_path, \*[, api_key, ...])        | Synthesize `text` to `out_path` (mp3).                                                                                                    |
| [`narrator_from_speak`](_autosummary/braidio.tts.html.md#braidio.tts.narrator_from_speak)(speak, \*[, strip_tags])       | A [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)-shaped synthesizer that speaks through `speak`.                              |
| [`register_tts`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts)(name[, speak, voice, ...])            | Register `speak` as the voice backend `name` (replacing any before).                                                                      |
| [`register_voxy_voice`](_autosummary/braidio.tts.html.md#braidio.tts.register_voxy_voice)(name, \*[, usd_per_1k_chars])  | Register a [`VoxyVoice`](_autosummary/braidio.tts.html.md#braidio.tts.VoxyVoice) as the voice backend `name`.                                        |
| [`resolve_voice_id`](_autosummary/braidio.tts.html.md#braidio.tts.resolve_voice_id)([voice_id])                       | Voice id from arg → `VOICE_ENV_VAR` env → default.                                                                                        |
| [`text_to_dialogue`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue)(turns, \*[, model_id, ...])       | Synthesize a multi-speaker exchange in ONE pass (ElevenLabs Text-to-Dialogue).                                                            |
| [`text_to_dialogue_with_timestamps`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue_with_timestamps)(turns, \*[, ...]) | [`text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue), plus *when* each input is spoken in the take.                        |
| [`tts_backend`](_autosummary/braidio.tts.html.md#braidio.tts.tts_backend)(name)                                  | The backend registered as `name`; `KeyError` naming the registered ones.                                                                  |
| [`tts_name`](_autosummary/braidio.tts.html.md#braidio.tts.tts_name)(speak)                                    | The voice backend a render used, as its settings record names it.                                                                         |
| [`unregister_tts`](_autosummary/braidio.tts.html.md#braidio.tts.unregister_tts)(name)                               | Remove the backend registered as `name`; returns it, or `None`.                                                                           |
| [`voice_for`](_autosummary/braidio.tts.html.md#braidio.tts.voice_for)([tts, speak, voice])                     | The voice a render speaks with: a ready `voice` wins, then an explicit `speak`, then the registered backend `tts` names, then ElevenLabs. |
| [`voice_native_break_s`](_autosummary/braidio.tts.html.md#braidio.tts.voice_native_break_s)(voice, model_id)              | The longest SSML `<break>` `voice` renders itself on `model_id`.                                                                          |

### Classes

| [`DialogueSegment`](_autosummary/braidio.tts.html.md#braidio.tts.DialogueSegment)(input_index, voice_id, ...)      | One span of a timed dialogue take: who spoke which input, and when.                                                                                                                                                          |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`ElevenLabsVoice`](_autosummary/braidio.tts.html.md#braidio.tts.ElevenLabsVoice)()                                | The default voice: ElevenLabs, with its on-disk cache and its one-pass Text-to-Dialogue (braidio#137).                                                                                                                       |
| [`SpeakVoice`](_autosummary/braidio.tts.html.md#braidio.tts.SpeakVoice)(speak, name)                          | Any other voice: a [`Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak) callable (a registered backend, a local model, a test).                                                                                            |
| [`TTSBackend`](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend)([speak, usd_per_1k_chars, voice])     | A named voice backend: its `speak` (or a whole `voice`) and what it costs.                                                                                                                                                   |
| [`VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend)(\*args, \*\*kwargs)                 | What a render speaks through (braidio#137, #199): a `name` for the render record and cache keys, and the two calls, both with [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)'s `return_cache_status` convention. |
| [`VoxyVoice`](_autosummary/braidio.tts.html.md#braidio.tts.VoxyVoice)(name, backend[, voice, model_id, ...]) | Any voxy backend as a render's voice: Seed Speech or OpenAI through fal/aix, a local model, ElevenLabs on another account.                                                                                                   |

### braidio.tts.DEFAULT_MODEL_ID *= 'eleven_v3'*

The narration model. eleven_v3 rather than eleven_multilingual_v2 because
v2 cannot render inline [audio tags] AT ALL, and tag density is the main
lever on whether a read sounds alive (braidio.style.audio_tag_rate). A v2
default caps every production at the flat end before an author writes a
word. Override per-render with `delivery=`, or persist your own in
~/.config/braidio/config.json — see braidio.defaults.

### braidio.tts.DEFAULT_TTS *= 'elevenlabs'*

How a render’s settings record names the default voice backend (no `speak=`).

### *class* braidio.tts.DialogueSegment(input_index, voice_id, start_s, end_s)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One span of a timed dialogue take: who spoke which input, and when.

ElevenLabs’ `VoiceSegment` in braidio’s vocabulary (seconds, from the
start of the take). One input (turn) may span several segments.

### *class* braidio.tts.ElevenLabsVoice

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The default voice: ElevenLabs, with its on-disk cache and its one-pass
Text-to-Dialogue (braidio#137).

Both calls look `braidio.narrate` / `braidio.render_dialogue` up at
call time, so the whole package has **one** place a test (or a host)
replaces the ElevenLabs synthesis. `return_cache_status` is forwarded
only when asked for, so the plain `narrate` shape still works as the
replacement.

#### narrate(text, out_path, `*`, return_cache_status=False, \*\*kw)

Narrate `text` to `out_path`; with `return_cache_status` also say whether the cache served it.

#### render_dialogue(turns, cast, `*`, out_path, return_cache_status=False, \*\*kw)

Render the dialogue `turns` with the `cast` to `out_path`.

### braidio.tts.Speak

`speak(text, *, voice) -> (audio_bytes, format)`,
`format` being the audio’s file extension (`"wav"`, `"mp3"`). `voice`
is the voice braidio resolved for the line (`None`: the backend’s default).

* **Type:**
  A text-to-speech backend

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[…], [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### *class* braidio.tts.SpeakVoice(speak, name)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Any other voice: a [`Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak) callable (a registered backend, a local
model, a test). Never cached, and with no one-pass dialogue, so a dialogue
is spoken turn by turn ([`braidio.conversation.render_turns_sequential()`](_autosummary/braidio.conversation.html.md#braidio.conversation.render_turns_sequential)),
its per-turn parts removed once the exchange is assembled.

#### narrate(text, out_path, `*`, return_cache_status=False, \*\*kw)

Narrate `text` to `out_path`; with `return_cache_status` also say whether the cache served it.

#### render_dialogue(turns, cast, `*`, out_path, return_cache_status=False, \*\*kw)

Render the dialogue `turns` with the `cast` to `out_path`.

### *class* braidio.tts.TTSBackend(speak=None, usd_per_1k_chars=None, voice=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named voice backend: its `speak` (or a whole `voice`) and what it costs.

`usd_per_1k_chars` is the backend’s rate: `0.0` for a local model,
`None` (default) when unknown, which a cost report then reads as
*unpriced* rather than free (the same rule as [`braidio.cost`](_autosummary/braidio.cost.html.md#module-braidio.cost)).
`voice` is a ready [`VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend) (its own cache, its own one-pass
dialogue) registered instead of a bare `speak` (braidio#203): exactly
one of the two is set.

#### chars_cost_usd(chars)

The spend for `chars` characters at this backend’s rate.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### cost_usd(text)

The spend for `text` at this backend’s rate (`None`: unpriced).

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.tts.TTS_BACKENDS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [TTSBackend](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend)]* *= mappingproxy({})*

The registered voice backends by name, read-only ([`register_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.register_tts),
[`unregister_tts()`](_autosummary/braidio.tts.html.md#braidio.tts.unregister_tts)). A name, not a callable, is what a
[`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) records (`tts=`), so the graph
can persist it, fold it into a cache key, and resolve it at render time.
Re-registering a name keeps the renders already cached under it: the key is
the name, so register a *different* name for a different voice.

### *class* braidio.tts.VoiceBackend(\*args, \*\*kwargs)

Bases: [`Protocol`](https://docs.python.org/3/library/typing.html#typing.Protocol)

What a render speaks through (braidio#137, #199): a `name` for the
render record and cache keys, and the two calls, both with
[`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)’s `return_cache_status` convention. A voice with no
one-pass dialogue renders it turn by turn through its own `narrate`
(as [`SpeakVoice`](_autosummary/braidio.tts.html.md#braidio.tts.SpeakVoice) does). [`ElevenLabsVoice`](_autosummary/braidio.tts.html.md#braidio.tts.ElevenLabsVoice) and
[`SpeakVoice`](_autosummary/braidio.tts.html.md#braidio.tts.SpeakVoice) are the two shipped; pass your own as `voice=`.
(Not [`braidio.multivoice.Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice), `braidio.Voice`: that is one
voice of a narration pool, an ElevenLabs id and name.)

#### narrate(text, out_path, `*`, return_cache_status=False, \*\*kw)

Narrate `text` to `out_path`; with `return_cache_status` also say whether the cache served it.

#### render_dialogue(turns, cast, `*`, out_path, return_cache_status=False, \*\*kw)

Render the dialogue `turns` with the `cast` to `out_path`.

### *class* braidio.tts.VoxyVoice(name, backend, voice=None, model_id=None, instruction=None, voice_map=dict(), options=dict(), cache=True, validate='rate')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Any voxy backend as a render’s voice: Seed Speech or OpenAI through fal/aix,
a local model, ElevenLabs on another account.

Inline `[audio tags]` are not stripped here: voxy renders them in the
engine’s dialect (performed by eleven_v3/v4, turned into a natural-language
instruction per part on Seed Speech or gpt-4o-mini-tts, removed elsewhere,
pause tags becoming silence; `voxy.direction`). `instruction` is a
standing delivery note for instruction engines. Synthesis is cached in
voxy’s speech cache (`cache`; `True` = the default folder), so an
unchanged line re-renders free and reports `was_cached`.

Which voice speaks a line: `voice_map[line voice]` when the line’s voice
(a beat’s `voice=`, a cast role’s id) is mapped, else `voice`. The
shipped formats resolve lines to ElevenLabs ids, which mean nothing to
another engine, so an unmapped line voice is never sent. ElevenLabs-only
arguments (`model_id` of the delivery, `voice_settings`, `api_key`,
`output_format`) are accepted and ignored; `options` are this
engine’s own (`{"language": "en"}`, `{"speed": 1.05}`). Set the
engine’s language there: Seed Speech detects it per request and once read
an English sentence full of numbers in Tagalog. New takes are validated
before caching (`validate`).

Register it under its own name and select it by that name:

```default
register_voxy_voice("seed-tim", backend="fal", voice="tim_en",
                    model_id="fal-ai/bytedance/seed-speech/tts/v2",
                    usd_per_1k_chars=0.03)
render_format(fmt, script, source=None, config=fmt.weave.with_(tts="seed-tim"))
```

#### narrate(text, out_path, `*`, voice_id=None, return_cache_status=False, \*\*\_)

Narrate `text` to `out_path`; with `return_cache_status` also say whether the cache served it.

#### render_dialogue(turns, cast, `*`, out_path, return_cache_status=False, \*\*kw)

Render the dialogue `turns` with the `cast` to `out_path`.

#### validate *: [Any](https://docs.python.org/3/library/typing.html#typing.Any)* *= 'rate'*

run on every new take before it is cached; `"rate"` (default) is
`voxy.speaking_rate_check` (a hosted engine once returned 29 s of breath
for a sentence), `None` disables, a callable `(speech, text) -> problem | None`

### braidio.tts.check_voice_id(voice_id)

`voice_id`, refused unless it has the form of an ElevenLabs id.

```pycon
>>> check_voice_id("JBFqnCBsd6RMkjVDRZzb")
'JBFqnCBsd6RMkjVDRZzb'
>>> check_voice_id("George (warm)")
Traceback (most recent call last):
    ...
ValueError: invalid voice_id: 'George (warm)' is not an ElevenLabs voice id
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.tts.narrate(text, out_path, `*`, api_key=None, voice_id=None, model_id='eleven_v3', voice_settings=None, output_format='mp3_44100_128', refresh=False, return_cache_status=False, language_code=None)

Synthesize `text` to `out_path` (mp3). Returns the path.

`language_code` (ISO 639-1, e.g. `"fr"`) tells the model which language
to read in ([`braidio.delivery.Delivery.language_code`](_autosummary/braidio.delivery.html.md#braidio.delivery.Delivery.language_code)); `None` lets
it detect the language.

Caching is handled by `mixing.text_to_speech` (keyed on text+voice+model);
pass `refresh=True` to regenerate.

`api_key` is an optional per-request ElevenLabs key: when given it wins
over the environment; when `None` (default) resolution falls back to
`$ELEVENLABS_API_KEY` (unchanged behavior). This is what lets a caller
thread a per-user BYO key without touching the process environment.

`return_cache_status`: when `True`, return `(path, was_cached)` where
`was_cached` is `True` iff mixing served the audio from its on-disk cache
(no ElevenLabs call = $0 real spend). Lets the caller attribute real cost
(braidio#8). Default `False` keeps the `Path` return.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### braidio.tts.narrator_from_speak(speak, `*`, strip_tags=True)

A [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)-shaped synthesizer that speaks through `speak`.

`voice_id` is handed to `speak` as `voice`: braidio’s resolved id for
the line, which under the shipped formats and the default cast is an
ElevenLabs id (pass `voice_id=` / `cast=` in the backend’s vocabulary,
or map ids inside `speak`); `None` only when nothing named a voice.
Inline `[audio tags]` are eleven_v3 markup, so with `strip_tags` (the
default) they are removed before `speak` sees the text, rather than read
aloud. The ElevenLabs-only arguments (`api_key`, `model_id`,
`voice_settings`, so a paced turn’s `speed` too) are accepted and
ignored. Nothing is cached: every call reaches `speak`. The file is
written at `out_path` with the suffix `speak` reported.

```pycon
>>> import tempfile
>>> fake = lambda text, *, voice: (text.encode(), "wav")
>>> with tempfile.TemporaryDirectory() as d:
...     out = narrator_from_speak(fake)("[pause] hi", Path(d) / "a.mp3", voice_id="v")
...     out.suffix, out.read_bytes()
('.wav', b'hi')
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### braidio.tts.register_tts(name, speak=None, `*`, voice=None, usd_per_1k_chars=None)

Register `speak` as the voice backend `name` (replacing any before).

`name` is what `WeaveConfig(tts=name)` selects, on either render path.
[`DEFAULT_TTS`](_autosummary/braidio.tts.html.md#braidio.tts.DEFAULT_TTS) is ElevenLabs itself and cannot be taken. Register a
[`Speak`](_autosummary/braidio.tts.html.md#braidio.tts.Speak) callable as `speak`, or a ready [`VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend)
instance as `voice=` (its own cache, its own one-pass dialogue), which
the graph path then uses whole too (braidio#203). A voice is registered
under its own `name`, so a render’s record and its config agree.

```pycon
>>> b = register_tts("doc-tone", lambda text, *, voice: (b"", "wav"), usd_per_1k_chars=0.0)
>>> tts_backend("doc-tone") is b, b.cost_usd("hello")
(True, 0.0)
>>> unregister_tts("doc-tone") is b
True
```

* **Return type:**
  [`TTSBackend`](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend)

### braidio.tts.register_voxy_voice(name, `*`, usd_per_1k_chars=None, \*\*voice_kwargs)

Register a [`VoxyVoice`](_autosummary/braidio.tts.html.md#braidio.tts.VoxyVoice) as the voice backend `name`.

`usd_per_1k_chars` is the engine’s rate (`None`: unpriced, which cost
reports show as such, never as free). The rest goes to [`VoxyVoice`](_autosummary/braidio.tts.html.md#braidio.tts.VoxyVoice).

* **Return type:**
  [`TTSBackend`](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend)

### braidio.tts.resolve_voice_id(voice_id=None)

Voice id from arg → `VOICE_ENV_VAR` env → default.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.tts.text_to_dialogue(turns, `*`, model_id='eleven_v3', output_format='mp3_44100_128', settings=None, seed=None, api_key=None, cache=True, refresh=False, return_cache_status=False)

Synthesize a multi-speaker exchange in ONE pass (ElevenLabs Text-to-Dialogue).

Unlike per-line [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate), this renders the whole conversation together
so prosody is conditioned across turns — the key to sounding like people
*talking to each other* rather than alternating monologues (see braidio#1 /
`docs/research/conversational-vs-narration-tts.md`). `eleven_v3` only.

**Cached** (like [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate)/`mixing.text_to_speech`): the result is
keyed on the SHA-256 of every parameter that affects the audio (turns,
voices, model, settings, seed, format). A cache hit returns the *same* bytes
instantly — no API call, deterministic master, and the basis for partial
re-render (change one exchange → only its key changes). `cache=True`
(default) uses `DIALOGUE_CACHE_ENV_KEY` / the default cache dir;
`cache=False` disables it; a path uses that dir. `refresh=True` forces a
re-render (to re-roll a v3 take). Because v3 is nondeterministic, caching a
seedless call freezes one random take — pass a `seed` for reproducibility.

* **Parameters:**
  * **turns** – ordered `(voice_id, text)` pairs (or `{"voice_id", "text"}`).
    Keep each request under ~2000 chars total (API limit).
  * **settings** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – optional model settings dict (e.g. `{"stability": 0.45}`).
  * **return_cache_status** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – when `True`, return `(audio, was_cached)` where
    `was_cached` is `True` iff the bytes came from the on-disk cache
    (no ElevenLabs call = $0 real spend) — the same attribution
    [`narrate()`](_autosummary/braidio.tts.html.md#braidio.tts.narrate) offers (braidio#8). Default `False` keeps the
    `bytes` return.
* **Return type:**
  [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes) | [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes), [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]
* **Returns:**
  raw audio bytes in `output_format`.

### braidio.tts.text_to_dialogue_with_timestamps(turns, `*`, model_id='eleven_v3', output_format='mp3_44100_128', settings=None, seed=None, api_key=None, cache=True, refresh=False, return_cache_status=False)

[`text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue), plus *when* each input is spoken in the take.

One Text-to-Dialogue pass through ElevenLabs’ `convert_with_timestamps`
— the same cross-turn prosody as [`text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue), billed the same
(per character of the submitted text) — returning
`(audio, segments)`: the take’s bytes and its
[`DialogueSegment`](_autosummary/braidio.tts.html.md#braidio.tts.DialogueSegment)s, in the API’s order.

Cached exactly like [`text_to_dialogue()`](_autosummary/braidio.tts.html.md#braidio.tts.text_to_dialogue) (same parameters, same
`cache`/`refresh` semantics), under its own key, with the audio and
the timings stored as **one** entry: a cache hit returns both, with no API
call. The caller’s `api_key` reaches the client and nothing else — it is
not part of the key and never written to the cache.

`return_cache_status=True` returns `(audio, segments, was_cached)`.

### braidio.tts.tts_backend(name)

The backend registered as `name`; `KeyError` naming the registered ones.

* **Return type:**
  [`TTSBackend`](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend)

### braidio.tts.tts_name(speak)

The voice backend a render used, as its settings record names it.

`None` is the default backend; a callable is named `module:qualname`,
seeing through `functools.partial` (a `name` attribute wins).

```pycon
>>> import functools
>>> tts_name(None)
'elevenlabs'
>>> tts_name(functools.partial(narrator_from_speak, strip_tags=False))
'braidio.tts:narrator_from_speak'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.tts.unregister_tts(name)

Remove the backend registered as `name`; returns it, or `None`.

* **Return type:**
  [`TTSBackend`](_autosummary/braidio.tts.html.md#braidio.tts.TTSBackend) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### braidio.tts.voice_for(tts=None, `*`, speak=None, voice=None)

The voice a render speaks with: a ready `voice` wins, then an explicit
`speak`, then the registered backend `tts` names, then ElevenLabs. The
one place that choice is made, on every render path (braidio#137, #199).

```pycon
>>> voice_for().name
'elevenlabs'
>>> voice_for(speak=lambda text, *, voice: (b"", "wav")).name
'braidio.tts:<lambda>'
```

* **Return type:**
  [`VoiceBackend`](_autosummary/braidio.tts.html.md#braidio.tts.VoiceBackend)

### braidio.tts.voice_native_break_s(voice, model_id)

The longest SSML `<break>` `voice` renders itself on `model_id`.

ElevenLabs: voxy’s per-model table (3 s on the v2 family, none on v3/v4).
Any other voice: none, so every break becomes real silence between turns.

```pycon
>>> voice_native_break_s(ElevenLabsVoice(), "eleven_multilingual_v2")
3.0
>>> voice_native_break_s(ElevenLabsVoice(), "eleven_v4")
0.0
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)


# _autosummary/braidio.video.html.md

# braidio.video

Turn a rendered production into a Ken Burns film over still images.

braidio’s delegation table sends *video render* to `reelee` – and still does
for anything with generated footage, characters or shots. This module is the one
case reelee cannot serve: reelee imports braidio, so braidio cannot import
reelee. What it needs instead is a leaf dependency, and pan/zoom over stills is
exactly that: `burns` owns the motion, this module owns *where the cuts go*,
which is braidio-specific knowledge because only braidio knows where a beat ends.

**Optional layer.** Nothing here is imported by `braidio/__init__` eagerly and
no function-level dependency is imported at module scope, so `import
braidio.video` succeeds with nothing extra installed. `HAS_VIDEO` reports
whether the render path’s dependencies (`braidio[video]` -> `burns`,
`pillow`) are actually present; [`plan_spans()`](_autosummary/braidio.video.html.md#braidio.video.plan_spans) and [`assign_stills()`](_autosummary/braidio.video.html.md#braidio.video.assign_stills)
are pure and work regardless.

The seams, and what each defaults to:

Deliberately *not* seams: sentence splitting, the credits-card layout, the
panel-length bounds. They are written directly, with constants at module top.

Why the blurred fill: a pool of found stills mixes portrait and landscape, and
cover-cropping a tall image into a wide frame throws most of it away. Compositing
onto a blurred, darkened enlargement of the image itself keeps the whole picture
and never shows dead black bars.

### Module Attributes

| [`CANVAS_VERSION`](_autosummary/braidio.video.html.md#braidio.video.CANVAS_VERSION)   | Bump when [`prepare_still()`](_autosummary/braidio.video.html.md#braidio.video.prepare_still)'s output changes for the same bytes and size (blur, darkening, resampling).   |
|-------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|

### Functions

| [`assign_stills`](_autosummary/braidio.video.html.md#braidio.video.assign_stills)(spans, stills, \*[, zoom])          | Attach stills to `spans`, cycling so none repeats back-to-back.                                                                                                                                                                                               |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`credits_card`](_autosummary/braidio.video.html.md#braidio.video.credits_card)(lines, dst, \*[, heading, ...])      | Render an end card listing `lines`, **fitted** so none is lost.                                                                                                                                                                                               |
| [`missing_dependencies`](_autosummary/braidio.video.html.md#braidio.video.missing_dependencies)()                            | Which `braidio[video]` dependencies are absent (empty when ready).                                                                                                                                                                                            |
| [`plan_spans`](_autosummary/braidio.video.html.md#braidio.video.plan_spans)(timeline, \*[, min_panel_s, ...])      | Cut `timeline` into contiguous spans of roughly one still each.                                                                                                                                                                                               |
| [`prepare_still`](_autosummary/braidio.video.html.md#braidio.video.prepare_still)(src, dst, \*[, size, refresh, key]) | Composite `src` onto a blurred fill of itself at exactly `size`.                                                                                                                                                                                              |
| [`content_keyed_prepare`](_autosummary/braidio.video.html.md#braidio.video.content_keyed_prepare)(workdir, size)              | A `prepare=` for [`render_video()`](_autosummary/braidio.video.html.md#braidio.video.render_video) that names each canvas by the source's **bytes**, the frame size and [`CANVAS_VERSION`](_autosummary/braidio.video.html.md#braidio.video.CANVAS_VERSION), never by its ordinal or filename stem. |
| [`source_digest`](_autosummary/braidio.video.html.md#braidio.video.source_digest)(src)                                | The sha256 hex digest of the still's bytes: what a canvas is keyed on.                                                                                                                                                                                        |
| [`save_atomically`](_autosummary/braidio.video.html.md#braidio.video.save_atomically)(img, dst, \*\*encode)             | `img.save(dst)` through a sibling temp file and an atomic rename.                                                                                                                                                                                             |
| [`render_video`](_autosummary/braidio.video.html.md#braidio.video.render_video)(panels, \*, audio_path, out_path)    | Render `panels` as one film and mux `audio_path` under it.                                                                                                                                                                                                    |
| [`concat_argv`](_autosummary/braidio.video.html.md#braidio.video.concat_argv)(listing, \*, audio_path, ...[, ...])  | Join the pieces a concat `listing` names, under `audio_path`, as the delivered mp4.                                                                                                                                                                           |
| [`segment_argv`](_autosummary/braidio.video.html.md#braidio.video.segment_argv)(source, in_s, frames, \*, out_path)  | One cut: exactly `frames` frames of `source` from `in_s`, as a piece.                                                                                                                                                                                         |
| [`frame_counts`](_autosummary/braidio.video.html.md#braidio.video.frame_counts)(panels, \*, fps)                     | Frames per panel, rounded on the ABSOLUTE timeline so they never drift.                                                                                                                                                                                       |
| [`runs`](_autosummary/braidio.video.html.md#braidio.video.runs)(panels)                                      | Group consecutive panels into `("footage" | "stills", indices)` runs.                                                                                                                                                                                         |

### Classes

| [`Footage`](_autosummary/braidio.video.html.md#braidio.video.Footage)(path[, in_s])                        | Recorded video a panel plays as it is — a straight cut, no camera move.                                     |
|-----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------|
| [`Panel`](_autosummary/braidio.video.html.md#braidio.video.Panel)(start, end, still[, style, zoom, ...]) | A [`Span`](_autosummary/braidio.video.html.md#braidio.video.Span) with a still and its camera move — or with footage. |
| [`Span`](_autosummary/braidio.video.html.md#braidio.video.Span)(start, end, beat_index[, kind, label])  | A stretch of screen time, before any image is chosen for it.                                                |

### braidio.video.CANVAS_VERSION *= '1'*

Bump when [`prepare_still()`](_autosummary/braidio.video.html.md#braidio.video.prepare_still)’s output changes for the same bytes and size
(blur, darkening, resampling). It is part of every canvas’s stamp and of the
content-keyed canvas name, so a canvas made by an older algorithm is rebuilt
instead of served from a shared workdir.

### *class* braidio.video.Footage(path, in_s=0.0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Recorded video a panel plays as it is — a straight cut, no camera move.

`in_s` is where in `path` the panel’s span starts; the panel’s own
duration says how much of it plays. A screen recording, a clip of a talk,
a phone video: anything ffmpeg reads.

### *class* braidio.video.Panel(start, end, still, style='push', zoom=1.18, label='', footage=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`Span`](_autosummary/braidio.video.html.md#braidio.video.Span) with a still and its camera move — or with footage.

With `footage` set, the panel plays that video over its span and
`still`/`style`/`zoom` are not rendered: `still` stays the panel’s
poster (what a storyboard or a picker shows for it).

#### *property* duration *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end - start`).

### *class* braidio.video.Span(start, end, beat_index, kind='', label='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A stretch of screen time, before any image is chosen for it.

`beat_index` / `kind` / `label` carry the beat this came from, so a
caller assigning pictures can see what is being said over each span.

#### *property* duration *: [float](https://docs.python.org/3/builtins/functions.html#float)*

Length in seconds (`end - start`).

### braidio.video.assign_stills(spans, stills, `*`, zoom=1.18)

Attach stills to `spans`, cycling so none repeats back-to-back.

This is the *mechanical* default. Which picture belongs over which sentence is
an authoring decision — it needs to know what is being said — so a caller that
cares builds [`Panel`](_autosummary/braidio.video.html.md#braidio.video.Panel) objects directly and uses each span’s `label`
and `beat_index` to choose. This function is what you want when the stills
are interchangeable texture.

### Examples

```pycon
>>> spans = [Span(0, 5, 0), Span(5, 10, 1), Span(10, 15, 2)]
>>> [p.still for p in assign_stills(spans, ["a.jpg", "b.jpg"])]
['a.jpg', 'b.jpg', 'a.jpg']
>>> [p.style for p in assign_stills(spans, ["a.jpg", "b.jpg"])]
['push', 'drift', 'push']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Panel`](_autosummary/braidio.video.html.md#braidio.video.Panel)]

### braidio.video.concat_argv(listing, `*`, audio_path, out_path, total_frames, fps=30, ffmpeg='ffmpeg', crf=18)

Join the pieces a concat `listing` names, under `audio_path`, as the delivered mp4.

```pycon
>>> argv = concat_argv("l.txt", audio_path="a.wav", out_path="o.mp4", total_frames=90)
>>> argv[argv.index("-t") + 1], argv[argv.index("-f") + 1]
('3.000', 'concat')
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.video.content_keyed_prepare(workdir, size)

A `prepare=` for [`render_video()`](_autosummary/braidio.video.html.md#braidio.video.render_video) that names each canvas by the
source’s **bytes**, the frame size and [`CANVAS_VERSION`](_autosummary/braidio.video.html.md#braidio.video.CANVAS_VERSION), never by its
ordinal or filename stem.

Naming by ordinal and stem would let two renders into one folder collide, serve
a stale canvas for a swapped still with the same stem, or a landscape canvas
to a vertical cut. This is [`render_video()`](_autosummary/braidio.video.html.md#braidio.video.render_video)’s default.

Returns `prepare(src, dst_ignored, *, size=size) -> Path`: `dst_ignored` is
there only to fit `render_video`’s `prepare` signature; a caller of its own
passes `None`. The bytes are hashed once, here, and the digest handed on.

### braidio.video.credits_card(lines, dst, `*`, heading='Credits', footer='', size=(1920, 1080))

Render an end card listing `lines`, **fitted** so none is lost.

Reusing a photograph under CC BY / CC BY-SA is conditional on crediting it, so
for a film built from found images this card is part of the licence
compliance, not decoration. Generate `lines` from whatever manifest recorded
the fetches, so the card cannot drift from what was actually used.

Because it is compliance, it must not *silently* drop an attribution — and a
fixed 31px leading did exactly that past roughly thirty lines: the tail ran
off the bottom of the frame and the footer drew over whatever was left. A
forty-three-image film credited twenty-eight of them and looked fine.

So the type is fitted to the content instead. Leading shrinks first, then the
list goes to two columns, and only if it still will not fit does this raise —
which is the right failure, because a caller who cannot see the problem cannot
fix it. Pass a bigger `size` or split across two cards.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.video.frame_counts(panels, `*`, fps)

Frames per panel, rounded on the ABSOLUTE timeline so they never drift.

Rounding each duration alone would let a film of many short panels slide
off its narration by a frame per cut; rounding each boundary keeps every
cut within half a frame of where the audio says it is.

```pycon
>>> ps = [Panel(0, 1.01, "a"), Panel(1.01, 2.02, "b"), Panel(2.02, 3.03, "c")]
>>> frame_counts(ps, fps=30)
[30, 31, 30]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]

### braidio.video.missing_dependencies()

Which `braidio[video]` dependencies are absent (empty when ready).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.video.plan_spans(timeline, `*`, min_panel_s=5.0, max_panel_s=9.0)

Cut `timeline` into contiguous spans of roughly one still each.

Cuts land on **beat boundaries** wherever a beat is already a comfortable
length, because that is where the narration actually changes subject. A beat
longer than `max_panel_s` is divided into equal parts (so a 30-second
passage becomes four panels rather than one stalled photograph); a beat
shorter than `min_panel_s` is merged forward into the next one rather than
producing a flicker.

The result is gapless and ordered: `spans[i].end == spans[i + 1].start`.

* **Parameters:**
  * **timeline** – a [`TimelineBreakdown`](_autosummary/braidio.timeline.html.md#braidio.timeline.TimelineBreakdown).
  * **min_panel_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – below this, a beat is merged into the following span.
  * **max_panel_s** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – above this, a beat is split into equal parts.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Span`](_autosummary/braidio.video.html.md#braidio.video.Span)]
* **Returns:**
  Spans covering the whole production, in playback order.

### Examples

```pycon
>>> from braidio.timeline import build_timeline
>>> tl = build_timeline(kinds=["narration"], durations=[20.0])
>>> [round(s.duration, 2) for s in plan_spans(tl)]
[6.67, 6.67, 6.67]
```

A short beat does not become its own panel:

```pycon
>>> tl = build_timeline(kinds=["narration", "narration"], durations=[2.0, 8.0])
>>> len(plan_spans(tl))
1
```

### braidio.video.prepare_still(src, dst, `*`, size=(1920, 1080), refresh=False, key=None)

Composite `src` onto a blurred fill of itself at exactly `size`.

Nothing is cropped away and no dead black bar appears, whatever the source
aspect. Idempotent *for the same input*: `dst` is reused only when a
sidecar (`<dst>.src`) records that it was made from these source bytes at
this `size`. A different still, or a different size, into the same `dst`
is rebuilt; so is a `dst` with no sidecar (its origin is unknown).
`refresh=True` rebuilds unconditionally. The canvas algorithm’s version
([`CANVAS_VERSION`](_autosummary/braidio.video.html.md#braidio.video.CANVAS_VERSION)) is in the stamp too, so a `dst` made by an older
one is rebuilt. `key` is the source’s [`source_digest()`](_autosummary/braidio.video.html.md#braidio.video.source_digest) when the caller
already has it (the bytes are then not read twice).

### Examples

```pycon
>>> import tempfile
>>> from pathlib import Path
>>> from PIL import Image
>>> d = Path(tempfile.mkdtemp())
>>> Image.new("RGB", (40, 20), "red").save(d / "a.png")
>>> Image.new("RGB", (40, 20), "blue").save(d / "b.png")
>>> out = prepare_still(d / "a.png", d / "o.jpg", size=(64, 36))
>>> before = out.read_bytes()
>>> prepare_still(d / "a.png", d / "o.jpg", size=(64, 36)).read_bytes() == before
True
>>> prepare_still(d / "b.png", d / "o.jpg", size=(64, 36)).read_bytes() == before
False
```

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.video.render_video(panels, `*`, audio_path, out_path, size=(1920, 1080), fps=30, workdir=None, prepare=None, path_for=None, runner=None, footage_duration=None, \*\*write_kwargs)

Render `panels` as one film and mux `audio_path` under it.

Stills get a Ken Burns move; panels with [`Footage`](_autosummary/braidio.video.html.md#braidio.video.Footage) play their video
as a straight cut. A film of stills only is one `burns.ken_burns_film`
pass rather than per-panel renders plus a concat: that avoids a re-encode
seam at every cut and a frozen frame at every panel tail. A film with
footage renders each run of consecutive stills that way (silent), cuts each
run and each footage panel into a piece of exactly its frames, one at a time
so memory stays flat ([`segment_argv()`](_autosummary/braidio.video.html.md#braidio.video.segment_argv)), and joins the pieces under the
audio in one final encode ([`concat_argv()`](_autosummary/braidio.video.html.md#braidio.video.concat_argv)).

* **Parameters:**
  * **panels** ([`Sequence`](https://docs.python.org/3/library/typing.html#typing.Sequence)[[`Panel`](_autosummary/braidio.video.html.md#braidio.video.Panel)]) – the stills (or footage) and their screen time, in order.
  * **audio_path** – the finished mix. Its length should match the panels; pad it
    first if the film ends on a credits card.
  * **out_path** – mp4 to write.
  * **size** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]) – frame geometry and rate.
  * **fps** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – frame geometry and rate.
  * **workdir** – where prepared canvases are cached (default: next to `out_path`).
  * **prepare** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]]) – still -> frame-sized image. Default [`prepare_still()`](_autosummary/braidio.video.html.md#braidio.video.prepare_still).
  * **path_for** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`object`](https://docs.python.org/3/builtins/functions.html#object)]]) – `(image_path, index, panel) -> BurnsPath`. Default is
    `burns.content_aware_path_for`, which frames on the image’s salient
    region so a slow push stays on the subject.
  * **runner** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`object`](https://docs.python.org/3/builtins/functions.html#object)]]) – runs an ffmpeg argv (default [`subprocess.run()`](https://docs.python.org/3/library/subprocess.html#subprocess.run) with
    `check=True`); only the footage path shells out.
  * **footage_duration** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`float`](https://docs.python.org/3/builtins/functions.html#float)]]) – a footage file’s length in seconds (default: ffprobe);
    an in-point at or past it is refused before anything renders.
  * **\*\*write_kwargs** – forwarded to `burns.ken_burns_film` (the still runs;
    the footage path encodes its own pieces).
* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)
* **Returns:**
  The written mp4 path.

### braidio.video.runs(panels)

Group consecutive panels into `("footage" | "stills", indices)` runs.

Each footage panel is its own run (it has its own in-point); consecutive
stills share one, rendered as a single Ken Burns pass.

```pycon
>>> P = lambda f=None: Panel(0, 1, "a.jpg", footage=f)
>>> runs([P(), P(), P(Footage("v.mp4")), P(Footage("v.mp4", 3)), P()])
[('stills', [0, 1]), ('footage', [2]), ('footage', [3]), ('stills', [4])]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]]]

### braidio.video.save_atomically(img, dst, \*\*encode)

`img.save(dst)` through a sibling temp file and an atomic rename.

A cached canvas is shared: the studio’s move preview and a render can both
ask for it at once, and a reader that opens a half-written JPEG would
otherwise cache the truncation under its content key for good.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.video.segment_argv(source, in_s, frames, `*`, out_path, size=(1920, 1080), fps=30, ffmpeg='ffmpeg')

One cut: exactly `frames` frames of `source` from `in_s`, as a piece.

Seeked at the input (fast, and exact in modern ffmpeg), resampled to
`fps`, fitted inside `size` without cropping (letterboxed on black),
and — should the source run out early — held on its last frame rather than
cutting short, so the picture never slides off the narration. Pieces are
near-lossless (they are re-encoded once more, by [`concat_argv()`](_autosummary/braidio.video.html.md#braidio.video.concat_argv)).

```pycon
>>> argv = segment_argv("rec.mp4", 2.5, 60, out_path="p.mp4", size=(1080, 1920))
>>> argv[argv.index("-ss") + 1], argv[argv.index("-t") + 1]
('2.500', '3.000')
>>> "trim=end_frame=60" in argv[argv.index("-vf") + 1]
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### braidio.video.source_digest(src)

The sha256 hex digest of the still’s bytes: what a canvas is keyed on.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/braidio.voice_library.html.md

# braidio.voice_library

Voice-pool sourcing and curation from the ElevenLabs shared Voice Library.

The premade pools in [`braidio.multivoice`](_autosummary/braidio.multivoice.html.md#module-braidio.multivoice) are the safe default. For a large
“many people / interviews” cast, the shared Voice Library has thousands of
voices of uneven quality, so they go through a pipeline before use:

1. [`fetch_shared_voices()`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.fetch_shared_voices) pages through `GET /v1/shared-voices`;
2. [`curate()`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.curate) keeps the ones fit for narration (use case, language,
   popularity, notice period, an explicit deny list);
3. [`dedup_voices()`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.dedup_voices) drops near-identical entries;
4. [`diverse_pool()`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.diverse_pool) picks `n` voices spread across gender, accent and age,
   returned as [`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice) so `assign_voices` and
   `render_multivoice` take them unchanged.

The network edge is the `get_page` keyword (`params -> response dict`); the
default calls the API with `$ELEVENLABS_API_KEY`, and tests pass a fake. A
shared voice may have to be added to the account’s library
(`POST /v1/voices/add/{public_owner_id}/{voice_id}`) before TTS can use it;
[`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice) keeps `public_owner_id` for that step.

### Functions

| [`curate`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.curate)(voices, \*[, use_cases, languages, ...])   | Voices fit for narration, most-used first.                                  |
|----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`dedup_voices`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.dedup_voices)(voices, \*[, key])                   | Drop near-identical voices, keeping the first of each group (order = rank). |
| [`diverse_pool`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.diverse_pool)(voices, n, \*[, spread, seed])       | `n` voices spread as evenly as possible over the `spread` attributes.       |
| [`fetch_shared_voices`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.fetch_shared_voices)(\*[, max_voices, ...])        | Yield shared voices, page by page, until `max_voices` or the end.           |
| [`http_get_page`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.http_get_page)(params, \*[, api_key, timeout])     | One page of `GET /v1/shared-voices` (the default `get_page`).               |

### Classes

| [`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice)(voice_id, name[, ...])   | One shared-library voice, with the fields curation needs.   |
|---------------------------------------------------------------------------------------|-------------------------------------------------------------|

### *class* braidio.voice_library.SharedVoice(voice_id, name, public_owner_id='', gender='', age='', accent='', language='', use_case='', descriptive='', category='', cloned_by_count=0, usage_character_count_1y=0, notice_period=None, free_users_allowed=True, preview_url='', extra=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One shared-library voice, with the fields curation needs.

#### *classmethod* from_api(d)

Build a voice from an API payload, keeping unknown fields in `extra`.

* **Return type:**
  [`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice)

#### to_voice()

As a [`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice) (gender `M`/`F`/`N`).

* **Return type:**
  [`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice)

### braidio.voice_library.curate(voices, `*`, use_cases=('narrative_story', 'conversational', 'informative_educational'), languages=('en',), min_cloned_by=0, min_usage_1y=0, min_notice_days=None, free_users_only=False, deny_ids=(), allow_ids=None)

Voices fit for narration, most-used first. `None` disables a filter.

`allow_ids` (an audition allowlist) keeps only those ids; `deny_ids`
drops voices auditioned as unfit. `min_notice_days` keeps only voices
their owner cannot withdraw at short notice (protects a long production); an
unknown notice period counts as 0, so it is dropped. `languages` match on
the code before any region (`"en-US"` is `"en"`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice)]

### braidio.voice_library.dedup_voices(voices, `*`, key=None)

Drop near-identical voices, keeping the first of each group (order = rank).

Default key: same owner, base name, gender and accent — the shape of an
owner re-uploading one voice under variants. Pass `key` to tighten or
loosen (e.g. an embedding-cluster id once a quality gate exists).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice)]

### braidio.voice_library.diverse_pool(voices, n, `*`, spread=('gender', 'accent', 'age'), seed=0)

`n` voices spread as evenly as possible over the `spread` attributes.

Round-robins over the `spread[0]` groups (gender: an even M/F split
when `n` is even), and within each group prefers attribute values not yet
used, so the pool differs in accent and age too. Values are compared
case-insensitively; voices with no `spread[0]` value (or a gender other
than male/female) only fill places the main groups cannot. Input order is
the preference order (pass [`curate()`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.curate)’s ranking); `seed` only picks
which group goes first.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Voice`](_autosummary/braidio.multivoice.html.md#braidio.multivoice.Voice)]

### braidio.voice_library.fetch_shared_voices(`*`, max_voices=500, page_size=100, get_page=None, \*\*filters)

Yield shared voices, page by page, until `max_voices` or the end.

`filters` are passed as API query parameters (e.g. `language="en"`,
`use_cases=["narrative_story"]`, `gender="female"`, `sort="cloned_by_count"`).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`SharedVoice`](_autosummary/braidio.voice_library.html.md#braidio.voice_library.SharedVoice)]

### braidio.voice_library.http_get_page(params, `*`, api_key=None, timeout=30)

One page of `GET /v1/shared-voices` (the default `get_page`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/braidio.weave.html.md

# braidio.weave

Weave narration + audio clips on a timeline (#21) — the reusable mix engine.

Two generic, Hamilton-agnostic primitives:

- [`extract_padded()`](_autosummary/braidio.weave.html.md#braidio.weave.extract_padded) — extract `[start, end]` from a source asset but
  **padded** by pre/post-roll (so the words are captured cleanly) with in/out
  fades on the padded edges. The padded, faded edges are what we tuck under the
  neighbouring narration.
- [`weave_timeline()`](_autosummary/braidio.weave.html.md#braidio.weave.weave_timeline) — place ordered narration/clip parts on a timeline
  where each clip **overlaps its neighbours** by `clip_edge_overlap_s` and its
  faded padded edges duck under the speech, so **speech stays dominant**, then
  mix (`amix` sum) and master it with one measured gain and a true-peak
  limit (`mixing.loudness.level_file()`), so the mix keeps its dynamics.

This is the audio counterpart of a video timeline; it consumes plain file paths

+ numbers, no Genius/lyrics knowledge (that resolution lives in
  `graph/align.py` and the Hamilton adapters). Ducking here is achieved by
  fade-shaped overlap; a dynamic sidechain duck (`duck_db`) is a documented
  refinement (see #21 / the research).

### Module Attributes

| [`MAX_OVERLAP_TURN_S`](_autosummary/braidio.weave.html.md#braidio.weave.MAX_OVERLAP_TURN_S)   | past it two voices talking over each other stop being understood (Hamilton#22).                    |
|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`MIN_CUT_SHARE`](_autosummary/braidio.weave.html.md#braidio.weave.MIN_CUT_SHARE)        | A cut shorter than this share of what was asked, from a source that had more to give, is an error. |

### Functions

| [`bed_spans`](_autosummary/braidio.weave.html.md#braidio.weave.bed_spans)(bed, starts, durs, items, \*, ...)     | The bed's files and their start times (seconds) under a laid-out timeline.   |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`duck_regions`](_autosummary/braidio.weave.html.md#braidio.weave.duck_regions)(starts, durs, kinds, ...)           | Per part, the `(from_s, to_s)` span *within its own audio* to duck.          |
| [`duration_s`](_autosummary/braidio.weave.html.md#braidio.weave.duration_s)(path)                                 | The media duration in seconds, read with `ffprobe`.                          |
| [`extract_padded`](_autosummary/braidio.weave.html.md#braidio.weave.extract_padded)(asset_path, start_s, end_s, ...)  | Extract `[start_s-pre_roll, end_s+post_roll]` with in/out fades.             |
| [`interrupting_boundaries`](_autosummary/braidio.weave.html.md#braidio.weave.interrupting_boundaries)(kinds, placements, ...)  | The `(prev, cur)` sequential-part pairs where `cur` interrupts `prev`.       |
| [`lay_bed`](_autosummary/braidio.weave.html.md#braidio.weave.lay_bed)(mix_path, bed_path, out_path, \*[, ...]) | Put a bed stem back under a mix, both from time 0, and master the sum.       |
| [`layout_placed`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed)(kinds, durs, placements, \*, ...)  | Start offset (s) of each part, placement-aware.                              |
| [`layout_starts`](_autosummary/braidio.weave.html.md#braidio.weave.layout_starts)(kinds, durs, \*, ...)              | Start offset (s) of each part (all sequential).                              |
| [`weave_timeline`](_autosummary/braidio.weave.html.md#braidio.weave.weave_timeline)(items, out_path, \*[, ...])       | Place items on a timeline and mix.                                           |

### Classes

| [`TimelineItem`](_autosummary/braidio.weave.html.md#braidio.weave.TimelineItem)(kind, path[, placement, ...])   | One part on the weave timeline.                                       |
|-----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap)([max_s, jitter, duck_db, seed])  | How much the next speaker may start before the previous one finishes. |

### braidio.weave.MAX_OVERLAP_TURN_S *= 0.4*

past it two
voices talking over each other stop being understood (Hamilton#22).

* **Type:**
  Upper bound of the intelligible range for a speaker interruption

### braidio.weave.MIN_CUT_SHARE *= 0.5*

A cut shorter than this share of what was asked, from a source that had more to give, is an error.

### *class* braidio.weave.TimelineItem(kind, path, placement='sequential', duck_db=0.0, spotlight=False, speaker=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One part on the weave timeline.

`placement` `"sequential"` (default — narration, and clean `before` /
`after` clips) lays the part in its own slot. `"under"` overlays the part
beneath the *following* sequential part (it does not consume its own slot),
attenuated by `duck_db` — a ducked underlay (a clip talked over, or later a
music bed).

`spotlight` marks the part the music bed drops out for (fade-to-spotlight):
the bed is silent over this part’s span and resumes after it. Inert without
a bed.

### *class* braidio.weave.TurnOverlap(max_s=0.0, jitter=0.3, duck_db=0.0, seed=0)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

How much the next speaker may start before the previous one finishes.

The pure, render-time view of [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)’s
`overlap_*` knobs, so the layout and the mixer take one value instead of
four loose floats. `max_s == 0` means no interruption (the historical
butt-join with a crossfade). It lives here, not in `weave_config`, so the
weave stays free of the TTS/mixing imports that module carries.

`jitter` shortens each overlap by a seeded random fraction up to that
amount (so it is not mechanical); `duck_db` (≤ 0) lowers the outgoing voice
over the overlap; `seed` makes both reproducible — `WeaveConfig` passes
its `voice_seed`, so one seed fixes the casting and the interruptions.

The overlap is measured between *file* boundaries: the layout sees each
part’s duration only, so a beat that opens with its own lead silence
(`Narration.lead_gap_s`) spends the overlap on that silence first — an
incoming beat with a lead gap ≥ the overlap is not heard to interrupt.

```pycon
>>> TurnOverlap(max_s=0.5)
Traceback (most recent call last):
    ...
ValueError: TurnOverlap.max_s (WeaveConfig.overlap_turn_s) must be in [0, 0.4], got 0.5
```

#### *property* is_on *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether a change of speaker is laid out as an interruption.

### braidio.weave.bed_spans(bed, starts, durs, items, `*`, work_dir, stem, sample_rate=44100)

The bed’s files and their start times (seconds) under a laid-out timeline.

One whole-span file posted by `bed.lead_in_s` when no item is spotlit (the
plain path); else, fade-to-spotlight, the regions around the spotlit items
([`braidio.music.bed_regions()`](_autosummary/braidio.music.html.md#braidio.music.bed_regions)). `starts`/`durs` are the items’
positions ([`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed)); the files are written in `work_dir`,
named from `stem`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### braidio.weave.duck_regions(starts, durs, kinds, placements, speakers, overlap)

Per part, the `(from_s, to_s)` span *within its own audio* to duck.

The tail of an outgoing voice that the next speaker talks over, at each of
[`interrupting_boundaries()`](_autosummary/braidio.weave.html.md#braidio.weave.interrupting_boundaries); empty when `overlap.duck_db` is 0. Pure,
from the laid-out starts.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`float`](https://docs.python.org/3/builtins/functions.html#float)]]

### braidio.weave.duration_s(path)

The media duration in seconds, read with `ffprobe`.

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)

### braidio.weave.extract_padded(asset_path, start_s, end_s, out_path, `*`, pre_roll_s=0.4, post_roll_s=0.3, fade_in_s=0.5, fade_out_s=0.8, min_len_s=2.2)

Extract `[start_s-pre_roll, end_s+post_roll]` with in/out fades.

The target words sit in the middle; the padded, faded head/tail are the
parts that overlap (tuck under) neighbouring narration in the weave.

Two guards keep **short** clips from sounding like they just swell in and
out (no steady body):

- the tail is extended so the clip is at least `min_len_s` long, giving the
  fade somewhere to breathe;
- the fades are **adaptive** — capped to a fraction of the clip so they never
  swallow it (a 1.5 s clip gets ~0.3 s fades, not 0.5 s + 0.8 s).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.weave.interrupting_boundaries(kinds, placements, speakers, overlap)

The `(prev, cur)` sequential-part pairs where `cur` interrupts `prev`.

The one definition [`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed) (where to start) and
[`duck_regions()`](_autosummary/braidio.weave.html.md#braidio.weave.duck_regions) (what to duck) share: overlap is on, both parts are
narration (a clip or sting never interrupts nor is interrupted), both have a
speaker, and the speakers differ.

```pycon
>>> interrupting_boundaries(
...     ["narration", "narration", "clip", "narration", "narration"],
...     ["sequential"] * 5, ["a", "b", None, "b", "c"], TurnOverlap(0.3))
[(0, 1), (3, 4)]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]]

### braidio.weave.lay_bed(mix_path, bed_path, out_path, `*`, bed_gain_db=0.0, target_lufs=-16.0, true_peak=-1.0, sample_rate=44100)

Put a bed stem back under a mix, both from time 0, and master the sum.

`bed_path` is what [`weave_timeline()`](_autosummary/braidio.weave.html.md#braidio.weave.weave_timeline) wrote to `bed_out_path`: the
bed at the level it has against the voice stem, so laying it under that
voice gives the episode’s balance back. Under a mix made *from* the voice
stem at another level (a sound design, which foley masters, braidio#227),
pass that change as `bed_gain_db` (the mix’s loudness less the voice
stem’s) so the bed follows the voice. Mastered as [`weave_timeline()`](_autosummary/braidio.weave.html.md#braidio.weave.weave_timeline)
masters. Returns `out_path`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### braidio.weave.layout_placed(kinds, durs, placements, `*`, clip_edge_overlap_s, narration_crossfade_s, speakers=None, overlap=None)

Start offset (s) of each part, placement-aware. Pure function.

Sequential parts advance a running cursor: a clip (or a part following a clip)
starts `clip_edge_overlap_s` before the cursor so its faded edges tuck under
the neighbour; narration-after-narration overlaps by `narration_crossfade_s`.
An `"under"` part starts *at* the cursor (concurrent with the next
sequential part) and does **not** advance it — so it overlays what follows.
Clamped ≥ 0.

With `speakers` (one id per part, `None` = no speaker) and an `overlap`
that is on, each boundary [`interrupting_boundaries()`](_autosummary/braidio.weave.html.md#braidio.weave.interrupting_boundaries) names starts up to
`max_s` early instead (an interruption), capped by both turns’ lengths and
shortened by a jitter drawn from `Random(f"{seed}:{i}")` — per part index,
so editing one boundary does not reshuffle the others. Overlap is measured
between file boundaries, lead silence included (see [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap)).

While overlap is on, two floors keep it to two voices at once: a part laid
after a non-clip part never starts before the end of any earlier sequential
part but the last, and a narration part never starts before the end of any
earlier narration but the most recent. Neither applies with overlap off, so
the default layout is unchanged.

```pycon
>>> layout_placed(["narration"] * 3, [2.0, 0.3, 2.0], ["sequential"] * 3,
...     clip_edge_overlap_s=0.5, narration_crossfade_s=0.12,
...     speakers=["a", "b", "b"], overlap=TurnOverlap(0.4, 0.0))
[0.0, 1.7, 2.0]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.weave.layout_starts(kinds, durs, `*`, clip_edge_overlap_s, narration_crossfade_s)

Start offset (s) of each part (all sequential). Thin wrapper over
[`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed) — kept for callers that don’t use placement.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### braidio.weave.weave_timeline(items, out_path, `*`, clip_edge_overlap_s=0.5, narration_crossfade_s=0.12, target_lufs=-16.0, true_peak=-1.0, sample_rate=44100, bed=None, overlap=None, voice_out_path=None, bed_out_path=None)

Place items on a timeline and mix. Clips overlap neighbours by
`clip_edge_overlap_s` (their faded edges tuck under narration); narration
parts butt-join with a small crossfade. Returns `out_path`.

`bed` (a [`MusicBed`](_autosummary/braidio.music.html.md#braidio.music.MusicBed)) lays an instrumental underscore
under the whole production: it’s rendered to cover the timeline, attenuated,
and mixed in posted by `bed.lead_in_s`. Items marked `spotlight` open a
gap in it (the bed is rendered as the regions around them — see
[`braidio.music.bed_regions()`](_autosummary/braidio.music.html.md#braidio.music.bed_regions)); with none marked the bed is the single
whole-span file. Falls back to a plain concat feel when
`clip_edge_overlap_s == 0` and there’s nothing to overlay.

`overlap` (a [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap), e.g. `WeaveConfig.turn_overlap()`)
lays a change of speaker as an interruption and, with `duck_db`, lowers
the outgoing voice’s talked-over tail (see [`layout_placed()`](_autosummary/braidio.weave.html.md#braidio.weave.layout_placed)).

The mix is mastered with one measured gain to `target_lufs` (LUFS) and a
true-peak limit at `true_peak` (dBTP), so it keeps its own dynamics: a
quiet passage stays quiet relative to its loud neighbours.

With a `bed`, two stems of the same layout can be written in the same call
(braidio#227), each sample-aligned with `out` from time 0:
`voice_out_path` gets the mix without the bed, mastered like `out` (what
a sound designer should listen to: a bed in the “voice” reads as speech to
an aligner), and `bed_out_path` gets the bed alone, at the level it has
against that voice stem (the voice stem’s mastering gain applied; without a
voice stem, the bed as it is in the mix before mastering), so
`lay_bed(voice_stem, bed_stem)` gives the mix’s balance back. Without a bed
neither is written: `out` already is the voice. A bed stem is written
lossless (FLAC); a bed that peaks above full scale at that level is clipped
there, where the mix’s limiter would have held it.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)


# _autosummary/braidio.weave_config.html.md

# braidio.weave_config

WeaveConfig — every editing choice for weaving narration + segments (#20).

One frozen config object that exposes **all** the knobs (casting, turns, pacing,
timing, clip weaving, loudness) so a composer picks combinations rather than
inheriting one hardcoded style (the “enable all choices” mandate of #18/#28).

Defaults come from `docs/research/podcast-audio-weaving-editing.md`. This
module is deliberately **Hamilton-agnostic** — no Genius/LRCLIB/episode imports —
so it can move to the reusable weave package unchanged (#19). It references the
generic voice pools/ids only.

The config is designed to serialize cleanly ([`WeaveConfig.to_dict()`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig.to_dict)) into a
`render-config` provenance node (#26), so a render is reproducible from its
recorded choices.

### Functions

| [`pick_voice`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.pick_voice)(voices, \*, seed, ordinal)   | Deterministic pool pick for beat `ordinal` (`seed` rotates the pool).                                              |
|------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`speaker_key`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.speaker_key)(voice)                      | The identity two parts are compared on for interruption: unset → default.                                          |
| [`turn_overlap_of`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.turn_overlap_of)(config)                 | [`WeaveConfig.turn_overlap()`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig.turn_overlap) for a serialized config (`to_dict()`). |

### Classes

| [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)([voices, pool_label, ...])   | All editing choices for a narration+segment weave.   |
|-------------------------------------------------------------------------------------------|------------------------------------------------------|

### *class* braidio.weave_config.WeaveConfig(voices=('JBFqnCBsd6RMkjVDRZzb', ), pool_label='single', voice_seed=7, avoid_immediate_repeat=True, narration_voice=None, tts=None, model_id='eleven_multilingual_v2', voice_settings=<factory>, language_code=None, segmentation_unit='beat', min_turn=2, max_turn=4, speed_base=1.0, speed_jitter=0.04, crossfade_s=0.12, gap_turn_s=0.0, overlap_turn_s=0.0, overlap_jitter=0.3, overlap_duck_db=0.0, clip_pre_roll_s=0.4, clip_post_roll_s=0.3, clip_fade_in_s=0.5, clip_fade_out_s=0.8, clip_min_len_s=2.2, clip_edge_overlap_s=0.5, duck_db=-15.0, target_lufs=-16.0, true_peak_dbtp=-1.0, sample_rate=44100)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

All editing choices for a narration+segment weave. Frozen + serializable.

#### cast_voice(ordinal, `*`, override=None)

The voice beat `ordinal` speaks with: `override`, else the
production’s `narration_voice`, else the pool pick.

`None` means “the renderer’s default voice”. One definition for both
render paths, so a script is cast (and so interrupts) the same on each.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### *property* casts_voices *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether `voices` is a real casting choice, not the inert default.

The default single voice means “whatever the renderer’s default is” (the
env override included), so it must not pin a voice onto a beat.

#### *classmethod* from_snapshot(snapshot)

Rebuild a config from a serialized one ([`to_dict()`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig.to_dict)).

A knob the snapshot omits takes the default (one written before the
knob existed); a key that is not a field is ignored.

* **Return type:**
  [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)

#### *property* is_multivoice *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether more than one voice is configured.

#### *property* paces_narration *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether a render cuts each narration beat into separately-spoken turns.

`False` (the default, `segmentation_unit="beat"`) is one TTS call per
beat — no intra-beat gaps, no per-turn speed, so `gap_turn_s` and
`speed_jitter` do nothing on the [`braidio.render.render_production()`](_autosummary/braidio.render.html.md#braidio.render.render_production)
path. Opt in by setting `segmentation_unit` to a smaller unit.

```pycon
>>> WeaveConfig().paces_narration
False
>>> WeaveConfig(segmentation_unit="sentence").paces_narration
True
```

#### to_dict()

Stable serialization for a `render-config` provenance node (#26).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

#### turn_overlap()

The speaker-interruption knobs as the value the weave consumes.

Its `seed` is `voice_seed`: one seed fixes casting and interruptions.

* **Return type:**
  [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap)

#### with_(\*\*changes)

Return a copy with fields overridden (e.g. `cfg.with_(min_turn=1)`).

* **Return type:**
  [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig)

### braidio.weave_config.pick_voice(voices, `*`, seed, ordinal)

Deterministic pool pick for beat `ordinal` (`seed` rotates the pool).

```pycon
>>> pick_voice(["a", "b", "c"], seed=1, ordinal=0)
'b'
>>> pick_voice([], seed=1, ordinal=0) == DEFAULT_VOICE_ID
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.weave_config.speaker_key(voice)

The identity two parts are compared on for interruption: unset → default.

```pycon
>>> speaker_key(None) == speaker_key("") == DEFAULT_VOICE_ID
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### braidio.weave_config.turn_overlap_of(config)

[`WeaveConfig.turn_overlap()`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig.turn_overlap) for a serialized config (`to_dict()`).

A knob the mapping omits takes the [`WeaveConfig`](_autosummary/braidio.weave_config.html.md#braidio.weave_config.WeaveConfig) default, so a
snapshot written before the knob existed means “no interruption”.

```pycon
>>> turn_overlap_of({}).is_on
False
>>> turn_overlap_of({"overlap_turn_s": 0.2, "voice_seed": 3}).seed
3
```

* **Return type:**
  [`TurnOverlap`](_autosummary/braidio.weave.html.md#braidio.weave.TurnOverlap)


# _autosummary/braidio.wire_limits.html.md

# braidio.wire_limits

Constants the MCP tools and the genre ops both enforce: one definition each.

Dependency-free on purpose (no `nw`, no `fastmcp`), so both surfaces import it.

### Module Attributes

| [`DEFAULT_DELIVERY`](_autosummary/braidio.wire_limits.html.md#braidio.wire_limits.DEFAULT_DELIVERY)   | The narration register a render voices with when the caller names none.             |
|---------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`MAX_DESIGN_USD`](_autosummary/braidio.wire_limits.html.md#braidio.wire_limits.MAX_DESIGN_USD)     | The most one `design_sound` call may be allowed to spend, whatever the caller asks. |
| [`MAX_DESIGN_EVENTS`](_autosummary/braidio.wire_limits.html.md#braidio.wire_limits.MAX_DESIGN_EVENTS)  | The most sounds per sentence a caller may ask `design_sound` for.                   |

### braidio.wire_limits.DEFAULT_DELIVERY *= 'narration'*

The narration register a render voices with when the caller names none.

### braidio.wire_limits.MAX_DESIGN_EVENTS *= 12*

The most sounds per sentence a caller may ask `design_sound` for.

### braidio.wire_limits.MAX_DESIGN_USD *= 2.0*

The most one `design_sound` call may be allowed to spend, whatever the caller asks.


# ai-agents.html.md

# For AI agents

`braidio` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `braidio`

Use `braidio` to produce narrated commentary audio — a podcast-style episode that talks *about* something (a song, a book, a film, a paper, an event) and weaves in clips of the source. Trigger on requests like “make a podcast-style commentary”, “turn this document/article/paper into an episode”, “narrate over these clips”, “two hosts discussing this”, “duo commentary track”, “panel discussion audio”, “roundtable about this”, “debate two sides of this”, “audio essay”, “documentary voice-over”, “Song Exploder style breakdown”, “interview-style audio”, “deep dive on this track”, “add a narrator over this song”, “voice this script with two speakers”, “commentary with clips of the original”. Covers: authoring the Script of beats, picking a ready-made format template (solo / deep-dive / interview / panel / debate / documentary VO), estimating the ElevenLabs cost before paying, pulling source audio into an asset library, and rendering the mixed episode. For plain audio/video editing (trim, fade, concat, transcribe, dub) use `mixing` instead; braidio is the layer that *composes a production*.

```bash
gh skill install reeleehq/braidio braidio --agent claude-code
```

Source: [`braidio/data/skills/braidio`](https://github.com/reeleehq/braidio/tree/HEAD/braidio/data/skills/braidio) (bundled with the pip package).

### `braidio-commentary-video`

Turn a braidio commentary episode into a watchable video — a Ken Burns pan/zoom film over still images, cut to the narration, optionally captioned and published. Use when someone wants a commentary/analysis *video* rather than audio: “make a video essay about this song”, “turn this episode into a video”, “Ken Burns video over these images”, “video version of the podcast”, “publish this commentary to YouTube”, “add visuals to the narration”, “slideshow video with narration”, “music video essay”. Covers picking the format and fixing the robotic-TTS defaults, planning panels from the render’s own timeline, sourcing freely-licensed stills, rendering with `burns`, building captions without ASR, and publishing privately with `yb`. For audio only, use the `braidio` skill; for generated footage, characters or shots, use `reelee`.

```bash
gh skill install reeleehq/braidio braidio-commentary-video --agent claude-code
```

Source: [`braidio/data/skills/braidio-commentary-video`](https://github.com/reeleehq/braidio/tree/HEAD/braidio/data/skills/braidio-commentary-video) (bundled with the pip package).

The bundled skills are also on disk after `pip install braidio`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Subagents

Subagents are Markdown files with a frontmatter (`name`, `description`, `tools`) and a system prompt as the body. Copy one into your project’s `.claude/agents/` (or your agent host’s equivalent) to delegate the task it describes.

### `commentary-video`

Build a commentary video end to end from a subject — research it, author the script, render the audio with braidio, source freely-licensed stills, cut them into a Ken Burns film, caption it, and hand back a file (publishing only if asked). Use when someone names a target and wants the finished thing: “make a video essay about <song/book/film/paper>”, “do the Actually Romantic treatment for ”, “commentary video on ”, “video readout of my article”, an explainer resting on sources (historical, technical, educational) where the cited pages and papers should appear on screen with the quoted passage highlighted as it is read. Returns the artifact paths, the sources it used, and anything it could not source. Does not publish without an explicit instruction to.

Source: [`.claude/agents/commentary-video.md`](https://github.com/reeleehq/braidio/tree/HEAD/.claude/agents/commentary-video.md); tools: `Bash, Read, Write, Edit, Glob, Grep, WebSearch, WebFetch, Skill`.

## Instruction files

Files agents read before working in this repository.

- [`.claude/CLAUDE.md`](https://github.com/reeleehq/braidio/tree/HEAD/.claude/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://reeleehq.github.io/braidio/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`braidio.md`](https://reeleehq.github.io/braidio/braidio.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://reeleehq.github.io/braidio/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-26 13:36 UTC** from commit c9f20fd on branch main, for **braidio 0.0.170** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.170) is behind the latest release on PyPI (0.0.171): `pip install braidio` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | c9f20fd93f689cd22f40b77936d8136098d6bcb4 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 51954464271                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | c9f20fd93f689cd22f40b77936d8136098d6bcb4 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme pydata_sphinx_theme) |
| accent        | #006e5b                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.171, newer than the documented version (0.0.170).

## Reproduce

```bash
git clone https://github.com/reeleehq/braidio && cd braidio
git checkout c9f20fd93f689cd22f40b77936d8136098d6bcb4
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


