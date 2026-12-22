"""Speak one narration beat with a person's recording instead of TTS (braidio#86, item 1).

A recording does not edit a render. It is an **authoring** decision, recorded
as one ``take-override/v1`` node per beat (identity: its ``beat_id``), and the
ordinary narration transform honours it: when a beat has an override made
against its current text, ``narration_render.tts`` plans a render keyed
``upload:<artifact_id>`` that derives from the override, and completes it from
the recording with no synthesis and no spend. So a re-weave with the same
script is how the recording reaches the mix, and every later member shifts by
the difference in length (``braidio.importing.NARRATION_REPLACEMENT_NOTE``
says why that is a re-weave and never an in-place edit).

Why a separate node rather than rewriting the beat's TTS render in place: a
render's ``cache_key`` names the audio it holds. An uploaded recording kept
under the beat's TTS key would be served by the render cache to *another*
beat with the same words, and an older TTS node with the same key could
displace it on a config round-trip. ``upload:<artifact_id>`` cannot equal any
computed key, the same bargain as the importer's
:data:`~braidio.importing.IMPORTED_CACHE_KEY_PREFIX`.

A beat has one override for the words it says; a trim adds one for the shorter text the
script will say next, and leaves the first where it was.

What keeps, and what drops, an override:

- **editing the beat's text drops it, by design.** The override records a
  digest of the words the person said; once the beat says something else the
  recording no longer speaks it, so the beat is synthesized again. Restoring
  the original text brings the recording back.
- **changing the voice or the weave-config keeps it.** The upload render's key
  depends on the recording alone, not on any synthesis setting.
- **moving the line to another script position drops it.** A beat's identity
  is its script position (``beat_id``), so the override stays with the
  position it was recorded for; the moved words are synthesized there, and
  the recording speaks again only if those words come back to that position.
- **whitespace does not matter.** The digest is of the normalized words, so
  re-flowing a line keeps its recording.
- :func:`restore_take` removes the override for the current words; the next
  re-weave synthesizes the beat again (a cache hit when its TTS render is still fresh).

The verbs:

- :func:`preview_take` — free, writes nothing (no node, no file): how long the
  recording is against the take the current mix plays, and which members of
  that mix it moves;
- :func:`replace_take` — validates the recording, copies it into the project
  by content (``data/takes/<artifact_id><suffix>``) and writes the beat's
  override;
- :func:`restore_take` — removes the one for the current words;
- :func:`~braidio.transforms.trim_take` (``_take_trim.py``) — cuts words out of the take
  the beat has, and records the result for the words that are left.

Scope: narration beats of a project braidio wove. A dialogue exchange is not
a narration beat, and an imported production's mix is not exactly the sum of
its takes (braidio#86, "two traps"), so a beat whose take was imported is
refused rather than silently re-woven.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Optional

from lacing import Annotation, Artifact

from braidio.bodies import TAKE_OVERRIDE_V1, TakeOverrideBodyV1
from braidio.transforms._common import (
    TIER_NARRATION_RENDER,
    TIER_NARRATIVE_BEAT,
    TIER_TAKE_OVERRIDE,
    annotation_parents,
    beat_id as _beat_id,
    file_url,
    node_ref,
)

#: Where an uploaded recording is kept, under the project root (beside
#: ``data/tts``). Files are named by content: ``<artifact_id><suffix>``.
TAKES_SUBDIR = ("data", "takes")
#: The ``was_generated_by`` of a take-override node and of its recording.
REPLACE_TAKE = "braidio:replace_take"
#: The ``was_generated_by`` of a trimmed take and of its override (``_take_trim.py``).
TRIM_TAKE = "braidio:trim_take"
#: Who a take-override is attributed to (what ingest's authored nodes say).
_ATTRIBUTED_TO = "agent:braidio"
#: Prefix of a narration render's ``cache_key`` when it is spoken by a
#: take-override. A computed key is a 64-hex digest, so this can never equal
#: one: no render cache can serve a person's recording to another beat, and
#: no synthesized take can stand in for the recording.
UPLOAD_CACHE_KEY_PREFIX = "upload:"


def text_digest(text: str) -> str:
    """The SHA-256 of a beat's words: what a take-override was recorded against.

    Whitespace is normalized first, so re-flowing a line (a trailing space, a
    line break) keeps its recording; changing a word drops it.

    >>> text_digest("hello  world ") == text_digest("hello world") != text_digest("hello.")
    True
    """
    words = " ".join(text.split())
    return hashlib.sha256(words.encode("utf-8")).hexdigest()


def upload_cache_key(artifact_id: str) -> str:
    """The ``cache_key`` of a narration render spoken by recording ``artifact_id``.

    >>> upload_cache_key("ab" * 32)[:12]
    'upload:ababa'
    """
    return f"{UPLOAD_CACHE_KEY_PREFIX}{artifact_id}"


def take_override_for(project, beat: Annotation) -> Optional[Annotation]:
    """The override that speaks narration ``beat`` now, or ``None``.

    The beat's override, if its ``text_digest`` matches the beat's **current**
    text; one recorded against other words is ignored (it no longer says what
    the beat says). Read by ``narration_render.tts`` at plan time.
    """
    overrides = _overrides_now(project, beat)
    if len(overrides) > 1:
        raise ValueError(
            f"expected at most one {TIER_TAKE_OVERRIDE!r} node for the words of beat "
            f"{beat.body.get('beat_id')!r}, found {len(overrides)}: an override "
            "is identified by its beat and the words it says — run restore_take on "
            "it, then replace_take again"
        )
    return overrides[0] if overrides else None


@dataclass(frozen=True)
class TakePreview:
    """What replacing one take would do, before anything is written.

    ``render_id`` is the take ``episode_id`` (the newest mix that plays this
    beat) plays now; ``shifted_member_ids`` are the members heard after it,
    each of which moves by ``delta_s``.
    """

    beat_id: str
    render_id: str
    old_duration_s: float
    new_duration_s: float
    episode_id: Optional[str] = None
    shifted_member_ids: tuple[str, ...] = ()

    @property
    def delta_s(self) -> float:
        """How much later everything after the take is heard (negative: earlier)."""
        return self.new_duration_s - self.old_duration_s


def preview_take(project, beat, recording) -> TakePreview:
    """What :func:`replace_take` would change for ``beat``. Free; writes nothing.

    ``beat`` is the narration beat's script position (``int``) or its
    ``beat_id`` string; ``recording`` is a local audio file. Refuses exactly
    what :func:`replace_take` refuses, and a beat no mix plays yet.
    """
    node = _narration_beat(project, beat)
    _refuse_imported(project, node)
    new_duration = _recording_duration(_existing(recording))
    episode, render = _heard_take(project, node)
    members = [str(m) for m in episode.body.get("ordered_member_ids") or ()]
    return TakePreview(
        beat_id=str(node.body["beat_id"]),
        render_id=str(render.id),
        old_duration_s=float(render.body.get("duration_s") or 0.0),
        new_duration_s=new_duration,
        episode_id=str(episode.id),
        shifted_member_ids=tuple(members[members.index(str(render.id)) + 1 :]),
    )


def replace_take(project, beat, recording) -> Annotation:
    """Have ``recording`` speak narration ``beat``; return its take-override node.

    The recording must be playable audio with a positive duration. It is
    copied into the project by content (``data/takes/<artifact_id><suffix>``),
    so the take does not depend on where it was uploaded from, and recorded
    against the beat's current text. An override the beat already has for these words is
    rewritten under the same id, and a trim still waiting that was cut from the take this
    one replaces goes with it; a recording made for other words stays. Nothing is heard
    until the project is re-woven: run ``weave_project`` again with the same
    script (:func:`preview_take` says what will move).
    """
    node = _narration_beat(project, beat)
    _refuse_imported(project, node)
    src = _existing(recording)
    duration = _recording_duration(src)
    artifact_id = Artifact.from_path(
        src,
        kind="audio",
        was_generated_by=REPLACE_TAKE,
        was_attributed_to=_ATTRIBUTED_TO,
    ).asset_id
    dst = _store_recording(project, src, artifact_id=artifact_id)
    beat_id = str(node.body["beat_id"])
    replaced = _overrides_now(project, node)
    old = {o.body["artifact_id"] for o in replaced} or _woven_artifacts(project, node)
    return _write_override(
        project,
        beat_id=beat_id,
        artifact_id=artifact_id,
        copy=dst,
        duration=duration,
        digest=text_digest(node.body.get("text", "") or ""),
        replacing=[
            *replaced,
            *(o for a in old - {artifact_id} for o in _trims_of(project, beat_id, a)),
        ],
        provenance=_content_provenance(
            artifact_id, generated_by=REPLACE_TAKE, activity="import"
        ),
    )


def _write_override(
    project,
    *,
    beat_id: str,
    artifact_id: str,
    copy: Path,
    duration: float,
    digest: str,
    replacing: list[Annotation],
    provenance,
) -> Annotation:
    """Record that recording ``copy`` speaks the words ``digest`` names for a beat.

    The overrides ``replacing`` go, the new one under the first's id; one that already
    says exactly this is returned as it is.
    """
    body = TakeOverrideBodyV1(
        beat_id=beat_id,
        artifact_id=artifact_id,
        url=file_url(copy),
        duration_s=duration,
        text_digest=digest,
    ).model_dump(mode="json")
    current = replacing
    if len(current) == 1 and current[0].body == body:
        return current[0]  # the same recording again: not rewritten, not re-dated
    ann = Annotation(
        id=current[0].id if current else uuid.uuid4(),
        tier=TIER_TAKE_OVERRIDE,
        reference=current[0].reference if current else node_ref(TIER_TAKE_OVERRIDE),
        body=body,
        body_schema_uri=TAKE_OVERRIDE_V1,
        provenance=provenance,
    )
    for old in current:
        project.graph.remove_annotation(old.id)
    project.graph.add_annotation(ann)
    return ann


def restore_take(
    project, beat, *, text: Optional[str] = None, every_wording: bool = False
) -> Optional[Annotation]:
    """Remove the take-override that speaks ``beat`` now; return it (``None``: it had none).

    That is the one made for the beat's current words. One made for others (the recording a
    :func:`~braidio.transforms.trim_take` was cut from, a trim still waiting) stays, and
    speaks when the script says its words. ``text=`` removes the one made
    for those words instead (a trim you no longer want), when there is one;
    ``every_wording=True`` removes them all, and returns the last.

    The next re-weave synthesizes the beat again — a cache hit, at no cost,
    while its earlier TTS render is still fresh. The recording's file stays
    in ``data/takes``: other overrides may name the same bytes.
    """
    if text is not None and every_wording:
        raise ValueError("text= names one wording and every_wording= all: give one")
    beat_id = _as_beat_id(beat)
    if every_wording:
        removed = _overrides_of(project, beat_id)
    elif text is not None:
        removed = _overrides_saying(project, beat_id, text_digest(text))
    else:
        removed = [
            o
            for b in _beats(project)
            if str(b.body.get("beat_id")) == beat_id
            for o in _overrides_now(project, b)
        ]
    for ann in removed:
        project.graph.remove_annotation(ann.id)
    return removed[-1] if removed else None


def _as_beat_id(beat) -> str:
    return _beat_id(beat) if isinstance(beat, int) else str(beat)


def _overrides_of(project, beat_id: str) -> list[Annotation]:
    return [a for a in _all_overrides(project) if str(a.body.get("beat_id")) == beat_id]


def _overrides_now(project, beat: Annotation) -> list[Annotation]:
    """The overrides of narration ``beat`` made for the words it says now."""
    digest = text_digest(beat.body.get("text", "") or "")
    return _overrides_saying(project, str(beat.body.get("beat_id")), digest)


def _overrides_saying(project, beat_id: str, digest: str) -> list[Annotation]:
    """The overrides of a beat made for the words ``digest`` names."""
    return [
        o
        for o in _overrides_of(project, beat_id)
        if o.body.get("text_digest") == digest
    ]


def _trims_of(project, beat_id: str, artifact_id: str) -> list[Annotation]:
    """A beat's overrides that were cut from the take ``artifact_id``, or from one that was."""
    overrides = _overrides_of(project, beat_id)
    found: list[Annotation] = []
    sources = {artifact_id}
    while sources:  # a trim made by braidio 0.0.166 names only the take right before it
        cut = [o for o in overrides if o not in found and sources & set(_cut_from(o))]
        found += cut
        sources = {o.body["artifact_id"] for o in cut}
    return found


