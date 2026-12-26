"""Строгий профиль для новых схем из текста. Вход через drakon_build.py.

Проверка дерева DSL и независимых маршрутов по рёбрам уже собранной схемы.
Ничего не читает с диска и не исполняет текст иконок.
"""

import re

from drakon_format import QUESTION_FORBIDDEN


def b_body_check(a_lines):
    return any(o_line.kind not in ("comment", "callout") for o_line in a_lines)


def s_icon_validate(o_line, s_raw):
    s_kind, s_text = o_line.kind, o_line.text
    a_children = o_line.children
    a_kinds = [o_child.kind for o_child in a_children]
    if s_kind in ("jump", "address"):
        return "переходы ^ и & не поддерживаются при сборке из текста, используйте ~ или фазы @"
    if s_kind not in ("case", "yes", "no", "par", "parbranch") and not s_text.strip():
        return "нужен текст иконки " + s_kind
    if s_kind == "question":
        if a_kinds != ["yes", "no"]:
            return "нужны ровно два блока в порядке да: и нет: (по одному каждого вида)"
        if not any(b_body_check(o.children) for o in a_children):
            return "оба ответа пусты, уточните последствия решения"
        for o_pattern, s_name in QUESTION_FORBIDDEN:
            if o_pattern.search(s_text):
                return f"вопрос содержит {s_name}, разделите условия или поменяйте полярность и ответы"
    elif s_kind == "select":
        if s_text.endswith("?"):
            return "после $ укажите значение без вопросительного знака"
        if len(a_kinds) < 2 or set(a_kinds) != {"case"}:
            return "после $ нужны хотя бы два варианта ="
        a_labels = [o.text.strip() for o in a_children]
        if len(set(a_labels)) != len(a_labels) or "" in a_labels[:-1]:
            return "варианты должны различаться, пустой = допустим только последним"
    elif s_kind == "par":
        if len(a_kinds) < 2 or set(a_kinds) != {"parbranch"}:
            return "после !par нужны хотя бы два блока ветка:"
    elif s_kind in ("branch", "case", "loop", "parbranch"):
        if not b_body_check(a_children):
            return f"пустой блок {s_kind}, укажите выполняемые шаги"
    elif s_kind == "action":
        if a_kinds not in ([], ["duration"]):
            return "у действия допустима только одна вложенная подпись %"
        if s_raw.startswith(("!", "^", "<", "```", "- ", "• ")):
            return "неизвестный маркер или разметка Markdown, проверьте DSL"
        if re.match(r"^(если|иначе|пока|if|else|while)\b|^(да|нет|yes|no|ветка|branch):", s_text, re.I):
            return "условие в действии, используйте ? с да:/нет: или цикл ~"
        if s_raw.endswith("?") and not s_raw.startswith("\\"):
            return "вопрос записан как действие, укажите ? и оба ответа"
        if s_text.endswith((".", ":", ";")):
            return "уберите конечный знак действия"
    elif s_kind not in ("yes", "no") and a_children:
        return f"у {s_kind} нет вложенного блока, проверьте отступ"
    return ""


def o_side_phases_get(a_roots):
    """Разрешённый боковой адрес заканчивает фазу перед общей следующей."""
    a_phases = [o for o in a_roots if o.kind == "branch"]
    o_allowed = set()
    for o_phase in a_phases[:-1]:
        if not o_phase.children:
            continue
        o_last = o_phase.children[-1]
        if o_last.kind != "question" or [o.kind for o in o_last.children] != ["yes", "no"]:
            continue
        o_yes, o_no = o_last.children
        if b_body_check(o_yes.children) and len(o_no.children) == 1:
            o_allowed.add(o_no.children[0].lineno)
    return o_allowed


