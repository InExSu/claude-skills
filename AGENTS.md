# AGENTS.md — как читать этот репозиторий из агента

Этот репозиторий — набор скиллов в формате открытого стандарта [Agent Skills](https://agentskills.io)
([спецификация](https://github.com/agentskills/agentskills), тег `MIT`).

## Что здесь устроено

- Каждый скилл — папка `<имя-скилла>/SKILL.md`. Имя во frontmatter (`name`) всегда
  совпадает с именем папки; формат имён: строчные буквы, цифры, одиночные дефисы.
- Перед использованием скилла прочитай из его `SKILL.md`:
  - `description` — когда применять и, что не менее важно, когда **не** применять;
  - `allowed-tools` — только в `ru-psychoagent` и `if-condition-refactor`; это поле
    в стандарте экспериментальное, поддерживается не всеми агентами, и его содержимое
    влияет только на предодобрение инструментов, а не на доступность скилла;
  - `license` — во всех скиллах `MIT`.
- Не предполагай, что все инструменты/расширения твоего агента доступны другим
  агентам: этот репозиторий сознательно избегает агент-специфичных полей
  (`disable-model-invocation`, `context: fork`, хуки). Единственное исключение —
  `mcp__*` в `allowed-tools` у `ru-psychoagent`, имеющее смысл только в агентах
  с MCP-поддержкой и таким синтаксисом; игнорируй его, если твой агент его не понимает.
- Относительные пути внутри одного скилла всегда ведут внутрь его же папки
  (исключение — `drakonhub` и `drakon-silhouette` с подпапками `reference/`,
  `scripts/`, `templates/`). Копирование папки скилла целиком ничего не ломает.

## Как подключиться

- Отдай агенту файл `SKILL.md` (или папку скилла целиком) на чтение, либо скопируй
  папку в каталог скиллов твоего агента. Проверочные точки из каталога:
  `README.md` / `README.ru.md` (EN/RU).
- Для `drakonhub` три скрипта из четырёх требуют только Python 3 и стандартную
  библиотеку (`json`, `re`, `sys`, `textwrap`); сетевых запросов нет.
  `drakon-silhouette` — быстрый силуэт по Шалыто: компилятор на чистом Python,
  без Node/Playwright; регрессы: `python3 drakon-silhouette/tests/test_sil.py`.
  `spec-first-engineering` — исполняемый пример ограниченной проверки модели:
  `python3 spec-first-engineering/scripts/check_demo_model.py` (только стандартная
  библиотека; проверяет 7 safety-предикатов и ловит 3 внесённых дефекта).
  Проверки:
  `python3 scripts/drakon_tool.py check templates/choice-and-loop.drakon`,
  `python3 scripts/drakon_dsl.py roundtrip templates/minimal.drakon`,
  `python3 scripts/drakon_render.py svg templates/silhouette.drakon /tmp/out.svg`.
- Четвёртый скрипт, `drakonhub/scripts/drakon_try.py`, — необязательный: он
  строит холст настоящим движком DrakonHub и ловит зависания редактора. Ему
  нужны `git`, `node`, `playwright` и chromium в кэше Playwright; при первом
  запуске он клонирует `stepan-mitkin/drakonhub_desktop` в `drakonhub/.cache/`
  (каталог в `.gitignore`). Без него скилл полностью работоспособен.

## Каталог (кратко)

Testing: `tdd-bugfix`, `quality-tests`, `self-test-design`, `game-ui-probe`, `proof-of-correctness`,
`pluscal-tlc-model-checking` (PlusCal + TLC: модель управления прогоном).
Architecture: `pure-functions`, `if-condition-refactor`, `noosphere`,
`state-machine-if-improves-understanding`, `spaghetti-rwd`. Naming: `hungarian-notation`
(opt-in), `constant-naming-convention`, `explicit-boolean-returns`, `token-economy`.
Pipelines & process: `rwd-chain`, `spec-driven-dev`, `spec-first-engineering`, `gauntlet-loop`.
Prompting & review: `altitude-prompt`, `depth-prompt`, `range-prompt`,
`drift-check`, `elephant-goldfish-review`. Session cost: `agent-token-budget`.
Agents & diagrams: `ru-psychoagent`, `orca-ade`, `drakonhub` (DSL → JSON-диаграмма ДРАКОН,
просмотр на https://drakonhub.com). Game graphics: `casual-game-graphics`.
