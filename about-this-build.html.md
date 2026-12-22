# About this build

This documentation was built on **2026-12-22 03:29 UTC** from commit 3594c08 on branch main, for **braidio 0.0.163** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.163) is behind the latest release on PyPI (0.0.164): `pip install braidio` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3594c08c326867d290d3e4c9973829e2cad208a6 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 50962527963                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 3594c08c326867d290d3e4c9973829e2cad208a6 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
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

Latest release: 0.0.164, newer than the documented version (0.0.163).

## Reproduce

```bash
git clone https://github.com/reeleehq/braidio && cd braidio
git checkout 3594c08c326867d290d3e4c9973829e2cad208a6
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
