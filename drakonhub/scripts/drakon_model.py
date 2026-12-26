"""Декларативная модель конечных входов. Запуск через drakon_run.py, см. reference/interpreter.md."""

import itertools
import json
import operator
import re

from drakon_parallel import o_forks_get
from drakon_format import check_drakon, s_loop_end_find


def o_object_create(a_pairs):
    o_result = {}
    for s_name, m_value in a_pairs:
        if s_name in o_result:
            raise ValueError(f"Повтор ключа {s_name!r}")
        o_result[s_name] = m_value
    return o_result


def o_json_load(s_path):
    with open(s_path, encoding="utf-8") as o_file:
        o_data = json.load(o_file, object_pairs_hook=o_object_create)
    if not isinstance(o_data, dict):
        raise ValueError(f"{s_path}: ожидается объект JSON")
    return o_data


def v_fields_check(o_value, a_allowed, s_where):
    if not isinstance(o_value, dict):
        raise ValueError(f"{s_where}: ожидается объект")
    a_extra = o_value.keys() - set(a_allowed)
    if a_extra:
        raise ValueError(f"{s_where}: неизвестные поля {sorted(a_extra)}")


def b_boolean_check(m_value):
    if type(m_value) is not bool:
        raise ValueError(f"Ожидалось логическое значение, получено {m_value!r}")
    return m_value


def b_equal_check(m_left, m_right):
    # В Python False == 0 даже внутри списков. В модели типы различаются.
    return json.dumps(m_left, sort_keys=True, allow_nan=False) == json.dumps(
        m_right, sort_keys=True, allow_nan=False)


o_binary = {"add": operator.add, "sub": operator.sub, "lt": operator.lt,
            "le": operator.le, "gt": operator.gt, "ge": operator.ge}
o_arity = {**dict.fromkeys(o_binary, (2,)), "eq": (2,), "ne": (2,),
           "if": (3,), "not": (1,), "len": (1,), "number": (1,),
           "count": (2,), "at": (2, 3), "lit": (1,)}


def v_expression_validate(m_expr, a_names):
    if isinstance(m_expr, str) and m_expr.startswith("$") and m_expr[1:] not in a_names:
        raise ValueError(f"Неизвестная переменная {m_expr}")
    if isinstance(m_expr, dict):
        raise ValueError("Для литерала объекта используйте [\"lit\", ...]")
    if not isinstance(m_expr, list):
        return
    if not m_expr or not isinstance(m_expr[0], str):
        raise ValueError("Ожидается [операция, аргументы...]")
    s_op, *a_args = m_expr
    if s_op not in o_arity and s_op not in ("and", "or", "concat"):
        raise ValueError(f"Неизвестная операция {s_op!r}")
    if not a_args or (s_op in o_arity and len(a_args) not in o_arity[s_op]):
        raise ValueError(f"{s_op}: неверное число аргументов")
    if s_op != "lit":
        for m_arg in a_args:
            v_expression_validate(m_arg, a_names)


