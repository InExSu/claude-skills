#!/usr/bin/env python3
"""Проверенная сборка из канонического DSL, подготовленного моделью.

Из папки drakonhub:
  python3 scripts/drakon_build.py templates/order.dsl out.drakon
  python3 scripts/drakon_build.py templates/order.dsl out.drakon --expect templates/order.paths.json --engine --json
  --engine   требовать рендер и псевдокод настоящего DrakonHub
  --expect   сверить маршруты из требований с рёбрами графа
  --json     один отчёт JSON, включая текст для обратной сверки
  --profile  вывести длительность и пик памяти шагов Python

Код 0 означает успех запрошенных проверок, 1 — отказ, 2 — неверный вызов.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
import tracemalloc
from dataclasses import dataclass, field
from itertools import zip_longest
from pathlib import Path

from drakon_contract import s_paths_validate, s_source_validate
from drakon_format import (DslError, build_diagram, check_drakon, diagram_to_dsl,
                           load_doc, parse_dsl, save_doc)


@dataclass
class NS_Container:
    o_args: argparse.Namespace
    f_RWD_Start_Time: float = field(default_factory=time.perf_counter)
    a_Log: list = field(default_factory=list)
    a_Profile: list = field(default_factory=list)
    o_Error: dict = None
    s_step: str = ""
    s_source: str = ""
    a_roots: list = field(default_factory=list)
    o_doc: dict = field(default_factory=dict)
    s_readback: str = ""
    s_engine: str = "skipped"
    s_temp: str = ""


def b_Has_Error(ns):
    return ns.o_Error is not None


def v_Error_Set(ns, s_code, s_message):
    ns.o_Error = dict(s_Code=s_code, s_Message=s_message, s_Step=ns.s_step,
                      f_Time=time.time(), a_Stack=traceback.format_stack(limit=4))


def s_Error_Get(ns):
    o_error = ns.o_Error
    return f"[{o_error['s_Step']}] {o_error['s_Code']}: {o_error['s_Message']}"


def v_RWD(c_step, ns):
    if b_Has_Error(ns) and c_step != v_profile_RWD:
        return
    ns.s_step = c_step.__name__
    f_start = time.perf_counter()
    try:
        c_step(ns)
    except (DslError, ValueError, OSError, RecursionError, subprocess.SubprocessError) as o_exc:
        v_Error_Set(ns, type(o_exc).__name__, str(o_exc))
    if c_step != v_profile_RWD:
        ns.a_Log.append(ns.s_step)
        if ns.o_args.b_profile:
            ns.a_Profile.append(dict(s_Step=ns.s_step, b_Ok=not b_Has_Error(ns),
                                     f_Ms=(time.perf_counter()-f_start)*1000,
                                     i_PeakBytes=tracemalloc.get_traced_memory()[1]))


def v_source_load_RWD(ns):
    o_args = ns.o_args
    if o_args.o_dest.suffix.lower() != ".drakon" or o_args.o_dest.resolve() in (
            o_args.o_src.resolve(), Path(o_args.s_expect).resolve()):
        v_Error_Set(ns, "DEST", "задайте отдельный выходной файл с расширением .drakon")
        return
    ns.s_source = o_args.o_src.read_text(encoding="utf-8").rstrip("\n")
    ns.a_roots = parse_dsl(ns.s_source)
    s_error = s_source_validate(ns.a_roots, ns.s_source)
    if s_error:
        v_Error_Set(ns, "DSL", s_error)


def v_graph_create_RWD(ns):
    ns.o_doc = build_diagram(ns.a_roots)
    a_errors, a_remarks = check_drakon(ns.o_doc)
    if a_errors or a_remarks:
        v_Error_Set(ns, "GRAPH", "\n".join(a_errors + a_remarks))


def v_fidelity_check_RWD(ns):
    ns.s_readback = diagram_to_dsl(ns.o_doc)
    for i, (s_old, s_new) in enumerate(zip_longest(ns.s_source.split("\n"),
                                                  ns.s_readback.split("\n"), fillvalue=""), 1):
        if s_old != s_new:
            v_Error_Set(ns, "FIDELITY", f"строка {i}: источник {s_old!r}, из схемы {s_new!r}")
            return
    o_rebuilt = build_diagram(parse_dsl(ns.s_readback))
    if o_rebuilt != ns.o_doc or diagram_to_dsl(o_rebuilt) != ns.s_readback:
        v_Error_Set(ns, "ROUNDTRIP", "повторная сборка изменила граф или текст")


def v_paths_check_RWD(ns):
    a_paths = json.loads(Path(ns.o_args.s_expect).read_text(encoding="utf-8"))
    s_error = s_paths_validate(ns.o_doc, a_paths)
    if s_error:
        v_Error_Set(ns, "PATH", s_error)


def v_candidate_save_RWD(ns):
    o_dest = ns.o_args.o_dest
    with tempfile.NamedTemporaryFile(dir=o_dest.parent, suffix=".drakon", delete=False) as o_file:
        ns.s_temp = o_file.name
    save_doc(ns.o_doc, ns.s_temp)
    if load_doc(ns.s_temp) != ns.o_doc:
        v_Error_Set(ns, "WRITE", "записанный граф изменился")


def v_engine_check_RWD(ns):
    ns.s_engine = "failed"
    o_proc = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("drakon_try.py")), "check", ns.s_temp],
        capture_output=True, text=True, timeout=210)
    if o_proc.returncode or not o_proc.stdout.startswith("OK\t"):
        s_reason = o_proc.stdout.strip() or o_proc.stderr.strip() or "нет ответа"
        v_Error_Set(ns, "ENGINE", s_reason[:1000])
        return
    ns.s_engine = "passed"


def v_result_save_RWD(ns):
    os.replace(ns.s_temp, ns.o_args.o_dest)
    ns.s_temp = ""


def v_profile_RWD(ns):
    o_report = dict(b_Ok=not b_Has_Error(ns), s_Engine=ns.s_engine, a_Log=ns.a_Log,
                    s_Readback=ns.s_readback)
    if b_Has_Error(ns):
        o_report["o_Error"] = ns.o_Error
    if ns.o_args.b_profile:
        o_report.update(a_Profile=ns.a_Profile, f_TotalMs=(time.perf_counter()-ns.f_RWD_Start_Time)*1000)
    if ns.o_args.b_json:
        print(json.dumps(o_report, ensure_ascii=False))
        return
    if b_Has_Error(ns):
        print("Ошибка", s_Error_Get(ns), file=sys.stderr)
    else:
        print(f"OK {ns.o_args.o_dest} | DrakonHub: {ns.s_engine}")
        print(ns.s_readback)
    if ns.o_args.b_profile:
        for o_row in ns.a_Profile:
            print("{s_Step} ok={b_Ok} {f_Ms:.2f} ms peak={i_PeakBytes} B".format(**o_row))
        print(f"Итого {o_report['f_TotalMs']:.2f} ms, ok={o_report['b_Ok']}")


def i_main_process(a_args):
    if not a_args:
        print(__doc__)
        return 2
    o_parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    o_parser.add_argument("o_src", type=Path, metavar="input.dsl")
    o_parser.add_argument("o_dest", type=Path, metavar="output.drakon")
    o_parser.add_argument("--engine", action="store_true", dest="b_engine")
    o_parser.add_argument("--expect", default="", dest="s_expect", metavar="paths.json")
    o_parser.add_argument("--json", action="store_true", dest="b_json")
    o_parser.add_argument("--profile", action="store_true", dest="b_profile")
    ns = NS_Container(o_parser.parse_args(a_args))
    if ns.o_args.b_profile:
        tracemalloc.start()
    try:
        v_RWD(v_source_load_RWD, ns)
        v_RWD(v_graph_create_RWD, ns)
        v_RWD(v_fidelity_check_RWD, ns)
        if ns.o_args.s_expect:
            v_RWD(v_paths_check_RWD, ns)
        v_RWD(v_candidate_save_RWD, ns)
        if ns.o_args.b_engine:
            v_RWD(v_engine_check_RWD, ns)
        v_RWD(v_result_save_RWD, ns)
        v_RWD(v_profile_RWD, ns)
    finally:
        if ns.s_temp:
            Path(ns.s_temp).unlink(missing_ok=True)
        if ns.o_args.b_profile:
            tracemalloc.stop()
    return int(b_Has_Error(ns))


if __name__ == "__main__":
    sys.exit(i_main_process(sys.argv[1:]))
