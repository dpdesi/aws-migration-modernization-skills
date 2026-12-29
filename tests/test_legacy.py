import json,subprocess,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
class LegacyRegression(unittest.TestCase):
    def test_original_seven_scripts_are_unchanged(self):
        for f in sorted((ROOT/"tests/golden").glob("*.json")):
            with self.subTest(f=f.name):
                case=json.loads(f.read_text())
                proc=subprocess.run([sys.executable,str(ROOT/case["script"])],input=json.dumps(case["input"]),
                                    text=True,capture_output=True,check=True)
                self.assertEqual(json.loads(proc.stdout),case["expected"])
