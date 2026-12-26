#!/usr/bin/env python3
"""drakon_format: общее ядро скилла drakonhub.

Загрузка, проверка, построение и сериализация диаграмм ДРАКОН (.drakon)
и ментальных карт (.graf) редактора DrakonHub (Степан Митькин).

Только стандартная библиотека Python 3 (json, re, sys, html, textwrap).

Соглашения формата (проверены по drakon_examples и исходникам редактора):
  * Корень: {"type": "drakon", "items": {id: item}, "style": "..."}.
  * Ветка 0 (branchId 0) — главная; силуэт — ветки 0..N-1.
  * question: flag1=1 означает one="да", two="нет" (и наоборот при flag1=0).
  * select.one — первый case; case.two — следующий case (у последнего нет).
  * loopbegin/loopend — скобки цикла; явное ребро назад — только arrow-loop.
  * comment висит на узле (comment.one), в поток не входит.
  * duration живёт в action.side; callout и header — вне потока.
  * только нативные типы иконок и нативные поля: самодельные поля
    (s_Join, a_Cases, s_Finally, s_Note и т.п.) не допускаются —
    они не переносятся в DrakonHub и ломают импорт схемы.
"""

import json
import re

# --------------------------------------------------------------------------
# Типы иконок и их связи
# --------------------------------------------------------------------------

ICON_TYPES = {
    "action", "question", "select", "case", "branch", "header", "end",
    "comment", "loopbegin", "loopend", "arrow-loop", "duration", "callout",
    "insertion", "address", "simpleinput", "simpleoutput",
    "input", "output", "shelf", "process",
    # таймеры и критические секции (движок DrakonHub)
    "timer", "pause", "ctrlstart", "ctrlend",
    # параллельные процессы
    "junction", "parbegin", "parend",
    # служебные и mind-map
    "params", "drakon-image", "idea", "ridea", "conclusion",
}

# Нативные поля иконок. Любое другое поле (s_Join, a_Cases, s_Finally,
# s_Note, ret и т.п.) не переносится редактором DrakonHub и запрещено.
NODE_FIELDS = {kind: {"type", "style"} for kind in ICON_TYPES}
for _kind in ("action", "insertion", "address", "simpleinput", "simpleoutput",
              "input", "output", "shelf", "process", "timer", "pause",
              "ctrlstart", "ctrlend", "arrow-loop", "comment",
              "loopbegin", "loopend", "parbegin", "parend", "junction"):
    NODE_FIELDS[_kind].update(("content", "one"))
NODE_FIELDS["action"].add("side")
NODE_FIELDS["question"].update(("content", "flag1", "one", "two"))
NODE_FIELDS["select"].update(("content", "one"))
NODE_FIELDS["case"].update(("content", "one", "two"))
NODE_FIELDS["parbegin"].add("two")
NODE_FIELDS["junction"].add("two")
NODE_FIELDS["branch"].update(("content", "branchId", "one"))
NODE_FIELDS["header"].add("content")
NODE_FIELDS["end"].add("content")
NODE_FIELDS["duration"].add("content")
NODE_FIELDS["callout"].update(("content", "left", "top", "width", "height",
                               "px", "py", "zIndex"))
for _kind in ("params", "drakon-image", "idea", "ridea", "conclusion"):
    NODE_FIELDS[_kind].add("content")

ROOT_FIELDS = {"type", "items", "style", "name"}

# Поля-ссылки на другие узлы (обязательные). "side" — опциональная ссылка action.
LINK_FIELDS = {
    "action": ("one",),
    "question": ("one", "two"),
    "select": ("one",),
    "case": ("one",),
    "branch": ("one",),
    "comment": ("one",),
    "loopbegin": ("one",),
    "loopend": ("one",),
    "arrow-loop": ("one",),
    "insertion": ("one",),
    "address": ("one",),
    "simpleinput": ("one",),
    "simpleoutput": ("one",),
    "input": ("one",),
    "output": ("one",),
    "shelf": ("one",),
    "process": ("one",),
    "timer": ("one",),
    "pause": ("one",),
    "ctrlstart": ("one",),
    "ctrlend": ("one",),
    "parbegin": ("one",),
    "parend": ("one",),
}

# Узлы, участвующие в потоке управления (достижимость от веток, выход в end).
FLOW_TYPES = set(ICON_TYPES) - {
    "header", "comment", "callout", "duration", "params", "drakon-image",
    "idea", "ridea", "conclusion",
}

# Узлы без исходящих рёбер.
SINK_TYPES = {"header", "end", "callout", "duration", "params", "drakon-image",
              "idea", "ridea", "conclusion"}

# Слова, запрещённые в вопросах по правилам ДРАКОН (вопрос — атомарный).
QUESTION_FORBIDDEN = (
    (re.compile(r"\bи\b", re.IGNORECASE), '"и"'),
    (re.compile(r"\bили\b", re.IGNORECASE), '"или"'),
    (re.compile(r"\bне\b|\bнет\b|\bnever\b|\bnot\b", re.IGNORECASE), 'отрицание'),
    (re.compile(r"\band\b|\bor\b", re.IGNORECASE), '"and/or"'),
)


# --------------------------------------------------------------------------
# Загрузка / сохранение
# --------------------------------------------------------------------------

