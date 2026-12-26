#!/usr/bin/env python3
"""Independent cases, interpreter/compiled CLI differential, drift and mutations."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
DEFAULT_HUB = ROOT.parents[2] / "drakonhub"
COMPILER = ROOT.parents[1] / "scripts" / "compile_native_js.py"
TRACE_FIELDS = ("id", "type", "text", "outcome", "event", "next")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def o_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def v_save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def o_exec(args, expected=0, cwd=ROOT, raw=None):
    proc = subprocess.run([str(a) for a in args], cwd=cwd, input=raw, text=True,
                          capture_output=True, timeout=260, env=ENV)
    if proc.returncode != expected:
        raise AssertionError(f"{args}: exit {proc.returncode} != {expected}\n{proc.stdout}\n{proc.stderr}")
    return proc


def o_cli(value=None, cwd=ROOT, code=0, args=(), raw=None):
    if raw is None:
        raw = json.dumps(value, ensure_ascii=False)
    return json.loads(o_exec(["node", "cli.mjs", *args], cwd=cwd,
                             expected=code, raw=raw).stdout)


def a_trace(result):
    # lane/schedule only describe the interpreter's scheduler, not sequential
    # control. note is model-only explanatory text. Compare all executable steps.
    return [{k: step[k] for k in TRACE_FIELDS if k in step} for step in result["trace"]]


def v_expect(case, result):
    assert result["status"] == "ok", (case["id"], result["status"])
    assert result["events"] == case["events"], (case["id"], case["events"], result["events"])


def v_expect_failure(case, result):
    try:
        v_expect(case, result)
    except AssertionError:
        # Failure must be the semantic events, NOT syntax or invalid status.
        assert result["status"] == "ok" and result["events"] != case["events"]
        return
    raise AssertionError(f"Mutation survived independent expectation {case['id']}")


def v_compile(hub, graph, model, out, code=0, check=False):
    args = [sys.executable, COMPILER, graph, model, out, "--drakonhub", hub]
    if check:
        args.append("--check")
    return o_exec(args, expected=code)


def v_verify(hub, engine=False):
    graph = o_json(ROOT / "orders.drakon")
    model = o_json(ROOT / "orders.model.json")
    cases = o_json(ROOT / "acceptance.json")
    assert [case["input"]["orders"] for case in cases] == model["domains"]["orders"]
    assert len({case["id"] for case in cases}) == len(cases)
    build = [sys.executable, ROOT / "build.py", "--check", "--drakonhub", hub]
    if engine:
        build.append("--engine")
    original = {p: p.read_bytes() for p in (ROOT/"orders.drakon",ROOT/"generated/orders.mjs")}
    print(o_exec(build).stdout.strip().splitlines()[-1])

    checks = o_exec([sys.executable, hub/"scripts/drakon_run.py", "check", ROOT/"orders.drakon",
                     ROOT/"orders.model.json", "--max-runs", str(len(cases)),
                     "--traces", "--json"])
    report = json.loads(checks.stdout)
    assert report["status"] == "ok" and report["complete"] and report["runs"] == len(cases)
    assert report["truncated"] == 0 and report["coverage"]["missing"] == []
    assert len(report["traces"]) == len(cases)
    by_id = {case["id"]:case for case in cases}
    count_steps=0
    for case, interpretation in zip(cases, report["traces"]):
        assert interpretation["input"] == case["input"]
        compiled = o_cli(case["input"])
        v_expect(case, interpretation)
        v_expect(case, compiled)
        assert a_trace(compiled) == a_trace(interpretation), ("trace mismatch",case["id"])
        count_steps+=len(compiled["trace"])
        print("PASS",case["id"],len(compiled["trace"]),"steps",",".join(compiled["events"]))
    print(f"Model and real CLI: {len(cases)}/{len(cases)}, {count_steps} identical executable steps,"
          f" outcomes {report['coverage']['covered']}/{report['coverage']['total']}, complete=true")

    # CLI input contract and bounded execution are observable; no real effects.
    invalid = [
        ("broken-json", None, "{"),
        ("wrong-input-keys", {"orders":[],"extra":1}, None),
        ("paid-not-boolean", {"orders":[{"paid":1,"need":2,"responses":[3]}]}, None),
        ("invalid-quantity", {"orders":[{"paid":True,"need":0,"responses":[3]}]}, None),
        ("invalid-stock", {"orders":[{"paid":True,"need":2,"responses":[-1]}]}, None),
        ("fractional-literal", None, '{"orders":[{"paid":true,"need":1.0,"responses":[1]}]}'),
        ("nested-exponent-literal", None, '{"orders":[{"paid":true,"need":1,"responses":[1e0]}]}'),
        ("unsafe-literal", None, '{"orders":[{"paid":true,"need":1,"responses":[9007199254740993]}]}'),
    ]
    for name,value,raw in invalid:
        result=o_cli(value, code=2, raw=raw)
        assert result["status"] == "error" and "events" not in result, name
        print("PASS CLI rejects",name)
    limited=o_cli(by_id["batch-resets"]["input"],code=3,args=("--max-steps","1"))
    assert limited["status"]=="incomplete" and limited["events"]==[] and len(limited["trace"])==1
    print("PASS step budget returns incomplete (not ok)")

    with tempfile.TemporaryDirectory(prefix="drakon-native-test-") as td:
        tmp=Path(td)
        shutil.copyfile(ROOT/"cli.mjs",tmp/"cli.mjs")
        out=tmp/"generated/orders.mjs"
        out.parent.mkdir()
        graph_path=tmp/"orders.drakon"
        model_path=tmp/"orders.model.json"

        def reset():
            shutil.copyfile(ROOT/"generated/orders.mjs",out)
            v_save(graph_path,graph)
            v_save(model_path,model)

        def mutation(name, changed_graph, changed_model, case_id):
            reset()
            v_save(graph_path,changed_graph)
            v_save(model_path,changed_model)
            before=out.read_bytes()
            rejected=v_compile(hub,graph_path,model_path,out,code=1,check=True)
            assert "DRIFT" in rejected.stderr and out.read_bytes()==before
            v_compile(hub,graph_path,model_path,out)
            assert out.read_bytes()!=before
            result=o_cli(by_id[case_id]["input"],cwd=tmp)
            v_expect_failure(by_id[case_id],result)
            print("PASS mutation",name,"DRIFT + semantic failure",case_id,result["events"])

        # Flip only native polarity. Graph remains valid, old unpaid
        # independent expectation must now see an erroneous warehouse request.
        changed_graph=copy.deepcopy(graph)
        paid=next(item for item in changed_graph["items"].values()
                  if item.get("content")=="Заказ оплачен?")
        paid["flag1"]=1-paid["flag1"]
        mutation("native-question-polarity",changed_graph,model,"unpaid")

        # Alter executable predicate but leave requirements/expectations untouched.
        changed_model=copy.deepcopy(model)
        changed_model["rules"]["Пока ответ отсутствует и попыток меньше 2"]["test"]=[
            "and",["eq","$answer",None],["lt","$attempts",1]]
        mutation("retry-limit",graph,changed_model,"second-attempt")

        # Strict booleans: compiler syntax accepts a numeric guard expression,
        # execution must fail rather than treat 1 as truthy.
        reset()
        bad=copy.deepcopy(model)
        bad["rules"]["Заказ оплачен?"]["test"]=1
        v_save(model_path,bad)
        v_compile(hub,graph_path,model_path,out)
        result=o_cli(by_id["exact-stock"]["input"],cwd=tmp,code=2)
        assert result["status"]=="error" and "boolean" in result["message"]
        print("PASS non-boolean guard rejected at runtime")

        # Computational fixture: equal integer zeros take the same path.
        # Keep the real original model intact; only the temporary guard changes.
        reset()
        zero=copy.deepcopy(model)
        zero["rules"]["Заказ оплачен?"]["test"]=["eq",["at",["at","$order","responses"],0],0]
        v_save(model_path,zero)
        v_compile(hub,graph_path,model_path,out)
        raw='{"orders":[{"paid":true,"need":1,"responses":[%s]}]}'
        expected=["ask","hold","order-done","summary"]
        first=o_cli(cwd=tmp,raw=raw%"0")
        negative=o_cli(cwd=tmp,raw=raw%"-0")
        assert first["events"]==negative["events"]==expected
        assert a_trace(first)==a_trace(negative)
        print("PASS JSON integer -0 and 0 have identical control trace")

        # Verification assertions do not secretly control compiled execution.
        reset()
        independent=copy.deepcopy(model)
        independent["post"]["Одна общая сводка"]=False
        v_save(model_path,independent)
        v_compile(hub,graph_path,model_path,out,check=True)
        # The independent model must detect that impossible assertion; code
        # should remain byte-identical and continue to satisfy the real input.
        counter=json.loads(o_exec([sys.executable,hub/"scripts/drakon_run.py","check",
                    graph_path,model_path,"--max-runs",str(len(cases)),"--json"],expected=1).stdout)
        assert counter["status"]=="counterexample"
        v_expect(by_id["empty"],o_cli(by_id["empty"]["input"],cwd=tmp))
        print("PASS verification oracle does not affect generated actions")

        # Fail closed on executable text/unknown expressions and on unsupported
        # parallel structure. Previously generated file must survive each error.
        for name, bad_rule, wanted in [
            ("eval expression",["eval","process.exit(0)"],"Неизвестная операция"),
            ("effect-driven condition",["gt",["len","$events"],0],"computational data"),
            ("unbound symbol","$unknown","Неизвестная переменная"),
        ]:
            reset()
            bad=copy.deepcopy(model)
            bad["rules"]["Заказ оплачен?"]["test"]=bad_rule
            v_save(model_path,bad)
            before=out.read_bytes()
            failure=v_compile(hub,graph_path,model_path,out,code=2)
            assert wanted in failure.stderr and out.read_bytes()==before,(name,failure.stderr)
            print("PASS rejected",name)
        reset()
        parallel=hub/"templates/parallel-and-timer.drakon"
        before=out.read_bytes()
        failure=v_compile(hub,parallel,model_path,out,code=2)
        assert "Unsupported sequential icon" in failure.stderr and out.read_bytes()==before
        print("PASS refuses parallel icon; no sequential serialization")
        # No generated file is ever executed on a failed validation.

    assert all(p.read_bytes()==content for p,content in original.items())
    print("OK original graph/generated code unchanged by checks; 2 semantic mutations and 6 compiler/control checks")
    return 0


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drakonhub",type=Path,default=Path(os.environ.get("DRAKONHUB_DIR",DEFAULT_HUB)))
    parser.add_argument("--engine",action="store_true")
    args=parser.parse_args()
    try:
        sys.exit(v_verify(args.drakonhub.resolve(),args.engine))
    except (AssertionError,ValueError,KeyError,OSError,subprocess.SubprocessError) as exc:
        print("FAIL",exc,file=sys.stderr)
        sys.exit(1)
