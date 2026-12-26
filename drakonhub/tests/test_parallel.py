"""Регрессии планировщика. python3 -m unittest discover -s tests"""

from pathlib import Path
import sys
import unittest

o_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(o_root / "scripts"))
from drakon_format import build_diagram, parse_dsl
from drakon_model import o_json_load
from drakon_run import Interpreter


def o_build(s_source):
    return build_diagram(parse_dsl("# Проверка\n" + s_source))


class ParallelTest(unittest.TestCase):
    def test_template_both_orders_single_continuation(self):
        o_doc = o_json_load(o_root / "templates/parallel-and-timer.drakon")
        o_report = Interpreter(o_doc).o_check(b_traces=True)
        self.assertEqual(2, o_report["runs"])
        self.assertEqual([["0.1"], ["0.2"]], [o["schedule"] for o in o_report["traces"]])
        for o_run in o_report["traces"]:
            self.assertEqual(["Собрать итог", "Пауза перед завершением"], o_run["events"][-2:])
            self.assertEqual(1, sum(o["type"] == "parend" for o in o_run["trace"]))

    def test_race_and_replay(self):
        o_doc = o_build("""  !par Счётчик
    ветка:
      Читать A
      Писать A
    ветка:
      Читать B
      Писать B""")
        o_model = {"initial": {"n": 0, "a": 0, "b": 0}, "rules": {
            "Читать A": {"set": {"a": "$n"}}, "Писать A": {"set": {"n": ["add", "$a", 1]}},
            "Читать B": {"set": {"b": "$n"}}, "Писать B": {"set": {"n": ["add", "$b", 1]}}},
            "post": {"two": ["eq", "$n", 2]}}
        o_machine = Interpreter(o_doc, o_model)
        o_report = o_machine.o_check()
        self.assertEqual((6, 4), (o_report["runs"], o_report["failures"]))
        o_bad = o_report["counterexample"]
        self.assertEqual(o_bad, o_machine.o_run({}, a_schedule=o_bad["schedule"]))
        for a_bad in ([], ["0.3"], o_bad["schedule"] + ["0.1"]):
            with self.assertRaisesRegex(ValueError, "schedule"):
                o_machine.o_run({}, a_schedule=a_bad)
        self.assertEqual("incomplete", o_machine.o_check(i_max_runs=1)["status"])
        self.assertEqual("incomplete", o_machine.o_check(i_max_steps=3)["status"])

    def test_nested_join_and_three_lanes(self):
        o_doc = o_build("""  !par Наружный
    ветка:
      !par Внутри
        ветка:
          A
        ветка:
          B
      C
    ветка:
      D
    ветка:
      E
  F""")
        o_report = Interpreter(o_doc).o_check(b_traces=True)
        # Пять шагов первой линии, включая fork/join, и два одиночных шага.
        self.assertEqual(2 * 7 * 6, o_report["runs"])
        for o_run in o_report["traces"]:
            a = o_run["events"]
            self.assertLess(max(a.index("A"), a.index("B")), a.index("C"))
            self.assertEqual("F", a[-1])
            self.assertEqual(sorted("ABCDEF"), sorted(a))

    def test_loop_frames_and_shared_state(self):
        o_doc = o_build("""  ~ Партии
    !par Сумма
      ветка:
        ~ Элементы
          Учесть
      ветка:
        Добавить
    Записать""")
        o_model = {"domains": {"rows": [[[1], [2]], []]}, "initial": {"sum": 0},
                   "rules": {"Партии": {"each": "$rows", "as": "row"},
                             "Элементы": {"each": "$row", "as": "x"},
                             "Учесть": {"set": {"sum": ["add", "$sum", "$x"]}},
                             "Добавить": {"set": {"sum": ["add", "$sum", 10]}},
                             "Записать": {"emit": "done"}},
                   "post": {"sum": ["eq", "$sum", ["if", ["eq", ["len", "$rows"], 0], 0, 23]],
                            "joins": ["eq", ["len", "$events"], ["len", "$rows"]]}}
        o_report = Interpreter(o_doc, o_model).o_check()
        self.assertEqual(("ok", 26), (o_report["status"], o_report["runs"]))

    def test_bypass_and_shared_action_rejected(self):
        for s_target in ("4", "6"):
            o_doc = o_json_load(o_root / "templates/parallel-and-timer.drakon")
            o_doc["items"]["7"]["one"] = s_target
            with self.assertRaisesRegex(ValueError, "Пересечение|без parend"):
                Interpreter(o_doc)


if __name__ == "__main__":
    unittest.main()
