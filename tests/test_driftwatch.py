import json
import tempfile
import unittest
from pathlib import Path

from driftwatch import compare, load_rows, profile_rows, worst_severity
from driftwatch.cli import main
from driftwatch.profile import infer_type, is_null, profile_column


def rows(**columns):
    names = list(columns)
    return [dict(zip(names, values)) for values in zip(*columns.values())]


class TestProfile(unittest.TestCase):
    def test_null_tokens(self):
        for value in [None, "", " NULL ", "n/a", float("nan")]:
            self.assertTrue(is_null(value), value)
        self.assertFalse(is_null("0"))

    def test_infer_types(self):
        self.assertEqual(infer_type(["1", "2.5", ""]), "numeric")
        self.assertEqual(infer_type(["true", "False"]), "boolean")
        self.assertEqual(infer_type(["a", "1"]), "string")
        self.assertEqual(infer_type(["", None]), "empty")

    def test_numeric_profile(self):
        col = profile_column("x", ["10", "20", "30", ""])
        self.assertEqual(col.kind, "numeric")
        self.assertEqual(col.nulls, 1)
        self.assertAlmostEqual(col.mean, 20.0)
        self.assertAlmostEqual(col.stdev, 10.0)
        self.assertEqual((col.minimum, col.maximum), (10.0, 30.0))

    def test_string_profile_top_values(self):
        col = profile_column("city", ["a", "b", "a", "a"])
        self.assertEqual(col.distinct, 2)
        self.assertEqual(col.top_values[0], {"value": "a", "count": 3})

    def test_profile_rows_unions_columns(self):
        profile = profile_rows([{"a": 1}, {"a": 2, "b": "x"}])
        self.assertEqual(profile.row_count, 2)
        self.assertEqual(profile.columns["b"].nulls, 1)


class TestLoadRows(unittest.TestCase):
    def _write(self, name, content):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_csv(self):
        path = self._write("d.csv", "a,b\n1,x\n2,y\n")
        self.assertEqual(load_rows(path), [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}])

    def test_jsonl_skips_blank_lines(self):
        path = self._write("d.jsonl", '{"a": 1}\n\n{"a": 2}\n')
        self.assertEqual(load_rows(path), [{"a": 1}, {"a": 2}])

    def test_jsonl_rejects_non_object(self):
        path = self._write("d.jsonl", "[1, 2]\n")
        with self.assertRaises(ValueError):
            load_rows(path)

    def test_json_array(self):
        path = self._write("d.json", json.dumps([{"a": 1}]))
        self.assertEqual(load_rows(path), [{"a": 1}])

    def test_unsupported_suffix(self):
        path = self._write("d.parquet", "nope")
        with self.assertRaises(ValueError):
            load_rows(path)


class TestCompare(unittest.TestCase):
    def setUp(self):
        self.baseline = profile_rows(rows(
            score=[str(n) for n in range(90, 110)],
            tier=["free", "pro"] * 10,
        ))

    def checks(self, findings):
        return {(f.check, f.severity) for f in findings}

    def test_identical_has_no_drift(self):
        self.assertEqual(compare(self.baseline, self.baseline), [])

    def test_missing_column_is_critical(self):
        current = profile_rows(rows(score=["100"] * 20))
        findings = compare(self.baseline, current)
        self.assertIn(("missing_column", "critical"), self.checks(findings))
        self.assertEqual(worst_severity(findings), "critical")

    def test_added_column_is_warning(self):
        current = profile_rows(rows(
            score=[str(n) for n in range(90, 110)],
            tier=["free", "pro"] * 10,
            extra=["x"] * 20,
        ))
        self.assertIn(("added_column", "warning"), self.checks(compare(self.baseline, current)))

    def test_type_change_is_critical(self):
        current = profile_rows(rows(score=["high"] * 20, tier=["free", "pro"] * 10))
        self.assertIn(("type_change", "critical"), self.checks(compare(self.baseline, current)))

    def test_null_rate_spike(self):
        current = profile_rows(rows(
            score=[str(n) for n in range(90, 100)] + [""] * 10,
            tier=["free", "pro"] * 10,
        ))
        self.assertIn(("null_rate", "critical"), self.checks(compare(self.baseline, current)))

    def test_mean_shift(self):
        current = profile_rows(rows(
            score=[str(n) for n in range(190, 210)],
            tier=["free", "pro"] * 10,
        ))
        self.assertIn(("mean_shift", "critical"), self.checks(compare(self.baseline, current)))

    def test_new_category(self):
        current = profile_rows(rows(
            score=[str(n) for n in range(90, 110)],
            tier=["free", "enterprise"] * 10,
        ))
        self.assertIn(("new_categories", "warning"), self.checks(compare(self.baseline, current)))

    def test_row_count_collapse(self):
        current = profile_rows(rows(score=["100"] * 4, tier=["free"] * 4))
        self.assertIn(("row_count", "warning"), self.checks(compare(self.baseline, current)))


class TestCli(unittest.TestCase):
    def _write(self, name, content):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_profile_command(self):
        path = self._write("d.csv", "a\n1\n2\n")
        self.assertEqual(main(["profile", path]), 0)

    def test_compare_exit_codes(self):
        base = self._write("base.csv", "a,b\n1,x\n2,y\n")
        same = self._write("same.csv", "a,b\n1,x\n2,y\n")
        broken = self._write("broken.csv", "a\n1\n2\n")
        self.assertEqual(main(["compare", base, same]), 0)
        self.assertEqual(main(["compare", base, broken]), 1)
        self.assertEqual(main(["compare", base, broken, "--fail-on", "critical"]), 1)

    def test_missing_file_exit_2(self):
        self.assertEqual(main(["profile", "/nonexistent/nope.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
