# About this build

This documentation was built on **2026-12-22 05:15 UTC** from commit bd799e5 on branch main, for **braidio 0.0.166** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | bd799e5cccd6f45f429ccd387de6f45145c24b02 |
| Branch              | main                                     |
| Tags at this commit | 0.0.166                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 50978096018                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 530e646001422d879dd4117bb1e42fbaab779e97 (in the history of the built commit) |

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

Latest release: 0.0.166, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/braidio && cd braidio
git checkout bd799e5cccd6f45f429ccd387de6f45145c24b02
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
