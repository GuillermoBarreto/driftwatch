"""driftwatch: catch dataset drift before it reaches a model or a report."""

from .compare import Finding, Thresholds, compare, render_text, worst_severity
from .profile import DatasetProfile, load_rows, profile_file, profile_rows

__version__ = "0.1.0"

__all__ = [
    "DatasetProfile",
    "Finding",
    "Thresholds",
    "compare",
    "load_rows",
    "profile_file",
    "profile_rows",
    "render_text",
    "worst_severity",
]