def _cut_from(override: Annotation) -> list[str]:
    """The takes a trim was cut from, nearest first, back to the one that was whole.

    Each trim names them all, so it is known for a cut of a recording even when the trim
    between the two is gone. (One made by braidio 0.0.166, or cut from such a trim, may name
    fewer.) Empty for an override that is no trim.
    """
    if override.provenance.was_generated_by != TRIM_TAKE:
        return []
    return list(override.provenance.was_derived_from[1:])


def _woven_artifacts(project, beat: Annotation) -> set[str]:
    """The take that says ``beat``'s current words in the current mix, as an artifact id.

    Empty when there is no mix yet, or its take is out of date.
    """
    import nw

    in_mix = _take_in_mix(project, beat)
    if in_mix is None or in_mix[1].id not in nw.fresh_ids(project):
        return set()
    return {in_mix[1].body["artifact_id"]}


def _beats(project) -> list[Annotation]:
    import nw

    return nw.annotations_at_tier(project.root, TIER_NARRATIVE_BEAT)


def _narration_beat(project, beat) -> Annotation:
    """The ``narrative-beat`` node of ``beat``; ``ValueError`` names the ones there are."""
    wanted = _as_beat_id(beat)
    beats = _beats(project)
    hits = [a for a in beats if a.body.get("beat_id") == wanted]
    if not hits:
        known = sorted(a.body.get("beat_id", "?") for a in beats)
        raise ValueError(
            f"no narration beat {wanted!r} in this project "
            f"(narration beats: {', '.join(known) or 'none'})"
        )
    return hits[-1]


