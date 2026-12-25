import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from csv_quality.core import check_csv, valid_type, validate_schema

class QualityTests(unittest.TestCase):
    def check(self, text, schema):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            path.write_text(text, encoding="utf-8")
            return check_csv(path, schema)

    def test_required_type_and_unique(self):
        issues = self.check("id,age\na,12\na,no\n,3\n", {
            "id": {"required": True, "unique": True}, "age": {"type": "integer"}})
        self.assertEqual([x["code"] for x in issues], ["duplicate", "invalid_type", "required"])

    def test_missing_column_and_width(self):
        issues = self.check("id\na,b\n", {"age": {}})
        self.assertEqual([x["code"] for x in issues], ["missing_column", "row_width"])

    def test_duplicate_headers(self):
        with self.assertRaises(ValueError):
            self.check("id,id\na,b\n", {"id": {}})

    def test_dates_and_finite_numbers(self):
        self.assertTrue(valid_type("2024-02-29", "date"))
        for value in ["2023-02-29", "20240229"]:
            self.assertFalse(valid_type(value, "date"))
        for value in ["NaN", "Infinity", "oops"]:
            self.assertFalse(valid_type(value, "number"))

    def test_schema_validation(self):
        for schema in [[], {}, {"id": {"type": "unknown"}}, {"id": {"required": "yes"}}]:
            with self.assertRaises(ValueError):
                validate_schema(schema)

    def test_clean_data(self):
        self.assertEqual(self.check("id,note\n1,\"hello, world\"\n", {"id": {"type": "integer"}}), [])

    def test_markdown_clean_example(self):
        result = subprocess.run([sys.executable, "-m", "csv_quality", "--format", "markdown",
                                 "examples/people.csv", "examples/schema.json"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "**Status** Valid", "**Issues** 0", "", "| Row | Column | Code |", "| --- | --- | --- |",
        ])

    def test_report_formats_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "sample.csv"
            schema = Path(tmp) / "schema.json"
            column = "a\\|b\r\n*c*<tag>"
            schema.write_text(json.dumps({column: {"required": True}}), encoding="utf-8")
            data.write_text(f'"{column}",id\n,1\n2\n', encoding="utf-8")
            cmd = [sys.executable, "-m", "csv_quality", data, schema]
            default = subprocess.run(cmd, capture_output=True, text=True)
            explicit = subprocess.run(cmd + ["--format", "json"], capture_output=True, text=True)
            self.assertEqual(default.returncode, 1)
            self.assertEqual(explicit.returncode, 1)
            self.assertEqual(explicit.stdout, default.stdout)
            self.assertEqual(json.loads(default.stdout), {"valid": False, "issues": [
                {"row": 2, "column": column, "code": "required"},
                {"row": 3, "column": None, "code": "row_width"},
            ]})
            report = subprocess.run(cmd + ["--format", "markdown"], capture_output=True, text=True)
            self.assertEqual(report.returncode, 1)
            self.assertEqual(report.stdout.splitlines(), [
                "**Status** Invalid", "**Issues** 2", "", "| Row | Column | Code |",
                "| --- | --- | --- |", r"| 2 | a\\\|b<br>\*c\*\<tag\> | required |",
                "| 3 | — | row_width |",
            ])
            data.write_text("id,id\n", encoding="utf-8")
            for fmt in ["json", "markdown", "unknown"]:
                with self.subTest(fmt=fmt):
                    result = subprocess.run(cmd + ["--format", fmt], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("error:", result.stderr)

    def test_cli(self):
        result = subprocess.run([sys.executable, "-m", "csv_quality", "examples/people.csv",
                                 "examples/schema.json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
