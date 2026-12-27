#!/usr/bin/env python3
"""Small, intentionally bounded model-checking example; not a verifier of real games."""
from collections import deque
from dataclasses import dataclass, replace
from typing import NamedTuple

MAX_GENERATION = 3
SCORES = (75, 80, 300)

@dataclass(frozen=True)
class State:
    mode: str = "menu"  # menu, running, paused, result
    origin: str = "none"  # none, manual, demo
    generation: int = 0
    personal: int = 0
    demo: int = 0
    posted: bool = False
    # Abstract durable effects: generation IDs of personal result posts.
    posts: tuple = ()

class Event(NamedTuple):
    kind: str
    generation: int = -1
    score: int = 0

EVENTS = tuple(Event(k) for k in ("manual", "demo", "stop", "pause", "resume")) + tuple(
    Event(k, gen, score)
    for k in ("tick", "finish")
    for gen in range(MAX_GENERATION + 1)
    for score in SCORES
)

def step(s, e, mutation=None):
    # No further starts at the finite model boundary. No ID wraparound.
    if e.kind in ("manual", "demo") and s.mode in ("menu", "result") and s.generation < MAX_GENERATION:
        return replace(s, mode="running", origin=e.kind, generation=s.generation + 1, demo=0, posted=False)
    if e.kind == "stop" and s.mode != "menu":
        return replace(s, mode="menu", origin="none", demo=0, posted=False)
    if e.kind == "pause" and s.mode == "running":
        return replace(s, mode="paused")
    if e.kind == "resume" and s.mode == "paused":
        return replace(s, mode="running")
    if e.kind not in ("tick", "finish"):
        return s
    if e.generation != s.generation and mutation != "accept-stale":
        return s
    if s.mode != "running" and not (mutation == "duplicate-finish" and e.kind == "finish" and s.mode == "result"):
        return s
    if e.kind == "tick":
        if s.origin == "demo":
            return replace(s, demo=max(s.demo, e.score))
        return s  # this abstraction posts only on finish
    if s.origin == "demo":
        if mutation == "demo-writes-personal":
            return replace(s, mode="result", personal=max(s.personal, e.score))
        return replace(s, mode="result", demo=max(s.demo, e.score))
    if s.origin == "manual" and (not s.posted or mutation == "duplicate-finish"):
        return replace(s, mode="result", personal=max(s.personal, e.score), posted=True,
                       posts=s.posts + (s.generation,))
    return s

def violation(s, e, n):
    if n.mode == "menu" and n.origin != "none":
        return "menu cannot own a session"
    if n.mode != "menu" and n.origin not in ("manual", "demo"):
        return "active mode must have an origin"
    if s.origin == "demo" and n.personal != s.personal:
        return "demo changed personal record"
    if s.origin == "demo" and n.posts != s.posts:
        return "demo emitted a personal result"
    if e.kind in ("tick", "finish") and e.generation != s.generation and n != s:
        return "stale callback changed session"
    if s.mode == "paused" and e.kind in ("tick", "finish") and n != s:
        return "paused session progressed"
    if len(n.posts) != len(set(n.posts)):
        return "duplicate personal result for a generation"
    if n.personal < s.personal:
        return "personal record decreased"
    return None

def check(mutation=None):
    start = State()
    prev = {start: None}
    q = deque([start])
    edges = 0
    while q:
        s = q.popleft()
        for e in EVENTS:
            n = step(s, e, mutation)
            edges += 1
            v = violation(s, e, n)
            if v:
                trace = [e]
                cur = s
                while prev[cur] is not None:
                    cur, pe = prev[cur]
                    trace.append(pe)
                return False, len(prev), edges, v, list(reversed(trace))
            if n not in prev:
                prev[n] = (s, e)
                q.append(n)
    return True, len(prev), edges, "", []

def main():
    ok, states, edges, _, _ = check()
    assert ok
    print(f"PASS: {states} reachable states, {edges} state-event pairs; generations 0..{MAX_GENERATION}")
    for m in ("accept-stale", "demo-writes-personal", "duplicate-finish"):
        ok, states, edges, why, trace = check(m)
        assert not ok, f"Mutation escaped: {m}"
        print(f"MUTATION CAUGHT: {m}: {why}; witness={trace}")
    print("This proves only the enumerated finite model's listed safety predicates, not liveness or a real game.")

if __name__ == "__main__":
    main()