def _takes_of(project, beat: Annotation) -> list[Annotation]:
    """Every narration render derived from ``beat``, current or historical."""
    import nw

    return [
        a
        for a in nw.annotations_at_tier(project.root, TIER_NARRATION_RENDER)
        if beat.id in annotation_parents(a)
    ]


def _refuse_imported(project, beat: Annotation) -> None:
    """Refuse a beat whose take an imported production shipped (braidio#86, trap 1)."""
    from braidio.importing import IMPORTED_CACHE_KEY_PREFIX

    if any(
        str(t.body.get("cache_key", "")).startswith(IMPORTED_CACHE_KEY_PREFIX)
        for t in _takes_of(project, beat)
    ):
        raise ValueError(
            f"narration beat {beat.body.get('beat_id')!r} is a take of an imported "
            "production: its mix is not exactly the sum of its takes, so re-weaving "
            "it would change more than this line (braidio#86). Replacing an "
            "imported take is not supported yet."
        )


def _heard_take(project, beat: Annotation) -> tuple[Annotation, Annotation]:
    """``(episode, render)``: the current mix, and ``beat``'s take in it.

    The current mix is :meth:`braidio.Project.current_episode` (the one rule
    every "current" reader shares, braidio#169); the take is read from its
    ``ordered_member_ids``, never "the last render derived from the beat": a
    beat's history holds takes no current mix plays.
    """
    in_mix = _take_in_mix(project, beat)
    if in_mix is None:
        raise ValueError(
            f"narration beat {beat.body.get('beat_id')!r} is in no woven mix yet: "
            "weave the project first"
        )
    return in_mix


