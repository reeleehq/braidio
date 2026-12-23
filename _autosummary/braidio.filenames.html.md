# braidio.filenames

Names that become file names: the one rule for what a plain name is.

A script’s `id_slug`, a speaker’s role and a voice’s name all end up in the names
of the files a render writes. [`check_plain_name()`](#braidio.filenames.check_plain_name) refuses a name that is not a
single file name (for a name its author chose and can change); [`file_label()`](#braidio.filenames.file_label)
turns any text into one (for a label that only decorates a numbered file).

The rule is `nw.paths.check_path_segment`’s, which the project ids and render names
follow, plus a length and no control characters. It is stated again here because
braidio’s functional core runs without `nw`; `tests/test_plain_names.py` compares
the two.

### Module Attributes

| [`MAX_NAME_BYTES`](#braidio.filenames.MAX_NAME_BYTES)   | a file name holds 255, and a render adds the profile, the delivery and the part's number to it.   |
|-------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|

### Functions

| [`check_plain_name`](#braidio.filenames.check_plain_name)(value, \*[, what])   | `value`, refused unless it is a plain file name: some text, not `.` or `..`, with no `/`, `\`, `:` or control character, of at most [`MAX_NAME_BYTES`](#braidio.filenames.MAX_NAME_BYTES).   |
|----------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`file_label`](#braidio.filenames.file_label)(value)                     | `value` as a piece of a file name: every other run of characters is a `-`.                                                                                                                             |

### braidio.filenames.MAX_NAME_BYTES *= 150*

a file name holds 255, and a render adds
the profile, the delivery and the part’s number to it.

* **Type:**
  The longest plain name, in UTF-8 bytes

### braidio.filenames.check_plain_name(value, `*`, what='name')

`value`, refused unless it is a plain file name: some text, not `.` or
`..`, with no `/`, `\`, `:` or control character, of at most
[`MAX_NAME_BYTES`](#braidio.filenames.MAX_NAME_BYTES). Returned unchanged.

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
