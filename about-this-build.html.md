# About this build

This documentation was built on **2026-12-22 05:44 UTC** from commit b824fe9 on branch main, for **braidio 0.0.166** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | b824fe966afe217d66adc32dda86238e950f1eca |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/reeleehq/braidio      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | reeleehq/braidio                                                              |
| Run          | 50982675487                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | b824fe966afe217d66adc32dda86238e950f1eca (in the history of the built commit) |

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
git checkout b824fe966afe217d66adc32dda86238e950f1eca
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
