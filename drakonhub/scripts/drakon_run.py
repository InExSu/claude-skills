"""Перебор путей и поиск контрпримеров в конечной модели ДРАКОН.

python3 scripts/drakon_run.py explore templates/choice-and-loop.drakon --loop-bound 2
python3 scripts/drakon_run.py check templates/silhouette.drakon templates/silhouette.model.json
python3 scripts/drakon_run.py run file.drakon model.json input.json --json
"""
import argparse
import json
import sys

from drakon_parallel import Scheduler
from drakon_model import (Graph, a_actions, a_inputs_get, b_boolean_check,
                          m_value_get, o_json_load, o_rules_create)


class Choices:
    """Повторяем префикс решений, затем идём по первым исходам до конца пути."""
    def __init__(self, a_prefix, i_bound):
        self.a_prefix = a_prefix
        self.i_bound = i_bound
        self.a_path = []
        self.a_next = None

    def m_choose(self, a_options):
        i_depth = len(self.a_path)
        i = self.a_prefix[i_depth] if i_depth < len(self.a_prefix) else 0
        if i + 1 < len(a_options):
            self.a_next = self.a_path + [i + 1]
        self.a_path.append(i)
        return a_options[i]


class State:
    """Новый контекст для каждого запуска. Все операции над данными функциональны."""
    def __init__(self, o_machine, o_input, o_choices):
        self.o_graph = o_machine.o_graph
        self.o_rules = o_machine.o_rules
        self.o_choices = o_choices
        self.o_vars = {**o_input, **o_machine.o_model.get("initial", {}), "events": []}
        self.a_stack = []

    def v_pop(self):
        o_rule = self.o_rules.get(self.a_stack.pop()["id"], {})
        for s_slot in ("as", "index"):
            if s_slot in o_rule:
                self.o_vars.pop(o_rule[s_slot], None)

    def b_loop_enter(self, s_id, o_rule):
        if not self.a_stack or self.a_stack[-1]["id"] != s_id:
            o_frame = {"id": s_id, "i": 0, "end": self.o_graph.o_pairs[s_id]}
            if "each" in o_rule:
                a_data = m_value_get(o_rule["each"], self.o_vars)
                if not isinstance(a_data, list):
                    raise ValueError("each ожидает массив")
                o_frame["data"] = a_data
            self.a_stack.append(o_frame)
        o_frame = self.a_stack[-1]
        i = o_frame["i"]
        if self.o_choices:
            return i < self.o_choices.i_bound and self.o_choices.m_choose([False, True])
        if "each" not in o_rule:
            return b_boolean_check(m_value_get(o_rule["test"], self.o_vars))
        if i >= len(o_frame["data"]):
            return False
        self.o_vars[o_rule["as"]] = o_frame["data"][i]
        if "index" in o_rule:
            self.o_vars[o_rule["index"]] = i
        return True

    def o_step(self, s_id):
        o_nodes, o_vars = self.o_graph.o_nodes, self.o_vars
        # Нативный досрочный выход ведёт сразу за парный loopend.
        if self.a_stack and s_id == o_nodes[self.a_stack[-1]["end"]]["one"]:
            self.v_pop()
        o_node = o_nodes[s_id]
        s_kind, s_label = o_node["type"], o_node.get("content", "")
        o_vars.update(id=s_id, label=s_label, event=None)
        o_rule = self.o_rules.get(s_id, {})
        o_step = {"id": s_id, "type": s_kind, "text": s_label, "note": ""}
        s_next = o_node.get("one")
        if s_kind == "question":
            b_yes = (self.o_choices.m_choose([True, False]) if self.o_choices else
                     b_boolean_check(m_value_get(o_rule["test"], o_vars)))
            s_next = o_node["one" if int(b_yes) == o_node["flag1"] else "two"]
            o_step["outcome"] = "да" if b_yes else "нет"
            o_step["note"] = o_step["outcome"].capitalize()
        elif s_kind == "select":
            o_cases = self.o_graph.o_cases[s_id]
            s_case = (self.o_choices.m_choose(list(o_cases)) if self.o_choices else
                      m_value_get(o_rule["test"], o_vars))
            if not isinstance(s_case, str):
                raise ValueError("select ожидает строку")
            if s_case not in o_cases:
                if "" not in o_cases:
                    raise ValueError(f"Нет варианта {s_case!r}")
                s_case = ""
            o_step["outcome"], s_next = s_case, o_cases[s_case]
        elif s_kind == "loopbegin":
            b_enter = self.b_loop_enter(s_id, o_rule)
            o_step["outcome"] = "enter" if b_enter else "exit"
            if not b_enter:
                s_next = o_nodes[self.a_stack[-1]["end"]]["one"]
                self.v_pop()
                o_step["note"] = "Цикл завершён"
        elif s_kind == "loopend":
            if not self.a_stack or self.a_stack[-1]["end"] != s_id:
                raise ValueError("Нарушена вложенность циклов")
            self.a_stack[-1]["i"] += 1
            s_next = self.a_stack[-1]["id"]
            o_step["note"] = "Проверить условие цикла"
        elif s_kind in a_actions:
            o_vars.update({s: m_value_get(m, o_vars) for s, m in o_rule.get("set", {}).items()})
            if self.o_choices or "emit" in o_rule:
                s_event = s_label if self.o_choices else o_rule["emit"]
                o_step["event"] = o_vars["event"] = s_event
                o_vars["events"] = o_vars["events"] + [s_event]
        elif s_kind == "end" and self.a_stack:
            raise ValueError("Незакрытый цикл")
        if "note" in o_rule and not ("each" in o_rule and o_step["outcome"] == "exit"):
            o_step["note"] = str(m_value_get(o_rule["note"], o_vars))
        o_step["next"] = s_next
        return o_step


