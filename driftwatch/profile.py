"""Dataset loading and column profiling for driftwatch.

Standard library only. Supports CSV, JSON Lines, and JSON arrays of objects
-- the three shapes most ML/data pipelines hand around between stages.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

NULL_TOKENS = {"", "null", "none", "nan", "na", "n/a"}
BOOL_TOKENS = {"true", "false"}


def is_null(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip().lower() in NULL_TOKENS


def as_number(value):
    """Return value as a float, or None if it is not numeric."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
        return number if math.isfinite(number) else None
    return None


def infer_type(values) -> str:
    """Infer a coarse column type from its non-null values."""
    present = [v for v in values if not is_null(v)]
    if not present:
        return "empty"
    if all(isinstance(v, bool) or str(v).strip().lower() in BOOL_TOKENS for v in present):
        return "boolean"
    if all(as_number(v) is not None for v in present):
        return "numeric"
    return "string"


def load_rows(path) -> list[dict]:
    """Load rows from a .csv, .jsonl/.ndjson, or .json (array) file."""
    path = Path(path)
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8")
    if suffix == ".csv":
        return [dict(row) for row in csv.DictReader(text.splitlines())]
    if suffix in {".jsonl", ".ndjson"}:
        rows = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object per line")
            rows.append(row)
        return rows
    if suffix == ".json":
        data = json.loads(text)
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise ValueError(f"{path}: expected a JSON array of objects")
        return data
    raise ValueError(f"unsupported file type {suffix!r}; use .csv, .jsonl, or .json")


@dataclass
class ColumnProfile:
    name: str
    kind: str
    count: int
    nulls: int
    distinct: int
    mean: float | None = None
    stdev: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    top_values: list = field(default_factory=list)

    @property
    def null_rate(self) -> float:
        return self.nulls / self.count if self.count else 0.0

    @property
    def distinct_ratio(self) -> float:
        present = self.count - self.nulls
        return self.distinct / present if present else 0.0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "type": self.kind,
            "count": self.count,
            "nulls": self.nulls,
            "null_rate": round(self.null_rate, 6),
            "distinct": self.distinct,
            "distinct_ratio": round(self.distinct_ratio, 6),
            "mean": self.mean,
            "stdev": self.stdev,
            "min": self.minimum,
            "max": self.maximum,
            "top_values": self.top_values,
        }


@dataclass
class DatasetProfile:
    row_count: int
    columns: dict

    def to_dict(self) -> dict:
        return {
            "row_count": self.row_count,
            "columns": {name: col.to_dict() for name, col in self.columns.items()},
        }


def profile_column(name: str, values: list) -> ColumnProfile:
    kind = infer_type(values)
    present = [v for v in values if not is_null(v)]
    counter = Counter(str(v) for v in present)
    profile = ColumnProfile(
        name=name,
        kind=kind,
        count=len(values),
        nulls=len(values) - len(present),
        distinct=len(counter),
        top_values=[{"value": v, "count": c} for v, c in counter.most_common(5)],
    )
    if kind == "numeric" and present:
        numbers = [as_number(v) for v in present]
        profile.mean = sum(numbers) / len(numbers)
        profile.minimum = min(numbers)
        profile.maximum = max(numbers)
        if len(numbers) > 1:
            variance = sum((n - profile.mean) ** 2 for n in numbers) / (len(numbers) - 1)
            profile.stdev = math.sqrt(variance)
        else:
            profile.stdev = 0.0
    return profile


def profile_rows(rows: list[dict]) -> DatasetProfile:
    names: list[str] = []
    for row in rows:
        for key in row:
            if key not in names:
                names.append(key)
    columns = {
        name: profile_column(name, [row.get(name) for row in rows]) for name in names
    }
    return DatasetProfile(row_count=len(rows), columns=columns)


def profile_file(path) -> DatasetProfile:
    return profile_rows(load_rows(path))
