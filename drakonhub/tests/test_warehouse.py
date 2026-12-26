"""Regression for the prose-to-diagram example. Run from drakonhub/tests or via discovery."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


o_root = Path(__file__).resolve().parents[1]
o_example = o_root / "examples" / "warehouse"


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


if __name__ == "__main__":
    unittest.main()
