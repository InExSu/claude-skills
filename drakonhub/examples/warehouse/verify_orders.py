"""Проверить маршруты склада на тестовых данных без сетевых обращений.
python3 verify_orders.py
python3 verify_orders.py --html /tmp/Orders.html

Модель знает только словарь Orders.txt. Вопросы читаются по flag1 и ссылкам
графа. Действия над реальными заказами не выполняются.
"""
import argparse
import base64
import copy
import json
import re
from pathlib import Path

o_root = Path(__file__).resolve().parent
s_orders_loop = "Для каждого заказа"
s_items_loop = "Для каждой позиции"
o_events = {
    "Напомнить об оплате": "remind",
    "Отметить нехватку": "short",
    "Передать позицию на ручную проверку": "review",
    "Передать заказ на сборку": "assemble",
    "Снять резервы заказа": "release",
    "Отложить заказ": "hold",
    "Записать итог заказа": "log",
    "Отправить сводный отчёт": "report",
}


def o_data_load(s_name):
    return json.loads((o_root / s_name).read_text(encoding="utf-8"))


def s_loop_end_find(o_nodes, s_start):
    """Найти парную скобку цикла по вертикали с учётом вложенности."""
    s_key, i_depth = s_start, 0
    for _ in range(len(o_nodes)):
        o_node = o_nodes[s_key]
        i_depth += (o_node["type"] == "loopbegin") - (o_node["type"] == "loopend")
        if i_depth == 0:
            return s_key
        s_key = o_node["one"]
    raise ValueError(f"Unmatched loop {s_start}")


def r_graph_process(o_doc, a_orders):
    o_nodes = o_doc["items"]
    o_pairs = {s_id: s_loop_end_find(o_nodes, s_id)
               for s_id, o_item in o_nodes.items() if o_item["type"] == "loopbegin"}
    s_key = next(o_item["one"] for o_item in o_nodes.values() if o_item.get("branchId") == 0)
    a_stack, a_effects, a_trace = [], [], []
    a_lines, a_line, o_reserved = [], [], set()
    i_order = i_line = i_count = 0
    m_reply = None
    # Конечная граница защищает тест от ошибочного возврата по графу.
    for _ in range(1000):
        o_node = o_nodes[s_key]
        s_kind, s_text = o_node["type"], o_node.get("content", "")
        o_step = {"id": s_key, "note": ""}
        a_trace.append(o_step)
        if s_kind == "end":
            if a_stack:
                raise ValueError("Unclosed loops")
            return a_effects, a_trace
        s_next = o_node["one"]
        if s_kind == "loopbegin":
            if not a_stack or a_stack[-1][0] != s_key:
                a_stack.append([s_key, 0])
            i = a_stack[-1][1]
            if s_text == s_orders_loop:
                b_go = i < len(a_orders)
                if b_go:
                    i_order, a_lines, o_reserved = i + 1, a_orders[i], set()
                    o_step["note"] = f"Заказ {i_order} из {len(a_orders)}"
            elif s_text == s_items_loop:
                b_go = i < len(a_lines or [])
                if b_go:
                    i_line, a_line = i + 1, a_lines[i]
                    o_step["note"] = f"Позиция {i_line} из {len(a_lines)} · нужно {a_line[0]} шт."
            else:
                o_match = re.fullmatch("Пока нет ответа и попыток меньше ([0-9]+)", s_text)
                if not o_match:
                    raise ValueError(s_text)
                i_limit = int(o_match.group(1))
                b_go = m_reply is None and i_count < i_limit
                o_step["note"] = (f"Попытка {i_count + 1} из {i_limit}" if b_go else
                                "Ответ есть" if m_reply is not None else "Лимит исчерпан")
            if not b_go:
                a_stack.pop()
                s_next = o_nodes[o_pairs[s_key]]["one"]
                o_step["note"] = o_step["note"] or "Цикл завершён"
        elif s_kind == "loopend":
            s_start, i = a_stack[-1]
            if o_pairs[s_start] != s_key:
                raise ValueError("Loop mismatch")
            a_stack[-1][1] = i + 1
            s_next = s_start
            o_step["note"] = "Проверить условие цикла"
        elif s_kind == "question":
            if s_text == "Заказ оплачен?":
                b_yes = a_lines is not None
            elif s_text == "Ответ получен?":
                b_yes = m_reply is not None
            elif s_text == "Товара хватает?":
                b_yes = m_reply >= a_line[0]
            elif s_text == "Всё зарезервировано?":
                b_yes = len(o_reserved) == len(a_lines or [])
            else:
                raise ValueError(s_text)
            s_next = o_node["one" if int(b_yes) == o_node["flag1"] else "two"]
            o_step["note"] = "Да" if b_yes else "Нет"
        elif s_text == "Получить список заказов":
            o_step["note"] = f"Заказов в списке — {len(a_orders)}"
        elif s_text == "Сбросить ответ":
            m_reply = None
        elif s_text == "Обнулить счётчик попыток":
            i_count = 0
        elif s_text == "Запросить остаток":
            m_reply = a_line[i_count + 1] if i_count + 1 < len(a_line) else None
            a_effects.append("ask")
            o_step["note"] = "Ответа нет" if m_reply is None else f"Остаток — {m_reply} шт."
        elif s_text == "Учесть попытку":
            i_count += 1
            o_step["note"] = f"Запросов по позиции — {i_count}"
        elif s_text == "Зарезервировать нужное количество":
            o_reserved.add(i_line)
            a_effects.append("reserve")
            o_step["note"] = f"Резерв — {a_line[0]} шт."
        else:
            s_event = o_events[s_text]
            if s_event == "release":
                o_step["note"] = f"Снято резервов — {len(o_reserved)}"
                o_reserved.clear()
            if s_event == "log":
                o_step["note"] = f"Заказ № {i_order}"
            a_effects.append(s_event)
        s_key = s_next
    raise RuntimeError("Trace exceeded 1000 steps")