def _take_in_mix(project, beat: Annotation) -> Optional[tuple[Annotation, Annotation]]:
    """What :func:`_heard_take` returns, or ``None`` when no mix plays the beat."""
    episode = project.current_episode()
    takes = {str(t.id): t for t in _takes_of(project, beat)}
    for member in (episode.body.get("ordered_member_ids") or ()) if episode else ():
        if str(member) in takes:
            return episode, takes[str(member)]
    return None


_CURRENT = object()  # "find the current episode yourself"


def pending_takes(project, *, episode=_CURRENT) -> tuple[str, ...]:
    """The ``beat_id``s whose recording the current mix does not play yet.

    :func:`replace_take` writes an authoring node, so nothing reads stale until
    the next re-weave plans it: this is how a host knows a re-weave is due. A
    beat counts when its override applies (made against the beat's current
    words) and no take **of that beat** in the current mix is keyed by that
    recording. ``episode``: the current episode when the caller already has it
    (``None`` = there is none); with no override at all nothing is looked up.
    Raises ``ValueError`` (naming the way out) when a beat has two overrides.
    """
    import nw

    overrides = _all_overrides(project)
    if not overrides:
        return ()
    if episode is _CURRENT:
        episode = project.current_episode()
    members = (
        {str(m) for m in (episode.body.get("ordered_member_ids") or ())}
        if episode
        else set()
    )
    heard = {  # (beat, key): a take is heard as ITS beat's, never another's
        (parent, a.body.get("cache_key"))
        for a in nw.annotations_at_tier(project.root, TIER_NARRATION_RENDER)
        if str(a.id) in members
        for parent in annotation_parents(a)
    }
    beats = {
        str(b.body.get("beat_id")): b
        for b in nw.annotations_at_tier(project.root, TIER_NARRATIVE_BEAT)
    }
    pending = []
    for beat_id in sorted({str(o.body.get("beat_id")) for o in overrides}):
        beat = beats.get(beat_id)
        override = take_override_for(project, beat) if beat is not None else None
        if override is not None and (
            (beat.id, upload_cache_key(override.body["artifact_id"])) not in heard
        ):
            pending.append(beat_id)
    return tuple(pending)


