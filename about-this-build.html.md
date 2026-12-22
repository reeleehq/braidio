# About this build

This documentation was built on **2026-12-22 21:24 UTC** from commit 53055fd on branch main, for **braidio 0.0.168** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 53055fdef27d0fa477ab3b2a8195802ee3711f9d |
| Branch              | main                                     |
| Tags at this commit | 0.0.168                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 51172263843                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 7c70a1efec77a712cce2395c249e29433ede86bd (in the history of the built commit) |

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

Latest release: 0.0.168, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/braidio && cd braidio
git checkout 53055fdef27d0fa477ab3b2a8195802ee3711f9d
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
