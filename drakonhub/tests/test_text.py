#!/usr/bin/env python3
"""Примеры из текста и регрессии сборки. Запуск из drakonhub: python3 tests/test_text.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

o_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(o_root / "scripts"))

from drakon_contract import s_paths_validate
from drakon_format import build_diagram, check_drakon, diagram_to_dsl, parse_dsl


def o_diagram_create(s_source):
    return build_diagram(parse_dsl(s_source))


class TextTest(unittest.TestCase):
    def test_output_is_an_operation(self):
        s_source = "# Диалог\n  << Принять запрос\n  >> Отправить ответ"
        o_items = o_diagram_create(s_source)["items"]
        o_input = next(o for o in o_items.values() if o["type"] == "simpleinput")
        self.assertEqual("simpleoutput", o_items[o_input["one"]]["type"])

    def test_three_phases_follow_the_text_on_both_paths(self):
        s_source = """# Заказ
@ Приём
  Принять заявку
@ Проверка
  ? Есть запас?
    да:
      Собрать заказ
    нет:
      Записать отказ
@ Итог
  Уведомить клиента"""
        o_doc = o_diagram_create(s_source)
        o_items = o_doc["items"]
        o_phases = {o["branchId"]: o for o in o_items.values() if o["type"] == "branch"}
        self.assertEqual("Приём", o_phases[0]["content"])
        self.assertEqual(o_phases[1], o_items[o_items[o_phases[0]["one"]]["one"]])
        o_question = o_items[o_phases[1]["one"]]
        for s_exit in ("one", "two"):
            self.assertEqual(o_phases[2], o_items[o_items[o_question[s_exit]]["one"]])
        self.assertEqual(s_source, diagram_to_dsl(o_doc))

    def test_inner_loop_does_not_end_outer_body(self):
        s_source = """# Сборка
  ~ Для каждой коробки
    ~ Для каждого товара
      Уложить товар
    Закрыть коробку
  Отправить груз"""
        self.assertEqual(s_source, diagram_to_dsl(o_diagram_create(s_source)))

    def test_default_case_needs_no_trailing_whitespace(self):
        s_source = "# Доставка\n  $ Зона\n    = Центр\n      Вызвать курьера\n    =\n      Вызвать такси"
        self.assertEqual(s_source, diagram_to_dsl(o_diagram_create(s_source)))


class GraphTest(unittest.TestCase):
    def test_invalid_edges_and_types(self):
        for s_kind, s_field, m_bad in (
                ("case", "two", "missing"), ("case", "two", []),
                ("action", "type", {}), ("action", "two", "1"),
                ("question", "flag1", "0"), ("question", "flag1", True),
                ("question", "content", " "), ("loopbegin", "type", "action"),
                ("loopend", "type", "action"), ("end", "one", "1")):
            with self.subTest(s_kind=s_kind, s_field=s_field, m_bad=m_bad):
                o_doc = o_diagram_create("""# Обход
  ~ Для каждой записи
    ? Запись готова?
      да:
        $ Тип
          = А
            Проверить
          =
            Отложить
      нет:
        Пропустить
  Сохранить""")
                o_node = next(o for o in o_doc["items"].values() if o["type"] == s_kind)
                o_node[s_field] = m_bad
                self.assertTrue(check_drakon(o_doc)[0])

    def test_break_must_target_immediate_continuation(self):
        o_doc = o_diagram_create("""# Проверка
  ~ Для каждой записи
    ? Запись готова?
      да:
        Печать
      нет:
  Завершить
  Проверить итог""")
        o_items = o_doc["items"]
        o_question = next(o for o in o_items.values() if o["type"] == "question")
        o_question["two"] = o_items[o_question["two"]]["one"]
        self.assertEqual([], check_drakon(o_doc)[0])  # break в нативном файле
        o_question["two"] = o_items[o_question["two"]]["one"]
        self.assertTrue(check_drakon(o_doc)[0])

    def test_malformed_target_returns_errors(self):
        o_doc = o_diagram_create("# Печать\n  Отправить\n    % 5 минут")
        o_items = o_doc["items"]
        s_side = next(o["side"] for o in o_items.values() if "side" in o)
        o_items[s_side] = []
        self.assertTrue(check_drakon(o_doc)[0])


class BuildTest(unittest.TestCase):
    def setUp(self):
        o_dir = tempfile.TemporaryDirectory()
        self.addCleanup(o_dir.cleanup)
        self.o_dir = Path(o_dir.name)
        self.o_src = self.o_dir / "input.dsl"
        self.o_dest = self.o_dir / "result.drakon"

    def o_run(self, s_source, *a_flags, i_code=0):
        self.o_src.write_text(s_source, encoding="utf-8")
        o_proc = subprocess.run(
            [sys.executable, str(o_root / "scripts/drakon_build.py"),
             str(self.o_src), str(self.o_dest), "--json", *a_flags],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(i_code, o_proc.returncode, o_proc.stderr + o_proc.stdout)
        return json.loads(o_proc.stdout)

    def test_rejects_ambiguous_dsl_and_preserves_file(self):
        self.o_dest.write_bytes(b"previous")
        for s_bad in (
            "", "  ? Готово?\n    да:\n      Выдать", "  ? Готово?\n    да:\n    нет:",
            "  ? Готово?\n    да:\n      Выдать\n    да:\n      Удалить\n    нет:",
            "  $ Канал\n    = Почта\n      Выдать", "  ~ Для каждой записи",
            "  $ Канал\n    = Почта\n      Выдать\n    = Почта\n      Отменить",
            "  $ Канал\n    =\n      Выдать\n    = Почта\n      Отменить",
            "  !par Два дела\n    ветка:\n    ветка:\n      Ответить",
            "  !timre 3 секунды", "  ^", "  !ctrl Начать\n  Действие",
            "  Завершить\n  > Затерянный комментарий", "  Принять. ", "Отправить",
            "  Если готово, отправить", "  Отправить?", "  ```dsl", "  > Только примечание",
            "  ? А и Б?\n    да:\n      Отправить\n    нет:\n      Отложить",
        ):
            with self.subTest(s_bad=s_bad):
                o_report = self.o_run("# Проверка\n" + s_bad, i_code=1)
                self.assertFalse(o_report["b_Ok"])
                self.assertIn("строка", o_report["o_Error"]["s_Message"])
                self.assertEqual(b"previous", self.o_dest.read_bytes())
                self.assertEqual([self.o_src, self.o_dest], sorted(self.o_dir.iterdir()))

    def test_build_templates_and_fixtures(self):
        for o_file in sorted((o_root / "templates").glob("*.dsl")) + sorted(
                (o_root / "tests/fixtures").glob("*.dsl")):
            with self.subTest(s_file=o_file.name):
                s_source = o_file.read_text(encoding="utf-8")
                o_report = self.o_run(s_source)
                self.assertTrue(o_report["b_Ok"])
                self.assertEqual("skipped", o_report["s_Engine"])
                self.assertEqual(s_source.rstrip("\n"), o_report["s_Readback"])
                o_doc = json.loads(self.o_dest.read_text(encoding="utf-8"))
                self.assertEqual([], check_drakon(o_doc)[0])

    def test_order_contract_rejects_swapped_outcomes(self):
        o_order = o_root / "templates/order.dsl"
        s_source = o_order.read_text(encoding="utf-8")
        a_flags = ["--expect", str(o_order.with_suffix(".paths.json"))]
        self.o_run(s_source, *a_flags)
        o_bytes = self.o_dest.read_bytes()
        s_mutant = s_source.replace("Собрать заказ", "Отказать").replace(
            "Сообщить об отсутствии", "Собрать заказ").replace("Отказать", "Сообщить об отсутствии")
        self.assertNotEqual(s_source, s_mutant)
        self.assertEqual([], check_drakon(o_diagram_create(s_mutant))[0])
        o_report = self.o_run(s_mutant, *a_flags, i_code=1)
        self.assertEqual("PATH", o_report["o_Error"]["s_Code"])
        self.assertEqual(o_bytes, self.o_dest.read_bytes())

    def test_engine_required_cannot_silently_fall_back(self):
        self.o_dest.write_bytes(b"old")
        with patch.dict(os.environ, {"CHROME_BIN": str(self.o_dir / "absent")}):
            o_report = self.o_run("# Отчёт\n  Отправить отчёт", "--engine", i_code=1)
        self.assertEqual("failed", o_report["s_Engine"])
        self.assertEqual("ENGINE", o_report["o_Error"]["s_Code"])
        self.assertEqual(b"old", self.o_dest.read_bytes())
        self.assertEqual([self.o_src, self.o_dest], sorted(self.o_dir.iterdir()))

    def test_select_default_and_missing_path(self):
        o_src = o_root / "templates/routing.dsl"
        s_dsl = o_src.read_text(encoding="utf-8")
        o_paths = o_src.with_suffix(".paths.json")
        self.o_run(s_dsl, "--expect", str(o_paths))
        a_paths = json.loads(o_paths.read_text(encoding="utf-8"))
        s_error = s_paths_validate(o_diagram_create(s_dsl), a_paths[:-1])
        self.assertIn("нет маршрута", s_error)

    def test_negative_polarity_follows_flag(self):
        o_paths = o_root / "templates/order.paths.json"
        a_paths = json.loads(o_paths.read_text(encoding="utf-8"))
        o_doc = o_diagram_create((o_root / "templates/order.dsl").read_text(encoding="utf-8"))
        o_question = next(o for o in o_doc["items"].values() if o["type"] == "question")
        o_question["flag1"] = 0
        self.assertIn("Собрать заказ", s_paths_validate(o_doc, a_paths))
        o_question["one"], o_question["two"] = o_question["two"], o_question["one"]
        self.assertEqual("", s_paths_validate(o_doc, a_paths))

    def test_packing_contract_detects_wrong_loop_scope(self):
        a_paths = [["~ Для каждой коробки", "~ Для каждого товара в коробке",
                    "Уложить товар", "~", "Закрыть коробку", "~", "Отправить груз"]]
        s_source = (o_root / "templates/packing.dsl").read_text(encoding="utf-8")
        self.assertEqual("", s_paths_validate(o_diagram_create(s_source), a_paths))
        s_mutant = s_source.replace("    Закрыть", "  Закрыть")
        self.assertIn("Закрыть коробку", s_paths_validate(o_diagram_create(s_mutant), a_paths))

    def test_incomplete_silhouette_has_no_shared_final_phase(self):
        s_source = """# Заказ
@ Решение
  ? Доступен?
    да:
      Собрать
    нет:
      @ Отказ
        Отменить"""
        o_report = self.o_run(s_source, i_code=1)
        self.assertIn("фаз", o_report["o_Error"]["s_Message"])
        self.assertFalse(self.o_dest.exists())

    def test_bad_indentation_names_first_different_line(self):
        o_report = self.o_run("# Заказ\nОтправить заказ", "--profile", i_code=1)
        self.assertEqual("FIDELITY", o_report["o_Error"]["s_Code"])
        self.assertIn("строка 2", o_report["o_Error"]["s_Message"])
        self.assertFalse(o_report["a_Profile"][-1]["b_Ok"])
        self.assertFalse(self.o_dest.exists())

    def test_rebuild_is_byte_stable(self):
        s_source = "# Заказ\n  << Принять заказ\n  >> Отправить итог"
        self.o_run(s_source)
        o_before = self.o_dest.read_bytes()
        self.o_run(s_source, "--profile")
        self.assertEqual(o_before, self.o_dest.read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
