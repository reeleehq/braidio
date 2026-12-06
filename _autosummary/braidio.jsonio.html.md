# braidio.jsonio

JSON (de)serialization helpers for braidio’s wire surfaces (MCP tools, genre ops).

Fastmcp-free on purpose: `braidio.genre_ops` runs inside a host that never installs
the MCP extra. `braidio.mcp._helpers` re-exports this module for the tools.

MCP tools speak plain JSON, but braidio returns rich Python: frozen dataclasses,
`pathlib.Path`, `str`-enums, pydantic `lacing.Annotation`s, `UUID`s.
[`to_json()`](#braidio.jsonio.to_json) coerces any of those to a JSON-friendly structure (recursing into
dataclasses so nested `Path`/enum values are coerced too — which
`dataclasses.asdict` would not do), and [`script_from_json()`](#braidio.jsonio.script_from_json) /
[`source_from_json()`](#braidio.jsonio.source_from_json) build braidio’s frozen input types from a JSON envelope.

### Functions

| [`script_from_json`](#braidio.jsonio.script_from_json)(payload)   | Build a [`braidio.Script`](braidio.html.md#braidio.Script) from a JSON envelope.                                 |
|------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| [`script_to_json`](#braidio.jsonio.script_to_json)(script)      | The inverse of [`script_from_json()`](#braidio.jsonio.script_from_json): a Script as its JSON envelope.                           |
| [`source_from_json`](#braidio.jsonio.source_from_json)(payload)   | Build a [`braidio.TimedLineSegmentSource`](braidio.html.md#braidio.TimedLineSegmentSource) from JSON, or `None`. |
| [`to_json`](#braidio.jsonio.to_json)(obj)                | Recursively coerce a braidio return value into JSON-friendly data.                                                                           |

### braidio.jsonio.script_from_json(payload)

Build a [`braidio.Script`](braidio.html.md#braidio.Script) from a JSON envelope.

Each beat dispatches on a `"type"` discriminator: `"narration"` →
`Narration`, `"segment"` → `SegmentBeat`, `"dialogue"` →
`Dialogue` (its `turns` are normalized to a tuple of `(role, text)`
tuples), `"scene_break"` → `SceneBreak`. Extra keys per beat are
passed through to the dataclass, so an unknown key raises a clear
`TypeError` rather than being silently dropped.

### braidio.jsonio.script_to_json(script)

The inverse of [`script_from_json()`](#braidio.jsonio.script_from_json): a Script as its JSON envelope.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### braidio.jsonio.source_from_json(payload)

Build a [`braidio.TimedLineSegmentSource`](braidio.html.md#braidio.TimedLineSegmentSource) from JSON, or `None`.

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
