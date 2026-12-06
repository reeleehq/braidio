"""Constants the MCP tools and the genre ops both enforce: one definition each.

Dependency-free on purpose (no ``nw``, no ``fastmcp``), so both surfaces import it.
"""

#: The narration register a render voices with when the caller names none.
DEFAULT_DELIVERY = "narration"

#: The most one ``design_sound`` call may be allowed to spend, whatever the caller asks.
MAX_DESIGN_USD = 2.0

#: The most sounds per sentence a caller may ask ``design_sound`` for.
MAX_DESIGN_EVENTS = 12
