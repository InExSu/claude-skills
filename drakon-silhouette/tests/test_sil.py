#!/usr/bin/env python3
"""Regression tests for the fast silhouette compiler. Standard library only.

Run from the skill folder:
    python3 tests/test_sil.py
"""

import contextlib
import glob
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from drakon_format import check_drakon, diagram_to_dsl  # noqa: E402
from sil_compile import SilError, compile_sil, parse_sil  # noqa: E402

FIXTURES_DIR = os.path.join(ROOT, "tests", "fixtures")
TEMPLATES_DIR = os.path.join(ROOT, "templates")


def load_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class SilTest(unittest.TestCase):
    def test_templates_compile_and_read(self):
        for path in sorted(glob.glob(os.path.join(TEMPLATES_DIR, "*.sil"))):
            with self.subTest(fixture=os.path.basename(path)):
                title, states = parse_sil(load_text(path))
                doc = compile_sil(title, states)
                errors, remarks = check_drakon(doc, path)
                self.assertEqual([], errors, path)
                self.assertEqual([], remarks, path)
                text = diagram_to_dsl(doc)
                self.assertIn("@ ", text)
                self.assertIn("КОНЕЦ", text)

    def test_diamond_fixture_is_canonical(self):
        path = os.path.join(FIXTURES_DIR, "diamond.sil")
        title, states = parse_sil(load_text(path))
        doc = compile_sil(title, states)
        errors, _ = check_drakon(doc, path)
        self.assertEqual([], errors)
        # diamond: S1 -> {S2,S3}, S2 -> {S4,S5}, S3 -> S2, {S4,S5} -> S6
        branches = [v for v in doc["items"].values() if v.get("type") == "branch"]
        self.assertEqual(7, len(branches))  # 6 states + terminal
        self.assertEqual(list(range(7)), sorted(v["branchId"] for v in branches))

    def test_backward_edge_is_rejected(self):
        """Обратный -> между ветками ломает раскладку — отвергаем."""
        path = os.path.join(FIXTURES_DIR, "cycle.sil")
        title, states = parse_sil(load_text(path))
        with self.assertRaises(SilError) as ctx:
            compile_sil(title, states)
        self.assertIn("используй `loop`", str(ctx.exception))

    def test_loop_compiles_to_drakon(self):
        """Цикл в .sil компилируется и проходит структурную проверку."""
        source = """# Тест
@ Start Старт
  оператор
  loop Бой
    шаг
    ? Ещё?
      да:
      нет:
  ? Погиб?
    да -> Поражение
    нет:
@ Поражение Конец
  экран поражения
"""
        title, states = parse_sil(source)
        doc = compile_sil(title, states)
        errors, remarks = check_drakon(doc, "loop-test")
        self.assertEqual([], errors)
        self.assertEqual([], remarks)
        kinds = [v.get("type") for v in doc["items"].values()]
        self.assertIn("loopbegin", kinds)
        self.assertIn("loopend", kinds)

    def test_unreachable_state_is_rejected(self):
        path = os.path.join(FIXTURES_DIR, "unreachable.sil")
        title, states = parse_sil(load_text(path))
        with self.assertRaises(SilError) as ctx:
            compile_sil(title, states)
        self.assertIn("недостижимые", str(ctx.exception))

    def test_statements_after_branched_question_are_rejected(self):
        source = """# Тест
@ S1 Старт
  ? Вопрос?
    да -> S2
    нет -> S3
  Недостижимый оператор
@ S2 Второй
  Действие
@ S3 Третий
  Готово
"""
        title, states = parse_sil(source)
        with self.assertRaises(SilError) as ctx:
            compile_sil(title, states)
        self.assertIn("недостижимы", str(ctx.exception))

    def test_end_alias_is_supported(self):
        source = """# Тест
@ S1 Старт
  -> END
"""
        title, states = parse_sil(source)
        doc = compile_sil(title, states)
        errors, remarks = check_drakon(doc, "end-alias")
        self.assertEqual([], errors)
        self.assertEqual([], remarks)


if __name__ == "__main__":
    unittest.main(verbosity=2)
