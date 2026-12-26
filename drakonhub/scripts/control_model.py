"""Finite explicit control/data model with deterministic replay and BFS."""
from collections import deque
from copy import deepcopy
import json


def key(config):
    return json.dumps(config, sort_keys=True, allow_nan=False)


def explore(initial, successors, terminal, invariant, limit=10000):
    """successors yields (transition ID, new configuration); callbacks must be pure."""
    if limit < 1:
        raise ValueError('limit must be positive')
    start = deepcopy(initial)
    queue = deque([(start, [])])
    seen = {key(start)}
    outcomes = []
    truncated = False
    while queue:
        state, trace = queue.popleft()
        if not invariant(deepcopy(state)):
            return dict(status='violation', trace=trace, state=state, visited=len(seen))
        if terminal(deepcopy(state)):
            outcomes.append(state)
            continue
        edges = list(successors(deepcopy(state)))
        if not edges:
            return dict(status='deadlock', trace=trace, state=state, visited=len(seen))
        ids = [label for label, _ in edges]
        if len(set(ids)) != len(ids):
            raise ValueError('ambiguous transition IDs')
        for label, target in edges:
            target = deepcopy(target)
            fingerprint = key(target)
            if fingerprint in seen:
                continue
            if len(seen) >= limit:
                truncated = True
                continue
            seen.add(fingerprint)
            queue.append((target, trace + [label]))
    return dict(status='incomplete' if truncated else 'safe', visited=len(seen), outcomes=outcomes)


def replay(initial, successors, trace):
    state = deepcopy(initial)
    for label in trace:
        matches = [target for name, target in successors(deepcopy(state)) if name == label]
        if len(matches) != 1:
            raise ValueError('disabled or ambiguous transition: ' + label)
        state = deepcopy(matches[0])
    return state
