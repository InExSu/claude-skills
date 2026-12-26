"""Структурная проверка !par и планировщик. Запуск через drakon_run.py explore/check/run."""

from copy import copy


def o_forks_get(o_nodes, o_pairs):
    """Каждый узел принадлежит ровно одной линии. У развилки один общий барьер."""
    o_forks, o_joins, o_paths, o_tails = {}, {}, {}, {}
    a_todo = [(s, ()) for s, o in o_nodes.items() if o["type"] == "branch"]
    while a_todo:
        s_id, a_path = a_todo.pop()
        o_node = o_nodes[s_id]
        s_kind = o_node["type"]
        if s_kind == "parend":
            if not a_path:
                raise ValueError(f"parend {s_id} вне параллельного блока")
            s_fork, _ = a_path[-1]
            if o_joins.setdefault(s_fork, s_id) != s_id or o_tails.setdefault(s_id, s_fork) != s_fork:
                raise ValueError(f"Нет единого parend у блока {s_fork}")
            a_path = a_path[:-1]
        if s_id in o_paths:
            if o_paths[s_id] != a_path:
                raise ValueError(f"Пересечение параллельных линий в узле {s_id}")
            continue
        o_paths[s_id] = a_path
        if s_kind == "parbegin":
            a_heads, a_seen = [], set()
            s_part = s_id
            while s_part:
                if s_part in a_seen or s_part in o_tails:
                    raise ValueError(f"Повтор parbegin {s_part}")
                a_seen.add(s_part)
                o_tails[s_part] = s_id
                a_heads.append(o_nodes[s_part]["one"])
                s_part = o_nodes[s_part].get("two")
            if len(a_heads) < 2:
                raise ValueError(f"У parbegin {s_id} нужна вторая линия")
            o_forks[s_id] = a_heads
            for i, s_head in enumerate(a_heads):
                a_todo.append((s_head, a_path + ((s_id, i),)))
        else:
            if a_path and s_kind in ("end", "branch"):
                raise ValueError(f"Выход из блока в {s_id} без parend")
            a_todo.extend((o_node[s], a_path) for s in ("one", "two") if s in o_node)
    for s_id in o_forks:
        if s_id not in o_joins:
            raise ValueError(f"У parbegin {s_id} нет parend")
    for s_start, s_end in o_pairs.items():
        if o_paths[s_start] != o_paths[s_end]:
            raise ValueError(f"Цикл {s_start} пересекает границу параллельного блока")
    return o_forks


class Scheduler:
    """Одна иконка атомарна. Стек каждой линии свой, события и initial общие."""

    def __init__(self, o_state, o_choices, a_replay, o_initial):
        self.o_choices = o_choices
        self.o_shared = {**o_initial, "events": []}
        self.o_ready = {"0": (o_state.o_graph.s_entry, o_state)}
        self.o_waiting = {}
        self.a_schedule = []
        self.a_replay = a_replay
        if a_replay is not None and not isinstance(a_replay, list):
            raise ValueError("schedule должен быть массивом")

    def s_choose(self):
        a_ready = sorted(self.o_ready)
        if len(a_ready) == 1:
            return a_ready[0]
        if self.a_replay is not None:
            i = len(self.a_schedule)
            if i >= len(self.a_replay) or self.a_replay[i] not in a_ready:
                raise ValueError(f"Недопустимый шаг schedule[{i}], доступны {a_ready}")
            s_lane = self.a_replay[i]
        else:
            s_lane = self.o_choices.m_choose(a_ready) if self.o_choices else a_ready[0]
        self.a_schedule.append(s_lane)
        return s_lane

    def v_advance(self, s_lane, s_id, o_state):
        if o_state.o_graph.o_nodes[s_id]["type"] != "parend":
            self.o_ready[s_lane] = (s_id, o_state)
            return
        # Линия, дошедшая до барьера, больше не участвует в выборе.
        s_parent = s_lane.rsplit(".", 1)[0]
        o_parent, i_left = self.o_waiting[s_parent]
        if i_left > 1:
            self.o_waiting[s_parent] = (o_parent, i_left - 1)
        else:
            del self.o_waiting[s_parent]
            self.o_ready[s_parent] = (s_id, o_parent)

    def r_step(self, s_lane):
        s_id, o_state = self.o_ready.pop(s_lane)
        o_state.o_vars.update(self.o_shared)
        o_step = o_state.o_step(s_id)
        self.o_shared = {s: o_state.o_vars[s] for s in self.o_shared}
        if o_state.o_graph.o_forks:
            o_step["lane"] = s_lane
        if o_step["type"] == "parbegin":
            a_heads = o_state.o_graph.o_forks[s_id]
            o_step["next"] = a_heads
            self.o_waiting[s_lane] = (o_state, len(a_heads))
            for i, s_head in enumerate(a_heads, 1):
                o_child = copy(o_state)
                o_child.o_vars = o_state.o_vars.copy()
                o_child.a_stack = []
                self.v_advance(f"{s_lane}.{i}", s_head, o_child)
        elif o_step["type"] != "end":
            self.v_advance(s_lane, o_step["next"], o_state)
        return o_step, o_state
