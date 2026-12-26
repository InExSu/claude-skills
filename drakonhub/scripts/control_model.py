"""Finite explicit control/data model with deterministic replay and BFS."""
from collections import deque
from copy import deepcopy
import json


def key(config):
    return json.dumps(config, sort_keys=True, allow_nan=False)


def cycle_trace(edges, paths):
    """Iterative DFS: return a reachable lasso, not a vague cycle warning."""
    color = {}
    for start in edges:
        if start in color:
            continue
        color[start] = 1
        stack = [(start, iter(edges[start]))]
        ancestry = {start: 0}
        labels = []
        while stack:
            node, children = stack[-1]
            try:
                label, target = next(children)
            except StopIteration:
                color[node] = 2
                ancestry.pop(node)
                stack.pop()
                if labels:
                    labels.pop()
                continue
            if color.get(target) == 1:
                prefix = paths[target]
                return prefix + labels[ancestry[target]:] + [label], len(prefix), target
            if not color.get(target):
                color[target] = 1
                ancestry[target] = len(stack)
                labels.append(label)
                stack.append((target, iter(edges.get(target, []))))
    return None


def explore(initial, successors, terminal, invariant, limit=10000, observe=None):
    """successors yields (transition ID, new configuration); callbacks must be pure.

    observe, if supplied, receives a detached configuration and its shortest trace
    once per dequeued state, including initial, terminal and failing states.

    safe means all reachable states passed invariant and every maximal path
    reaches a terminal in this finite graph. A reachable cycle is reported
    separately even if an exit is also possible (no fairness assumption).
    """
    if type(limit) is not int or limit < 1:
        raise ValueError('limit must be positive')
    start = deepcopy(initial)
    fingerprint = key(start)
    queue = deque([fingerprint])
    states = {fingerprint: start}
    paths = {fingerprint: []}
    edges = {}
    outcomes = []
    truncated = False
    edge_count = 0
    while queue:
        fingerprint = queue.popleft()
        state, trace = states[fingerprint], paths[fingerprint]
        edges[fingerprint] = []
        if observe is not None:
            observe(deepcopy(state), list(trace))
        if not invariant(deepcopy(state)):
            return dict(status='violation', trace=trace, state=state, visited=len(states), transitions=edge_count)
        if terminal(deepcopy(state)):
            outcomes.append(state)
            continue
        options = list(successors(deepcopy(state)))
        if not options:
            return dict(status='deadlock', trace=trace, state=state, visited=len(states), transitions=edge_count)
        ids = [label for label, _ in options]
        if len(set(ids)) != len(ids):
            raise ValueError('ambiguous transition IDs')
        for label, target in options:
            target = deepcopy(target)
            dest = key(target)
            if dest not in states:
                if len(states) >= limit:
                    truncated = True
                    continue
                states[dest] = target
                paths[dest] = trace + [label]
                queue.append(dest)
            edges[fingerprint].append((label, dest))
            edge_count += 1
    lasso = cycle_trace(edges, paths)
    if lasso:
        trace, cycle_start, repeated = lasso
        return dict(status='cycle', trace=trace, cycle_start=cycle_start, state=states[repeated],
                    visited=len(states), transitions=edge_count, incomplete=truncated)
    return dict(status='incomplete' if truncated else 'safe', visited=len(states),
                transitions=edge_count, outcomes=outcomes)


def replay(initial, successors, trace):
    state = deepcopy(initial)
    for label in trace:
        matches = [target for name, target in successors(deepcopy(state)) if name == label]
        if len(matches) != 1:
            raise ValueError('disabled or ambiguous transition: ' + label)
        state = deepcopy(matches[0])
    return state