def s_block_validate(a_lines, a_source, s_parent, o_names, o_allowed):
    a_ctrl = []
    for i, o_line in enumerate(a_lines):
        s_kind = o_line.kind
        s_raw = a_source[o_line.lineno - 1].strip()
        s_error = s_icon_validate(o_line, s_raw)
        if s_kind == "branch":
            if s_parent != "root" and o_line.lineno not in o_allowed:
                s_error = ("вложенная фаза @ допустима в нет: последнего вопроса фазы "
                           "с непустым да: и общей следующей фазой @")
            if o_line.text in o_names:
                s_error = "повторное имя фазы @"
            o_names.add(o_line.text)
        if s_kind == "comment" and (i + 1 == len(a_lines) or a_lines[i + 1].kind == "callout"):
            s_error = "поместите комментарий > над его иконкой"
        if s_kind == "ctrlstart":
            a_ctrl.append(o_line.lineno)
        if s_kind == "ctrlend":
            if not a_ctrl:
                s_error = "нет !ctrl на том же уровне"
            else:
                a_ctrl.pop()
        if s_error:
            return f"строка {o_line.lineno}: {s_error}"
        if o_line.children:
            s_error = s_block_validate(o_line.children, a_source, s_kind, o_names, o_allowed)
            if s_error:
                return s_error
    if a_ctrl:
        return f"строка {a_ctrl[-1]}: добавьте !endctrl на том же уровне"
    return ""


def s_source_validate(a_roots, s_source):
    if not a_roots or a_roots[0].kind != "title":
        return "строка 1: начните с # и названия алгоритма"
    if not b_body_check(a_roots[1:]):
        return "строка 1: после заголовка нужны шаги алгоритма"
    for i, s_line in enumerate(s_source.split("\n"), 1):
        if "\t" in s_line:
            return f"строка {i}: замените табуляцию пробелами"
    return s_block_validate(a_roots, s_source.split("\n"), "root", set(), o_side_phases_get(a_roots))


def o_choices_get(o_items, o_node):
    """Выбор по реальным ссылкам. У каждого пути свой ответ на каждой развилке."""
    if o_node["type"] == "question":
        s_yes, s_no = ("one", "two") if o_node["flag1"] == 1 else ("two", "one")
        return {"да": o_node[s_yes], "нет": o_node[s_no]}
    o_choices = {}
    s_id = o_node["one"]
    while s_id:
        o_case = o_items[s_id]
        o_choices[o_case.get("content", "")] = o_case["one"]
        s_id = o_case.get("two", "")
    return o_choices


def s_paths_validate(o_doc, a_paths):
    """Сверить полные пути до end. Одна структурная итерация на пару скобок."""
    if not isinstance(a_paths, list) or not a_paths:
        return "нужен непустой JSON-массив маршрутов"
    o_items = o_doc["items"]
    s_entry = next(s for s, o in o_items.items() if o.get("branchId") == 0)
    o_choices = {s: o_choices_get(o_items, o) for s, o in o_items.items()
                 if o["type"] in ("question", "select")}
    o_missing = {(s, s_answer) for s in o_choices for s_answer in o_choices[s]}
    for i, a_path in enumerate(a_paths, 1):
        if not isinstance(a_path, list):
            return f"маршрут {i}: нужен массив шагов"
        s_id, j = s_entry, 0
        while o_items[s_id]["type"] != "end":
            o_node = o_items[s_id]
            s_kind, s_text = o_node["type"], o_node.get("content", "")
            s_where = f"маршрут {i}, шаг {j+1}, узел {s_id}"
            if s_kind in ("comment", "branch"):
                s_id = o_node["one"]
                continue
            if s_kind == "parbegin":
                return f"{s_where}: у !par нет единого порядка, проверьте ветки отдельно без --expect"
            if j == len(a_path):
                return f"{s_where}: после ожидаемого конца есть {s_text!r}"
            m_step = a_path[j]
            if s_id in o_choices:
                if not isinstance(m_step, dict) or list(m_step) != [s_text]:
                    return f"{s_where}: ожидалось {m_step!r}, развилка схемы {s_text!r}"
                s_answer = m_step[s_text]
                if not isinstance(s_answer, str) or s_answer not in o_choices[s_id]:
                    return f"{s_where}: нет ответа {s_answer!r} для {s_text!r}"
                o_missing.discard((s_id, s_answer))
                s_id = o_choices[s_id][s_answer]
            else:
                if s_kind == "loopbegin":
                    s_text = "~ " + s_text
                elif s_kind == "loopend":
                    s_text = "~"
                if m_step != s_text:
                    return f"{s_where}: ожидалось {m_step!r}, в схеме {s_text!r}"
                s_id = o_node["one"]
            j += 1
        if j != len(a_path):
            return f"маршрут {i}: схема завершилась до шага {j+1} {a_path[j]!r}"
    if o_missing:
        s_id, s_answer = min(o_missing)
        return f"нет маршрута для {o_items[s_id]['content']!r}, ответ {s_answer!r}"
    return ""


if __name__ == "__main__":
    print(__doc__)
