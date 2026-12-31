"""Both public introductions must track the actual CLI and local guides."""
import pathlib
import re
import unittest
from glimmer_core.__main__ import COMMANDS
ROOT=pathlib.Path(__file__).resolve().parents[1]
class DocsCatalog(unittest.TestCase):
    def test_bilingual_command_coverage(self):
        for name in ("README.md","README.es.md"):
            text=(ROOT/name).read_text()
            for command in COMMANDS:
                with self.subTest(readme=name,command=command):self.assertIn("`"+command+"`",text)
    def test_local_links(self):
        for name in ("README.md","README.es.md","ECOSYSTEM-PORTABILITY.md"):
            text=(ROOT/name).read_text()
            for path in re.findall(r"\]\(([^):#]+\.(?:md|json))\)",text):
                with self.subTest(readme=name,path=path):self.assertTrue((ROOT/path).is_file())
if __name__=="__main__":unittest.main()
