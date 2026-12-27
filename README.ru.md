> [!IMPORTANT]
> **Репозиторий архивный.** Дальнейшее развитие системы навыков ведётся в [AI-Agent-Skill-System-for-Software-Design](https://github.com/InExSu/AI-Agent-Skill-System-for-Software-Design). Этот репозиторий сохраняется для истории и совместимости.

<div align="center">

# 🧠 Скиллы для AI-агентов

**Коллекция [Agent Skills](https://agentskills.io) для AI-агентов** — стандарты кода, дисциплина тестирования, архитектурные паттерны, проектирование агентов и инструменты для диаграмм DRAKON. Подходит любому агенту, реализующему открытый стандарт, в том числе [Claude Code](https://claude.com/claude-code).

[![Skills](https://img.shields.io/badge/%D1%81%D0%BA%D0%B8%D0%BB%D0%BB%D0%BE%D0%B2-33-blue?style=flat-square)](#-каталог-скиллов)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-open%20standard-D97757?style=flat-square)](https://agentskills.io)
[![Python](https://img.shields.io/badge/python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)](#-drakonhub-под-микроскопом)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES6%2B-F7DF1E?style=flat-square&logo=javascript&logoColor=black)](#-каталог-скиллов)
[![Markdown](https://img.shields.io/badge/docs-RU%20%7C%20EN-000000?style=flat-square&logo=markdown&logoColor=white)](#-каталог-скиллов)

[![Last commit](https://img.shields.io/github/last-commit/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills/commits/master)
[![Commit activity](https://img.shields.io/github/commit-activity/y/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills/commits/master)
[![Repo size](https://img.shields.io/github/repo-size/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills)
[![Archived](https://img.shields.io/badge/status-archived-lightgrey?style=flat-square)](https://github.com/InExSu/AI-Agent-Skill-System-for-Software-Design)
[![CI](https://github.com/InExSu/claude-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/InExSu/claude-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/%D0%BB%D0%B8%D1%86%D0%B5%D0%BD%D0%B7%D0%B8%D1%8F-MIT-green?style=flat-square)](LICENSE)

[English](README.md) · **Русский**

</div>

---

## 📖 Что это

Это набор **скиллов для AI-агентов, реализующих открытый стандарт [Agent Skills](https://agentskills.io)**. Скилл — папка с файлом `SKILL.md`, во frontmatter которого указаны `name` и `description`. Агент читает описания при старте и сам решает, применим ли скилл к текущей задаче, — поэтому после установки они включаются в обычном диалоге, без специальных команд.

Большинство скиллов — **контракты поведения**: они запрещают класс удобных, но вредных упрощений (тавтологичные тесты, правка кода без воспроизводящего теста, функции-спагетти, токены, потраченные на вежливость). Меньшая часть — **инструментарий**: `drakonhub` поставляет Python-скрипты, справку по формату файлов и готовые шаблоны.

```mermaid
flowchart LR
    A[Запрос пользователя] --> B{Агент сверяет<br/>описание скилла}
    B -->|подходит| C[Загружается SKILL.md]
    B -->|не подходит| D[Ответ без скилла]
    C --> E{Правила и инструменты<br/>из скилла}
    E --> F[Ограниченный, проверяемый результат]
```

---

## 📚 Каталог скиллов

### 🧪 Тестирование и корректность

| Скилл | Что он требует |
|---|---|
| **[tdd-bugfix](tdd-bugfix/SKILL.md)** | Исправление багов строго по циклу **RED → YELLOW → GREEN**: сначала падающий тест, воспроизводящий баг, затем минимальная заплатка, затем чистая правка. Патчить исходники до появления красного теста запрещено. |
| **[quality-tests](quality-tests/SKILL.md)** | Тесты, которые проверяют поведение, а не наращивают покрытие. Таблица диагностики в начале плюс разделы об антипаттернах (тавтологичные тесты), о том, что тестировать, и почему набор тестов не ловит баги. |
| **[self-test-design](self-test-design/SKILL.md)** | Программы проектируются как надёжные устройства: Design-For-Test, встроенное самотестирование (BIST/POST), контракт `TestPort`, таблицы переходов состояний. Золотое правило: проверяй **отсутствие нежелательного** поведения, а не только наличие желаемого. |
| **[game-ui-probe](game-ui-probe/SKILL.md)** | Браузерные UI-пробы для игр и веб-приложений: скриншоты, computed style, направления камер, геометрия HUD и проверка «элемент виден и не за краем». Превращает «выглядит нормально» в числа и assert. |
| **[proof-of-correctness](proof-of-correctness/SKILL.md)** | Минимальное доказательство корректности кода — три вопроса (контракт, инвариант, граница доверия) за секунды, не часы. Ловит логические баги до запуска тестов. Без формальных методов (не Coq/Lean). |
| **[pluscal-tlc-model-checking](pluscal-tlc-model-checking/SKILL.md)** | Модель управления прогоном на PlusCal и проверка её TLC: метки — единственная переменная состояния, атомарные шаги, lock и ретраи, dry-run, флаги конфига, по инварианту на каждое обещание, живость. Реальные грабли (метка `Done` запрещена, `with` не парсится в pcal 1.11) и перенос модели обратно в код. |
| **[mail-vpn-smtp](mail-vpn-smtp/SKILL.md)** | Чинит «не удалось установить соединение с SMTP» в Thunderbird, когда VPN включён и его нельзя отключать: доказывает маршрут/фаервол/порт сокет-тестами, пускает только SMTP-хост мимо туннеля через per-host маршрут, переключает на STARTTLS 587. Ловушка AmneziaWG/WireGuard с `0.0.0.0/0`. |

### 🏗️ Архитектура и рефакторинг

| Скилл | Что он требует |
|---|---|
| **[pure-functions](pure-functions/SKILL.md)** | 7 аксиом для функций JavaScript/TypeScript: отображение входов в выходы, детерминизм, отсутствие побочных эффектов, формат результата `ok/error`, предусловия/постусловия/инварианты. |
| **[if-condition-refactor](if-condition-refactor/SKILL.md)** | Сложные условия `if`/`switch` превращаются в читаемые предикатные функции: ниже цикломатическая сложность, лучше тестируемость, никакой бизнес-логики внутри условий. |
| **[noosphere](noosphere/SKILL.md)** | Единый источник истины: один глобальный объект состояния `ns`, инициализируемый один раз и изменяемый через определённый интерфейс. Чистые функции **не должны** зависеть от `ns`. |
| **[state-machine-if-improves-understanding](state-machine-if-improves-understanding/SKILL.md)** | Правило выбора: когда switch-машина состояний Шалыто оправдана (нелинейные переходы, retry-циклы, постраничная загрузка), а когда лучше обычный SRP-код. |
| **[spaghetti-rwd](spaghetti-rwd/SKILL.md)** | Разбивает монолитную функцию на цепочку шагов с единственной ответственностью, разделяющих один объект состояния и выполняемых общим раннером. *(opt-in: `@spaghetti`)* |

### ✍️ Имена и стиль *(opt-in)*

| Скилл | Что он требует |
|---|---|
| **[hungarian-notation](hungarian-notation/SKILL.md)** | Префиксы типов для переменных, функций, ключей объектов, свойств классов и констант в любом языке. Только явное включение. *(активация: `@hungarian`)* |
| **[constant-naming-convention](constant-naming-convention/SKILL.md)** | Константы названы описательно, **включая хранимое значение**, чтобы код документировал сам себя. |
| **[explicit-boolean-returns](explicit-boolean-returns/SKILL.md)** | Смысл кода возврата назван словами: предикат именуется да/нет-вопросом (0 = «да»), статус у вызова поясняется словами, один `return 0` с противоположными трактовками у двух читателей — болезнь, а не гибкость. |
| **[token-economy](token-economy/SKILL.md)** | Каждый токен должен работать: никакой вежливости «для галочки» и пересказа уже сказанного — в промптах, инструкциях, документации и коде. |

### 🔗 Конвейеры и процесс

| Скилл | Что он требует |
|---|---|
| **[rwd-chain](rwd-chain/SKILL.md)** | Паттерн конвейера на JavaScript: каждый шаг — декорируемая функция над общим мутабельным `NS_Container`; если шаг выставил `s_Error`, цепочка останавливается. Поля для профилирования и логирования встроены. |
| **[spec-driven-dev](spec-driven-dev/SKILL.md)** | Спецификация первична, потом тесты, потом код. Глубина по риску (мини-спека для утилит, полная + защита данных для записи вовне). Каждое требование трассируется до теста. Антипаттерны запрещены явно. |
| **[spec-first-engineering](spec-first-engineering/SKILL.md)** | Проектирование, изменение и проверка систем от семантики домена, контрактов и иерархических машин состояний. Глубина по риску — от одного регрессионного теста до model checking; есть исполняемый пример ограниченной проверки модели с мутационными проверками. |
| **[gauntlet-loop](gauntlet-loop/SKILL.md)** | Цель + планка → мелкие части → builder строит → независимый critic сравнивает → починка → повтор. Без фиксированного числа раундов. Critic не имеет памяти рассуждений builder. *(метод, не код-скилл)* |

### 🎯 Промптинг и ревью

| Скилл | Что он требует |
|---|---|
| **[altitude-prompt](altitude-prompt/SKILL.md)** | Просить результат, а не задачу. «Панель, которая отвечает на вопросы, задаваемые каждую неделю» лучше, чем «панель с данными»: агент сам разбивает цель на задачи, а результат проверяется по цели. |
| **[depth-prompt](depth-prompt/SKILL.md)** | Просить глубину, а не достаточность. Добавка «сделай настолько хорошо, насколько возможно» заставляет агента проверять крайние случаи, обрабатывать ошибки и писать тесты вместо остановки на «работает». |
| **[range-prompt](range-prompt/SKILL.md)** | Описывать приложение через то, что оно делает для людей (глаголами), и разводить субагентов по областям — ревью покрывает всю поверхность, а не один угол. |
| **[drift-check](drift-check/SKILL.md)** | После реализации сверить код с планами и README: список всех расхождений и багов, затем предложения по исправлению. Ловит тихий разрыв между договорённостью и тем, что построено. |
| **[elephant-goldfish-review](elephant-goldfish-review/SKILL.md)** | Автор (elephant) держит контекст и пишет план; ревьюеры (goldfish) видят его с нулевым контекстом и атакуют: есть ли способ проще, понятен ли план без контекста, масштабируемость, хватает ли ясности для реализации без угадывания. |

### 🤖 ИИ-агенты, 🐉 Диаграммы и 🎮 Графика игр

| Скилл | Что он требует |
|---|---|
| **[agent-token-budget](agent-token-budget/SKILL.md)** | Расход токенов в сессиях агента: размер промпта, рост контекста, вывод инструментов, сжатие истории, выбор модели и лимиты шлюза. Превращает «почему кончаются кредиты» в бюджет с измеренной причиной. |
| **[ru-psychoagent](ru-psychoagent/SKILL.md)** | Принципы архитектуры ИИ-агентов из отечественной психологической школы — Лурия, Выготский, Бернштейн, Бахтин: внутренняя речь, сенсомоторные петли, смыслообразование. |
| **[drakonhub](drakonhub/SKILL.md)** | Преобразует текст в схему ДРАКОН. Сверяет пути с требованиями, [перебирает входы и находит контрпримеры](drakonhub/reference/interpreter.md), проверяет рендер и генерацию псевдокода в DrakonHub. Читает карты .graf. |
| **[drakon-silhouette](drakon-silhouette/SKILL.md)** | Быстрый силуэт ДРАКОН по коду: найти конечный автомат управления по Шалыто — управляющие состояния и переходы — и отбросить вычислительные состояния. Компактный DSL `.sil`, компилятор на чистом Python, без headless-движка. |
| **[drakon-4-code](drakon-4-code/SKILL.md)** | Сохраняет и переиспользует опыт создания DRAKON-схем как источника истины для генерации кода на любом языке: сгенерированные артефакты, приёмочные тесты и мутационные проверки. |
| **[browser-background](browser-background/SKILL.md)** | Фоновая автоматизация браузера через `orca computer`: никогда `--restore-window`, по возможности `--no-screenshot`, фокус по индексам из `get-app-state` — окно не перехватывает ввод. |
| **[orca-ade](orca-ade/SKILL.md)** | Управление Orca ADE CLI из агента: репозитории, worktree, терминалы, запуск/чтение/ожидание/уборка субагентов. Критический урок — проверяй бинарник агента в PATH до `worktree create --agent`. |
| **[casual-game-graphics](casual-game-graphics/SKILL.md)** | Графика и визуальный фидбек простых браузерных игр (три-в-ряд, кликеры, головоломки): таблица game-feel событий, удержание в первые 10 секунд, бюджеты производительности, адаптивное качество, доступность. Антипаттерны запрещены. |

---

## 🐉 drakonhub под микроскопом

Два скилла с исполняемым инструментарием. [`drakonhub`](drakonhub/SKILL.md) превращает обычный текст в диаграмму ДРАКОН (`.drakon`) и ментальные карты (`.graf`): полные правила, DSL, валидатор, рендер, шаблоны и медленная проверка настоящим движком. [`drakon-silhouette`](drakon-silhouette/SKILL.md) — быстрый путь: выделить конечный автомат управления по Шалыто из кода и нарисовать только состояния и переходы за ~20 мс на чистом Python. Для просмотра — [DrakonHub](https://drakonhub.com/) Степана Митькина.

Пример проверенной сборки заказа из каталога `drakonhub`. Добавьте `--engine` для проверки в Chromium.

```sh
python3 scripts/drakon_build.py templates/order.dsl order.drakon --expect templates/order.paths.json
```

---

## 📂 Структура репозитория

```
claude-skills/
├── README.md                  ← английская версия
├── README.ru.md               ← вы здесь (русская версия)
├── CONTRIBUTING.md            ← как предложить скилл или правку
├── CONTRIBUTING.ru.md
├── CODE_OF_CONDUCT.md         ← Contributor Covenant 2.1
├── SECURITY.md                ← модель угроз и как сообщить
├── LICENSE                    ← MIT
├── .editorconfig
├── .githooks/pre-commit       ← те же проверки, что в CI, перед каждым коммитом
├── .github/
│   ├── workflows/ci.yml       ← проверки на каждый push и pull request
│   ├── ISSUE_TEMPLATE/        ← формы бага и предложения скилла, плюс config.yml
│   ├── scripts/check_skills.py
│   └── PULL_REQUEST_TEMPLATE.md
├── AGENTS.md                  ← машиночитаемые заметки для AI-агентов, потребляющих репозиторий
├── install-links.sh           ← слинковать все скиллы в ~/.claude/skills
├── agent-token-budget/
│   └── SKILL.md
├── altitude-prompt/
│   └── SKILL.md
├── browser-background/
│   └── SKILL.md
├── casual-game-graphics/
│   └── SKILL.md
├── constant-naming-convention/
│   └── SKILL.md
├── depth-prompt/
│   └── SKILL.md
├── drakonhub/
│   ├── SKILL.md
│   ├── reference/{file-format,engine-rules,code-generator}.md
│   ├── scripts/{drakon_build,drakon_contract,drakon_format,drakon_tool,drakon_dsl,drakon_render,drakon_try}.py
│   ├── scripts/{sequence_format,state_format}.py
│   └── templates/{minimal,choice-and-loop,silhouette,select,parallel-and-timer}.drakon
│                  {workout,parallel-and-timer,order,packing,retry,routing}.dsl {mind-map.graf,silhouette.mmd}
│                  {oauth2-flow.seq,order-state.sm}
├── drakon-silhouette/
│   ├── SKILL.md
│   ├── reference/{shalyto-control-states,silhouette-dsl}.md
│   ├── scripts/{sil_compile,drakon_format}.py
│   ├── templates/{order,worker}.sil
│   └── tests/{test_sil.py,fixtures/*.sil}
├── drift-check/
│   └── SKILL.md
├── elephant-goldfish-review/
│   └── SKILL.md
├── gauntlet-loop/
│   └── SKILL.md
├── hungarian-notation/SKILL.md
├── if-condition-refactor/SKILL.md
├── noosphere/SKILL.md
├── orca-ade/
│   └── SKILL.md
├── pluscal-tlc-model-checking/
│   └── SKILL.md
├── pure-functions/SKILL.md
├── proof-of-correctness/
│   └── SKILL.md
├── quality-tests/SKILL.md
├── mail-vpn-smtp/
│   └── SKILL.md
├── range-prompt/
│   └── SKILL.md
├── ru-psychoagent/SKILL.md
├── rwd-chain/SKILL.md
├── self-test-design/SKILL.md
├── spaghetti-rwd/SKILL.md
├── spec-driven-dev/
│   └── SKILL.md
├── spec-first-engineering/
│   ├── SKILL.md
│   ├── references/{mathematics,workflow}.md
│   └── scripts/check_demo_model.py
├── state-machine-if-improves-understanding/SKILL.md
├── tdd-bugfix/SKILL.md
└── token-economy/SKILL.md
```

Все скиллы устроены одинаково: одна папка, один `SKILL.md`, YAML-frontmatter с `name` + `description` (у части указан ещё `allowed-tools`).

---

## 🚀 Установка

Склонируйте один раз, затем укажите своему агенту на папки:

```bash
git clone https://github.com/InExSu/claude-skills.git /tmp/claude-skills
```

Скиллы — это обычные папки, их потребит всё, что реализует стандарт [Agent Skills](https://agentskills.io). Куда именно положить папки, зависит от агента — смотрите его документацию про каталог скиллов. Два примера с Claude Code:

```bash
# все проекты: личные скиллы
mkdir -p ~/.claude/skills
cp -R /tmp/claude-skills/*/ ~/.claude/skills/

# один проект
mkdir -p .claude/skills
cp -R /tmp/claude-skills/*/ .claude/skills/
```

Ни регистрации, ни файла конфигурации: если папка с `SKILL.md` есть там, где агент ищет скиллы, — скилл установлен.

Чтобы поставить один скилл, скопируйте только его папку — она самодостаточна (справка и скрипты, если есть, лежат внутри той же папки):

```bash
cp -R /tmp/claude-skills/tdd-bugfix ~/.claude/skills/
```

Либо слинкуйте все скиллы из клона симлинками, чтобы `git pull` обновлял их на месте:

```bash
./install-links.sh    # линкует скиллы репозитория в ~/.claude/skills (SKILLS_TARGET — переопределить)
```

### Использование скилла с другим агентом

- Скилл — это сама папка: отдайте агенту `SKILL.md` (или папку с ним) — как файл для чтения, либо скопируйте папку в каталог скиллов вашего агента, как в примерах выше. Раскладка всегда одинакова: `SKILL.md` плюс, для `drakonhub`, подпапки `reference/`, `scripts/` и `templates/`.
- Два момента, которые агенты обрабатывают по-разному, — стоит знать заранее: предодобренные инструменты (`allowed-tools` в двух здешних скиллах помечен в стандарте как экспериментальный и поддерживается неравномерно) и то, как агент сопоставляет `description`, — точные фразы-триггеры живут во frontmatter каждого скилла (см. таблицу скиллов или выполните `skills-ref to-prompt <папка-скилла>`).

---

## 🛠 Использование

1. **Просто спрашивайте.** Описания написаны под живые формулировки: *«исправь баг»*, *«fix this bug»*, *«почему тесты ничего не ловят»*, *«сделай диаграмму алгоритма»*, *«разбей функцию»*. Подходящий скилл загрузится сам.
2. **Opt-in скиллы** сами не срабатывают — нужен явный токен активации: `@hungarian` для венгерской нотации, `@spaghetti` для RWD-декомпозиции.
3. **Комбинируйте осознанно.** `tdd-bugfix` + `quality-tests` или `spaghetti-rwd` + `noosphere` + `rwd-chain` образуют связный процесс: разложить, договориться о состоянии, собрать конвейер.
4. **Указывайте на файл.** Для `drakonhub` упоминание конкретного `.drakon` плюс *«проверь»* или *«отрисуй»* выбирает нужный скрипт.

### Карта композиций скиллов

Скиллы задуманы для совместной работы. Частые комбинации:

| Процесс | Скиллы | Что даёт |
|---|---|---|
| Багфикс с качеством | `tdd-bugfix` + `quality-tests` | Красный тест → минимальный патч → чистый рефакторинг, тесты проверяют поведение, а не покрытие |
| Декомпозиция → состояние → конвейер | `spaghetti-rwd` + `noosphere` + `rwd-chain` | Разбить монолит, договориться об общем `ns`, собрать раннер шагов |
| Чистые предикаты | `pure-functions` + `if-condition-refactor` | Сложные условия превращаются в тестируемые чистые функции с контрактом ok/error |
| Спека → тест → код → багфикс | `spec-driven-dev` + `tdd-bugfix` | Написать спецификацию, вывести тесты, сгенерировать код, чинить баги в рамках спецификации |
| Доказательство + самотест | `proof-of-correctness` + `self-test-design` | Рассуждать о контрактах при проектировании, проверять отсутствие нежелательного поведения при выполнении |
| Имена + константы | `hungarian-notation` + `constant-naming-convention` | Типизированные имена со значениями, код документирует сам себя |

### Автоматические проверки

CI запускается на каждый push и pull request ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). Те же команды работают локально:

```bash
python3 .github/scripts/check_skills.py       # frontmatter, каталог README, относительные ссылки
cd drakonhub
for f in templates/*.drakon; do python3 scripts/drakon_tool.py check "$f"; done
python3 scripts/drakon_dsl.py roundtrip templates/minimal.drakon
python3 scripts/drakon_render.py svg templates/silhouette.drakon /tmp/out.svg
python3 scripts/drakon_render.py mermaid templates/silhouette.drakon /tmp/out.mmd
cd ..
python3 drakon-silhouette/tests/test_sil.py
python3 spec-first-engineering/scripts/check_demo_model.py
```

### Хук перед коммитом (рекомендуется)

В репозитории лежит хук, который гоняет те же проверки перед каждым коммитом — сломанный `SKILL.md` или устаревший каталог README не доедет до CI. Включается один раз после клона:

```bash
git config core.hooksPath .githooks
```

Это всё — ни установки, ни зависимостей. Хук лежит в [`.githooks/pre-commit`](.githooks/pre-commit), работает пару секунд. Пропустить для одного коммита: `git commit --no-verify`; прогнать вручную: `.githooks/pre-commit`.

---

## 🤝 Как добавить свой скилл

Pull request'ы приветствуются — от исправления опечатки до целого нового скилла. Полный процесс описан в **[CONTRIBUTING.ru.md](CONTRIBUTING.ru.md)**: каким должно быть хорошее `description`, правила к содержанию, проверки перед отправкой и что мержится быстрее всего. Шаблон pull request'а спрашивает, какую проблему решает правка и когда скилл **не** должен срабатывать.

Новый скилл — это просто папка с `SKILL.md`:

```markdown
---
name: my-skill
description: >
  Точные условия срабатывания — когда применять и, что не менее важно, когда НЕТ.
---

# My Skill

## Правила
...
```

Правила, которые держат коллекцию полезной:

- **Описание — это API.** Явно указывайте и триггеры, и исключения: скилл, который срабатывает везде, не срабатывает нигде.
- **Требуйте, а не советуйте.** Запрет («никогда не патчить код, пока нет падающего теста») работает лучше мягкой рекомендации.
- **Показывайте плохое и хорошее.** Пары «до/после» учат лучше абстракций.
- **Указывайте область применения.** Отмечайте язык или фреймворк, чтобы скилл не протекал в чужую работу.

---

## 📄 Лицензия

[MIT](LICENSE) © 2026 Михаил Попов (InExSu)

Простыми словами: используйте, форкайте, встраивайте в свой продукт, изменяйте, продавайте. Единственная обязанность — сохранять уведомление об авторских правах и текст лицензии вместе с копией. Гарантий нет.

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction...
```

Вклад принимается под той же лицензией — см. [CONTRIBUTING.ru.md](CONTRIBUTING.ru.md).

<div align="center">

**[⬆ наверх](#-скиллы-для-ai-агентов)** · [English version](README.md)

</div>
