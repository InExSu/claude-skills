#!/usr/bin/env python3
"""sil_compile: .sil (control states) -> .drakon silhouette, fast path.

No browser, no Node, no Playwright. Only Python 3 standard library and the
structural checker from drakon_format.py.

Input format (.sil)
-------------------
    # Заголовок диаграммы
    @ StateId Подпись состояния
      Действие в этом состоянии
      ? Атомарный вопрос?
        да -> OtherState
        нет -> ThirdState
      -> OtherState            (явный переход в конце состояния)

Rules enforced by the compiler:
  * state ids are unique; each state is a separate silhouette branch;
  * a transition target must be a declared state;
  * the graph must be acyclic: cycles are collapsed into one state first
    (see SKILL.md), because a back edge breaks the DrakonHub layout;
  * transitions go forward in topological order, so every `end` sits in the
    last (terminal) branch;
  * terminal states have no outgoing transitions; the compiler appends the
    final `КОНЕЦ` branch with the only `end` automatically.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from drakon_format import (  # noqa: E402
    DslError,
    check_drakon,
    diagram_to_dsl,
    load_doc,
    save_doc,
)

STATE_RE = re.compile(r"^@\s*([\w.\-]+)(?:\s+(.*))?$")
TRANS_RE = re.compile(r"^->\s*([\w.\-]+)\s*$")
BRANCH_RE = re.compile(r"^(да|нет|yes|no)\s*->\s*([\w.\-]+)\s*$", re.IGNORECASE)
END_ID = "__END__"


class SilError(Exception):
    pass


def read_text(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        raise SilError("файл не найден: %s" % path)


def parse_sil(text):
    """Разобрать .sil. Вернуть (title, states)."""
    title = ""
    states = []
    current = None
    for lineno, raw in enumerate(text.split("\n"), 1):
        if not raw.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        body = raw.strip()
        if body.startswith("#") and not states and indent == 0:
            title = body[1:].strip()
            continue
        match = STATE_RE.match(body) if indent == 0 else None
        if match:
            current = {"id": match.group(1), "label": (match.group(2) or "").strip(),
                       "stmts": [], "line": lineno}
            states.append(current)
            continue
        if current is None:
            raise SilError("строка %d: оператор вне состояния" % lineno)
        if body.startswith("?"):
            cond = body[1:].strip()
            if not cond:
                raise SilError("строка %d: пустой вопрос" % lineno)
            current["stmts"].append({"kind": "question", "cond": cond,
                                     "yes": None, "no": None, "line": lineno})
            continue
        match = TRANS_RE.match(body)
        if match:
            current["stmts"].append({"kind": "jump", "target": match.group(1),
                                     "line": lineno})
            continue
        match = BRANCH_RE.match(body)
        if match:
            if not current["stmts"] or current["stmts"][-1]["kind"] != "question":
                raise SilError("строка %d: %s -> ... без вопроса выше" % (lineno, match.group(1)))
            key = "yes" if match.group(1).lower() in ("да", "yes") else "no"
            if current["stmts"][-1][key] is not None:
                raise SilError("строка %d: ветка вопроса '%s' уже задана"
                               % (lineno, match.group(1)))
            current["stmts"][-1][key] = match.group(2)
            continue
        current["stmts"].append({"kind": "action", "text": body, "line": lineno})
    if not states:
        raise SilError("нет ни одного состояния @")
    ids = [s["id"] for s in states]
    if len(set(ids)) != len(ids):
        raise SilError("дублирующиеся id состояний")
    return title, states


def normalize_target(name):
    if name.upper() in ("КОНЕЦ", "END", END_ID):
        return END_ID
    return name


def successors(state):
    out = []
    for stmt in state["stmts"]:
        if stmt["kind"] == "jump":
            out.append(normalize_target(stmt["target"]))
        elif stmt["kind"] == "question":
            out.extend(normalize_target(value) for value in (stmt["yes"], stmt["no"]) if value)
    return out


def topological_order(states):
    """Stable topological order: start state first, then forward transitions."""
    ids = [s["id"] for s in states]
    deps = {name: [] for name in ids}
    for state in states:
        for target in successors(state):
            if target == END_ID:
                continue
            if target not in deps:
                raise SilError("состояние %s: переход в необъявленное %s"
                               % (state["id"], target))
            deps[target].append(state["id"])
    start = ids[0]
    remaining = set(ids)
    order = []
    while remaining:
        ready = [name for name in ids if name in remaining
                 and all(src not in remaining for src in deps[name])]
        if not ready:
            cycle = ", ".join(name for name in ids if name in remaining)
            raise SilError("цикл между состояниями: %s — сверни цикл в одно состояние"
                           % cycle)
        pick = ready[0]
        order.append(pick)
        remaining.remove(pick)
    if deps[start]:
        raise SilError("стартовое состояние %s имеет входящие переходы; "
                       "сделай его первым и без входящих" % start)
    return order


class Builder:
    def __init__(self):
        self.items = {}
        self.seq = 0

    def add(self, kind, **fields):
        self.seq += 1
        node_id = str(self.seq)
        node = {"type": kind, "style": ""}
        node.update(fields)
        self.items[node_id] = node
        return node_id


def compile_sil(title, states):
    """Compile acyclic .sil into a .drakon document."""
    by_id = {state["id"]: state for state in states}
    ordered = [by_id[name] for name in topological_order(states)]
    reachable = {ordered[0]["id"]}
    queue = [ordered[0]]
    while queue:
        state = queue.pop()
        for target in successors(state):
            if target in by_id and target not in reachable:
                reachable.add(target)
                queue.append(by_id[target])
    unreachable = [state["id"] for state in states if state["id"] not in reachable]
    if unreachable:
        raise SilError("недостижимые состояния: %s" % ", ".join(unreachable))
    ordered.append({"id": END_ID, "label": "КОНЕЦ", "stmts": []})

    builder = Builder()
    end_id = builder.add("end")
    header_id = builder.add("header")
    if title:
        builder.items[header_id]["content"] = title

    branch_of = {}
    for state in ordered:
        branch_of[state["id"]] = builder.add(
            "branch", branchId=0, content=(state["label"] or state["id"]), one=end_id)

    def target(name):
        name = normalize_target(name)
        if name not in branch_of:
            raise SilError("неизвестная цель перехода: %s" % name)
        return branch_of[name]

    def build_state(state):
        if state["id"] == END_ID:
            return end_id
        if not state["stmts"]:
            return target(END_ID)
        cont = None
        for index, stmt in enumerate(state["stmts"]):
            if stmt["kind"] == "question" and stmt["yes"] and stmt["no"] \
                    and index != len(state["stmts"]) - 1:
                raise SilError("состояние %s: строки после вопроса с двумя ветками "
                               "недостижимы" % state["id"])
        for index in range(len(state["stmts"]) - 1, -1, -1):
            stmt = state["stmts"][index]
            if stmt["kind"] == "action":
                if cont is None:
                    cont = target(END_ID)
                cont = builder.add("action", content=stmt["text"], one=cont)
            elif stmt["kind"] == "jump":
                if index != len(state["stmts"]) - 1:
                    raise SilError("состояние %s: операторы после ->" % state["id"])
                cont = target(stmt["target"])
            elif stmt["kind"] == "question":
                if cont is None:
                    cont = target(END_ID)
                yes = target(stmt["yes"]) if stmt["yes"] else cont
                no = target(stmt["no"]) if stmt["no"] else cont
                cond = stmt["cond"]
                if not cond.endswith("?"):
                    cond += "?"
                cont = builder.add("question", flag1=1, content=cond, one=yes, two=no)
        return cont

    for state in ordered:
        entry = build_state(state)
        builder.items[branch_of[state["id"]]]["one"] = entry or end_id
    for number, state in enumerate(ordered):
        builder.items[branch_of[state["id"]]]["branchId"] = number

    doc = {"type": "drakon", "items": builder.items, "style": ""}
    if title:
        doc["name"] = title
    return doc


def cmd_to_drakon(src, dst):
    try:
        title, states = parse_sil(read_text(src))
        doc = compile_sil(title, states)
    except SilError as exc:
        print("ошибка: %s: %s" % (src, exc))
        return 1
    errors, remarks = check_drakon(doc, src)
    for message in remarks:
        print("замечание: %s" % message)
    for message in errors:
        print("ошибка: %s" % message)
    if errors:
        return 1
    save_doc(doc, dst)
    print("OK: %s -> %s (%d состояний, %d иконок)"
          % (src, dst, len(states), len(doc["items"])))
    return 0


def cmd_check(src):
    try:
        title, states = parse_sil(read_text(src))
        doc = compile_sil(title, states)
    except SilError as exc:
        print("ошибка: %s: %s" % (src, exc))
        return 1
    errors, remarks = check_drakon(doc, src)
    for message in remarks:
        print("замечание: %s" % message)
    for message in errors:
        print("ошибка: %s" % message)
    if errors:
        return 1
    print("OK: %s: %d состояний, структура валидна" % (src, len(states)))
    return 0


def cmd_read(src):
    """Read a .sil or a .drakon as canonical silhouette DSL."""
    try:
        if src.lower().endswith(".sil"):
            title, states = parse_sil(read_text(src))
            text = diagram_to_dsl(compile_sil(title, states))
        else:
            text = diagram_to_dsl(load_doc(src))
    except (SilError, DslError, ValueError) as exc:
        print("ошибка: %s" % exc)
        return 1
    print(text)
    return 0


def main(argv):
    if len(argv) == 4 and argv[1] == "to-drakon":
        return cmd_to_drakon(argv[2], argv[3])
    if len(argv) == 3 and argv[1] == "check":
        return cmd_check(argv[2])
    if len(argv) == 3 and argv[1] == "read":
        return cmd_read(argv[2])
    print("использование:")
    print("  sil_compile.py to-drakon <вход.sil> <выход.drakon>")
    print("  sil_compile.py check     <файл.sil>")
    print("  sil_compile.py read      <файл.sil|.drakon>")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
