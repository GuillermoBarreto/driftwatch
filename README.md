# driftwatch

Profile a dataset and flag drift against a baseline — before a silent schema
change, a null-rate spike, or a shifted distribution reaches a model or a
report.

Pipelines break quietly. An upstream column gets renamed, a join starts
dropping half its rows, a score that used to sit near 90 now sits near 140.
Nothing throws. The output just gets worse. driftwatch is a small,
dependency-free check you can run between pipeline stages or in CI to catch
that class of breakage early.

## What it checks

- **Schema** — columns missing from, or added to, the baseline; column type
  changes (numeric → string, and so on)
- **Null rate** — per-column movement past a configurable threshold
- **Numeric drift** — mean shift measured in baseline standard deviations
- **Categorical drift** — new values appearing in low-cardinality columns
- **Shape** — row-count collapse or explosion, distinct-ratio swings

Findings carry a severity (`info` / `warning` / `critical`), and the CLI exit
code is designed for CI: `0` clean, `1` drift at or above `--fail-on`,
`2` usage or file error.

## Install

Requires Python 3.10+. No runtime dependencies.

```bash
git clone https://github.com/GuillermoBarreto/driftwatch.git
cd driftwatch
pip install .
```

Or run it without installing: `python -m driftwatch ...` from the repo root.

## Usage

Profile one dataset (CSV, JSON Lines, or a JSON array of objects):

```bash
driftwatch profile examples/baseline.csv
```

Compare a new dataset against a baseline:

```bash
$ driftwatch compare examples/baseline.csv examples/current.csv
3 drift finding(s):
  [CRITICAL] column 'score' null rate moved 0.0% -> 50.0%
  [CRITICAL] column 'score' mean moved 91.4 -> 140 (21.88 baseline sigmas)
  [WARNING] column 'tier' has values not in baseline top values: enterprise
```

Machine-readable output and tunable thresholds:

```bash
driftwatch compare baseline.jsonl today.jsonl --json --fail-on warning
driftwatch compare baseline.csv today.csv --null-rate-delta 0.05 --mean-shift-sigmas 0.25
```

As a library:

```python
from driftwatch import profile_file, compare, render_text

findings = compare(profile_file("baseline.csv"), profile_file("today.csv"))
print(render_text(findings))
```

## Roadmap

- Saved baseline profiles (`driftwatch snapshot`) so CI compares against a
  checked-in profile instead of the raw baseline file
- Distribution tests beyond mean shift: PSI and Kolmogorov–Smirnov for
  numeric columns, chi-square for categorical ones
- Parquet and TSV input
- Markdown report output for pull-request comments
- Per-column threshold overrides via a config file

## License

MIT — see [LICENSE](LICENSE).