@dataclass(frozen=True)
class CarriedPicks:
    """What survives a re-weave of the panel track, beat by beat (braidio#86).

    ``picks`` is the pick map to hand ``video_panels.plan`` over the NEW mix:
    ``{beat_id: [still_key, ...]}`` (pick mappings with ``with_reasons``) for the
    beats whose take is the same in both mixes. ``fresh`` lists the beats whose
    take changed (a recording replaced or restored): their old pictures were
    chosen against words spoken another way, so they are left out of ``picks``
    for a fresh choice instead of being kept silently. ``render_map`` is the
    old-to-new narration render id of every beat in both mixes, the evidence.
    """

    picks: dict
    fresh: tuple[str, ...]
    render_map: dict


def carry_forward_picks(
    project, old_episode, new_episode, *, with_reasons: bool = False
) -> CarriedPicks:
    """Carry the panel picks of ``old_episode`` over a re-weave to ``new_episode``.

    Each replace or restore gives a beat a different narration render, so the
    mix's members change for that beat only. The mapping is by beat (the take of
    the same beat in each mix, found through :func:`_takes_of`): a beat whose
    render is the same in both keeps its picks (:func:`picks_from_panels` over the
    old track); one whose render differs is ``fresh``. Plugs in between a
    re-weave and ``video_panels.plan``: ``plan(picks=carried.picks)``, then pick
    for ``carried.fresh``. Reads only; ``old_episode`` without a panel track
    carries nothing.

    Label cards are intervals on the mix rather than a beat's:
    :func:`carry_forward_cards` moves those.
    """
    import nw

    from braidio.transforms._common import graph_index
    from braidio.transforms._video_panels import panels_for_episode, picks_from_panels

    def take_ids(episode) -> dict[str, str]:
        members = {str(m) for m in (episode.body.get("ordered_member_ids") or ())}
        out: dict[str, str] = {}
        for a in nw.annotations_at_tier(project.root, TIER_NARRATION_RENDER):
            if str(a.id) in members:
                for parent in annotation_parents(a):
                    out[str(parent)] = str(a.id)
        return out

    beat_ids = {
        str(b.id): str(b.body.get("beat_id"))
        for b in nw.annotations_at_tier(project.root, TIER_NARRATIVE_BEAT)
    }
    old, new = take_ids(old_episode), take_ids(new_episode)
    render_map = {
        beat_ids[b]: {"old": old[b], "new": new[b]}
        for b in old
        if b in new and b in beat_ids
    }
    changed = {b for b, m in render_map.items() if m["old"] != m["new"]}
    panels = panels_for_episode(project, old_episode.id)
    carried = picks_from_panels(panels, graph_index(project), with_reasons=with_reasons)
    gone = {beat_ids[b] for b in old if b not in new and b in beat_ids}
    picks = {b: v for b, v in carried.items() if b not in changed and b not in gone}
    return CarriedPicks(
        picks=picks, fresh=tuple(sorted(changed & set(carried))), render_map=render_map
    )