def a_cases_check():
    o_doc, a_cases = o_data_load("Orders.drakon"), o_data_load("Orders.cases.json")
    a_runs, o_covered = [], set()
    for o_case in a_cases:
        a_got, a_trace = r_graph_process(o_doc, o_case["orders"])
        if a_got != o_case["expected"]:
            raise ValueError((o_case["case"], a_got, o_case["expected"]))
        a_runs.append({"case": o_case["case"], "trace": a_trace})
        for o_seen in a_trace:
            if o_doc["items"][o_seen["id"]]["type"] == "question":
                o_covered.add((o_seen["id"], o_seen["note"]))
        print("PASS", o_case["case"], "·", " ".join(a_got))
    if len(o_covered) != 2 * sum(o_item["type"] == "question" for o_item in o_doc["items"].values()):
        raise ValueError("Incomplete decision coverage")
    print(f"Covered {len(o_covered)} question outcomes")
    v_mutations_check(o_doc, a_cases)
    return a_runs


def v_mutations_check(o_doc, a_cases):
    for s_label, s_needle, s_field, m_replacement in [
        ("Fourth attempt", "Пока нет ответа и попыток меньше 3", "content", "Пока нет ответа и попыток меньше 4"),
        ("Inverted stock decision", "Товара хватает?", "flag1", 0),
        ("Inverted payment decision", "Заказ оплачен?", "flag1", 0),
    ]:
        o_changed = copy.deepcopy(o_doc)
        o_target = next(o_item for o_item in o_changed["items"].values() if o_item.get("content") == s_needle)
        o_target[s_field] = m_replacement
        a_failures = []
        for o_case in a_cases:
            a_actual = r_graph_process(o_changed, o_case["orders"])[0]
            if a_actual != o_case["expected"]:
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
