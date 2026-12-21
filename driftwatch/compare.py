"""Compare a baseline dataset profile against a new one and flag drift."""

from __future__ import annotations

from dataclasses import dataclass

from .profile import DatasetProfile

SEVERITIES = ("info", "warning", "critical")


@dataclass(frozen=True)
class Thresholds:
    null_rate_delta: float = 0.10
    mean_shift_sigmas: float = 0.5
    distinct_ratio_delta: float = 0.25
    row_count_ratio: float = 0.5


@dataclass
class Finding:
    severity: str
    column: str | None
    check: str
    message: str

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "column": self.column,
            "check": self.check,
            "message": self.message,
        }


def compare(
    baseline: DatasetProfile,
    current: DatasetProfile,
    thresholds: Thresholds = Thresholds(),
) -> list[Finding]:
    findings: list[Finding] = []

    if baseline.row_count:
        ratio = current.row_count / baseline.row_count
        if ratio < 1 - thresholds.row_count_ratio or ratio > 1 + thresholds.row_count_ratio:
            findings.append(Finding(
                "warning", None, "row_count",
                f"row count changed from {baseline.row_count} to {current.row_count}",
            ))

    for name in baseline.columns:
        if name not in current.columns:
            findings.append(Finding(
                "critical", name, "missing_column",
                f"column {name!r} present in baseline is missing",
            ))
    for name in current.columns:
        if name not in baseline.columns:
            findings.append(Finding(
                "warning", name, "added_column",
                f"column {name!r} is new and not in the baseline",
            ))

    for name, base in baseline.columns.items():
        cur = current.columns.get(name)
        if cur is None:
            continue

        if base.kind != cur.kind and "empty" not in (base.kind, cur.kind):
            findings.append(Finding(
                "critical", name, "type_change",
                f"column {name!r} type changed from {base.kind} to {cur.kind}",
            ))
            continue

        null_delta = cur.null_rate - base.null_rate
        if abs(null_delta) >= thresholds.null_rate_delta:
            severity = "critical" if null_delta >= 2 * thresholds.null_rate_delta else "warning"
            findings.append(Finding(
                severity, name, "null_rate",
                f"column {name!r} null rate moved {base.null_rate:.1%} -> {cur.null_rate:.1%}",
            ))

        if base.kind == "numeric" and cur.kind == "numeric" and base.mean is not None:
            scale = base.stdev if base.stdev else (abs(base.mean) or 1.0)
            shift = abs(cur.mean - base.mean) / scale
            if shift >= thresholds.mean_shift_sigmas:
                severity = "critical" if shift >= 2 * thresholds.mean_shift_sigmas else "warning"
                findings.append(Finding(
                    severity, name, "mean_shift",
                    f"column {name!r} mean moved {base.mean:.4g} -> {cur.mean:.4g} "
                    f"({shift:.2f} baseline sigmas)",
                ))

        if base.kind == "string" and cur.kind == "string":
            base_values = {entry["value"] for entry in base.top_values}
            new_values = [e["value"] for e in cur.top_values if e["value"] not in base_values]
            # Only flag when the baseline looked categorical, not free text.
            if base.distinct <= 20 and new_values:
                findings.append(Finding(
                    "warning", name, "new_categories",
                    f"column {name!r} has values not in baseline top values: "
                    + ", ".join(sorted(new_values)),
                ))

        distinct_delta = abs(cur.distinct_ratio - base.distinct_ratio)
        if distinct_delta >= thresholds.distinct_ratio_delta:
            findings.append(Finding(
                "warning", name, "distinct_ratio",
                f"column {name!r} distinct ratio moved "
                f"{base.distinct_ratio:.2f} -> {cur.distinct_ratio:.2f}",
            ))

    findings.sort(key=lambda f: -SEVERITIES.index(f.severity))
    return findings


def worst_severity(findings: list[Finding]) -> str | None:
    if not findings:
        return None
    return max(findings, key=lambda f: SEVERITIES.index(f.severity)).severity


def render_text(findings: list[Finding]) -> str:
    if not findings:
        return "No drift detected."
    lines = [f"{len(findings)} drift finding(s):"]
    for finding in findings:
        lines.append(f"  [{finding.severity.upper()}] {finding.message}")
    return "\n".join(lines)
