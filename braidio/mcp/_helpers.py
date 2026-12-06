"""The MCP tools' JSON helpers: re-exported from :mod:`braidio.jsonio`, their home.

They moved so :mod:`braidio.genre_ops` can use them without importing this package
(whose ``__init__`` pulls in ``fastmcp``).
"""

from braidio.jsonio import script_from_json, script_to_json, source_from_json, to_json

__all__ = ["to_json", "script_from_json", "script_to_json", "source_from_json"]
