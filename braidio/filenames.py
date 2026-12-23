"""Names that become file names: the one rule for what a plain name is.

A script's ``id_slug``, a speaker's role and a voice's name all end up in the names
of the files a render writes. :func:`check_plain_name` refuses a name that is not a
single file name (for a name its author chose and can change); :func:`file_label`
turns any text into one (for a label that only decorates a numbered file).

The rule is ``nw.paths.check_path_segment``'s, which the project ids and render names
follow, plus a length and no control characters. It is stated again here because
braidio's functional core runs without ``nw``; ``tests/test_plain_names.py`` compares
the two.
"""

from __future__ import annotations

import re

#: What a plain name may not hold: separators, ``:`` (a Windows drive), and control
#: characters.
_NOT_IN_A_NAME = re.compile(r"[/\\:\x00-\x1f\x7f]")

#: The longest plain name, in UTF-8 bytes: a file name holds 255, and a render adds
#: the profile, the delivery and the part's number to it.
MAX_NAME_BYTES = 150

_MAX_LABEL_BYTES = 40

_NOT_IN_A_LABEL = re.compile(r"[^\w-]+")


def check_plain_name(value: str, *, what: str = "name") -> str:
    """``value``, refused unless it is a plain file name: some text, not ``.`` or
    ``..``, with no ``/``, ``\\``, ``:`` or control character, of at most
    :data:`MAX_NAME_BYTES`. Returned unchanged.

    >>> check_plain_name("ep-01", what="id_slug")
    'ep-01'
    >>> check_plain_name("season 1/ep 1", what="id_slug")
    Traceback (most recent call last):
        ...
    ValueError: invalid id_slug: 'season 1/ep 1' is not a plain file name (no '/', '\\\\' or ':')
    """
    if (
        not isinstance(value, str)
        or value.strip() in ("", ".", "..")
        or _NOT_IN_A_NAME.search(value)
    ):
        raise ValueError(
            f"invalid {what}: {value!r} is not a plain file name (no '/', '\\\\' or ':')"
        )
    try:
        size = len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ValueError(f"invalid {what}: {value!r} is not text") from exc
    if size > MAX_NAME_BYTES:
        raise ValueError(f"invalid {what}: longer than {MAX_NAME_BYTES} bytes")
    return value


def file_label(value: str) -> str:
    """``value`` as a piece of a file name: every other run of characters is a ``-``.

    >>> file_label("Ana"), file_label("Host / Guest"), file_label("?")
    ('Ana', 'Host-Guest', 'x')
    """
    label = _NOT_IN_A_LABEL.sub("-", value).strip("-").encode("utf-8", "ignore")
    return label[:_MAX_LABEL_BYTES].decode("utf-8", "ignore") or "x"
