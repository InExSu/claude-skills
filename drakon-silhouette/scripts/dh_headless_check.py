#!/usr/bin/env python3
"""Headless-проверка .drakon реальным движком DrakonHub.

Используется, если доступен репозиторий Степана Митькина
(drakonhub_desktop). Поднимает локальный HTTP-сервер на его папке,
открывает drakonhub.html в headless Chromium (Playwright) и через
page.evaluate вызывает DrakonCanvas.setDiagram() для каждого .drakon.

Ловит ошибки раскладки (head.right is busy, head.down is busy и т.п.),
которые структурный валидатор drakon_format.py не видит.

Использование:
  python3 dh_headless_check.py FILE.drakon [FILE2.drakon ...]
  python3 dh_headless_check.py --auto     # все .drakon в ./Схемы

Переменные окружения:
  DRAKONHUB_REPO   путь к drakonhub_desktop (ищется автоматически)
  NODE_PATH        путь к node_modules с playwright (по умолчанию ~/node_modules)
"""
import http.server
import os
import subprocess
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path

S_PROBE = """
const { chromium } = require('playwright');
(async () => {
  const base = process.argv[2];
  const files = process.argv.slice(3);
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await page.goto(base + '/drakonhub.html', { waitUntil: 'load', timeout: 30000 });

  const results = [];
  for (const f of files) {
    const data = await page.evaluate(async ({ base, file }) => {
      try {
        const doc = await (await fetch(base + '/' + file)).json();
        const inst = {
          config: dh2config(), core: dh2core(), canvas: drakon_canvas(),
          widget: drakonhubwidget_10(), edit: edit_tools(), html: html_0_1(),
          widgets: simplewidgets_0_1(), utils: utils(), common: dh2common(),
        };
        inst.common.drakon_canvas = inst.canvas; inst.common.gconfig = inst.config;
        inst.common.html = inst.html; inst.common.utils = inst.utils;
        inst.common.widgets = inst.widgets;
        inst.core.drakon_canvas = inst.canvas; inst.core.gconfig = inst.config;
        inst.core.html = inst.html; inst.core.utils = inst.utils;
        inst.core.widgets = inst.widgets;
        inst.canvas.edit_tools = inst.edit; inst.canvas.gconfig = inst.config;
        inst.canvas.html = inst.html;
        inst.canvas.tracing = {
          trace(){}, getTraces(){return [];}, registerEvent(){},
          startEvent(){}, stopEvent(){},
        };
        inst.canvas.utils = inst.utils;
        inst.widget.drakon_canvas = inst.canvas; inst.widget.gconfig = inst.config;
        inst.widget.html = inst.html; inst.widget.tracing = inst.canvas.tracing;
        inst.widget.utils = inst.utils; inst.widget.widgets = inst.widgets;
        inst.edit.utils = inst.utils;
        inst.widgets.gconfig = inst.config; inst.widgets.html = inst.html;
        inst.widgets.tracing = inst.canvas.tracing; inst.widgets.utils = inst.utils;

        const dc = inst.canvas.DrakonCanvas();
        dc.init({});
        const host = document.createElement('div');
        document.body.appendChild(host);
        dc.render(1200, 900, inst.config);
        const diagram = Object.assign({ id: 'probe', type: 'drakon', name: 'probe' }, doc);
        try {
          await dc.setDiagram('probe', diagram, { onChange(){}, onChanged(){} }, false);
          return { ok: true, nodes: Object.keys(dc.visuals ? dc.visuals.nodes : {}).length };
        } catch (e) {
          return { ok: false, err: e.message,
                   stack: (e.stack || '').split('\\n').slice(0, 5) };
        }
      } catch (e) {
        return { ok: false, err: e.message };
      }
    }, { base, file: f });
    results.push({ file: f, ...data });
  }
  console.log(JSON.stringify({ results, errors }, null, 2));
  await browser.close();
})().catch(e => { console.error(e); process.exit(2); });
"""


def find_repo() -> Path | None:
    env = os.environ.get("DRAKONHUB_REPO")
    if env and Path(env).is_dir():
        return Path(env)
    home = Path.home()
    for p in [
        home / "Documents/GitHub/_Different/drakonhub_desktop",
        home / "dev/drakonhub_desktop",
        home / "drakonhub_desktop",
    ]:
        if (p / "drakonhub.html").is_file():
            return p
    return None


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--auto":
        files = sorted(Path.cwd().glob("Схемы/*.drakon"))
    else:
        files = [Path(a) for a in args]

    if not files:
        print("Укажите .drakon файлы или --auto", file=sys.stderr)
        return 2

    repo = find_repo()
    if repo is None:
        print("DrakonHub repo не найден; headless-проверка пропущена")
        return 0

    probe = Path(tempfile.gettempdir()) / "dh_probe.js"
    probe.write_text(S_PROBE, encoding="utf-8")

    # Копируем схемы во временную папку внутри репозитория, чтобы fetch их видел.
    tmp = repo / "_probe_schemas"
    tmp.mkdir(exist_ok=True)
    rel = []
    for f in files:
        dest = tmp / f.name
        dest.write_bytes(Path(f).read_bytes())
        rel.append("_probe_schemas/" + f.name)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Quiet, directory=str(repo))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()

    env = dict(os.environ)
    env["NODE_PATH"] = env.get("NODE_PATH", str(Path.home() / "node_modules"))
    try:
        r = subprocess.run(
            ["node", str(probe), f"http://127.0.0.1:{server.server_address[1]}"] + rel,
            capture_output=True, text=True, cwd=str(repo), env=env, timeout=180,
        )
    finally:
        server.shutdown()

    out = r.stdout.strip() or r.stderr.strip()
    print(out)

    import json
    try:
        data = json.loads(out)
    except Exception:
        return 1
    bad = [x for x in data.get("results", []) if not x.get("ok")]
    for x in bad:
        print("FAIL:", x["file"], x.get("err"), file=sys.stderr)
    return 1 if bad or r.returncode != 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