@dataclass(frozen=True)
class CarriedCards:
    """Where the label cards of one mix belong on a re-woven one (braidio#86).

    ``cards`` is ``{card annotation id: (start_s, end_s)}`` on the NEW mix.
    ``fresh`` lists the cards that cannot be placed without looking: one starts or
    ends inside a take that was replaced (the words under it are spoken another
    way), or the two mixes do not play the same lines.
    """

    cards: dict
    fresh: tuple[str, ...]
    #: The mixes it was worked out between, and where each placed card sat then.
    old_episode_id: str = ""
    new_episode_id: str = ""
    was: Mapping = MappingProxyType({})


def carry_forward_cards(project, old_episode, new_episode) -> CarriedCards:
    """Move the label cards of ``old_episode`` onto ``new_episode``'s timeline.

    A card is pinned in seconds on the mix. Each end of it is re-pinned to what was
    playing there: the same offset from the start of the same member, so everything
    after a replaced take shifts with it. An end that sits on a member's boundary
    follows that boundary even when its take changed. Reads only: it says where
    each card goes; :func:`apply_carried_cards` moves them.

    Only a re-weave of the **same lines** is followed: as many members, each the
    same one or a narration take recorded or restored (:func:`replace_take`,
    :func:`restore_take`). A line added, removed or rewritten leaves every card
    ``fresh``: a beat is known by its position, so there is no telling which
    words a card was about.
    """
    import nw

    from braidio.transforms._common import TIER_LABEL_TRACK, graph_index
    from braidio.transforms._episode import member_spans

    index = {str(k): v for k, v in graph_index(project).items()}

    def recorded(member_id: str) -> bool:
        member = index.get(member_id)
        return member is not None and member.body.get("source") == "upload"

    # A re-weave rewrites a beat in place, so a take's parent shows today's words.
    # Its verifying trace keeps the beat as it read when the take was made.
    traces = {
        str(a.body.get("for_annotation_id")): a.body.get("upstream") or ()
        for a in index.values()
        if "verifying-trace/" in a.body_schema_uri
    }

    def line_of(member_id: str):
        member = index.get(member_id)
        beats = {
            str(p)
            for p in (annotation_parents(member) if member is not None else ())
            if getattr(index.get(str(p)), "tier", None) == TIER_NARRATIVE_BEAT
        }
        said = {
            (u.get("annotation_id"), u.get("value_digest"))
            for u in traces.get(member_id, ())
            if u.get("annotation_id") in beats
        }
        return said or None  # unknown: never taken to be the same line

    def same_line(a: str, b: str) -> bool:
        if a == b:
            return True
        return (
            (recorded(a) or recorded(b))
            and line_of(a) is not None
            and (line_of(a) == line_of(b))
        )

    old_ids = [str(m) for m in old_episode.body.get("ordered_member_ids") or ()]
    new_ids = [str(m) for m in new_episode.body.get("ordered_member_ids") or ()]
    same_lines = len(old_ids) == len(new_ids) and all(map(same_line, old_ids, new_ids))

    def sequential(episode) -> dict:
        return {
            m.position: (m.member_id, m.start_s, m.end_s)
            for m in member_spans(project, episode)
            if same_lines and m.start_s is not None and not m.concurrent
        }

    old, new = sequential(old_episode), sequential(new_episode)
    mix_end = float(new_episode.body.get("duration_s") or 0.0) or float("inf")
    cards, fresh, was = {}, [], {}
    for track in nw.annotations_at_tier(project.root, TIER_LABEL_TRACK):
        if not _pinned_to(track, old_episode):
            continue
        was[str(track.id)] = track.reference
        interval = track.reference.interval
        start = remap_time(interval.start.to_seconds(), old, new)
        end = remap_time(interval.end.to_seconds(), old, new, closing=True)
        if start is None or end is None or not start < end <= mix_end + 2e-3:
            fresh.append(str(track.id))
        else:
            cards[str(track.id)] = (start, end)
    return CarriedCards(
        cards=cards,
        fresh=tuple(sorted(fresh)),
        old_episode_id=str(old_episode.id),
        new_episode_id=str(new_episode.id),
        was=was,
    )


