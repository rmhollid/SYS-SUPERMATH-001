![Supermath: bounded search and auditable results](.github/branding/supermath.svg)

# Supermath

**Propose the next point to test in a large search space.** Supermath accepts a JSON request with a search space, objectives, constraints, and any observations. It returns a candidate and a record of why it was selected. It does not run the experiment or claim a global optimum.

**v0.5.8 · Review** | [Standard](spec/STD-SUPERMATH-001_v0.5.8.txt) · [Changes](CHANGELOG_v0.5.8.txt) · [Package CI](https://github.com/rmhollid/SYS-SUPERMATH-001/actions/workflows/package-ci.yml) · [MIT](LICENSE)

## Run an example

From a checkout of this repository, run:

```sh
python3 prg/cli/supermath_cli_v0.5.8.py scaled-search \
  --request fixtures/construction/scaled_search_request_v0.1.0.json
```

Only Python 3 and its standard library are needed for this example. The [fixture](fixtures/construction/scaled_search_request_v0.1.0.json) describes a grid of **100,001,100,001 points**. With no prior observations, the result proposes the center: `x = 0.0`, `y = 500000`. The program does not enumerate the entire grid or evaluate an objective in this run.

## Where to start

- **Run other operations:** [operator notes](read%20me.txt), including adaptive search, self-test, and newline-delimited JSON.
- **See how inputs are shaped:** [search fixtures](fixtures/construction/) and [schemas](schemas/).
- **Trace authority and implementation:** [dependency graph](indexes/DEPENDENCY_GRAPH_v0.5.8.json) and [package manifest](MANIFEST.sha256).

This repository contains the mathematical construction and search system. The separate Supermath ARM64 numerical backend is not included. The packaged standard declares STSF 7.8.23. A passing package check does not certify conformance with a newer STSF version.
