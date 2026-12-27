#!/usr/bin/env python3
"""Check a finite hierarchy and select inputs covering new decisions."""
import argparse
import json
import os
from pathlib import Path
import sys


def a_Review_Get(o_machine, s_goto, s_return):
    # Intern equivalent suffixes once, even when paths converge.
    o_ids, o_cache, o_modes = {}, {}, {}
    a_review = []

    def i_Node_Get(s_id):
        if s_id in o_cache:
            return o_cache[s_id]
        o_node = o_machine.nodes[s_id]
        s_type, s_label = o_node['type'], o_node['content']
        a_key = (s_type, s_label)
        if s_type == 'question':
            a_edges = ('one', 'two') if o_node['flag1'] else ('two', 'one')
            i_yes, i_no = (i_Node_Get(o_node[s_edge]) for s_edge in a_edges)
            if i_yes == i_no:
                a_review.append(['same-arms', o_machine.name, s_id])
            a_key += (i_yes, i_no)
        elif s_type != 'action' or not s_label.startswith((s_goto, s_return)):
            a_key += (i_Node_Get(o_node['one']),)
        o_cache[s_id] = o_ids.setdefault(a_key, len(o_ids))
        return o_cache[s_id]

    for s_mode, s_id in o_machine.entries.items():
        o_node = o_machine.nodes[s_id]
        if o_node['type'] == 'action' and o_node['content'].startswith(s_goto):
            a_review.append(['transit', o_machine.name, s_mode])
        s_first = o_modes.setdefault(i_Node_Get(s_id), s_mode)
        if s_first != s_mode:
            a_review.append(['same-body', o_machine.name, s_first, s_mode])
    return a_review


def a_Coverage_Get(a_trace):
    a_hits = set()
    for o_row in a_trace:
        s_name = o_row['machine']
        if o_row['kind'] == 'dispatch':
            a_hits.add((s_name, 'mode', o_row['mode']))
        if o_row['kind'] == 'insertion':
            a_hits.add((s_name, 'call', o_row['node']))
        for s_key in ('answer', 'target', 'result'):
            if s_key in o_row:
                a_hits.add((s_name, s_key, o_row['node'], o_row[s_key]))
    return a_hits


def r_Audit_Process(o_model, i_runs, i_steps):
    from drakon_hierarchy import GOTO, RETURN, a_inputs_get
    a_missing, a_review, a_tests = set(), [], []
    for s_name, o_machine in o_model.machines.items():
        a_review.extend(a_Review_Get(o_machine, GOTO, RETURN))
        a_missing.update((s_name, 'mode', s_mode) for s_mode in o_machine.states)
        for s_id, o_node in o_machine.nodes.items():
            s_type, s_text = o_node['type'], o_node.get('content', '')
            if s_type == 'question':
                a_missing.update((s_name, 'answer', s_id, s_answer) for s_answer in ('да', 'нет'))
            elif s_type == 'insertion':
                a_missing.add((s_name, 'call', s_id))
            elif s_type == 'action' and s_text.startswith(GOTO):
                a_missing.add((s_name, 'target', s_id, s_text[len(GOTO):]))
            elif s_type == 'action' and s_text.startswith(RETURN):
                a_missing.add((s_name, 'result', s_id, s_text[len(RETURN):]))
    o_report = dict(i_Total=len(a_missing), a_Review=a_review, a_Tests=a_tests, i_Runs=0)
    for o_input in a_inputs_get(o_model.domains):
        if o_report['i_Runs'] >= i_runs:
            return 3, dict(o_report, s_Status='incomplete', s_Limit='max-runs')
        o_run = o_model.run(o_input, i_steps)
        o_report['i_Runs'] += 1
        if o_run['status'] != 'ok':
            return (3 if o_run['status'] == 'incomplete' else 1), dict(
                o_report, s_Status=o_run['status'], o_Witness=o_run)
        a_new = a_missing & a_Coverage_Get(o_run['trace'])
        if a_new:
            a_tests.append(dict(o_Input=o_input, a_New=sorted(a_new)))
            a_missing -= a_new
    return int(bool(a_missing)), dict(o_report, s_Status='missing' if a_missing else 'ok',
                                      a_Missing=sorted(a_missing))


def i_Cli_Process():
    o_parser = argparse.ArgumentParser(description=__doc__)
    o_parser.add_argument('manifest', type=Path)
    o_default = Path(__file__).resolve().parents[2] / 'drakonhub'
    o_parser.add_argument('--hub', type=Path, default=Path(os.getenv('DRAKONHUB_DIR', o_default)))
    o_parser.add_argument('--max-runs', type=int, default=1000)
    o_parser.add_argument('--max-steps', type=int, default=1000)
    o_args = o_parser.parse_args()
    if min(o_args.max_runs, o_args.max_steps) < 1:
        o_parser.error('limits must be positive')
    sys.path.insert(0, str(o_args.hub.resolve() / 'scripts'))
    try:
        from drakon_hierarchy import Hierarchy
        from compile_hierarchy_js import v_Contracts_Validate
        o_model = Hierarchy(o_args.manifest)
        v_Contracts_Validate(o_model)
        i_code, o_report = r_Audit_Process(o_model, o_args.max_runs, o_args.max_steps)
    except (ValueError, TypeError, OSError, ImportError, KeyError, IndexError, RecursionError) as o_error:
        o_parser.error(str(o_error))
    print(json.dumps(o_report, ensure_ascii=False, indent=2))
    return i_code


if __name__ == '__main__':
    sys.exit(i_Cli_Process())
