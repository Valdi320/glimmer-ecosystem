"""Regression gate for the actual copy/paste JSON examples."""
import json
import pathlib
import re
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
def samples(name):
    text=(ROOT/name).read_text(encoding="utf-8")
    return [json.loads(x) for x in re.findall(r"printf '%s\\n' '([^'\n]+)'",text)]

class DocsExamples(unittest.TestCase):
    def test_exact_json_payloads_and_newlines(self):
        for name,count in (("QA.md",2),("GUIDED-CODE.md",2),("COMPILED-LANGUAGES.md",2)):
            rows=samples(name)
            self.assertEqual(len(rows),count)
            for row in rows:
                for case in row.get("cases",[]):
                    for key in ("stdin","expected_stdout"):
                        self.assertNotIn("\\n",case[key])
                        if case[key]:self.assertTrue(case[key].endswith("\n"))
    def test_actual_examples(self):
        python=samples("QA.md")[0]
        self.assertEqual(python["cases"],[{"stdin":"3\n","expected_stdout":"6\n"}])
        c,rust=samples("COMPILED-LANGUAGES.md")
        self.assertIn('puts("fictional")',c["source"])
        self.assertIn('println!("fictional")',rust["source"])
        self.assertEqual(samples("GUIDED-CODE.md")[1]["cases"][1],{"stdin":"5\n","expected_stdout":"10\n"})