def load_doc(path):
    """Прочитать .drakon / .graf файл, вернуть dict. Бросает ValueError."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise ValueError("файл не найден: %s" % path)
    except json.JSONDecodeError as exc:
        raise ValueError("невалидный JSON в %s: %s" % (path, exc))
    if not isinstance(data, dict):
        raise ValueError("%s: корень должен быть объектом" % path)
    return data


def save_doc(doc, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, ensure_ascii=False, indent=4)
        handle.write("\n")


def items_of(doc):
    items = doc.get("items")
    return items if isinstance(items, dict) else {}


def flow_successors(items, node_id):
    """Исходящие рёбра потока для узла (one/two; comment прозрачен)."""
    node = items.get(node_id)
    if node is None:
        return []
    if node.get("type") == "comment":
        target = node.get("one")
        return [target] if isinstance(target, str) and target in items else []
    if node.get("type") in SINK_TYPES:
        return []
    out = []
    for field in ("one", "two"):
        target = node.get(field)
        if isinstance(target, str) and target in items:
            out.append(target)
    return out


def flow_target(items, node_id):
    """Первый настоящий узел потока: комментарии прозрачны (comment.one).

    flow_successors отдаёт ребро НА комментарий как есть; анализ доминирования
    обязан пройти дальше по его one. Иначе иконка, перед которой стоит
    комментарий (частый случай — первый ребёнок ветки да:/нет:), вылетает из
    графа: преемник-комментарий не попадает в universe и отбрасывается.
    """
    seen = set()
    while isinstance(node_id, str) and node_id in items and node_id not in seen:
        if items[node_id].get("type") != "comment":
            return node_id
        seen.add(node_id)
        nxt = items[node_id].get("one")
        node_id = nxt if isinstance(nxt, str) else None
    return None


# --------------------------------------------------------------------------
# check: структурная проверка диаграммы
# --------------------------------------------------------------------------

def s_loop_end_find(o_items, s_id):
    """Спускаемся по основной вертикали с учётом вложенных пар."""
    o_seen = set()
    i_depth = 0
    while s_id in o_items and s_id not in o_seen:
        o_seen.add(s_id)
        s_kind = o_items[s_id]["type"]
        if s_kind == "loopbegin":
            i_depth += 1
        elif s_kind == "loopend":
            i_depth -= 1
            if not i_depth:
                return s_id
        elif s_kind == "branch":
            break
        s_id = o_items[s_id].get("one", "")
    return ""


def a_loops_validate(o_items, a_entries, s_label):
    """Стек ожидаемых loopend на входе в узел одинаков для всех путей."""
    o_seen, o_owners = {}, {}
    a_todo = [(s_id, ()) for s_id in a_entries]
    while a_todo:
        s_id, a_stack = a_todo.pop()
        # Нативный break допустим ровно в точку сразу после loopend.
        if a_stack and s_id == o_items[a_stack[-1]]["one"]:
            a_stack = a_stack[:-1]
        if s_id in o_seen:
            if o_seen[s_id] != a_stack:
                return [f"{s_label}: узел {s_id}: путь обходит границу цикла loopbegin/loopend"]
            continue
        o_seen[s_id] = a_stack
        s_kind = o_items[s_id]["type"]
        if s_kind == "loopbegin":
            s_end = s_loop_end_find(o_items, s_id)
            if not s_end or s_end in o_owners:
                return [f"{s_label}: у loopbegin {s_id} нет собственной пары loopend"]
            o_owners[s_end] = s_id
            a_stack += (s_end,)
        elif s_kind == "loopend":
            if not a_stack or a_stack[-1] != s_id:
                return [f"{s_label}: loopend {s_id} без парного loopbegin"]
            a_stack = a_stack[:-1]
        elif a_stack and s_kind in ("branch", "end"):
            return [f"{s_label}: переход к {s_id} обходит loopend {a_stack[-1]}"]
        a_todo.extend((s_next, a_stack) for s_next in flow_successors(o_items, s_id))
    return []


def check_drakon(doc, label="диаграмма"):
    """Вернуть (errors, remarks) — списки строк."""
    errors, remarks = [], []
    if not isinstance(doc, dict):
        return ["%s: корень не объект" % label], []
    if doc.get("type") != "drakon":
        errors.append('%s: type должен быть "drakon", а не %r' % (label, doc.get("type")))
    items = items_of(doc)
    if not items:
        return errors + ["%s: пустые или отсутствующие items" % label], remarks

    for field in doc:
        if field not in ROOT_FIELDS:
            errors.append("%s: неизвестное поле корня %r" % (label, field))

    style = doc.get("style", "")
    if not isinstance(style, str):
        errors.append("%s: style должен быть строкой" % label)
    elif style.strip():
        try:
            parsed = json.loads(style)
            if not isinstance(parsed, dict):
                errors.append("%s: style должен быть JSON-объектом в строке" % label)
        except ValueError:
            errors.append("%s: style не парсится как JSON" % label)

    for node_id, node in items.items():
        if not isinstance(node, dict):
            errors.append("%s: узел %s не объект" % (label, node_id))
            continue
        kind = node.get("type")
        if not isinstance(kind, str) or kind not in ICON_TYPES:
            errors.append("%s: узел %s: неизвестный тип %r" % (label, node_id, kind))
            continue
        for field in node:
            if field not in NODE_FIELDS[kind]:
                errors.append("%s: узел %s (%s): неизвестное поле %r"
                              % (label, node_id, kind, field))
        content = node.get("content", "")
        if not isinstance(content, str):
            errors.append("%s: узел %s: content должен быть строкой" % (label, node_id))
        elif kind in ("loopbegin", "question", "select") and not content.strip():
            errors.append("%s: узел %s (%s): нужен текст" % (label, node_id, kind))
        if kind == "question" and (type(node.get("flag1")) is not int or node["flag1"] not in (0, 1)):
            errors.append("%s: вопрос %s: flag1 должен быть 0 или 1" % (label, node_id))
        if kind in SINK_TYPES and "one" in node:
            errors.append("%s: узел %s (%s): лишнее one" % (label, node_id, kind))
        if "two" in node and kind not in ("question", "case", "parbegin", "junction"):
            errors.append("%s: узел %s (%s): лишнее two" % (label, node_id, kind))
        node_style = node.get("style", "")
        if not isinstance(node_style, str):
            errors.append("%s: узел %s: style должен быть строкой" % (label, node_id))
        a_fields = LINK_FIELDS.get(kind, ())
        if kind in ("case", "parbegin") and "two" in node:
            a_fields += ("two",)
        for field in a_fields:
            target = node.get(field)
            if target is None:
                errors.append("%s: узел %s (%s): нет обязательного поля %s"
                              % (label, node_id, kind, field))
            elif not isinstance(target, str) or target not in items:
                errors.append("%s: узел %s (%s): %s указывает на несуществующий узел %r"
                              % (label, node_id, kind, field, target))
        side = node.get("side")
        if side is not None:
            if kind != "action":
                errors.append("%s: узел %s (%s): side бывает только у action"
                              % (label, node_id, kind))
            elif not isinstance(side, str) or side not in items:
                errors.append("%s: узел %s: side указывает на несуществующий узел %r"
                              % (label, node_id, side))
            elif not isinstance(items[side], dict) or items[side].get("type") != "duration":
                errors.append("%s: узел %s: side должен указывать на duration" % (label, node_id))
        if kind == "branch":
            branch_id = node.get("branchId")
            if not isinstance(branch_id, int) or isinstance(branch_id, bool):
                errors.append("%s: ветка %s: branchId должен быть целым числом" % (label, node_id))
        if kind == "callout":
            for field in ("left", "top", "width", "height", "px", "py", "zIndex"):
                value = node.get(field)
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    errors.append("%s: выноска %s: поле %s должно быть числом"
                                  % (label, node_id, field))

    headers = [i for i, n in items.items() if isinstance(n, dict) and n.get("type") == "header"]
    ends = [i for i, n in items.items() if isinstance(n, dict) and n.get("type") == "end"]
    branches = [(i, n) for i, n in items.items()
                if isinstance(n, dict) and n.get("type") == "branch"]
    if len(headers) != 1:
        errors.append("%s: должен быть ровно один header, найдено %d" % (label, len(headers)))
    if len(ends) != 1:
        errors.append("%s: должен быть ровно один end, найдено %d" % (label, len(ends)))
    if not branches:
        errors.append("%s: нет ни одной ветки (branch)" % label)
    else:
        ids = sorted(n.get("branchId") for _, n in branches
                     if isinstance(n.get("branchId"), int) and not isinstance(n.get("branchId"), bool))
        if len(ids) != len(branches):
            pass  # уже сообщено выше
        elif len(set(ids)) != len(ids):
            errors.append("%s: дублирующиеся branchId" % label)
        elif ids and ids[0] == 0 and ids != list(range(len(ids))):
            errors.append("%s: разрывы в нумерации веток: %s" % (label, ids))
        elif ids and ids[0] != 0:
            remarks.append("%s: силуэт без главной ветки 0 (нативный стиль редактора)" % label)

    if errors:
        return errors, remarks

    # select -> case, case -> case
    for node_id, node in items.items():
        if not isinstance(node, dict):
            continue
        if node.get("type") == "select":
            first = node.get("one")
            if isinstance(first, str) and first in items:
                if items[first].get("type") != "case":
                    errors.append("%s: select %s должен указывать на case" % (label, node_id))
        if node.get("type") == "case":
            nxt = node.get("two")
            if isinstance(nxt, str) and nxt in items:
                if items[nxt].get("type") != "case":
                    errors.append("%s: case %s: two должен вести на case" % (label, node_id))

        if node.get("type") == "parbegin" and "two" in node:
            if items[node["two"]]["type"] != "parbegin":
                errors.append("%s: parbegin %s: two должен вести на parbegin" % (label, node_id))

    # duration обязан быть привязан ровно к одному action.side
    referenced = set()
    for node_id, node in items.items():
        if isinstance(node, dict) and node.get("type") == "action" and isinstance(node.get("side"), str):
            if node["side"] in referenced:
                errors.append("%s: duration %s привязан к двум действиям" % (label, node["side"]))
            referenced.add(node["side"])
    for node_id, node in items.items():
        if isinstance(node, dict) and node.get("type") == "duration" and node_id not in referenced:
            errors.append("%s: duration %s ни к чему не привязан (нет action.side)" % (label, node_id))

    # arrow-loop без текста
    for node_id, node in items.items():
        if isinstance(node, dict) and node.get("type") == "arrow-loop":
            if node.get("content", "") not in ("", None):
                errors.append("%s: arrow-loop %s должен быть без текста" % (label, node_id))

    if errors:
        return errors, remarks

    # --- анализ потока ---
    flow_ids = [i for i, n in items.items()
                if isinstance(n, dict) and n.get("type") in FLOW_TYPES]
    entries = [i for i, _ in branches]
    reachable = set()
    stack = list(entries)
    while stack:
        current = stack.pop()
        if current in reachable or current not in items:
            continue
        reachable.add(current)
        stack.extend(flow_successors(items, current))
    for node_id in flow_ids:
        if node_id not in reachable:
            errors.append("%s: узел %s недостижим ни из одной ветки" % (label, node_id))

    end_id = ends[0] if ends else None
    if end_id is not None:
        through = [i for i, n in items.items()
                   if isinstance(n, dict)
                   and (n.get("type") in FLOW_TYPES or n.get("type") == "comment")]
        can_finish = {end_id}
        changed = True
        while changed:
            changed = False
            for node_id in through:
                if node_id not in can_finish and \
                        any(s in can_finish for s in flow_successors(items, node_id)):
                    can_finish.add(node_id)
                    changed = True
        for node_id in flow_ids:
            if node_id not in can_finish:
                errors.append("%s: из узла %s нет пути в end" % (label, node_id))

    # end только в последней ветке: ранняя ветка в end ломает connectBranch
    # движка (head.right is busy). Хвост ранней ветки уходит вправо, на branch.
    if end_id is not None and len(branches) > 1:
        ordered = sorted(branches, key=lambda pair: pair[1].get("branchId", 0))
        for branch_node_id, branch_node in ordered[:-1]:
            seen = set()
            stack = [branch_node.get("one")]
            while stack:
                current = stack.pop()
                if not isinstance(current, str) or current not in items or current in seen:
                    continue
                seen.add(current)
                if items[current].get("type") == "branch":
                    continue
                if current == end_id:
                    errors.append("%s: ветка %s ведёт в end раньше последней ветки"
                                  % (label, branch_node_id))
                    break
                stack.extend(flow_successors(items, current))

    for node_id, node in items.items():
        if isinstance(node, dict) and node.get("type") == "question":
            target = node.get("one")
            if isinstance(target, str) and items.get(target, {}).get("type") == "branch":
                remarks.append("%s: вопрос %s: one ведёт на ветку — проверьте render"
                               % (label, node_id))

    # циклы допустимы только через явные линейные иконки:
    # arrow-loop (переход), loopbegin/loopend (скобки цикла)
    def find_bad_cycle():
        color = {}
        trail = []
        allowed = {"arrow-loop", "loopbegin", "loopend"}

        def visit(node_id):
            color[node_id] = 1
            trail.append(node_id)
            for succ in flow_successors(items, node_id):
                if items[succ].get("type") not in FLOW_TYPES \
                        and items[succ].get("type") != "comment":
                    continue
                if color.get(succ) == 1:
                    cycle = trail[trail.index(succ):] + [succ]
                    natural = items[succ].get("type") == "branch"
                    if not natural and not any(
                            items[c].get("type") in allowed for c in cycle):
                        return cycle
                elif color.get(succ) is None:
                    found = visit(succ)
                    if found:
                        return found
            trail.pop()
            color[node_id] = 2
            return None

        for node_id in flow_ids:
            if color.get(node_id) is None:
                found = visit(node_id)
                if found:
                    return found
        return None

    bad_cycle = find_bad_cycle()
    if bad_cycle:
        errors.append("%s: неструктурированный цикл без arrow-loop: %s"
                      % (label, " -> ".join(bad_cycle)))

    errors.extend(a_loops_validate(items, entries, label))

    # --- языковые правила ДРАКОН ---
    for node_id, node in items.items():
        if not isinstance(node, dict):
            continue
        content = node.get("content", "")
        if not isinstance(content, str) or not content.strip():
            continue
        if node.get("type") == "question":
            for pattern, name in QUESTION_FORBIDDEN:
                if pattern.search(content):
                    remarks.append("%s: вопрос %s содержит %s: %r"
                                   % (label, node_id, name, content))
                    break
        if node.get("type") == "select" and content.strip().endswith("?"):
            remarks.append("%s: выбор %s — переключатель, знак вопроса не нужен: %r"
                           % (label, node_id, content))
        if node.get("type") == "action" and content.strip().endswith((".", ":", ";")):
            remarks.append("%s: действие %s лучше без знака в конце: %r"
                           % (label, node_id, content))
    return errors, remarks


def check_graf(doc, label="карта"):
    errors = []
    if not isinstance(doc, dict):
        return ["%s: корень не объект" % label]
    if doc.get("type") != "graf":
        errors.append('%s: type должен быть "graf"' % label)
    items = items_of(doc)
    if not items:
        return errors + ["%s: пустые items" % label]
    for node_id, node in items.items():
        if not isinstance(node, dict):
            errors.append("%s: узел %s не объект" % (label, node_id))
            continue
        if node.get("type") not in ("idea", "ridea", "conclusion"):
            errors.append("%s: узел %s: неизвестный тип %r" % (label, node_id, node.get("type")))
        if not isinstance(node.get("content", ""), str):
            errors.append("%s: узел %s: content должен быть строкой" % (label, node_id))
        parent = node.get("parent")
        if parent != "root" and (not isinstance(parent, str) or parent not in items):
            errors.append("%s: узел %s: parent указывает на несуществующий узел" % (label, node_id))
    # ацикличность
    for node_id in items:
        seen, current = set(), node_id
        while isinstance(current, str) and current in items and current != "root":
            if current in seen:
                errors.append("%s: цикл в parent у узла %s" % (label, node_id))
                break
            seen.add(current)
            current = items[current].get("parent")
    return errors


# --------------------------------------------------------------------------
# DSL: компактный текст вместо ручного JSON
#
#   # Заголовок            заголовок диаграммы (первая строка)
#   > Комментарий          иконка-комментарий к следующему узлу
#   * Выноска              свободная выноска
#   @ Ветка                ветка силуэта (без @ — одна неявная ветка 0)
#   Действие               action
#   ? Вопрос?              question
#     да: / нет:           ветки вопроса (также yes:/no:)
#   $ Выбор                select
#     = Вариант            case (пустой = вариант по умолчанию)
#   ~ Цикл                 loopbegin...loopend (тело — вложенные строки)
#   ^                      стрелка-переход; внутри ~ — возврат к началу цикла
#   % Длительность         side-подпись действия (ребёнок действия)
#   + Вставка / & Адрес    insertion / address
# --------------------------------------------------------------------------

class DslError(Exception):
    pass


MARKER_STARTS = set("#>*@$=~?%+&^<>!")


def escape_content(text):
    """Экранировать контент для DSL: бэкслэши, переводы строк, ведущий маркер."""
    escaped = text.replace("\\", "\\\\").replace("\n", "\\n")
    if escaped[:1] in MARKER_STARTS:
        escaped = "\\" + escaped
    return escaped


def unescape_content(text):
    """Обратное преобразование escape_content."""
    if len(text) > 1 and text[0] == "\\" and text[1] in MARKER_STARTS:
        text = text[1:]
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text) and text[i + 1] in ("\\", "n"):
            out.append("\\" if text[i + 1] == "\\" else "\n")
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


class Line:
    __slots__ = ("kind", "text", "children", "lineno")

    def __init__(self, kind, text):
        self.kind = kind
        self.text = text
        self.children = []


def parse_dsl(text):
    """Разобрать DSL-текст в дерево Line. Бросает DslError."""
    raw = []
    for lineno, source in enumerate(text.split("\n"), 1):
        if not source.strip():
            continue
        expanded = source.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip(" "))
        body = expanded.strip()
        if body.startswith("#"):
            kind, content = "title", body[1:].strip()
        elif body.startswith(">>"):
            kind, content = "simpleoutput", body[2:].strip()
        elif body.startswith(">"):
            kind, content = "comment", body[1:].strip()
        elif body.startswith("*"):
            kind, content = "callout", body[1:].strip()
        elif body.startswith("@"):
            kind, content = "branch", body[1:].strip()
        elif body.startswith("$"):
            kind, content = "select", body[1:].strip()
        elif body.startswith("="):
            kind, content = "case", body[1:].strip()
        elif body.startswith("~"):
            kind, content = "loop", body[1:].strip()
        elif body.startswith("?"):
            kind, content = "question", body[1:].strip()
        elif body.startswith("%"):
            kind, content = "duration", body[1:].strip()
        elif body.startswith("<<"):
            kind, content = "simpleinput", body[2:].strip()
        elif body.startswith("+"):
            kind, content = "insertion", body[1:].strip()
        elif body.startswith("&"):
            kind, content = "address", body[1:].strip()
        elif body.startswith("!pause "):
            kind, content = "pause", body[7:].strip()
        elif body.startswith("!timer "):
            kind, content = "timer", body[7:].strip()
        elif body.startswith("!endctrl "):
            kind, content = "ctrlend", body[9:].strip()
        elif body.startswith("!ctrl "):
            kind, content = "ctrlstart", body[6:].strip()
        elif body == "!par" or body.startswith("!par "):
            kind, content = "par", body[4:].strip()
        elif body.rstrip(":").strip().lower() in ("ветка", "branch") and body.rstrip().endswith(":"):
            kind, content = "parbranch", ""
        elif body in ("^", "^ "):
            kind, content = "jump", ""
        elif body.rstrip(":").strip().lower() in ("да", "нет", "yes", "no") and body.rstrip().endswith(":"):
            word = body.rstrip(":").strip().lower()
            kind = "yes" if word in ("да", "yes") else "no"
            rest = body.split(":", 1)[1].strip()
            if rest:
                raise DslError("строка %d: после %s: не должно быть текста" % (lineno, body))
            content = ""
        else:
            kind, content = "action", body
        if kind not in ("yes", "no", "jump"):
            content = unescape_content(content)
        raw.append((indent, kind, content, lineno))

    roots = []
    stack = [(-1, roots)]
    for indent, kind, content, lineno in raw:
        if kind == "title" and (roots or indent != 0):
            raise DslError("строка %d: заголовок # только первой строкой" % lineno)
        while stack and indent <= stack[-1][0]:
            stack.pop()
        if not stack:
            raise DslError("строка %d: неверный отступ" % lineno)
        node = Line(kind, content)
        node.lineno = lineno
        stack[-1][1].append(node)
        if kind != "title":
            stack.append((indent, node.children))
    return roots


# --------------------------------------------------------------------------
# Раскладка выносок (*): метрики движка DrakonHub
# --------------------------------------------------------------------------
# Проверено по drakon_canvas.js: текст выноски — 14px Arial, padding 10,
# line-height 1.3 (≈18.19px); перенос не шире 400 (config.maxWidth), в
# canvas-режиме — по width - 2*10. Оценка консервативная: символ шире
# настоящего, строка выше настоящей, поэтому плашка не меньше текста и ряд
# не наезжает сам на себя.
CALLOUT_CHAR = 8.5           # ширина символа 14px Arial с запасом вверх
CALLOUT_PAD = 10             # padding плашки (движок)
CALLOUT_LINE_HEIGHT = 19     # 14px * 1.3 = 18.19, округляем вверх
CALLOUT_WIDTH_MIN = 140
CALLOUT_WIDTH_MAX = 400      # предел переноса текста движком
CALLOUT_ROW_LEFT = -200      # левый край первой колонки диаграммы
CALLOUT_ROW_BOTTOM = -100    # нижняя кромка ряда: выше заголовка в 2-3 строки
CALLOUT_TAIL = 40            # хвост-указатель вниз; конец ряда ≈ на -60
CALLOUT_GAP = 16


def _wrap_lines(text, per_line):
    """Число строк при переносе по словам: движок режет слова так же."""
    lines, used = 0, 0
    for word in text.split() or [""]:
        while len(word) > per_line:
            word = word[per_line:]
            lines += 1
            used = 0
        if used == 0:
            used = len(word)
            lines += 1
        elif used + 1 + len(word) <= per_line:
            used += 1 + len(word)
        else:
            lines += 1
            used = len(word)
    return max(lines, 1)


def callout_box(text):
    """Ширина и высота плашки выноски под текст (оценка по движку)."""
    one_line = len(text) * CALLOUT_CHAR + 2 * CALLOUT_PAD
    width = min(CALLOUT_WIDTH_MAX,
                max(CALLOUT_WIDTH_MIN, ((one_line + 7) // 8) * 8))
    per_line = max(int((width - 2 * CALLOUT_PAD) / CALLOUT_CHAR), 1)
    height = 2 * CALLOUT_PAD + _wrap_lines(text, per_line) * CALLOUT_LINE_HEIGHT
    return width, max(height, 40)


class Builder:
    def __init__(self):
        self.items = {}
        self.counter = 0
        self.loop_stack = []
        self.callout_x = CALLOUT_ROW_LEFT

    def new_id(self):
        self.counter += 1
        return str(self.counter)

    def add(self, kind, **fields):
        node_id = self.new_id()
        node = {"type": kind, "style": ""}
        node.update(fields)
        self.items[node_id] = node
        return node_id

    def add_callout(self, text):
        """Добавить выноску: плашки раскладываются рядом НАД диаграммой.

        Движок не связывает выноску с иконкой (noConnect['callout']), поэтому
        «привязанность» даёт раскладка: ряд над заголовком (хвосты смотрят
        вниз, на схему), плашки не наезжают друг на друга. Раньше все выноски
        получали одни и те же координаты и ложились друг на друга. Размер
        плашки — оценка под перенос текста движком (см. callout_box).
        """
        width, height = callout_box(text)
        left = self.callout_x
        self.callout_x = left + width + CALLOUT_GAP
        return self.add("callout", content=text, left=left,
                        top=CALLOUT_ROW_BOTTOM - height, width=width,
                        height=height, px=width // 2,
                        py=height + CALLOUT_TAIL, zIndex=1)


def build_diagram(roots):
    """Построить .drakon dict из дерева Line. Бросает DslError."""
    builder = Builder()
    end_id = builder.add("end")
    title = ""
    top = list(roots)
    if top and top[0].kind == "title":
        title = top[0].text
        top = top[1:]
    header_id = builder.add("header")
    if title:
        builder.items[header_id]["content"] = title
    doc = {"type": "drakon", "items": builder.items, "style": ""}
    if title:
        doc["name"] = title

    for node in top:
        if node.kind == "callout":
            builder.add_callout(node.text)

    branches = [n for n in top if n.kind == "branch"]
    if branches:
        if any(n.kind not in ("branch", "callout", "comment") for n in top):
            raise DslError("верхний уровень: либо ветки @, либо общий поток без них")
        # Каждая фаза получает уже построенное продолжение. Оба плеча
        # вопроса, все варианты и выход из цикла ведут к одной цели.
        s_next = end_id
        for node in reversed(top):
            if node.kind == "branch":
                s_next = build_construct(builder, node, s_next)
            elif node.kind == "comment":
                builder.add("comment", content=node.text, one=s_next)
    else:
        implicit = Line("branch", "")
        implicit.children = [n for n in top if n.kind != "callout"]
        entry = build_block(builder, implicit.children, end_id)
        builder.add("branch", branchId=0, one=entry or end_id)

    # Перенумеровать ветки: вложенные создаются внутри build_block раньше
    # верхнеуровневых, поэтому порядок создания обратному порядку слева
    # направо (правило 6). Проверено: прямой порядок даёт head.right is busy.
    branch_ids = [i for i, n in builder.items.items() if n["type"] == "branch"]
    for number, node_id in enumerate(reversed(branch_ids)):
        builder.items[node_id]["branchId"] = number

    return doc


def build_block(builder, lines, cont):
    """Построить цепочку; вернуть entry (или None для пустой). Справа налево."""
    nxt = cont
    for line in reversed(lines):
        nxt = build_construct(builder, line, nxt)
    return nxt


def build_construct(builder, line, cont):
    kind, text = line.kind, line.text
    if kind == "comment":
        return builder.add("comment", content=text, one=cont)
    if kind == "callout":
        builder.add_callout(text)
        return cont
    if kind == "action":
        side = None
        for child in line.children:
            if child.kind != "duration":
                raise DslError("у действия только %%-подпись, а не %r" % child.kind)
            side = builder.add("duration", content=child.text)
        fields = {"content": text, "one": cont}
        if side is not None:
            fields["side"] = side
        return builder.add("action", **fields)
    if kind in ("insertion", "address", "simpleinput", "simpleoutput",
                 "input", "output", "shelf", "process",
                 "timer", "pause", "ctrlstart", "ctrlend"):
        if line.children:
            raise DslError("%r не имеет вложенных строк" % kind)
        native = {"simpleinput": "simpleinput", "simpleoutput": "simpleoutput",
                  "input": "input", "output": "output"}.get(kind, kind)
        return builder.add(native, content=text, one=cont)
    if kind == "par":
        parend = builder.add("parend", one=cont)
        branches = []
        for child in line.children:
            if child.kind != "parbranch":
                raise DslError("у параллельного блока только ветка: подблоки")
            entry = build_block(builder, child.children, parend) or parend
            branches.append(entry)
        if len(branches) < 2:
            raise DslError("у параллельного блока минимум две ветки")
        prev = None
        for index in reversed(range(len(branches))):
            fields = {"one": branches[index]}
            if index == 0 and text:
                fields["content"] = text
            if prev is not None:
                fields["two"] = prev
            prev = builder.add("parbegin", **fields)
        return prev
    if kind == "branch":
        entry = build_block(builder, line.children, cont)
        return builder.add("branch", branchId=0, content=text, one=entry or cont)
    if kind == "question":
        yes_lines, no_lines = [], []
        for child in line.children:
            if child.kind == "yes":
                yes_lines.extend(child.children)
            elif child.kind == "no":
                no_lines.extend(child.children)
            else:
                raise DslError("у вопроса только да:/нет: блоки")
        yes_entry = build_block(builder, yes_lines, cont)
        no_entry = build_block(builder, no_lines, cont)
        return builder.add("question", flag1=1, content=text,
                           one=yes_entry or cont, two=no_entry or cont)
    if kind == "select":
        cases = [c for c in line.children if c.kind == "case"]
        if not cases or len(cases) != len(line.children):
            raise DslError("у выбора только = варианты")
        first_id, prev_id = None, None
        for case in cases:
            body = build_block(builder, case.children, cont)
            case_id = builder.add("case", content=case.text, one=body or cont)
            if prev_id is not None:
                builder.items[prev_id]["two"] = case_id
            if first_id is None:
                first_id = case_id
            prev_id = case_id
        return builder.add("select", content=text, one=first_id)
    if kind == "loop":
        loop_end = builder.add("loopend", one=cont)
        loop_begin = builder.add("loopbegin", content=text, one=loop_end)
        builder.loop_stack.append((loop_end, loop_begin))
        body = build_block(builder, line.children, loop_end)
        builder.items[loop_begin]["one"] = body or loop_end
        builder.loop_stack.pop()
        return loop_begin
    if kind == "jump":
        if line.children:
            target = builder.loop_stack[-1][1] if builder.loop_stack else cont
            entry = build_block(builder, line.children, target)
            return builder.add("arrow-loop", one=entry or target)
        target = cont
        if builder.loop_stack and target == builder.loop_stack[-1][0]:
            target = builder.loop_stack[-1][1]
        return builder.add("arrow-loop", one=target)
    if kind == "duration":
        raise DslError("% вне действия запрещён")
    raise DslError("неизвестная конструкция: %r" % kind)


# --------------------------------------------------------------------------
# Сериализатор: диаграмма -> DSL (каноническая форма)
# --------------------------------------------------------------------------

def compute_ipdom(items, flow_ids, end_id):
    """Непосредственные пост-доминаторы (итеративный data-flow, графы маленькие)."""
    nodes = [n for n in flow_ids if n in items]
    universe = set(nodes) | {end_id}
    pdom = {n: set(universe) for n in nodes}
    if end_id in items:
        pdom[end_id] = {end_id}
    # Рёбра на комментарий проскакиваем до настоящей иконки: иначе такой
    # преемник (комментария нет в universe) отбрасывается, и пост-доминатор
    # схлопывается на соседнюю иконку — канон уводит её из ветки.
    succs = {}
    for n in nodes:
        targets = []
        for succ in flow_successors(items, n):
            real = flow_target(items, succ)
            if real is not None and real in universe and real not in targets:
                targets.append(real)
        succs[n] = targets
    if end_id in items:
        succs[end_id] = []
    for _ in range(len(nodes) + 2):
        changed = False
        for node in nodes:
            if node == end_id:
                continue
            if succs[node]:
                merged = set(universe)
                for succ in succs[node]:
                    merged &= pdom.get(succ, set(universe))
            else:
                merged = {end_id} if end_id in items else set()
            new = {node} | merged
            if new != pdom[node]:
                pdom[node] = new
                changed = True
        if not changed:
            break
    ipdom = {}
    for node in nodes:
        strict = pdom[node] - {node}
        best = None
        for cand in strict:
            # Ближайший строгий пост-доминатор: все остальные кандидаты
            # стоят ПОСЛЕ него, то есть лежат в его множестве pdom.
            if all(other == cand or other in pdom.get(cand, set()) for other in strict):
                best = cand
                break
        ipdom[node] = best
    return ipdom


class Serializer:
    def __init__(self, items):
        self.items = items
        self.lines = []
        self.emitted = set()
        self.comment_map = {}
        for node_id, node in items.items():
            if node.get("type") == "comment":
                target = node.get("one")
                if isinstance(target, str):
                    self.comment_map.setdefault(target, []).append(node_id)
        flow_ids = [i for i, n in items.items() if n.get("type") in FLOW_TYPES]
        ends = [i for i, n in items.items() if n.get("type") == "end"]
        self.ipdom = compute_ipdom(items, flow_ids, ends[0] if ends else None)

    def emit(self, indent, text):
        self.lines.append("  " * indent + text)

    def emit_comments(self, target, indent):
        for comment_id in sorted(self.comment_map.get(target, [])):
            self.emit_comments(comment_id, indent)
            content = self.items[comment_id].get("content", "")
            self.emit(indent, "> " + escape_content(content))
            self.emitted.add(comment_id)

    def question_sides(self, node):
        if node.get("flag1"):
            return node.get("one"), node.get("two")
        return node.get("two"), node.get("one")

    def ser_seq(self, start, stop, indent):
        current = start
        while current and current != stop and current not in self.emitted:
            node = self.items.get(current)
            if node is None:
                return
            kind = node.get("type")
            # Следующую верхнюю фазу напечатает внешний обход без отступа.
            if kind == "end" or (kind == "branch" and stop is None and indent == 1):
                return
            if kind in ("comment", "callout", "duration", "header"):
                current = node.get("one")
                continue
            if kind == "loopend":
                current = node.get("one")
                continue
            self.emitted.add(current)
            self.emit_comments(current, indent)
            content = node.get("content", "")
            if kind in ("action", "insertion", "address", "simpleinput",
                          "simpleoutput", "input", "output", "shelf", "process",
                          "timer", "pause", "ctrlstart", "ctrlend"):
                prefix = {"action": "", "insertion": "+ ", "address": "& ",
                          "simpleinput": "<< ", "simpleoutput": ">> ",
                          "input": "<< ", "output": ">> ",
                          "timer": "!timer ", "pause": "!pause ",
                          "ctrlstart": "!ctrl ", "ctrlend": "!endctrl "}.get(kind, "")
                self.emit(indent, prefix + escape_content(content))
                side = node.get("side")
                if isinstance(side, str) and side in self.items:
                    self.emitted.add(side)
                    self.emit(indent + 1, "% " + escape_content(
                        self.items[side].get("content", "")))
                current = node.get("one")
            elif kind == "parbegin":
                self.emit(indent, ("!par " + escape_content(content)).rstrip())
                # цепочка parbegin: ветки — их one; слияние — parend, куда ведут ветки
                par_nodes, branches, tail = [], [], current
                while isinstance(tail, str) and tail in self.items \
                        and self.items[tail].get("type") == "parbegin" \
                        and tail not in par_nodes:
                    par_nodes.append(tail)
                    branches.append(self.items[tail].get("one"))
                    tail = self.items[tail].get("two")
                conv = None
                for entry in branches:
                    target = self.items.get(entry, {}).get("one") if entry else None
                    if isinstance(target, str) and target in self.items \
                            and self.items[target].get("type") == "parend":
                        conv = target
                        break
                if conv is None:
                    conv = self.ipdom.get(current)
                for par_id in par_nodes:
                    self.emitted.add(par_id)
                for entry in branches:
                    self.emit(indent + 1, "ветка:")
                    self.ser_subtree(entry, conv, indent + 2)
                # parend не помечаем заранее: цикл сам пройдёт его насквозь
                # (parend -> one), иначе условие «current not in emitted»
                # обрывает обход и хвост после блока теряется.
                current = conv
            elif kind == "parend":
                current = node.get("one")
            elif kind == "arrow-loop":
                self.emit(indent, "^")
                current = node.get("one")
            elif kind == "branch":
                self.emit(indent, "@ " + escape_content(content))
                current = node.get("one")
                indent += 1
            elif kind == "question":
                self.emit(indent, "? " + escape_content(content))
                yes_id, no_id = self.question_sides(node)
                conv = self.ipdom.get(current)
                self.emit(indent + 1, "да:")
                self.ser_subtree(yes_id, conv, indent + 2)
                self.emit(indent + 1, "нет:")
                self.ser_subtree(no_id, conv, indent + 2)
                current = conv
            elif kind == "select":
                self.emit(indent, "$ " + escape_content(content))
                conv = self.ipdom.get(current)
                # case — не точка слияния: ipdom выбора всегда первый case
                # (через него проходят все пути), пропускаем case-узлы вниз.
                while isinstance(conv, str) and conv in self.items \
                        and self.items[conv].get("type") == "case":
                    conv = self.ipdom.get(conv)
                case_id = node.get("one")
                while isinstance(case_id, str) and case_id in self.items \
                        and self.items[case_id].get("type") == "case" \
                        and case_id not in self.emitted:
                    self.emitted.add(case_id)
                    self.emit_comments(case_id, indent + 1)
                    self.emit(indent + 1, ("= " + escape_content(
                        self.items[case_id].get("content", ""))).rstrip())
                    self.ser_subtree(self.items[case_id].get("one"), conv, indent + 2)
                    case_id = self.items[case_id].get("two")
                current = conv
            elif kind == "loopbegin":
                self.emit(indent, "~ " + escape_content(content))
                conv = s_loop_end_find(self.items, current)
                if not conv:
                    raise DslError("у loopbegin %s нет парного loopend" % current)
                self.ser_subtree(node.get("one"), conv, indent + 1)
                current = conv
            else:
                current = node.get("one")

    def ser_subtree(self, start, stop, indent):
        if start and start != stop:
            self.ser_seq(start, stop, indent)


def encounter_order(items, branch_ids):
    """Порядок веток для сериализации: сначала источники, потом обход one-first.

    Источник — ветка, в которую нет прыжков из других веток (обычно главная).
    Порядок детерминирован структурой графа и контентом, поэтому одинаков
    для исходной и пересобранной диаграмм.
    """
    reaching = {}
    for root in branch_ids:
        seen, found, stack = set(), set(), [root]
        while stack:
            current = stack.pop()
            if current in seen or current not in items:
                continue
            seen.add(current)
            if items[current].get("type") == "branch" and current != root:
                found.add(current)
            stack.extend(flow_successors(items, current))
        reaching[root] = found

    def skey(branch_id):
        return (items[branch_id].get("content", ""), branch_id)

    sources = [b for b in branch_ids
               if not any(b in reaching[o] for o in branch_ids if o != b)]
    roots = sorted(sources, key=skey) + \
        sorted([b for b in branch_ids if b not in sources], key=skey)
    order, seen = [], set()
    for root in roots:
        stack = [root]
        while stack:
            current = stack.pop()
            if current in seen or current not in items:
                continue
            seen.add(current)
            if items[current].get("type") == "branch":
                order.append(current)
            stack.extend(reversed(flow_successors(items, current)))
    return order


def diagram_to_dsl(doc):
    """Диаграмма -> канонический DSL-текст. Бросает DslError."""
    items = items_of(doc)
    if not items:
        raise DslError("пустые items")
    headers = [n for n in items.values() if n.get("type") == "header"]
    branches = [(i, n) for i, n in items.items() if n.get("type") == "branch"]
    if len(headers) != 1:
        raise DslError("нужен ровно один header")
    if not branches:
        raise DslError("нет ни одной ветки")
    ser = Serializer(items)
    title = doc.get("name") or headers[0].get("content", "")
    if title:
        ser.emit(0, "# " + escape_content(title))
    ordered = encounter_order(items, [i for i, _ in branches])
    single_implicit = len(ordered) == 1 and not items[ordered[0]].get("content", "")
    for node_id in ordered:
        branch = items[node_id]
        if node_id in ser.emitted:
            continue
        if single_implicit:
            base = 1
        else:
            ser.emit_comments(node_id, 0)
            ser.emit(0, "@ " + branch.get("content", ""))
            base = 1
        ser.emitted.add(node_id)
        if single_implicit:
            ser.emit_comments(node_id, 1)
        ser.ser_seq(branch.get("one"), None, base)
    # Номера узлов — строки; с 8+ выносками лексикографический порядок
    # («10» < «3») выносил последнюю выноску вперёд и ломал канон.
    def node_order(node_id):
        return (0, int(node_id), "") if node_id.isdigit() else (1, 0, node_id)

    for node_id in sorted(ser.items, key=node_order):
        node = ser.items[node_id]
        if node.get("type") == "callout" and node_id not in ser.emitted:
            ser.emitted.add(node_id)
            ser.emit(0, "* " + escape_content(node.get("content", "")))
    return "\n".join(ser.lines)


def graf_to_outline(doc):
    """Ментальная карта -> план текстом."""
    items = items_of(doc)
    children = {}
    for node_id, node in items.items():
        parent = node.get("parent", "root")
        children.setdefault(parent, []).append(node_id)
    for key in children:
        children[key].sort(key=lambda i: (items[i].get("ordinal", 0), i))
    lines = []

    def visit(node_id, depth):
        node = items[node_id]
        lines.append("  " * depth + "- " + node.get("content", ""))
        for child in children.get(node_id, []):
            visit(child, depth + 1)

    for root in children.get("root", []):
        visit(root, 0)
    return "\n".join(lines)