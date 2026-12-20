# About this build

This documentation was built on **2026-12-20 16:26 UTC** from commit 4138a2b on branch main, for **braidio 0.0.162** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 4138a2b99c75f3f709a2902924f6fdf1dadfb82a |
| Branch              | main                                     |
| Tags at this commit | 0.0.162                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 50649298332                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 68a0f91987b1f7ce728e2bf9895dd0c8657ea2c5 (in the history of the built commit) |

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

Latest release: 0.0.162, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/reeleehq/braidio && cd braidio
git checkout 4138a2b99c75f3f709a2902924f6fdf1dadfb82a
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
