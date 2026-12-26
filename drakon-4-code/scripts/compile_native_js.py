#!/usr/bin/env python3
"""Generate an ES module from a native DrakonHub graph and declarative model.

Sequential subset only. No eval, execution of labels, external effects, or
generation from arbitrary JavaScript strings. See examples/native-orders.
"""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

FLOW = {
    "action", "input", "output", "simpleinput", "simpleoutput", "question",
    "branch", "loopbegin", "loopend", "comment", "header", "end",
}
ACTIONS = {"action", "input", "output", "simpleinput", "simpleoutput"}
DECISIONS = {"question", "loopbegin"}
OPS_BINARY = {"add", "sub", "lt", "le", "gt", "ge"}
MAX_SAFE = 2**53 - 1
MAX_NODES = 1000


def s_json(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def s_lit(value):
    # Parse an encoded JSON string rather than using JS object-literal syntax;
    # even keys like "__proto__" stay data. No executable fragments are accepted.
    if isinstance(value, (list, dict)):
        return "JSON.parse(" + s_json(s_json(value)) + ")"
    return s_json(value)


def v_json_check(value, depth=0):
    if depth > 32:
        raise ValueError("JSON depth exceeds 32")
    if value is None or type(value) in (bool, str):
        return
    if type(value) is int:
        if abs(value) > MAX_SAFE:
            raise ValueError("Only ECMAScript safe integers are supported")
        return
    if isinstance(value, (list, dict)):
        for item in (value.values() if isinstance(value, dict) else value):
            v_json_check(item, depth + 1)
        return
    raise ValueError("Only JSON with safe integer numbers is supported")


def o_hub_load(directory=None):
    root = Path(directory or os.environ.get("DRAKONHUB_DIR") or
                Path(__file__).resolve().parents[2] / "drakonhub").resolve()
    scripts = root / "scripts"
    for name in ("drakon_format.py", "drakon_model.py", "drakon_build.py"):
        if not (scripts / name).is_file():
            raise ValueError(f"Install drakonhub separately or set DRAKONHUB_DIR: missing {name}")
    # This loads the operator's trusted installed skill, not user input.
    sys.path.insert(0, str(scripts))
    return importlib.import_module("drakon_format"), importlib.import_module("drakon_model")


def s_expr(value, names):
    if isinstance(value, str) and value.startswith("$"):
        name = value[1:]
        if name not in names:
            raise ValueError(f"Rule may only read computational data: {value!r}")
        return f"v_Read(o_Data,{s_lit(name)})"
    if not isinstance(value, list):
        if isinstance(value, dict):
            raise ValueError("Object literals require ['lit', value]")
        return s_lit(value)
    if not value or not isinstance(value[0], str):
        raise ValueError("Expected [operator, arguments...]")
    op, *args = value
    if op == "lit":
        if len(args) != 1:
            raise ValueError("lit requires one argument")
        return s_lit(args[0])
    emitted = [s_expr(a, names) for a in args]
    if op in OPS_BINARY and len(emitted) == 2:
        return f"v_IntOp({s_lit(op)},{','.join(emitted)})"
    if op in ("eq", "ne") and len(emitted) == 2:
        return ("!" if op == "ne" else "") + f"v_Equal({','.join(emitted)})"
    if op in ("and", "or") and emitted:
        join = " && " if op == "and" else " || "
        return "(" + join.join(f"v_Bool({a})" for a in emitted) + ")"
    if op == "not" and len(emitted) == 1:
        return f"(!v_Bool({emitted[0]}))"
    if op == "if" and len(emitted) == 3:
        return f"(v_Bool({emitted[0]}) ? {emitted[1]} : {emitted[2]})"
    if op == "at" and len(emitted) in (2, 3):
        return f"v_At({','.join(emitted)})"
    if op == "len" and len(emitted) == 1:
        return f"v_Len({emitted[0]})"
    if op == "count" and len(emitted) == 2:
        return f"v_Count({','.join(emitted)})"
    raise ValueError(f"Unsupported executable expression: {op!r} (or wrong arity)")


# Only this fixed runtime template is emitted. Rules are compiled as static
# calls/literals; no rule may supply JS statements, dynamic property writes,
# new imports, event callbacks, or its own control-flow transition.
RUNTIME = """
// JSON equality: preserve types, ignore object key order, treat -0 as 0
// like Python JSON integers. Do not apply JS loose equality.
function v_Equal(a,b) {
    if(a===b) return true;
    if(Array.isArray(a)&&Array.isArray(b))
        return a.length===b.length&&a.every((v,i)=>v_Equal(v,b[i]));
    if(b_Object(a)&&b_Object(b))
        return Object.keys(a).length===Object.keys(b).length&&
            Object.keys(a).every(k=>Object.hasOwn(b,k)&&v_Equal(a[k],b[k]));
    return false;
}
function v_Bool(value) {
    if (typeof value !== 'boolean') throw Error('Guard must return boolean');
    return value;
}
function v_IntOp(op,l,r) {
    if (!Number.isSafeInteger(l) || !Number.isSafeInteger(r))
        throw Error('Expected safe integers for '+op);
    switch(op) {
        case 'lt': return l<r; case 'le': return l<=r;
        case 'gt': return l>r; case 'ge': return l>=r;
        case 'add': case 'sub': {
            const result=op==='add'?l+r:l-r;
            if(!Number.isSafeInteger(result)) throw Error('Integer overflow');
            return result;
        }
        default: throw Error('Unknown integer operation');
    }
}
function b_Object(value) {
    return value!==null && typeof value==='object' && !Array.isArray(value) &&
      (Object.getPrototypeOf(value)===Object.prototype || Object.getPrototypeOf(value)===null);
}
function v_Read(data,name) {
    if(!Object.hasOwn(data,name)) throw Error('Undefined computational data: '+name);
    return data[name];
}
function v_At(collection,key,...fallback) {
    if (Array.isArray(collection) && Number.isSafeInteger(key) && key>=0) {
        if(key<collection.length) return collection[key];
    } else if(b_Object(collection) && typeof key==='string') {
        if(Object.hasOwn(collection,key)) return collection[key];
    } else throw Error('at expects a list/index or object/string key');
    if(fallback.length===1) return fallback[0];
    throw Error('Missing item: '+String(key));
}
function v_Len(value) {
    if(Array.isArray(value)) return value.length;
    if(typeof value==='string') return [...value].length;
    if(b_Object(value)) return Object.keys(value).length;
    throw Error('len expects JSON array, object, or string');
}
function v_Count(array,value) {
    if(!Array.isArray(array)) throw Error('count expects array');
    return array.filter(item=>v_Equal(item,value)).length;
}
function v_JsonCheck(value, depth=0, budget={left:100000}) {
    if(--budget.left<0 || depth>32) throw Error('JSON input exceeds bounded size');
    if(value===null || typeof value==='boolean' || typeof value==='string' || Number.isSafeInteger(value)) return;
    if(Array.isArray(value)) {
        for(const item of value) v_JsonCheck(item,depth+1,budget);
        return;
    }
    if(b_Object(value)) {
        for(const k of Object.keys(value)) v_JsonCheck(value[k],depth+1,budget);
        return;
    }
    throw Error('Input must be JSON data with safe integer numbers');
}
"""


def s_compile(doc, model, hub_dir=None):
    v_json_check(doc)
    v_json_check(model)
    fmt, sem = o_hub_load(hub_dir)
    if not isinstance(doc, dict) or not isinstance(doc.get("items"), dict):
        raise ValueError("Expected native .drakon object")
    if not 1 <= len(doc["items"]) <= MAX_NODES:
        raise ValueError(f"Diagram must contain 1..{MAX_NODES} icons")
    for pair in doc["items"].items():
        sid, node = pair
        if not isinstance(node, dict) or node.get("type") not in FLOW:
            kind = node.get("type") if isinstance(node, dict) else None
            raise ValueError(f"Unsupported sequential icon {sid}: {kind!r}; parallel/select/explicit arrows are not compiled")
    errors, remarks = fmt.check_drakon(doc)
    if errors or remarks:
        raise ValueError("Native validation: " + "; ".join(errors + remarks))
    graph = sem.Graph(doc)
    rules = sem.o_rules_create(graph, model)
    if graph.o_forks:
        raise ValueError("Parallel processes are outside the sequential compiler profile")
    nodes = graph.o_nodes
    names = set(model.get("domains", {})) | set(model.get("initial", {}))
    for sid, rule in rules.items():
        if "note" in rule:
            raise ValueError(f"Rule {sid}: note annotations are outside this compiler profile")
        if "each" in rule:
            names.add(rule["as"])
            if "index" in rule:
                names.add(rule["index"])
    # Compiler records executable semantics, not acceptance or model properties.
    # They belong to independent checks, never to the generated decision logic.
    semantic = {"graph": doc, "rules": model.get("rules", {}),
                "initial": model.get("initial", {}),
                "inputNames": sorted(model.get("domains", {}))}
    digest = hashlib.sha256(s_json(semantic).encode()).hexdigest()
    lines = [
        "// Generated by compile_native_js.py from native .drakon + executable model rules. Do not edit.",
        "// Executable source SHA-256: " + digest,
        "// Scope: sequential graph; domain values and model assertions are not executable program logic.",
        RUNTIME.rstrip(), "",
        "export function run(o_Input, i_MaxSteps=500) {",
        "    if (!Number.isSafeInteger(i_MaxSteps) || i_MaxSteps<1 || i_MaxSteps>100000)",
        "        throw Error('Step budget must be an integer 1..100000');",
        f"    const a_Inputs={s_lit(sorted(model.get('domains', {})))};",
        "    if(!b_Object(o_Input) || !v_Equal(Object.keys(o_Input).sort(),a_Inputs))",
        "        throw Error('Input keys must match domains');",
        "    v_JsonCheck(o_Input);",
        f"    const o_Data=Object.assign(Object.create(null),o_Input,{s_lit(model.get('initial', {}))});",
        # Control data never resides in computational variables or effect list.
        f"    const o_Control={{pc:{s_lit(graph.s_entry)},stack:[]}};",
        "    const a_Events=[], a_Trace=[];",
        "    function v_Pop(){",
        "        const frame=o_Control.stack.pop();",
        "        for(const name of frame.slots) delete o_Data[name];",
        "    }",
        "    function v_Step(id,type,text,next,extra={}){",
        "        a_Trace.push({id,type,text,next,...extra});",
        "        o_Control.pc=next;",
        "    }",
        "    for(let step=0;step<i_MaxSteps;step++){",
        "        const previous=o_Control.stack.at(-1);",
        "        if(previous && previous.exit===o_Control.pc) v_Pop();",
        "        switch(o_Control.pc){",
    ]
    # Numeric/string IDs are always encoded literals, never concatenated as code.
    for sid in sorted(nodes):
        node = nodes[sid]
        kind = node["type"]
        if kind == "header":
            continue
        base = ",".join(s_lit(v) for v in (sid, kind, node.get("content", "")))
        rule = rules.get(sid, {})
        lines.append(f"        case {s_lit(sid)}: {{")
        prefix = "            "
        def add(line):
            lines.append(prefix + line)
        if kind in ACTIONS:
            sets = rule.get("set", {})
            if sets:
                pairs = ",".join("[" + s_lit(k) + "]:" + s_expr(v, names) for k,v in sorted(sets.items()))
                # All RHS evaluate against the pre-action state before updating.
                add("const patch={" + pairs + "}; Object.assign(o_Data,patch);")
            extra = ""
            if "emit" in rule:
                event = s_lit(rule["emit"])
                add(f"a_Events.push({event});")
                extra = f",{{event:{event}}}"
            add(f"v_Step({base},{s_lit(node['one'])}{extra}); continue;")
        elif kind == "question":
            yes = node["one"] if node["flag1"] == 1 else node["two"]
            no = node["two"] if node["flag1"] == 1 else node["one"]
            add("const answer=v_Bool(" + s_expr(rule["test"], names) + ");")
            add(f"v_Step({base},answer?{s_lit(yes)}:{s_lit(no)},{{outcome:answer?'да':'нет'}}); continue;")
        elif kind == "loopbegin":
            end = graph.o_pairs[sid]
            exit_id = nodes[end]["one"]
            slots = [rule[k] for k in ("as", "index") if k in rule]
            add(f"let frame=o_Control.stack.at(-1);")
            add(f"if(!frame || frame.id!=={s_lit(sid)}){{")
            add(f"    frame={{id:{s_lit(sid)},end:{s_lit(end)},exit:{s_lit(exit_id)},index:0,slots:{s_lit(slots)}}};")
            if "each" in rule:
                add(f"    frame.values={s_expr(rule['each'],names)};")
                add("    if(!Array.isArray(frame.values)) throw Error('each expects an array');")
            add("    o_Control.stack.push(frame);")
            add("}")
            if "each" in rule:
                add("const enter=frame.index<frame.values.length;")
                add("if(enter){")
                add(f"    o_Data[{s_lit(rule['as'])}]=frame.values[frame.index];")
                if "index" in rule:
                    add(f"    o_Data[{s_lit(rule['index'])}]=frame.index;")
                add("}")
            else:
                add(f"const enter=v_Bool({s_expr(rule['test'],names)});")
            add("if(!enter) v_Pop();")
            add(f"v_Step({base},enter?{s_lit(node['one'])}:{s_lit(exit_id)},{{outcome:enter?'enter':'exit'}}); continue;")
        elif kind == "loopend":
            add("const frame=o_Control.stack.at(-1);")
            add(f"if(!frame || frame.end!=={s_lit(sid)}) throw Error('Invalid loop stack');")
            add("frame.index++;")
            add(f"v_Step({base},frame.id); continue;")
        elif kind == "end":
            add("if(o_Control.stack.length) throw Error('Unclosed loop');")
            add(f"v_Step({base},null); return {{status:'ok',events:a_Events,trace:a_Trace}};")
        else:
            add(f"v_Step({base},{s_lit(node['one'])}); continue;")
        lines.append("        }")
    lines.extend([
        "        default: throw Error('Invalid control state');",
        "        }",
        "    }",
        "    return {status:'incomplete',limit:'max-steps',events:a_Events,trace:a_Trace};",
        "}", "",
    ])
    return "\n".join(lines)


def i_main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diagram", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--drakonhub", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    temp = None
    try:
        if args.output.suffix != ".mjs" or args.output.resolve() in (
                args.diagram.resolve(), args.model.resolve()):
            raise ValueError("Output must be a separate .mjs file")
        _, sem = o_hub_load(args.drakonhub)
        source = s_compile(sem.o_json_load(args.diagram), sem.o_json_load(args.model), args.drakonhub)
        # Syntax-check the precise bytes without evaluating the artifacts.
        with tempfile.NamedTemporaryFile(suffix=".mjs", delete=False) as fout:
            temp = Path(fout.name)
            fout.write(source.encode("utf-8"))
        checked = subprocess.run(["node", "--check", str(temp)], capture_output=True, text=True, timeout=20)
        if checked.returncode:
            raise ValueError("Generated JS syntax check failed: " + checked.stderr.strip())
        if args.check:
            if not args.output.is_file() or args.output.read_bytes() != source.encode("utf-8"):
                print("DRIFT " + str(args.output), file=sys.stderr)
                return 1
            print("OK exact generated bytes")
            return 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # Atomic replacement in the destination filesystem.
        destination_temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=args.output.parent, suffix=".mjs", delete=False) as fout:
                destination_temp = Path(fout.name)
                fout.write(source.encode("utf-8"))
            os.replace(destination_temp, args.output)
        finally:
            if destination_temp is not None:
                destination_temp.unlink(missing_ok=True)
        print("OK " + str(args.output))
        return 0
    except (ValueError, KeyError, TypeError, OSError, ImportError, RecursionError,
            subprocess.SubprocessError) as error:
        print("ERROR " + str(error), file=sys.stderr)
        return 2
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(i_main())
