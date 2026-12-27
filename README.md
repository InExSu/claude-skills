> [!IMPORTANT]
> **Archived repository.** Active development continues in [AI-Agent-Skill-System-for-Software-Design](https://github.com/InExSu/AI-Agent-Skill-System-for-Software-Design). This repository is retained for historical reference and compatibility.

<div align="center">

# 🧠 AI Agent Skills

**A curated collection of [Agent Skills](https://agentskills.io) for AI agents** — coding standards, testing discipline, architecture patterns, agent design and DRAKON diagram tooling. They work with any agent that implements the open standard, including [Claude Code](https://claude.com/claude-code).

[![Skills](https://img.shields.io/badge/skills-33-blue?style=flat-square)](#-skill-catalog)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-open%20standard-D97757?style=flat-square)](https://agentskills.io)
[![Python](https://img.shields.io/badge/python-3.x-3776AB?style=flat-square&logo=python&logoColor=white)](#-drakonhub-spotlight)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES6%2B-F7DF1E?style=flat-square&logo=javascript&logoColor=black)](#-skill-catalog)
[![Markdown](https://img.shields.io/badge/docs-Markdown-000000?style=flat-square&logo=markdown&logoColor=white)](#-skill-catalog)

[![Last commit](https://img.shields.io/github/last-commit/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills/commits/master)
[![Commit activity](https://img.shields.io/github/commit-activity/y/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills/commits/master)
[![Repo size](https://img.shields.io/github/repo-size/InExSu/claude-skills?style=flat-square)](https://github.com/InExSu/claude-skills)
[![Archived](https://img.shields.io/badge/status-archived-lightgrey?style=flat-square)](https://github.com/InExSu/AI-Agent-Skill-System-for-Software-Design)
[![CI](https://github.com/InExSu/claude-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/InExSu/claude-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

**English** · [Русский](README.ru.md)

</div>

---

## 📖 What is this?

This repository is a set of **skills for AI agents that implement the [Agent Skills](https://agentskills.io) open standard**. A skill is a folder with a `SKILL.md` file whose YAML frontmatter contains a `name` and a `description`. The agent reads the description at startup and decides on its own whether the skill applies to the current task — so, once installed, the skills activate during normal conversation, without any special effort.

Most skills are **behavioral contracts**: they forbid a class of convenient-but-harmful shortcuts (tautological tests, patching code without a reproducing test, spaghetti functions, tokens spent on politeness). A few are **tooling**: `drakonhub` ships Python scripts, a file-format reference and ready-made templates.

```mermaid
flowchart LR
    A[User request] --> B{The agent matches<br/>skill description}
    B -->|relevant| C[Load SKILL.md]
    B -->|not relevant| D[Answer without the skill]
    C --> E{Rules and tools<br/>from the skill}
    E --> F[Constrained, verifiable result]
```

---

## 📚 Skill catalog

### 🧪 Testing & correctness

| Skill | What it enforces |
|---|---|
| **[tdd-bugfix](tdd-bugfix/SKILL.md)** | Bug fixing through a strict **RED → YELLOW → GREEN** cycle: first a failing test that reproduces the bug, then a minimal patch, then a clean refactor. Never patch source code before the red test exists. |
| **[quality-tests](quality-tests/SKILL.md)** | Tests that check behavior instead of inflating coverage. A diagnostic start table plus sections on antipatterns (tautological tests), what to test, and why a suite fails to catch bugs. |
| **[self-test-design](self-test-design/SKILL.md)** | Build software like reliable hardware: Design-For-Test, built-in self-test (BIST/POST), the `TestPort` contract, state-transition tables. The golden rule: verify the **absence of unwanted** behavior, not only the presence of wanted behavior. |
| **[game-ui-probe](game-ui-probe/SKILL.md)** | Browser UI probing for games and web apps: screenshots, computed styles, camera directions, HUD geometry, and "element is visible and inside the frame" checks. Turns "looks fine" into numbers and asserts. |
| **[proof-of-correctness](proof-of-correctness/SKILL.md)** | Minimal correctness reasoning for any code fragment — three questions (contract, invariant, trust boundary) asked in seconds, not hours. Catches logical bugs before tests run. No formal methods (not Coq/Lean). |
| **[pluscal-tlc-model-checking](pluscal-tlc-model-checking/SKILL.md)** | A PlusCal model of run control checked by TLC: labels as the only state variable, atomic steps, lock and retries, dry-run, config flags, one invariant per promise, liveness. Real pitfalls (no `Done` label, no `with` in pcal 1.11) and how to carry the model back into code. |
| **[mail-vpn-smtp](mail-vpn-smtp/SKILL.md)** | Fix SMTP connection failures in Thunderbird when VPN must stay on: prove route vs. firewall vs. port with socket tests, send only the mail host around the tunnel with a per-host route, switch to STARTTLS 587. Covers AmneziaWG/WireGuard `0.0.0.0/0` split-tunnel trap. |

### 🏗️ Architecture & refactoring

| Skill | What it enforces |
|---|---|
| **[pure-functions](pure-functions/SKILL.md)** | 7 axioms for JavaScript/TypeScript functions: input→output mapping, determinism, no side effects, `ok/error` result format, preconditions/postconditions/invariants. |
| **[if-condition-refactor](if-condition-refactor/SKILL.md)** | Complex `if`/`switch` conditions become readable predicate functions — lower cyclomatic complexity, better testability, no inlined business logic inside conditions. |
| **[noosphere](noosphere/SKILL.md)** | A single source of truth: one global state object `ns`, initialized once, mutated through a defined interface. Pure functions must **not** depend on `ns`. |
| **[state-machine-if-improves-understanding](state-machine-if-improves-understanding/SKILL.md)** | A decision rule for when a Shalyto switch state machine is justified (non-linear transitions, retry loops, pagination) and when plain SRP code is the better answer. |
| **[spaghetti-rwd](spaghetti-rwd/SKILL.md)** | Splits a monolithic function into a chain of single-responsibility steps sharing one state object, executed by a common step runner. *(opt-in: `@spaghetti`)* |

### ✍️ Naming & style *(opt-in)*

| Skill | What it enforces |
|---|---|
| **[hungarian-notation](hungarian-notation/SKILL.md)** | Type prefixes for variables, functions, object keys, class properties and constants in any language. Explicit opt-in only. *(activate with `@hungarian`)* |
| **[constant-naming-convention](constant-naming-convention/SKILL.md)** | Constants named descriptively **including the value they hold**, so the code documents itself. |
| **[explicit-boolean-returns](explicit-boolean-returns/SKILL.md)** | Return-code meaning is stated in words: a predicate is named as a yes/no question (0 = yes), a status is glossed in words at the call site, and one `return 0` read with opposite meanings by two callers is a defect, not flexibility. |
| **[token-economy](token-economy/SKILL.md)** | Every token must earn its place: no politeness padding, no redundant restatement, in prompts, instructions, docs and code. |

### 🔗 Pipelines & process

| Skill | What it enforces |
|---|---|
| **[rwd-chain](rwd-chain/SKILL.md)** | JavaScript pipeline pattern: each step is a decorated function over a shared mutable `NS_Container`; any step setting `s_Error` halts the chain. Built-in profiling and logging fields. |
| **[spec-driven-dev](spec-driven-dev/SKILL.md)** | Specification first, then tests, then code. Risk-calibrated depth (mini-spec for utilities, full spec + data-protection for writes). Every requirement traceable to a test. Anti-patterns explicitly forbidden. |
| **[spec-first-engineering](spec-first-engineering/SKILL.md)** | Design, change and verify systems from domain semantics, contracts and hierarchical state machines. Risk-scaled rigor from a single regression test to model checking; includes a runnable bounded model-checking demo with mutation checks. |
| **[gauntlet-loop](gauntlet-loop/SKILL.md)** | Goal + bar → small parts → builder builds → independent critic compares → fix → repeat. No fixed round count. The critic has no memory of the builder's reasoning. *(method, not a code skill)* |

### 🎯 Prompting & review

| Skill | What it enforces |
|---|---|
| **[altitude-prompt](altitude-prompt/SKILL.md)** | Ask for the outcome, not the task. "Build a dashboard that answers the questions we ask every week" beats "build a dashboard with data" — the agent decomposes the goal itself and the result is checked against it. |
| **[depth-prompt](depth-prompt/SKILL.md)** | Ask for depth, not adequacy. Adding "make it as good as it can be" makes the agent probe edge cases, handle errors and add tests instead of stopping at "works". |
| **[range-prompt](range-prompt/SKILL.md)** | Describe an application by what it does for people (verbs), then spawn subagents per domain, so a review covers the whole surface instead of one angle. |
| **[drift-check](drift-check/SKILL.md)** | After implementation, diff the code against the plans and READMEs: list every divergence and bug, then propose fixes. Catches the silent gap between what was agreed and what was built. |
| **[elephant-goldfish-review](elephant-goldfish-review/SKILL.md)** | The author (elephant) keeps the context and writes the plan; reviewers (goldfish) see it with zero context and attack it — simpler alternative, understandable without context, scalable, unambiguous enough to build from. |

### 🤖 AI agents, 🐉 Diagrams & 🎮 Game graphics

| Skill | What it enforces |
|---|---|
| **[agent-token-budget](agent-token-budget/SKILL.md)** | Token burn in agent sessions: prompt size, context growth, tool output, history compaction, model choice and gateway limits. Turns "why is the credit balance dropping" into a budget with a measured cause. |
| **[ru-psychoagent](ru-psychoagent/SKILL.md)** | Architecture principles for AI agents drawn from the Russian psychological school — Luria, Vygotsky, Bernstein, Bakhtin: internal speech, sensorimotor loops, sense-making. |
| **[drakonhub](drakonhub/SKILL.md)** | Turn prose into DRAKON diagrams. Check paths, [explore finite inputs and replay counterexamples](drakonhub/reference/interpreter.md), then test rendering and pseudocode generation with DrakonHub. Also reads .graf mind maps. |
| **[drakon-silhouette](drakon-silhouette/SKILL.md)** | Fast DRAKON silhouette from code: find the finite control automaton (Shalyto) — control states and transitions — and drop computational states. Compact `.sil` DSL, pure-Python compiler, no headless engine. |
| **[drakon-4-code](drakon-4-code/SKILL.md)** | Save and reuse the practice of building DRAKON schemes as the source of truth for generating code in any language, with generated artifacts, acceptance tests and mutation checks. |
| **[browser-background](browser-background/SKILL.md)** | Background browser automation through `orca computer`: never `--restore-window`, use `--no-screenshot` where possible, focus elements by index from `get-app-state` — no window steals focus. |
| **[orca-ade](orca-ade/SKILL.md)** | Driving the Orca ADE CLI from inside an agent: repos, worktrees, terminals, subagent launch/read/wait/cleanup. The critical lesson — verify the agent binary is in PATH before `worktree create --agent`. |
| **[casual-game-graphics](casual-game-graphics/SKILL.md)** | Graphics and visual feedback for simple browser games (match-3, clickers, puzzles): game-feel event table, first-10-seconds retention, performance budgets, adaptive quality, accessibility. Anti-patterns forbidden. |

## 🐉 drakonhub spotlight

Two skills ship executable tooling. [`drakonhub`](drakonhub/SKILL.md) turns ordinary, human-readable text into a DRAKON diagram (`.drakon`) and structured mind maps (`.graf`) — full rules, DSL, validator, renderer and templates, with a slow headless-engine check. [`drakon-silhouette`](drakon-silhouette/SKILL.md) is the fast path: extract the finite control automaton (Shalyto) from code and draw only its states and transitions, in ~20 ms with pure Python. For viewing, use [DrakonHub](https://drakonhub.com/) by Stepan Mitkin.

From `drakonhub`, build an order flow and verify both outcomes. Add `--engine` to test in Chromium.

```sh
python3 scripts/drakon_build.py templates/order.dsl order.drakon --expect templates/order.paths.json
```

---

## 📂 Repository layout

```
claude-skills/
├── README.md                  ← you are here (English)
├── README.ru.md               ← Russian version
├── CONTRIBUTING.md            ← how to submit a skill or a fix
├── CONTRIBUTING.ru.md
├── CODE_OF_CONDUCT.md         ← Contributor Covenant 2.1
├── SECURITY.md                ← threat model and how to report
├── LICENSE                    ← MIT
├── .editorconfig
├── .githooks/pre-commit       ← same checks as CI, before every commit
├── .github/
│   ├── workflows/ci.yml       ← checks every push and pull request
│   ├── ISSUE_TEMPLATE/        ← bug report and skill proposal forms, plus config.yml
│   ├── scripts/check_skills.py
│   └── PULL_REQUEST_TEMPLATE.md
├── AGENTS.md                  ← machine-readable notes for AI agents consuming this repo
├── install-links.sh           ← symlink every skill into ~/.claude/skills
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

Every skill follows the same shape: one folder, one `SKILL.md`, YAML frontmatter with `name` + `description` (some also declare `allowed-tools`).

---

## 🚀 Getting started

Clone once, then point your agent at the folders:

```bash
git clone https://github.com/InExSu/claude-skills.git /tmp/claude-skills
```

The skills are ordinary folders; anything that implements the [Agent Skills](https://agentskills.io) standard can consume them. The exact place to put them depends on the agent — check its documentation for the skills directory. Two examples with Claude Code:

```bash
# every project: personal skills
mkdir -p ~/.claude/skills
cp -R /tmp/claude-skills/*/ ~/.claude/skills/

# one project only
mkdir -p .claude/skills
cp -R /tmp/claude-skills/*/ .claude/skills/
```

No registration step and no configuration file: if a folder with a `SKILL.md` is present where the agent looks for skills, the skill is installed.

To install a single skill, copy just its folder — it is self-contained (its reference material and scripts, if any, live inside the same folder):

```bash
cp -R /tmp/claude-skills/tdd-bugfix ~/.claude/skills/
```

Or symlink every skill from a clone, so `git pull` updates them in place:

```bash
./install-links.sh    # links this repo's skills into ~/.claude/skills (SKILLS_TARGET to override)
```

### Using a skill with another agent

- A skill is the folder itself: give your agent `SKILL.md` (or the folder containing it) — as a file it can read, or by copying the folder into the skills directory your agent uses, as in the examples above. The layout an agent needs is always the same: `SKILL.md` plus, for `drakonhub`, its `reference/`, `scripts/` and `templates/` subfolders.
- Two things an agent may handle differently, worth knowing upfront: pre-approved tools (`allowed-tools` in two of these skills is marked experimental in the standard and supported unevenly across agents), and how the agent matches the `description` — the exact phrasings that trigger a skill live in each skill's frontmatter (see the skill table or run `skills-ref to-prompt <skill-dir>`).

---

## 🛠 Usage

1. **Just ask.** Descriptions are written to trigger on real phrasing: *"fix this bug"*, *"исправь баг"*, *"why don't my tests catch anything"*, *"сделай диаграмму алгоритма"*, *"разбей функцию"*. The matching skill loads itself.
2. **Opt-in skills** never fire on their own — they require an explicit activation token: `@hungarian` for Hungarian notation, `@spaghetti` for the RWD decomposition.
3. **Combine deliberately.** `tdd-bugfix` + `quality-tests`, or `spaghetti-rwd` + `noosphere` + `rwd-chain`, form a coherent workflow: decompose, agree on state, wire the pipeline.
4. **Point at a file.** For `drakonhub`, referencing a concrete `.drakon` file plus *"check it"* or *"render it"* selects the right script.

### Skill composition map

Skills are designed to compose. Common combinations:

| Workflow | Skills | What it gives you |
|---|---|---|
| Bug fix with quality | `tdd-bugfix` + `quality-tests` | Red test → minimal patch → clean refactor, with tests that check behavior not coverage |
| Decompose → state → pipeline | `spaghetti-rwd` + `noosphere` + `rwd-chain` | Split a monolith, agree on shared `ns`, wire the step runner |
| Pure predicates | `pure-functions` + `if-condition-refactor` | Complex conditionals become testable pure functions with ok/error contracts |
| Spec → test → code → bugfix | `spec-driven-dev` + `tdd-bugfix` | Write the spec, derive tests, generate code, fix bugs within the spec framework |
| Proof + self-test | `proof-of-correctness` + `self-test-design` | Reason about contracts at design time, verify absence of unwanted behavior at runtime |
| Naming + constants | `hungarian-notation` + `constant-naming-convention` | Type-prefixed names with values embedded, so code documents itself |

### Automated checks

CI runs on every push and pull request ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). The same commands work locally:

```bash
python3 .github/scripts/check_skills.py       # frontmatter, README catalog, relative links
cd drakonhub
for f in templates/*.drakon; do python3 scripts/drakon_tool.py check "$f"; done
python3 scripts/drakon_dsl.py roundtrip templates/minimal.drakon
python3 scripts/drakon_render.py svg templates/silhouette.drakon /tmp/out.svg
python3 scripts/drakon_render.py mermaid templates/silhouette.drakon /tmp/out.mmd
cd ..
python3 drakon-silhouette/tests/test_sil.py
python3 spec-first-engineering/scripts/check_demo_model.py
```

### Pre-commit hook (recommended)

The repository ships a hook that runs the same checks before every commit, so a broken `SKILL.md` or a stale README catalog never reaches CI. Enable it once after cloning:

```bash
git config core.hooksPath .githooks
```

That is all — no installation, no dependencies. The hook lives in [`.githooks/pre-commit`](.githooks/pre-commit) and takes a couple of seconds. Skip it for a single commit with `git commit --no-verify`; run it by hand with `.githooks/pre-commit`.

---

## 🤝 Contributing

Pull requests are welcome — from a typo fix to a whole new skill. Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for the full process: what makes a good `description`, the content guidelines, the checks to run before submitting, and what gets merged fastest. The pull request template asks for the problem the change solves and when the skill should **not** fire.

A new skill is just a folder with a `SKILL.md`:

```markdown
---
name: my-skill
description: >
  Precise trigger conditions — when to use it, and just as importantly when NOT to.
---

# My Skill

## Rules
...
```

Guidelines that keep this collection useful:

- **The description is the API.** Be explicit about triggers *and* exclusions; skills that fire everywhere are skills that fire nowhere.
- **Enforce, don't advise.** Prefer prohibitions ("never patch before a failing test exists") over gentle recommendations.
- **Show bad and good.** Before/after code pairs teach far better than abstractions.
- **State the scope.** Note the language or framework a skill applies to, so it does not leak into unrelated work.

---

## 📄 License

[MIT](LICENSE) © 2026 Michael Popov (InExSu)

In plain terms: use it, fork it, ship it inside your own product, modify it, sell it. The only obligations are keeping the copyright notice and license text along with the copy. There is no warranty.

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction...
```

Contributions are accepted under the same license — see [CONTRIBUTING.md](CONTRIBUTING.md).

<div align="center">

**[⬆ back to top](#-ai-agent-skills)** · [Русская версия](README.ru.md)

</div>
---