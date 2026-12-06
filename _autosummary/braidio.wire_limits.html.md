# braidio.wire_limits

Constants the MCP tools and the genre ops both enforce: one definition each.

Dependency-free on purpose (no `nw`, no `fastmcp`), so both surfaces import it.

### Module Attributes

| [`DEFAULT_DELIVERY`](#braidio.wire_limits.DEFAULT_DELIVERY)   | The narration register a render voices with when the caller names none.             |
|---------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`MAX_DESIGN_USD`](#braidio.wire_limits.MAX_DESIGN_USD)     | The most one `design_sound` call may be allowed to spend, whatever the caller asks. |
| [`MAX_DESIGN_EVENTS`](#braidio.wire_limits.MAX_DESIGN_EVENTS)  | The most sounds per sentence a caller may ask `design_sound` for.                   |

### braidio.wire_limits.DEFAULT_DELIVERY *= 'narration'*

The narration register a render voices with when the caller names none.

### braidio.wire_limits.MAX_DESIGN_EVENTS *= 12*

The most sounds per sentence a caller may ask `design_sound` for.

### braidio.wire_limits.MAX_DESIGN_USD *= 2.0*

The most one `design_sound` call may be allowed to spend, whatever the caller asks.
