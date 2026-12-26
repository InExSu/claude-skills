"""Проверки на реальных графах. python3 -m unittest discover -s tests"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

o_root = Path(__file__).resolve().parents[1]
o_templates = o_root / "templates"
sys.path.insert(0, str(o_root / "scripts"))
from drakon_format import build_diagram, parse_dsl
from drakon_model import a_inputs_get, b_equal_check, o_json_load
from drakon_run import Interpreter


def o_build(s_source):
    return build_diagram(parse_dsl(s_source))


class InterpreterTest(unittest.TestCase):
    def setUp(self):
        self.o_doc = o_json_load(o_templates / "silhouette.drakon")
        self.o_model = o_json_load(o_templates / "silhouette.model.json")

    def test_explore_repeated_decisions_with_identical_targets(self):
        o_machine = Interpreter(o_json_load(o_templates / "choice-and-loop.drakon"))
        o_report = o_machine.o_check(b_traces=True)
        a_words = [tuple(o["outcome"] for o in r["trace"] if o["type"] == "question")
                   for r in o_report["traces"]]
        self.assertEqual([(), ("да",), ("да", "да"), ("да", "нет"),
                          ("нет",), ("нет", "да"), ("нет", "нет")], a_words)
        self.assertEqual(4, o_report["coverage"]["covered"])
        self.assertEqual(1, o_machine.o_check(i_loop_bound=0)["runs"])
        self.assertTrue(o_machine.o_check(i_max_runs=7)["complete"])
        self.assertEqual("incomplete", o_machine.o_check(i_max_runs=6)["status"])

    def test_real_branches_flag_and_shortest_replay(self):
        self.assertEqual("ok", Interpreter(self.o_doc, self.o_model).o_check()["status"])
        self.o_doc["items"]["20"]["flag1"] = 0
        o_machine = Interpreter(self.o_doc, self.o_model)
        o_report = o_machine.o_check()
        self.assertEqual(2, o_report["failures"])
        o_bad = o_report["counterexample"]
        self.assertEqual({"available": False}, o_bad["input"])
        self.assertEqual(("30", "invariants", ["accept", "ship"]),
                         (o_bad["node"], o_bad["group"], o_bad["events"]))
        self.assertEqual(o_bad, o_machine.o_run(o_bad["input"]))
        o_partial = o_machine.o_check(i_max_runs=1)
        self.assertFalse(o_partial["complete"])
        self.assertEqual("counterexample", o_partial["status"])
        self.assertEqual("post", o_partial["counterexample"]["group"])

    def test_select_default_and_no_case_fallthrough(self):
        o_doc = o_build((o_templates / "routing.dsl").read_text(encoding="utf-8"))
        o_model = {"domains": {"channel": ["Почта", "Кабинет", "другое"]},
                   "rules": {"Канал": {"test": "$channel"},
                             "Отправить письмо": {"emit": "mail"},
                             "Опубликовать отчёт": {"emit": "web"},
                             "Запросить выбор канала": {"emit": "ask"},
                             "Записать результат": {"emit": "log"}}, "post": {"ok": True}}
        for o_machine in (Interpreter(o_doc), Interpreter(o_doc, o_model)):
            o_report = o_machine.o_check(b_traces=True)
            self.assertEqual([["mail", "log"], ["web", "log"], ["ask", "log"]] if
                             not o_machine.b_explore else
                             [[s, "Записать результат"] for s in
                              ("Отправить письмо", "Опубликовать отчёт", "Запросить выбор канала")],
                             [r["events"] for r in o_report["traces"]])
        next(o for o in o_doc["items"].values() if o["type"] == "case" and not o.get("content")
             )["content"] = "Иное"
        with self.assertRaisesRegex(ValueError, "Нет варианта"):
            Interpreter(o_doc, o_model).o_check()

    def test_nested_foreach_with_reset_and_empty_sequences(self):
        o_doc = o_build("# Подсчёт\n  ~ Строки\n    ~ Ячейки\n      Учесть\n  Итог")
        o_model = {"domains": {"rows": [[], [[], [5, 6], [7]]]}, "initial": {"total": 0},
                   "rules": {"Строки": {"each": "$rows", "as": "row"},
                             "Ячейки": {"each": "$row", "as": "cell", "index": "i"},
                             "Учесть": {"set": {"total": ["add", "$total", "$cell"]},
                                        "note": "$i"}, "Итог": {"note": "$total"}},
                   "post": {"sum": ["eq", "$total", ["if", ["eq", ["len", "$rows"], 0], 0, 18]]}}
        o_report = Interpreter(o_doc, o_model).o_check(b_traces=True)
        self.assertEqual("ok", o_report["status"])
        self.assertEqual(["0", "1", "0", "18"], [o["note"] for o in o_report["traces"][1]["trace"]
                                                if o["type"] == "action"])
        # Внешний цикл 0..2, каждый внутренний 0..2.
        self.assertEqual(1 + 3 + 9, Interpreter(o_doc).o_check()["runs"])

    def test_break_exits_only_current_loop(self):
        o_doc = o_json_load(o_templates / "choice-and-loop.drakon")
        o_doc["items"]["50"]["two"] = "1"
        o_model = {"rules": {"Размяться": {}, "Повторить 10 раз": {"test": True},
                             "Поднять вес": {"emit": "lift"}, "Отдохнуть": {},
                             "Устал?": {"test": False}},
                   "post": {"one": ["eq", "$events", ["lit", ["lift"]]]}}
        self.assertEqual("ok", Interpreter(o_doc, o_model).o_check()["status"])
        o_model["rules"]["Устал?"]["test"] = True
        o_report = Interpreter(o_doc, o_model).o_check(i_max_steps=20)
        self.assertEqual(("incomplete", ["max-steps"], 1),
                         (o_report["status"], o_report["limits"], o_report["truncated"]))

    def test_finite_domains_and_simultaneous_updates(self):
        a_rows = list(a_inputs_get({"s": {"alphabet": [0, 1], "maxLength": 2}, "b": [True, False]}))
        self.assertEqual(14, len(a_rows))
        self.assertEqual({"s": [], "b": True}, a_rows[0])
        self.assertEqual({"s": [1, 1], "b": False}, a_rows[-1])
        self.assertFalse(b_equal_check([False], [0]))
        o_doc = o_build("# Обмен\n  Поменять")
        o_model = {"initial": {"a": 2, "b": 1},
                   "rules": {"Поменять": {"set": {"a": "$b", "b": "$a"}}},
                   "post": {"swap": ["eq", ["sub", "$b", "$a"], 1]}}
        self.assertEqual("ok", Interpreter(o_doc, o_model).o_check()["status"])

    def test_incomplete_or_unsafe_model_rejected_even_on_unused_path(self):
        for o_patch in ({"domains": {"available": []}}, {"invariants": {}, "post": {}},
                        {"extra": 1}, {"rules": {}}, {"post": {"typo": "$missing"}},
                        {"post": {"bad": ["if", True, True, ["eval", "1+1"]]}}):
            with self.subTest(o_patch=o_patch), self.assertRaises(ValueError):
                Interpreter(self.o_doc, {**self.o_model, **o_patch})
        with self.assertRaisesRegex(ValueError, "логическое"):
            Interpreter(self.o_doc, self.o_model).o_run({"available": 1})
        with self.assertRaisesRegex(ValueError, "не поддерживается"):
            Interpreter(o_json_load(o_templates / "parallel-and-timer.drakon"))

    def test_no_run_past_limit(self):
        self.o_model["domains"]["available"] = [True, "bad"]
        o_report = Interpreter(self.o_doc, self.o_model).o_check(i_max_runs=1)
        self.assertEqual("incomplete", o_report["status"])

    def test_cli_codes_and_single_json_document(self):
        def o_call(i_code, *a_args):
            o_proc = subprocess.run([sys.executable, o_root / "scripts/drakon_run.py",
                                     *a_args, "--json"], text=True, capture_output=True, timeout=10)
            self.assertEqual(i_code, o_proc.returncode, o_proc.stderr + o_proc.stdout)
            return json.loads(o_proc.stdout)

        with tempfile.TemporaryDirectory() as s_dir:
            o_path = Path(s_dir) / "input.json"
            o_file = o_templates / "silhouette.drakon"
            o_model = o_templates / "silhouette.model.json"
            self.assertEqual("ok", o_call(0, "check", o_file, o_model)["status"])
            self.assertEqual("incomplete", o_call(3, "explore", o_file, "--max-steps", "1")["status"])
            o_path.write_text('{"available":true,"available":false}', encoding="utf-8")
            self.assertIn("Повтор", o_call(2, "run", o_file, o_model, o_path)["message"])
            self.o_doc["items"]["20"]["flag1"] = 0
            o_changed = Path(s_dir) / "bad.drakon"
            o_changed.write_text(json.dumps(self.o_doc), encoding="utf-8")
            o_bad = o_call(1, "check", o_changed, o_model)["counterexample"]
            o_path.write_text(json.dumps(o_bad["input"]), encoding="utf-8")
            self.assertEqual(o_bad, o_call(1, "run", o_changed, o_model, o_path))


if __name__ == "__main__":
    unittest.main()