class Interpreter:
    def __init__(self, o_doc, o_model=None):
        self.o_graph = Graph(o_doc)
        self.b_explore = o_model is None
        self.o_model = {} if self.b_explore else o_model
        self.o_rules = {} if self.b_explore else o_rules_create(self.o_graph, o_model)

    def o_run(self, o_input, i_max_steps=500, o_choices=None, a_schedule=None):
        o_result = self.o_execute(o_input, i_max_steps, o_choices, a_schedule)
        if a_schedule is not None and a_schedule != o_result.get("schedule", []):
            raise ValueError("Лишние решения в schedule")
        return o_result

    def o_execute(self, o_input, i_max_steps, o_choices, a_schedule):
        if set(o_input) != self.o_model.get("domains", {}).keys():
            raise ValueError("Ключи входа должны совпадать с domains")
        if self.b_explore and o_choices is None:
            raise ValueError("Для одиночного запуска нужна модель")
        o_state = State(self, o_input, o_choices if self.b_explore else None)
        o_scheduler = Scheduler(o_state, o_choices, a_schedule, self.o_model.get("initial", {}))
        s_id, a_trace = self.o_graph.s_entry, []
        o_result = {"input": o_input, "trace": a_trace, "status": "incomplete"}
        if self.o_graph.o_forks:
            o_result["schedule"] = o_scheduler.a_schedule
        try:
            for _ in range(i_max_steps):
                s_lane = o_scheduler.s_choose()
                s_id = o_scheduler.o_ready[s_lane][0]
                o_step, o_state = o_scheduler.r_step(s_lane)
                a_trace.append(o_step)
                b_end = o_step["type"] == "end"
                for s_group in (("invariants", "post") if b_end else ("invariants",)):
                    for s_name, m_expr in self.o_model.get(s_group, {}).items():
                        if not b_boolean_check(m_value_get(m_expr, o_state.o_vars)):
                            return dict(o_result, status="counterexample", property=s_name,
                                        group=s_group, node=s_id, events=o_state.o_vars["events"])
                if b_end:
                    return dict(o_result, status="ok", events=o_state.o_vars["events"])
                s_id = next(iter(o_scheduler.o_ready), None)
        except (ValueError, KeyError, TypeError, IndexError) as o_error:
            raise ValueError(f"Узел {s_id}, вход {o_input!r}: {o_error}") from o_error
        return dict(o_result, limit="max-steps", node=s_id, events=o_state.o_vars["events"])

    def a_scenarios(self, i_loop_bound):
        for o_input in a_inputs_get(self.o_model.get("domains", {})):
            a_prefix = []
            while a_prefix is not None:
                o_choices = Choices(a_prefix, i_loop_bound)
                yield o_input, o_choices
                a_prefix = o_choices.a_next

    def o_check(self, i_max_runs=1000, i_max_steps=500, i_loop_bound=2, b_traces=False):
        if i_max_runs < 1 or i_max_steps < 1 or i_loop_bound < 0:
            raise ValueError("max-runs и max-steps должны быть > 0, loop-bound >= 0")
        o_report = {"mode": "explore" if self.b_explore else "check", "runs": 0,
                    "failures": 0, "truncated": 0, "limits": []}
        if self.b_explore:
            o_report["loopBound"] = i_loop_bound
        a_seen = set()
        for o_input, o_choices in self.a_scenarios(i_loop_bound):
            if o_report["runs"] == i_max_runs:
                o_report["limits"].append("max-runs")
                break
            o_run = self.o_run(o_input, i_max_steps, o_choices)
            o_report["runs"] += 1
            a_seen.update((o["id"], o["outcome"]) for o in o_run["trace"] if "outcome" in o)
            if b_traces:
                o_report.setdefault("traces", []).append(o_run)
            if o_run["status"] == "incomplete":
                o_report["truncated"] += 1
                if "unfinished" not in o_report:
                    o_report["unfinished"] = o_run
                    o_report["limits"].append("max-steps")
            if o_run["status"] == "counterexample":
                o_report["failures"] += 1
                o_best = o_report.get("counterexample")
                if not o_best or len(o_run["trace"]) < len(o_best["trace"]):
                    o_report["counterexample"] = o_run
        a_all = self.o_graph.a_outcomes
        o_report["coverage"] = {"covered": len(a_seen), "total": len(a_all),
                                "missing": sorted(a_all - a_seen)}
        o_report["complete"] = not o_report["limits"]
        o_report["status"] = ("counterexample" if o_report["failures"] else
                              "ok" if o_report["complete"] else "incomplete")
        return o_report


