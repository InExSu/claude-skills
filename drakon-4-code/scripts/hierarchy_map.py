#!/usr/bin/env python3
"""Карта синхронных вызовов по проверенной иерархии DrakonHub."""
import argparse
from collections import deque
from functools import lru_cache
import os
from pathlib import Path
import sys


def a_path_Calc(o_hierarchy):
    # Hierarchy has already rejected cycles. Cache suffixes, not visited flags:
    # a shared machine may also be reached through a longer chain.
    @lru_cache(maxsize=None)
    def a_suffix_Get(s_name):
        o_machine = o_hierarchy.machines[s_name]
        a_children = sorted(o_call['machine'] for o_call in o_machine.calls.values())
        a_paths = map(a_suffix_Get, a_children)
        return (s_name,) + max(a_paths, key=len, default=())

    return a_suffix_Get(o_hierarchy.root)


def a_map_Format(o_hierarchy, s_focus, s_transition):
    a_queue = deque([s_focus or o_hierarchy.root])
    a_seen = set()
    a_lines = []
    while a_queue:
        s_name = a_queue.popleft()
        if s_name in a_seen:
            continue
        a_seen.add(s_name)
        o_machine = o_hierarchy.machines[s_name]
        s_results = ', '.join(sorted(o_machine.outcomes))
        a_lines.append(f'{s_name} ({len(o_machine.states)} сост.) ⇒ {s_results}')
        for s_label, o_call in o_machine.calls.items():
            s_child = o_call['machine']
            a_lines.append(f'  + {s_label} → {s_child}' if s_label != s_child else f'  + {s_child}')
            if not s_focus:
                a_queue.append(s_child)
        a_local = []
        for s_mode, s_id in o_machine.entries.items():
            o_node = o_machine.nodes[s_id]
            if o_node['type'] == 'action' and o_node['content'].startswith(s_transition):
                s_target = o_node['content'][len(s_transition):]
                a_lines.append(f'  Транзит {s_name}: {s_mode} → {s_target}')
            elif s_mode not in o_machine.terminal_modes:
                a_local.append(s_mode)
        if s_focus:
            a_lines.append('  Вход: ' + o_machine.start)
            a_lines.append('  Рабочие состояния: ' + (', '.join(a_local) or '—'))
    return a_lines


def i_cli_Process():
    o_parser = argparse.ArgumentParser(description=__doc__)
    o_parser.add_argument('manifest', type=Path)
    o_default = Path(__file__).resolve().parents[2] / 'drakonhub'
    o_parser.add_argument('--hub', type=Path, default=Path(os.environ.get('DRAKONHUB_DIR', o_default)))
    o_parser.add_argument('--mermaid', action='store_true', help='Mermaid flowchart')
    o_parser.add_argument('--focus', default='', help='Одна машина и её прямые вызовы')
    o_parser.add_argument('--max-depth', type=int, help='Предел для всей иерархии, корень = 1')
    o_args = o_parser.parse_args()
    if o_args.max_depth is not None and o_args.max_depth < 1:
        o_parser.error('--max-depth >= 1')
    sys.path.insert(0, str(o_args.hub.resolve() / 'scripts'))
    try:
        from drakon_hierarchy import GOTO, Hierarchy
        o_hierarchy = Hierarchy(o_args.manifest.resolve())
        if o_args.focus and o_args.focus not in o_hierarchy.machines:
            o_parser.error('Нет машины ' + o_args.focus)
        a_path = a_path_Calc(o_hierarchy)
        a_lines = a_map_Format(o_hierarchy, o_args.focus, GOTO)
    except (ValueError, OSError, ImportError, TypeError, KeyError, IndexError, RecursionError) as o_error:
        o_parser.error(str(o_error))
    if o_args.mermaid:
        print('flowchart TD')
        for s_name, o_machine in o_hierarchy.machines.items():
            if o_args.focus and s_name != o_args.focus:
                continue
            print(f'    m_{s_name}["{s_name}"]')
            for s_child in sorted({o_call['machine'] for o_call in o_machine.calls.values()}):
                print(f'    m_{s_name} --> m_{s_child}["{s_child}"]')
    else:
        print(f'Глубина {len(a_path)}: ' + ' → '.join(a_path))
        print(*a_lines, sep='\n')
    if o_args.max_depth and len(a_path) > o_args.max_depth:
        print(f'Превышен предел глубины {o_args.max_depth}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(i_cli_Process())
