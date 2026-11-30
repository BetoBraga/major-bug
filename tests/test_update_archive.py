import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "update_archive.py"
DAY = "2026-11-26"


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copyfile(SCRIPT, self.root / SCRIPT.name)
        for language in ("en", "pt-br"):
            directory = self.directory(language)
            (directory / "issues").mkdir(parents=True)
            self.write_manifest(language, [{"date": DAY, "title": f"{language} <test>"}])
            (directory / "issues" / f"{DAY}.pdf").write_bytes(b"%PDF-1.4\nfixture")
            (directory / "index.html").write_text('<ul id="archive"></ul>\n', encoding="utf-8")

    def directory(self, language):
        return self.root / "docs" / language

    def write_manifest(self, language, entries):
        (self.directory(language) / "issues.json").write_text(json.dumps(entries), encoding="utf-8")

    def run_archive(self, *args):
        return subprocess.run([sys.executable, str(self.root / SCRIPT.name), *args],
                              capture_output=True, text=True, check=False)

    def pages(self):
        return [(self.directory(language) / "index.html").read_bytes()
                for language in ("en", "pt-br")]

    def test_check_rejects_stale_markup_without_writing(self):
        before = self.pages()
        result = self.run_archive("--check")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stale archive", result.stderr)
        self.assertEqual(self.pages(), before)
        generated = self.run_archive()
        self.assertEqual(generated.returncode, 0, generated.stderr)
        after = self.pages()
        self.assertIn(b"&lt;test&gt;", after[0])
        verified = self.run_archive("--check")
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertEqual(self.pages(), after)

    def test_unpaired_edition_leaves_both_pages_unchanged(self):
        self.write_manifest("pt-br", [])
        (self.directory("pt-br") / "issues" / f"{DAY}.pdf").unlink()
        before = self.pages()
        result = self.run_archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing from pt-br", result.stderr)
        self.assertEqual(self.pages(), before)

    def test_missing_pdf_leaves_both_pages_unchanged(self):
        (self.directory("pt-br") / "issues" / f"{DAY}.pdf").unlink()
        before = self.pages()
        result = self.run_archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"{DAY}.pdf", result.stderr)
        self.assertEqual(self.pages(), before)

    def test_file_with_wrong_signature_fails(self):
        (self.directory("pt-br") / "issues" / f"{DAY}.pdf").write_bytes(b"<html>not a PDF")
        result = self.run_archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PDF header", result.stderr)

    def test_orphan_pdf_fails(self):
        (self.directory("en") / "issues" / "2026-11-19.pdf").write_bytes(b"%PDF-1.4\nfixture")
        result = self.run_archive()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unlisted PDF", result.stderr)