def o_command_run(o_args):
    o_model = None if o_args.mode == "explore" else o_json_load(o_args.model)
    o_machine = Interpreter(o_json_load(o_args.diagram), o_model)
    if o_args.mode == "run":
        if o_args.max_steps <= 0:
            raise ValueError("max-steps должен быть > 0")
        o_input = o_json_load(o_args.input)
        if o_args.replay:
            if set(o_input) != {"input", "schedule"} or not isinstance(o_input["input"], dict) or not isinstance(o_input["schedule"], list):
                raise ValueError("--replay ожидает объект с полями input и schedule")
            return o_machine.o_run(o_input["input"], o_args.max_steps, a_schedule=o_input["schedule"])
        return o_machine.o_run(o_input, o_args.max_steps)
    return o_machine.o_check(o_args.max_runs, o_args.max_steps, getattr(o_args, "loop_bound", 2),
                             o_args.traces)


def i_main():
    o_parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    o_sub = o_parser.add_subparsers(dest="mode", required=True)
    for s_mode, s_help in (("explore", "Структурные маршруты без данных"),
                           ("check", "Перебор модельных входов"), ("run", "Повтор одного входа")):
        o_mode = o_sub.add_parser(s_mode, help=s_help)
        o_mode.add_argument("diagram")
        if s_mode != "explore":
            o_mode.add_argument("model")
        else:
            o_mode.add_argument("--loop-bound", type=int, default=2)
        if s_mode == "run":
            o_mode.add_argument("input")
            o_mode.add_argument("--replay", action="store_true", help="Повторить input и schedule")
        else:
            o_mode.add_argument("--max-runs", type=int, default=1000)
            o_mode.add_argument("--traces", action="store_true")
        o_mode.add_argument("--max-steps", type=int, default=500)
        o_mode.add_argument("--json", action="store_true")
    o_args = o_parser.parse_args()
    try:
        o_result = o_command_run(o_args)
    except (ValueError, KeyError, OSError, TypeError, RecursionError) as o_error:
        o_result = {"status": "error", "message": str(o_error)}
    print(json.dumps(o_result, ensure_ascii=False, indent=None if o_args.json else 2))
    return {"ok": 0, "counterexample": 1, "error": 2, "incomplete": 3}[o_result["status"]]


if __name__ == "__main__":
    sys.exit(i_main())
