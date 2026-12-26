"""Regression for the prose-to-diagram example. Run from drakonhub/tests or via discovery."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


o_root = Path(__file__).resolve().parents[1]
o_example = o_root / "examples" / "warehouse"
sys.path.insert(0, str(o_root / "scripts"))
from drakon_model import o_json_load
from drakon_run import Interpreter


class WarehouseTest(unittest.TestCase):
    def test_published_diagram_matches_dsl_and_orders_contract(self):
        with tempfile.TemporaryDirectory() as s_dir:
            o_out = Path(s_dir) / "Orders.drakon"
            o_proc = subprocess.run(
                [sys.executable, str(o_root / "scripts" / "drakon_build.py"),
                 str(o_example / "Orders.dsl"), str(o_out), "--expect",
                 str(o_example / "Orders.paths.json"), "--json"],
                capture_output=True, text=True, timeout=15)
            self.assertEqual(0, o_proc.returncode, o_proc.stdout + o_proc.stderr)
            self.assertTrue(json.loads(o_proc.stdout)["b_Ok"])
            self.assertEqual((o_example / "Orders.drakon").read_text(encoding="utf-8"),
                             o_out.read_text(encoding="utf-8"))

    def test_all_order_pairs_cover_each_decision(self):
        o_machine = Interpreter(o_json_load(o_example / "Orders.drakon"),
                                o_json_load(o_example / "Orders.model.json"))
        o_report = o_machine.o_check()
        self.assertEqual("ok", o_report["status"], o_report.get("counterexample"))
        self.assertEqual(1 + 12 + 12 ** 2, o_report["runs"])
        self.assertEqual({"total": 14, "covered": 14, "missing": []}, o_report["coverage"])

    def test_retry_mutation_finds_replayable_fourth_request(self):
        o_doc = o_json_load(o_example / "Orders.drakon")
        o_doc["items"]["19"]["content"] = "Пока нет ответа и попыток меньше 4"
        o_machine = Interpreter(o_doc, o_json_load(o_example / "Orders.model.json"))
        o_report = o_machine.o_check()
        self.assertTrue(o_report["complete"])
        self.assertEqual(46, o_report["failures"])
        o_example_run = o_report["counterexample"]
        self.assertEqual("Не более трёх запросов на позицию", o_example_run["property"])
        self.assertEqual("21", o_example_run["node"])
        self.assertEqual({"orders": [[[1, None, None, None, 7]]]}, o_example_run["input"])
        self.assertEqual(["ask"] * 4, o_example_run["events"])
        self.assertEqual(o_example_run, o_machine.o_run(o_example_run["input"]))

    def test_warehouse_replay_and_negative_controls(self):
        with tempfile.TemporaryDirectory() as s_dir:
            o_out = Path(s_dir) / "Orders.html"
            o_proc = subprocess.run(
                [sys.executable, str(o_example / "verify_orders.py"), "--html", str(o_out)],
                capture_output=True, text=True, timeout=15)
            self.assertEqual(0, o_proc.returncode, o_proc.stdout + o_proc.stderr)
            self.assertIn("PASS Пустое утро · report", o_proc.stdout)
            self.assertIn("PASS Нулевой остаток — ответ · ask short release hold log report",
                          o_proc.stdout)
            self.assertIn("REJECT Fourth attempt", o_proc.stdout)
            self.assertIn("REJECT Inverted stock decision", o_proc.stdout)
            self.assertIn("REJECT Inverted payment decision", o_proc.stdout)
            s_page = o_out.read_text(encoding="utf-8")
            self.assertIn("data:image/svg+xml;base64,", s_page)
            self.assertIn("Нулевой остаток — ответ", s_page)
            self.assertNotIn("WALKTHROUGH_DATA", s_page)
            self.assertNotIn("@@SVG@@", s_page)


if __name__ == "__main__":
    unittest.main()
