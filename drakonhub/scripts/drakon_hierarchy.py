#!/usr/bin/env python3
"""Проверяемая иерархия управляющих автоматов: validate, run, check.
Каждый автомат — отдельный нативный ДРАКОН; mode меняет только движок.
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

from drakon_format import build_diagram, check_drakon, diagram_to_dsl, parse_dsl
from drakon_contract import s_source_validate
from drakon_model import (Graph, a_domain_get, a_inputs_get, b_boolean_check, m_value_get,
                          o_json_load, v_expression_validate, v_fields_check)

STATE = 'Управляющее состояние'
GOTO = 'Переход: '
RETURN = 'Итог: '
RESERVED = {'mode', 'results', 'events'}
TYPES = {'bool': bool, 'int': int, 'str': str, 'list': list, 'object': dict, 'null': type(None)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_field(obj, name):
    value = obj.get(name, {})
    require(isinstance(value, dict), f'{name}: нужен объект')
    return value


def identifier(name):
    return isinstance(name, str) and name.isidentifier()


def check_expression(expr, names):
    v_expression_validate(expr, names)
    json.dumps(expr, allow_nan=False)


class Violation(Exception):
    def __init__(self, machine, group, prop):
        self.machine, self.group, self.prop = machine, group, prop


class Bound(Exception):
    pass


class Machine:
    def __init__(self, name, directory):
        self.name = name
        files = {suffix: (directory / (name + suffix)).resolve()
                 for suffix in ('.dsl', '.drakon', '.model.json')}
        require(all(path.parent == directory for path in files.values()), 'Файл за пределами комплекта')
        source = files['.dsl'].read_text(encoding='utf-8').rstrip('\n')
        roots = parse_dsl(source)
        error = s_source_validate(roots, source)
        require(not error, f'{name}: {error}')
        doc = o_json_load(files['.drakon'])
        errors, remarks = check_drakon(doc)
        require(not errors and not remarks, f'{name}: {errors + remarks}')
        require(diagram_to_dsl(doc) == source and build_diagram(roots) == doc,
                f'{name}: схема и канонический DSL расходятся; пересоберите')
        self.graph = Graph(doc)
        self.nodes = self.graph.o_nodes
        self.model = o_json_load(files['.model.json'])
        v_fields_check(self.model, ('initialMode', 'inputs', 'data', 'rules', 'calls',
                                    'outputs', 'invariants', 'post'), name)
        self.inputs = object_field(self.model, 'inputs')
        self.initial = object_field(self.model, 'data')
        self.rules = object_field(self.model, 'rules')
        self.calls = object_field(self.model, 'calls')
        self.outputs = object_field(self.model, 'outputs')
        self.invariants = object_field(self.model, 'invariants')
        self.post = object_field(self.model, 'post')
        self.start = self.model.get('initialMode')
        names = set(self.inputs) | set(self.initial)
        require(all(identifier(x) for x in names) and not names & RESERVED and not set(self.inputs) & set(self.initial),
                f'{name}: имена входов/данных должны различаться и не быть служебными')
        require(all(isinstance(t, str) and t in TYPES for t in self.inputs.values()), f'{name}: неизвестный тип входа')
        require(all(type(x) in TYPES.values() for x in self.initial.values()), f'{name}: данные должны быть JSON')
        json.dumps(self.model, allow_nan=False)
        self.names = names | RESERVED
        self.states, self.outcomes = self.validate_graph()
        require(self.start in self.states, f'{name}: начальное состояние не объявлено')
        require(bool(self.invariants or self.post), f'{name}: задайте проверяемое свойство')
        for expr in list(self.outputs.values()) + list(self.invariants.values()) + list(self.post.values()):
            check_expression(expr, self.names)
        require(all(identifier(x) for x in self.outputs), f'{name}: недопустимое имя выхода')

    def validate_graph(self):
        branches = [n for n in self.nodes.values() if n['type'] == 'branch']
        require(len(branches) == 1 and not self.graph.o_forks, f'{self.name}: один диспетчер, без параллельных/силуэтных блоков')
        dispatch = branches[0]['one']
        node = self.nodes[dispatch]
        require(node['type'] == 'select' and node.get('content') == STATE and len(self.graph.o_cases) == 1,
                f'{self.name}: первым узлом должен быть $ {STATE}')
        cases = self.graph.o_cases[dispatch]
        require(all(identifier(mode) for mode in cases), f'{self.name}: все состояния должны иметь уникальные имена')
        self.entries = {mode: self.nodes[case]['one'] for mode, case in cases.items()}
        used_rules, used_calls, reachable, leaf_outcomes, edges = set(), set(), set(), set(), {}
        label_nodes = {}
        terminal_modes = set()
        for mode, entry in self.entries.items():
            edges[mode] = set()
            kinds = set()
            seen = set()
            stack = [(entry, frozenset())]
            while stack:
                node_id, ancestors = stack.pop()
                require(node_id not in ancestors, f'{self.name}/{mode}: цикл внутри одного шага автомата')
                if node_id in seen:
                    continue
                seen.add(node_id)
                reachable.add(node_id)
                n = self.nodes[node_id]
                kind, label = n['type'], n.get('content', '')
                require(kind in ('action', 'question', 'insertion'), f'{self.name}/{mode}: путь должен закончиться переходом или итогом, узел {node_id}: {kind}')
                if kind == 'action' and label.startswith((GOTO, RETURN)):
                    require(self.nodes[n['one']]['type'] == 'end', f'{self.name}/{mode}: после перехода/итога нельзя выполнять действия')
                    reachable.add(n['one'])
                    if label.startswith(GOTO):
                        target = label[len(GOTO):]
                        require(target in self.entries, f'{self.name}: неизвестное состояние {target}')
                        edges[mode].add(target)
                        kinds.add('goto')
                    else:
                        outcome = label[len(RETURN):]
                        require(identifier(outcome), f'{self.name}: именованный итог обязателен')
                        leaf_outcomes.add(outcome)
                        kinds.add('return')
                    continue
                require(bool(label), f'{self.name}: пустая подпись узла {node_id}')
                # Одно правило на подпись; одинаковая подпись допустима только с той же семантикой.
                require(label_nodes.setdefault(label, kind) == kind, f'{self.name}: неоднозначная подпись {label}')
                if kind == 'insertion':
                    require(label in self.calls, f'{self.name}: для вставки {label} нет машины')
                    call = self.calls[label]
                    v_fields_check(call, ('machine', 'args'), label)
                    require(identifier(call.get('machine')), f'{label}: имя дочерней машины обязательно')
                    for expr in object_field(call, 'args').values():
                        check_expression(expr, self.names)
                    used_calls.add(label)
                else:
                    require(label in self.rules, f'{self.name}: нет правила для {label}')
                    rule = self.rules[label]
                    used_rules.add(label)
                    if kind == 'question':
                        v_fields_check(rule, ('test',), label)
                        require('test' in rule, f'{label}: отсутствует guard test')
                        check_expression(rule['test'], self.names)
                    else:
                        v_fields_check(rule, ('set', 'emit'), label)
                        changes = object_field(rule, 'set')
                        require(set(changes) <= set(self.initial), f'{label}: менять можно только локальные data (не mode, inputs или results)')
                        for expr in changes.values():
                            check_expression(expr, self.names)
                        if 'emit' in rule:
                            require(isinstance(rule['emit'], str) and rule['emit'], f'{label}: emit требует имя события')
                for target in ([n['one'], n['two']] if kind == 'question' else [n['one']]):
                    stack.append((target, ancestors | {node_id}))
            require(kinds in ({'goto'}, {'return'}), f'{self.name}/{mode}: нельзя смешивать итог и переход в одном состоянии')
            if kinds == {'return'}:
                first = self.nodes[entry]
                require(first['type'] == 'action' and first.get('content', '').startswith(RETURN),
                        f'{self.name}/{mode}: терминальное состояние содержит только Итог')
                terminal_modes.add(mode)
        # Иконки вне разрешённого потока не должны молча теряться.
        structural = {self.graph.s_entry, dispatch, *cases.values()}
        structural |= {k for k, n in self.nodes.items() if n['type'] == 'header'}
        require(set(self.nodes) == reachable | structural, f'{self.name}: неучтённые иконки в диспетчере')
        require(set(self.rules) == used_rules and set(self.calls) == used_calls, f'{self.name}: лишние rules/calls')
        require(bool(terminal_modes), f'{self.name}: нет терминального состояния')
        self.edges = edges
        self.terminal_modes = terminal_modes
        return set(cases), leaf_outcomes

    def validate_reachability(self):
        seen, waiting = set(), [self.start]
        while waiting:
            mode = waiting.pop()
            if mode in seen:
                continue
            seen.add(mode)
            waiting.extend(self.edges[mode] - seen)
        require(seen == self.states, f'{self.name}: структурно недостижимые состояния {sorted(self.states-seen)}')
        reverse = {mode: set() for mode in self.states}
        for mode, targets in self.edges.items():
            for target in targets:
                reverse[target].add(mode)
        reached, waiting = set(), list(self.terminal_modes)
        while waiting:
            mode = waiting.pop()
            if mode not in reached:
                reached.add(mode)
                waiting.extend(reverse[mode] - reached)
        require(reached == self.states, f'{self.name}: состояние без структурного пути к итогу')


class Hierarchy:
    def __init__(self, manifest):
        path = Path(manifest).resolve()
        description = o_json_load(path)
        v_fields_check(description, ('version', 'root', 'machines', 'domains'), 'hierarchy')
        require(type(description.get('version')) is int and description['version'] == 1, 'Нужна версия формата 1')
        names = description.get('machines')
        require(isinstance(names, list) and 0 < len(names) <= 64 and all(isinstance(n, str) and re.fullmatch(r'[a-z][a-z0-9_]*', n) for n in names) and len(set(names)) == len(names), 'Нужен уникальный список до 64 имён машин')
        self.root = description.get('root')
        require(self.root in names, 'Корневая машина не объявлена')
        self.machines = {name: Machine(name, path.parent) for name in names}
        self.domains = object_field(description, 'domains')
        require(set(self.domains) == set(self.machines[self.root].inputs), 'domains должны совпадать с входами корня')
        for machine in self.machines.values():
            machine.validate_reachability()
            for label, call in machine.calls.items():
                child_id = call['machine']
                require(child_id in self.machines, f'{machine.name}/{label}: неизвестная дочерняя машина {child_id}')
                require(set(object_field(call, 'args')) == set(self.machines[child_id].inputs), f'{machine.name}/{label}: аргументы не совпадают с входами дочерней машины')
        seen, active = set(), set()
        def visit(name):
            require(name not in active, f'Рекурсивный цикл вложения: {name}')
            if name in seen:
                return
            active.add(name)
            for call in self.machines[name].calls.values():
                visit(call['machine'])
            active.remove(name)
            seen.add(name)
        visit(self.root)
        require(seen == set(names), f'Машины вне иерархии: {sorted(set(names)-seen)}')
        # Тип всех явно заданных значений проверяется без декартова произведения.
        for key, domain in self.domains.items():
            expected = TYPES[self.machines[self.root].inputs[key]]
            if isinstance(domain, list):
                require(bool(domain) and all(type(value) is expected for value in domain),
                        f'domains/{key}: пустой домен или неверный тип')
            else:
                require(expected is list, f'domains/{key}: alphabet/maxLength задаёт массив')
                next(a_domain_get(domain))
        first = next(a_inputs_get(self.domains))
        self.check_inputs(self.machines[self.root], first)

    @staticmethod
    def check_inputs(machine, args):
        require(isinstance(args, dict) and set(args) == set(machine.inputs), f'{machine.name}: входы не совпадают с контрактом')
        for name, kind in machine.inputs.items():
            require(type(args[name]) is TYPES[kind], f'{machine.name}: неверный тип входа {name}, ожидается {kind}')

    def run(self, args, max_steps=1000):
        require(type(max_steps) is int and max_steps >= 1, 'max-steps должен быть положительным')
        trace, events, frames = [], [], []
        steps = 0
        def record(frame, kind, **extra):
            nonlocal steps
            if steps >= max_steps:
                raise Bound()
            steps += 1
            trace.append(dict(machine=frame['machine'].name, path=frame['path'], mode=frame['mode'], kind=kind, **extra))
        def env(frame):
            return dict(frame['inputs'], **frame['data'], mode=frame['mode'], results=frame['results'], events=events)
        def check(frame, group):
            for name, expression in getattr(frame['machine'], group).items():
                if not b_boolean_check(m_value_get(expression, env(frame))):
                    raise Violation(frame['machine'].name, group, name)
        def checkpoint():
            for frame in frames:
                check(frame, 'invariants')
        def snapshot():
            return [dict(machine=f['machine'].name, path=f['path'], mode=f['mode'], data=copy.deepcopy(f['data']), results=copy.deepcopy(f['results'])) for f in frames]
        def invoke(name, inputs, path):
            machine = self.machines[name]
            self.check_inputs(machine, inputs)
            frame = dict(machine=machine, inputs=copy.deepcopy(inputs), data=copy.deepcopy(machine.initial), results={}, mode=machine.start, path=path)
            frames.append(frame)
            record(frame, 'enter')
            checkpoint()
            while True:
                node_id = machine.entries[frame['mode']]
                record(frame, 'dispatch')
                while True:
                    n = machine.nodes[node_id]
                    kind, label = n['type'], n.get('content', '')
                    record(frame, kind, node=node_id, text=label)
                    if kind == 'question':
                        yes = b_boolean_check(m_value_get(machine.rules[label]['test'], env(frame)))
                        trace[-1]['answer'] = 'да' if yes else 'нет'
                        node_id = n['one' if int(yes) == n['flag1'] else 'two']
                    elif kind == 'insertion':
                        call = machine.calls[label]
                        child_args = {k: m_value_get(e, env(frame)) for k, e in object_field(call, 'args').items()}
                        result = invoke(call['machine'], child_args, path + [label])
                        record(frame, 'child_return', node=node_id, child=label, outcome=result['outcome'])
                        frame['results'][label] = result
                        checkpoint()
                        node_id = n['one']
                    elif label.startswith(GOTO):
                        target = label[len(GOTO):]
                        trace[-1]['target'] = target
                        frame['mode'] = target
                        checkpoint()
                        break
                    elif label.startswith(RETURN):
                        check(frame, 'post')
                        result = dict(outcome=label[len(RETURN):], data={k: copy.deepcopy(m_value_get(e, env(frame))) for k,e in machine.outputs.items()})
                        trace[-1]['result'] = result['outcome']
                        frames.pop()
                        return result
                    else:
                        rule = machine.rules[label]
                        changes = {k: copy.deepcopy(m_value_get(e, env(frame))) for k, e in object_field(rule, 'set').items()}
                        for k, value in changes.items():
                            require(type(value) is type(machine.initial[k]), f'{machine.name}/{label}: вычисление изменило тип {k}')
                        frame['data'].update(changes)
                        if 'emit' in rule:
                            events.append(rule['emit'])
                            trace[-1]['event'] = rule['emit']
                        checkpoint()
                        node_id = n['one']
        result = dict(input=copy.deepcopy(args), trace=trace, events=events)
        try:
            outcome = invoke(self.root, args, [self.root])
            return dict(result, status='ok', **outcome)
        except Bound:
            return dict(result, status='incomplete', limit='max-steps', frames=snapshot())
        except Violation as err:
            return dict(result, status='counterexample', machine=err.machine, group=err.group, property=err.prop, frames=snapshot())
        except (ValueError, KeyError, TypeError, IndexError) as err:
            raise ValueError(f'Машина {frames[-1]["machine"].name if frames else self.root}: {err}') from err

    def check(self, max_runs=1000, max_steps=1000):
        require(type(max_runs) is int and max_runs >= 1, 'max-runs должен быть положительным')
        runs, outcomes, coverage, unfinished = 0, {}, set(), None
        for args in a_inputs_get(self.domains):
            if runs >= max_runs:
                return dict(status='incomplete', runs=runs, limit='max-runs', outcomes=outcomes, coverage=sorted(coverage))
            run = self.run(args, max_steps)
            runs += 1
            coverage.update((row['machine'], row['mode']) for row in run['trace'] if row['kind'] == 'dispatch')
            if run['status'] == 'counterexample':
                return dict(status='counterexample', runs=runs, counterexample=run, coverage=sorted(coverage), outcomes=outcomes)
            if run['status'] == 'incomplete':
                unfinished = run
            else:
                outcome = run['outcome']
                outcomes[outcome] = outcomes.get(outcome, 0) + 1
        all_states = {(m.name, state) for m in self.machines.values() for state in m.states}
        return dict(status='incomplete' if unfinished else 'ok', runs=runs, outcomes=outcomes,
                    coverage=sorted(coverage), missing=sorted(all_states-coverage), unfinished=unfinished)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('validate', 'run', 'check'):
        p = sub.add_parser(command)
        p.add_argument('manifest')
        if command == 'run':
            p.add_argument('input')
        if command == 'check':
            p.add_argument('--max-runs', type=int, default=1000)
        if command != 'validate':
            p.add_argument('--max-steps', type=int, default=1000)
    args = parser.parse_args()
    try:
        h = Hierarchy(args.manifest)
        if args.command == 'validate':
            result = {'status': 'ok', 'root': h.root, 'machines': {key: {'states': sorted(m.states), 'children': [c['machine'] for c in m.calls.values()]} for key,m in h.machines.items()}}
        elif args.command == 'run':
            result = h.run(o_json_load(args.input), args.max_steps)
        else:
            result = h.check(args.max_runs, args.max_steps)
    except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError) as err:
        result = {'status': 'error', 'message': str(err)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {'ok': 0, 'counterexample': 1, 'error': 2, 'incomplete': 3}[result['status']]


if __name__ == '__main__':
    sys.exit(main())