def _pinned_to(track, episode) -> bool:
    """Whether label card ``track`` is on ``episode``'s mix: by the audio it names
    (an authored card) or by derivation (an imported one)."""
    return track.reference.asset_id == episode.body.get("artifact_id") or str(
        episode.id
    ) in {str(p) for p in annotation_parents(track)}


def apply_carried_cards(project, carried: CarriedCards) -> int:
    """Move the cards :func:`carry_forward_cards` placed onto the new mix.

    Each keeps its id and words and is re-pinned: the new mix's audio, its interval
    there, and that episode in place of the old one in what it derives from. A
    finish cut over the old pinning reads out of date, as it should. Returns how
    many moved; a card changed or removed since ``carried`` was worked out is left
    alone, so applying twice moves nothing the second time.

    The ``fresh`` cards are **not** touched: they still name their old seconds,
    and a finish takes every label track, so re-place or remove them before the
    next one. Re-importing an imported production puts its cards back where the
    import had them.
    """
    import nw
    from lacing import MediaRef, RationalTime, TimeInterval

    from braidio.transforms._common import _RATE, TIER_LABEL_TRACK, graph_index

    index = {str(k): v for k, v in graph_index(project).items()}
    new_episode = index.get(carried.new_episode_id)
    if new_episode is None or not new_episode.body.get("artifact_id"):
        raise ValueError(
            f"episode {carried.new_episode_id!r} has no rendered mix to pin to"
        )
    moved = 0
    for track in nw.annotations_at_tier(project.root, TIER_LABEL_TRACK):
        card_id = str(track.id)
        span = carried.cards.get(card_id)
        if span is None or track.reference != carried.was.get(card_id):
            continue
        derived = [
            new_episode.id if str(parent) == carried.old_episode_id else parent
            for parent in track.provenance.was_derived_from
        ]
        updated = track.model_copy(
            update={
                "reference": MediaRef(
                    asset_id=str(new_episode.body["artifact_id"]),
                    interval=TimeInterval.from_seconds_lossy(*span, rate=_RATE),
                ),
                "provenance": track.provenance.model_copy(
                    update={
                        "was_derived_from": list(dict.fromkeys(derived)),
                        "was_generated_by": "braidio:carry-forward-cards",
                        "generated_at_time": RationalTime.now(),
                    }
                ),
            }
        )
        # The store keeps ids unique, so replacing is removing, then adding: put
        # the card back if the second half fails.
        if not project.graph.remove_annotation(track.id):
            continue
        try:
            project.graph.add_annotation(updated)
        except BaseException:
            project.graph.add_annotation(track)
            raise
        moved += 1
    return moved


