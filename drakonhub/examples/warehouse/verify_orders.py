"""Проверить маршруты склада на тестовых данных без сетевых обращений.
python3 verify_orders.py
python3 verify_orders.py --html /tmp/Orders.html

Данные и поведение описаны в Orders.model.json. Этот скрипт сверяет
контрольные примеры и связывает трассы с подготовленными координатами.
"""
import argparse
import base64
import copy
import json
import sys
from pathlib import Path

o_root = Path(__file__).resolve().parent
sys.path.insert(0, str(o_root.parents[1] / "scripts"))
from drakon_model import o_json_load
from drakon_run import Interpreter


def o_data_load(s_name):
    return json.loads((o_root / s_name).read_text(encoding="utf-8"))


def o_case_run(o_machine, o_case):
    o_input = {s: o_case[s] for s in o_machine.o_model["domains"]}
    o_run = o_machine.o_run(o_input)
    if o_run["status"] == "incomplete":
        raise ValueError(f"{o_case['case']}: исчерпан лимит шагов")
    return o_run


def a_cases_check():
    o_doc = o_json_load(o_root / "Orders.drakon")
    o_model = o_json_load(o_root / "Orders.model.json")
    a_cases = o_data_load("Orders.cases.json")
    o_machine = Interpreter(o_doc, o_model)
    a_runs, o_covered = [], set()
    for o_case in a_cases:
        o_run = o_case_run(o_machine, o_case)
        a_got = o_run["events"]
        if o_run["status"] != "ok" or a_got != o_case["expected"]:
            raise ValueError((o_case["case"], o_run.get("property"), a_got, o_case["expected"]))
        a_trace = [{"id": o["id"], "note": o["note"]} for o in o_run["trace"]
                   if o["type"] != "branch"]
        a_runs.append({"case": o_case["case"], "trace": a_trace})
        o_covered.update((o["id"], o["outcome"]) for o in o_run["trace"] if o["type"] == "question")
        print("PASS", o_case["case"], "·", " ".join(a_got))
    if len(o_covered) != 2 * sum(o_item["type"] == "question" for o_item in o_doc["items"].values()):
        raise ValueError("Incomplete decision coverage")
    print(f"Covered {len(o_covered)} question outcomes")
    v_mutations_check(o_doc, o_model, a_cases)
    return a_runs


def v_mutations_check(o_doc, o_model, a_cases):
    for s_label, s_needle, s_field, m_replacement in [
        ("Fourth attempt", "Пока нет ответа и попыток меньше 3", "content", "Пока нет ответа и попыток меньше 4"),
        ("Inverted stock decision", "Товара хватает?", "flag1", 0),
        ("Inverted payment decision", "Заказ оплачен?", "flag1", 0),
    ]:
        o_changed = copy.deepcopy(o_doc)
        o_target = next(o_item for o_item in o_changed["items"].values() if o_item.get("content") == s_needle)
        o_target[s_field] = m_replacement
        o_machine = Interpreter(o_changed, o_model)
        a_failures = []
        for o_case in a_cases:
            o_run = o_case_run(o_machine, o_case)
            if o_run["status"] == "counterexample" or o_run["events"] != o_case["expected"]:
                a_failures.append(o_case["case"])
        if not a_failures:
            raise ValueError("Missed mutation " + s_label)
        print(f"REJECT {s_label}: {len(a_failures)}/{len(a_cases)} · {a_failures[0]}")


def s_view_create(a_runs):
    o_layout = o_data_load("Orders.layout.json")
    o_nodes = o_data_load("Orders.drakon")["items"]
    o_coords = {o["id"]: o for o in o_layout["coords"]}
    for o_run in a_runs:
        for o_step in o_run["trace"]:
            s_id = o_step["id"]
            o_icon = o_coords[s_id]
            o_node = o_nodes[s_id]
            s_label = "Конец" if o_node["type"] == "end" else o_node.get("content", "")
            if o_icon["type"] != o_node["type"] or o_icon["content"] != s_label:
                raise ValueError(f"Обновите SVG и координаты иконки {s_id}")
    o_data = {
        "runs": a_runs,
        "geometry": o_layout,
        "source": (o_root / "Orders.txt").read_text(encoding="utf-8"),
        "dsl": (o_root / "Orders.dsl").read_text(encoding="utf-8"),
    }
    s_svg = base64.b64encode((o_root / "Orders.svg").read_bytes()).decode("ascii")
    s_data = json.dumps(o_data, ensure_ascii=False).replace("<", "\\u003c")
    s_template = (o_root / "walkthrough.html.in").read_text(encoding="utf-8")
    return s_template.replace("@@SVG@@", s_svg).replace("WALKTHROUGH_DATA", s_data)


if __name__ == "__main__":
    o_parser = argparse.ArgumentParser(description=__doc__)
    o_parser.add_argument("--html", type=Path, dest="o_html", metavar="OUTPUT")
    o_args = o_parser.parse_args()
    a_results = a_cases_check()
    if o_args.o_html:
        if o_args.o_html.suffix.lower() != ".html":
            o_parser.error("Укажите выходной файл с расширением .html")
        o_args.o_html.write_text(s_view_create(a_results), encoding="utf-8")
