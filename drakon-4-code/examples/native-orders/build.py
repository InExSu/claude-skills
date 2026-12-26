#!/usr/bin/env python3
"""Build a validated native diagram from its DSL, then compile its rules to JS."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
DEFAULT_HUB = ROOT.parents[2] / "drakonhub"
COMPILER = ROOT.parents[1] / "scripts" / "compile_native_js.py"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true", help="read-only drift check of graph and generated code")
    p.add_argument("--engine", action="store_true", help="also use drakonhub's real renderer/pseudocode")
    p.add_argument("--drakonhub", type=Path, default=Path(os.environ.get("DRAKONHUB_DIR", DEFAULT_HUB)))
    args = p.parse_args()
    hub = args.drakonhub.resolve()
    try:
        with tempfile.TemporaryDirectory(prefix="drakon-native-") as tmp:
            graph = Path(tmp) / "orders.drakon"
            code = Path(tmp) / "orders.mjs"
            cmd = [sys.executable, str(hub / "scripts/drakon_build.py"), str(ROOT / "orders.dsl"),
                   str(graph), "--expect", str(ROOT / "orders.paths.json")]
            if args.engine:
                cmd.append("--engine")
            subprocess.run(cmd, check=True, timeout=240)
            subprocess.run([sys.executable, str(COMPILER), str(graph),
                            str(ROOT / "orders.model.json"), str(code), "--drakonhub",
                            str(hub)], check=True, timeout=40)
            targets = {ROOT / "orders.drakon": graph, ROOT / "generated/orders.mjs": code}
            dirty = [str(target.relative_to(ROOT)) for target, source in targets.items()
                     if not target.exists() or target.read_bytes() != source.read_bytes()]
            if args.check:
                if dirty:
                    print("DRIFT " + ", ".join(dirty), file=sys.stderr)
                    return 1
                print("OK graph and generated code match byte for byte")
                return 0
            # Both candidates have passed graph, path, model and JS syntax checks.
            # A later filesystem error may leave one replaced; --check catches it.
            for target, source in targets.items():
                target.parent.mkdir(parents=True, exist_ok=True)
                temp = None
                try:
                    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as fout:
                        temp = Path(fout.name)
                        fout.write(source.read_bytes())
                    os.replace(temp, target)
                finally:
                    if temp is not None:
                        temp.unlink(missing_ok=True)
            print("OK built .drakon and ES module")
            return 0
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        print("ERROR " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