def remap_time(
    t: float, old: dict, new: dict, *, closing: bool = False, slack_s: float = 2e-3
) -> float | None:
    """The instant of a re-woven mix that corresponds to ``t`` on the old one.

    ``old`` and ``new`` map a stable key to ``(take_id, start_s, end_s)``, the
    sequential members of each mix. ``t`` belongs to the last member that starts
    at or before it (strictly before, for the ``closing`` end of an interval, so
    a card ending where the next member begins stays with the one it covered).
    ``None`` when that member is gone, or ``t`` is inside it and its take changed.

    >>> old = {"a": ("a1", 0.0, 4.0), "b": ("b1", 4.0, 6.0)}
    >>> new = {"a": ("a2", 0.0, 7.0), "b": ("b1", 7.0, 9.0)}
    >>> remap_time(5.0, old, new), remap_time(4.0, old, new, closing=True)
    (8.0, 7.0)
    >>> remap_time(2.0, old, new) is None
    True
    """
    edge = -slack_s if closing else slack_s
    owners = [k for k, (_, start, _end) in old.items() if start < t + edge]
    key = max(owners, key=lambda k: old[k][1], default=None)
    if key is None or key not in new:
        return None
    take, start, end = old[key]
    new_take, new_start, new_end = new[key]
    if abs(t - start) <= slack_s:
        return new_start
    if t >= end - slack_s:  # its end, or the pause after it
        return round(new_end + max(t - end, 0.0), 3)
    if take != new_take:
        return None
    return round(new_start + (t - start), 3)


def _all_overrides(project) -> list[Annotation]:
    import nw

    return nw.annotations_at_tier(project.root, TIER_TAKE_OVERRIDE)


def _existing(recording) -> Path:
    path = Path(recording)
    if not path.is_file():
        raise FileNotFoundError(f"no recording at {path}")
    return path


def _recording_duration(path: Path) -> float:
    """The recording's length in seconds; ``ValueError`` unless it is playable audio.

    Never a best-effort ``0.0``: a take of no length would weave as silence
    where the line should be, and say nothing about why.
    """
    import braidio  # runtime attr access so tests can monkeypatch duration_s

    try:
        duration = float(braidio.duration_s(path))
    except (subprocess.CalledProcessError, KeyError, ValueError) as exc:
        raise ValueError(
            f"{path.name} is not a playable audio recording "
            "(ffprobe could not read its duration)"
        ) from exc
    if not duration > 0:  # also refuses NaN
        raise ValueError(f"{path.name} holds no audio (duration {duration} s)")
    return duration


def _store_recording(project, src: Path, *, artifact_id: str) -> Path:
    """Copy ``src`` into the project, named by its content; return the copy."""
    takes = Path(project.root).joinpath(*TAKES_SUBDIR)
    takes.mkdir(parents=True, exist_ok=True)
    dst = takes / f"{artifact_id}{src.suffix.lower()}"
    if not dst.exists():  # the name is the content: an existing copy is these bytes
        shutil.copyfile(src, dst)
    return dst


def _content_provenance(
    artifact_id: str, *others: str, generated_by: str, activity: str
):
    """The provenance of a node derived from a take's bytes alone (and ``others``')."""
    from lacing import Provenance, RationalTime

    return Provenance(
        was_generated_by=generated_by,
        was_attributed_to=_ATTRIBUTED_TO,
        was_derived_from=[artifact_id, *others],
        generated_at_time=RationalTime.now(),
        activity=activity,
    )
