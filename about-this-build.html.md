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
