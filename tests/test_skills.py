"""Offline checks using only synthetic data and Python's standard library."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
CHECK = SKILLS / "edit-sit-sbo" / "scripts" / "check_manuscript.py"


class SkillsTest(unittest.TestCase):
    def test_catalog_and_links(self):
        catalog = (ROOT / "README.md").read_text(encoding="utf-8")
        for folder in SKILLS.iterdir():
            if folder.is_dir():
                instructions = (folder / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("name: " + folder.name + "\n", instructions)
                self.assertIn("(skills/" + folder.name + "/)", catalog)
        for path in ROOT.rglob("*.md"):
            for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if not target.startswith(("http:", "https:", "#")):
                    self.assertTrue((path.parent / target).exists(), target)

    def audit(self, path):
        original = path.read_bytes()
        result = subprocess.check_output([sys.executable, "-X", "utf8", str(CHECK), str(path)])
        self.assertEqual(path.read_bytes(), original)
        return json.loads(result)

    def test_synthetic_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.txt"
            path.write_text("\n".join([
                "Мета. Зіставити два підходи.", "Методи дослідження. Порівняння.",
                "Вступ", "Мета статті. Зіставити два підходи.",
                "Виклад основного матеріалу дослідження",
                "Умовний приклад [1–2]. Див. табл. 1.",
                "A = 1. (1)", "B = 2. (3)", "Таблиця 1 – Дані", "Висновки",
                "Список бібліографічних посилань", "1. Приклад А.", "2. Приклад Б.",
                "References", "1. Example A.", "2. Example B.",
            ]), encoding="utf-8")
            report = self.audit(path)
            self.assertTrue(report["purpose_equal"])
            self.assertEqual(report["equations"]["missing"], [2])
            self.assertEqual(report["tables"]["no_caption"], [])
            self.assertEqual(report["bibliography"]["cited"], [1, 2])
            self.assertEqual(report["bibliography"]["not_cited"], [])

    def test_synthetic_word_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.docx"
            ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            with ZipFile(path, "w") as doc:
                doc.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>'
                             '<w:p><w:r><w:t>A = 1. (1)</w:t></w:r></w:p>'
                             '<w:p><w:r><w:t>B = 2. (1)</w:t></w:r></w:p>'
                             '<w:sectPr><w:cols w:num="2"/></w:sectPr></w:body></w:document>')
            report = self.audit(path)
            self.assertEqual(report["equations"]["duplicates"], [1])
            self.assertEqual(report["word"]["columns"], [2])


if __name__ == "__main__":
    unittest.main()