def m_value_get(m_expr, o_vars):
    """Данные из переменных никогда не трактуются как новые выражения."""
    if isinstance(m_expr, str) and m_expr.startswith("$"):
        return o_vars[m_expr[1:]]
    if not isinstance(m_expr, list):
        return m_expr
    s_op, *a_args = m_expr
    if s_op == "lit":
        return a_args[0]
    if s_op == "if":
        b_test = b_boolean_check(m_value_get(a_args[0], o_vars))
        return m_value_get(a_args[1] if b_test else a_args[2], o_vars)
    if s_op in ("and", "or"):
        c_fold = all if s_op == "and" else any
        return c_fold(b_boolean_check(m_value_get(m_arg, o_vars)) for m_arg in a_args)
    a_values = [m_value_get(m_arg, o_vars) for m_arg in a_args]
    m_first = a_values[0]
    if s_op in o_binary:
        if not all(type(m) is int for m in a_values):
            raise ValueError(f"{s_op}: нужны целые числа")
        return o_binary[s_op](*a_values)
    if s_op in ("eq", "ne"):
        return b_equal_check(*a_values) == (s_op == "eq")
    if s_op == "not":
        return not b_boolean_check(m_first)
    if s_op == "concat":
        if not all(type(m) in (str, int) for m in a_values):
            raise ValueError("concat: нужны строки или целые числа")
        s_value = "".join(map(str, a_values))
        if len(s_value) > 4096:
            raise ValueError("concat: превышено 4096 символов")
        return s_value
    if s_op == "number":
        a_numbers = re.findall(r"-?[0-9]+", m_first)
        if len(a_numbers) != 1:
            raise ValueError("number: ожидается одно целое число в подписи")
        return int(a_numbers[0])
    if s_op == "count" and isinstance(m_first, list):
        return sum(b_equal_check(m, a_values[1]) for m in m_first)
    if s_op == "len" and isinstance(m_first, (list, str, dict)):
        return len(m_first)
    if s_op == "at":
        m_key = a_values[1]
        if isinstance(m_first, list) and type(m_key) is int and m_key >= 0:
            if m_key < len(m_first):
                return m_first[m_key]
        elif isinstance(m_first, dict) and isinstance(m_key, str):
            if m_key in m_first:
                return m_first[m_key]
        else:
            raise ValueError("at: нужен список и индекс от 0 либо объект и строковый ключ")
        if len(a_values) == 3:
            return a_values[2]
        raise ValueError(f"at: отсутствует элемент {m_key!r}")
    raise ValueError(f"{s_op}: неверный тип аргумента")


def a_domain_get(m_domain):
    if isinstance(m_domain, list):
        if not m_domain:
            raise ValueError("Пустая область входов")
        yield from m_domain
        return
    v_fields_check(m_domain, ("alphabet", "maxLength"), "domains")
    a_symbols, i_max = m_domain.get("alphabet"), m_domain.get("maxLength")
    if not isinstance(a_symbols, list) or not a_symbols or type(i_max) is not int or not 0 <= i_max <= 32:
        raise ValueError("Нужны непустой alphabet и maxLength от 0 до 32")
    for i in range(i_max + 1):
        for a_word in itertools.product(a_symbols, repeat=i):
            yield list(a_word)


def a_inputs_get(o_domains):
    """Ленивое произведение, не материализует потенциально огромные области."""
    a_keys = list(o_domains)

    def a_rows_get(i, o_row):
        if i == len(a_keys):
            yield o_row
        else:
            s_key = a_keys[i]
            for m_value in a_domain_get(o_domains[s_key]):
                yield from a_rows_get(i + 1, {**o_row, s_key: m_value})

    yield from a_rows_get(0, {})


a_actions = {"action", "input", "output", "simpleinput", "simpleoutput", "insertion",
             "timer", "pause", "ctrlstart", "ctrlend", "process", "shelf"}
a_decisions = {"question", "select", "loopbegin"}


def a_cases_get(o_nodes, s_id):
    o_cases, a_seen = {}, set()
    while s_id:
        if s_id in a_seen:
            raise ValueError(f"Цикл case у {s_id}")
        a_seen.add(s_id)
        o_case = o_nodes[s_id]
        s_label = o_case.get("content", "")
        if s_label in o_cases or (not s_label and "two" in o_case):
            raise ValueError(f"case {s_id}: повтор или ранний вариант по умолчанию")
        o_cases[s_label] = s_id
        s_id = o_case.get("two", "")
    return o_cases


