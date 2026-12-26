"""End-to-end checks using the two stock files in Downloads."""
import csv
import hashlib
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from stock import MODELS, stock_file

ROOT = Path(__file__).resolve().parent


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def cli(self, script, *options, success=True):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / script), *options],
            cwd=self.folder, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0 if success else 2, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_diagnostics(self):
        for script, marker in [
            ("debug_phf.py", "FORM / L6FF"),
            ("debug_phf2.py", "Decompressed size"),
            ("debug_phf3.py", "HEAD"),
            ("debug_phf4.py", "dinf"),
            ("debug_phf5.py", "Container header"),
            ("debug_phf6.py", "Decompressed size"),
            ("parse_phf.py", "Stock round trip passed"),
        ]:
            with self.subTest(script=script):
                text = self.cli(script, "--pod", "both").stdout
                self.assertEqual(text.count(marker), 2)
                for model in MODELS:
                    self.assertIn(model, text)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_inventory(self):
        result = self.cli("parse_phf2.py", "--pod", "both")
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        self.assertEqual(len(rows), 182)
        for model, (product, digest) in MODELS.items():
            matches = [row for row in rows if row["device"] == model]
            self.assertEqual(len({row["model"] for row in matches}), 91)
            self.assertTrue(all(row["product"] == product and row["stock_sha256"] == digest
                                and row["source"] == "2.62 reference catalog" for row in matches))
        report = self.folder / "report.csv"
        self.cli("build_custom.py", "--pod", "both", "--report", report)
        self.assertEqual(report.read_text(encoding="utf-8"), result.stdout)
        report.write_text("preserve me", encoding="utf-8")
        self.cli("build_custom.py", "--report", report, success=False)
        self.assertEqual(report.read_text(encoding="utf-8"), "preserve me")

    def test_bad_inputs_and_output(self):
        source = Path.home() / "Downloads" / stock_file("HD500X")
        image = source.read_bytes()
        labeled = self.folder / stock_file("HD Pro X")
        labeled.write_bytes(image)
        target = self.folder / "report.csv"
        self.cli("build_custom.py", "--pod", labeled, "--report", target, success=False)
        self.assertFalse(target.exists())
        renamed = self.folder / "copy of stock.phf"
        labeled.rename(renamed)
        self.assertIn("HD500X", self.cli("parse_phf.py", "--pod", renamed).stdout)
        renamed.write_bytes(image[:-1])
        self.cli("parse_phf.py", "--pod", renamed, success=False)
        self.cli("build_custom.py", "--pod-out", labeled, success=False)
        self.cli("build_custom.py", "--report", labeled, success=False)
        self.assertFalse(labeled.exists())
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), MODELS["HD500X"][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
