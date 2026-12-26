#!/usr/bin/env python3
"""Примеры из текста и регрессии сборки. Запуск из drakonhub: python3 tests/test_text.py"""

import sys
import unittest
from pathlib import Path

o_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(o_root / "scripts"))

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