class Graph:
    def __init__(self, o_doc):
        a_errors, _ = check_drakon(o_doc)
        if a_errors:
            raise ValueError("; ".join(a_errors))
        self.o_nodes = o_doc["items"]
        self.o_pairs, self.o_cases, self.a_outcomes = {}, {}, set()
        self.s_entry = min((s for s, o in self.o_nodes.items() if o["type"] == "branch"),
                           key=lambda s: self.o_nodes[s]["branchId"])
        for s_id, o_node in self.o_nodes.items():
            s_kind = o_node["type"]
            if s_kind == "loopbegin":
                self.o_pairs[s_id] = s_loop_end_find(self.o_nodes, s_id)
                a_labels = ("enter", "exit")
            elif s_kind == "question":
                a_labels = ("да", "нет")
            elif s_kind == "select":
                self.o_cases[s_id] = a_cases_get(self.o_nodes, o_node["one"])
                a_labels = self.o_cases[s_id]
            elif s_kind in a_actions or s_kind in (
                    "parbegin", "parend", "case", "branch", "end", "loopend", "comment", "header", "callout",
                    "duration", "params", "drakon-image", "arrow-loop"):
                continue
            else:
                raise ValueError(f"Узел {s_id}: семантика {s_kind} не поддерживается")
            self.a_outcomes.update((s_id, s) for s in a_labels)
        self.o_forks = o_forks_get(self.o_nodes, self.o_pairs)


def o_rules_create(o_graph, o_model):
    v_fields_check(o_model, ("domains", "initial", "rules", "invariants", "post"), "model")
    for s_key in ("domains", "initial", "rules", "invariants", "post"):
        if not isinstance(o_model.get(s_key, {}), dict):
            raise ValueError(f"{s_key}: нужен объект")
    o_domains = o_model.get("domains", {})
    o_initial = o_model.get("initial", {})
    o_source = o_model.get("rules", {})
    a_names = {"events", "event", "label", "id"}
    for s_name in [*o_domains, *o_initial]:
        if not s_name.isidentifier() or s_name in a_names:
            raise ValueError(f"Недопустимое или повторное имя {s_name!r}")
        a_names.add(s_name)
    for m_domain in o_domains.values():
        next(a_domain_get(m_domain))
    if not (o_model.get("invariants") or o_model.get("post")):
        raise ValueError("Задайте хотя бы одно свойство invariants или post")
    a_expr = [*o_model.get("invariants", {}).values(), *o_model.get("post", {}).values()]
    o_rules, a_used = {}, set()
    for s_id, o_node in o_graph.o_nodes.items():
        s_kind = o_node["type"]
        if s_kind not in a_actions | a_decisions:
            continue
        s_name = "#" + s_id
        if s_name not in o_source:
            s_name = o_node.get("content", "")
        if s_name not in o_source:
            raise ValueError(f"Нет правила для узла {s_id} {s_name!r}")
        a_used.add(s_name)
        o_rule = o_rules[s_id] = o_source[s_name]
        if s_kind in a_actions:
            v_fields_check(o_rule, ("set", "emit", "note"), s_name)
            v_fields_check(o_rule.get("set", {}), o_initial, s_name)
            if "emit" in o_rule and (not isinstance(o_rule["emit"], str) or not o_rule["emit"]):
                raise ValueError(f"{s_name}: emit должен быть непустой строкой")
            a_expr.extend(o_rule.get("set", {}).values())
        elif s_kind == "loopbegin" and isinstance(o_rule, dict) and "each" in o_rule:
            v_fields_check(o_rule, ("each", "as", "index", "note"), s_name)
            for s_slot in ("as", "index"):
                if s_slot == "index" and s_slot not in o_rule:
                    continue
                s_var = o_rule.get(s_slot)
                if not isinstance(s_var, str) or not s_var.isidentifier() or s_var in a_names:
                    raise ValueError(f"{s_name}: требуется новое имя {s_slot}")
                a_names.add(s_var)
            a_expr.append(o_rule["each"])
        else:
            v_fields_check(o_rule, ("test", "note"), s_name)
            if "test" not in o_rule:
                raise ValueError(f"{s_name}: требуется test")
            a_expr.append(o_rule["test"])
        if "note" in o_rule:
            a_expr.append(o_rule["note"])
    if o_source.keys() != a_used:
        raise ValueError(f"Лишние правила: {sorted(o_source.keys() - a_used)}")
    for m_expr in a_expr:
        v_expression_validate(m_expr, a_names)
    return o_rules


if __name__ == "__main__":
    print(__doc__)
