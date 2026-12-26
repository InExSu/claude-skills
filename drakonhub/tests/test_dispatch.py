"""Проверка вложенных линий и воспроизведение гонки. python3 -m unittest discover -s tests"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

o_root = Path(__file__).resolve().parents[1]
o_example = o_root / "examples" / "dispatch"
sys.path.insert(0, str(o_root / "scripts"))
from drakon_format import build_diagram, parse_dsl
from drakon_model import o_json_load
from drakon_run import Interpreter


class DispatchTest(unittest.TestCase):
    def test_all_schedules_and_race(self):
        o_doc = o_json_load(o_example / "Dispatch.drakon")
        s_source = (o_example / "Dispatch.dsl").read_text(encoding="utf-8")
        self.assertEqual(o_doc, build_diagram(parse_dsl(s_source)))
        o_model = o_json_load(o_example / "Dispatch.model.json")
        o_report = Interpreter(o_doc, o_model).o_check(i_max_runs=15000)
        self.assertEqual(("ok", 11704, 6, []), (o_report["status"], o_report["runs"],
                         o_report["coverage"]["covered"], o_report["coverage"]["missing"]))
        # Намеренно читаем результат другой линии раньше внешнего барьера.
        o_model["rules"]["Подвести итог проверки документов"]["set"]["docs"].append(
            ["eq", "$enough", True])
        o_bad = Interpreter(o_doc, o_model).o_check(i_max_runs=15000)
        self.assertTrue(o_bad["complete"])
        self.assertEqual((11704, 3078), (o_bad["runs"], o_bad["failures"]))
        o_replay = o_json_load(o_example / "Replay.json")
        o_ex = o_bad["counterexample"]
        self.assertEqual(o_replay, {s: o_ex[s] for s in ("input", "schedule")})
        with tempfile.TemporaryDirectory() as s_tmp:
            o_file = Path(s_tmp) / "race.json"
            o_file.write_text(json.dumps(o_model), encoding="utf-8")
            for o_path, i_code, s_result in [(o_example / "Dispatch.model.json", 0, "ship"),
                                              (o_file, 1, "hold")]:
                o_proc = subprocess.run([sys.executable, o_root / "scripts/drakon_run.py", "run",
                                         o_example / "Dispatch.drakon", o_path,
                                         o_example / "Replay.json", "--replay", "--json"],
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(i_code, o_proc.returncode, o_proc.stderr + o_proc.stdout)
                o_run = json.loads(o_proc.stdout)
                self.assertEqual(["pay", "address", "docs", "ask", "stock", s_result, "log"],
                                 o_run["events"])
                if i_code:
                    self.assertEqual(o_ex, o_run)


if __name__ == "__main__":
    unittest.main()
