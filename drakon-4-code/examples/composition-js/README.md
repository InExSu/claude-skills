# Композиция ДРАКОН → JavaScript

Этот профиль компилирует уже проверенную
[композицию v1](../../../drakonhub/reference/composition.md):
родительская схема [pipeline](../../../drakonhub/examples/composed-order/README.md)
вставкой вызывает существующую [параллельную группу](../../../drakonhub/examples/concurrent-order/README.md).
Схемы DSL/.drakon и sidecar остаются в DrakonHub, не дублируются здесь.

## Сборка и запуск

Из корня репозитория, Python 3 для генерации и проверки, Node.js 18+ для
исполнения (без npm-зависимостей; Python в runtime не требуется):

```sh
python3 drakon-4-code/scripts/compile_compose_js.py \
  drakonhub/examples/composed-order.json \
  drakon-4-code/examples/composition-js/generated
python3 drakon-4-code/scripts/compile_compose_js.py \
  drakonhub/examples/composed-order.json \
  drakon-4-code/examples/composition-js/generated --check
node drakon-4-code/examples/composition-js/cli.mjs validate
node drakon-4-code/examples/composition-js/cli.mjs check
node drakon-4-code/examples/composition-js/cli.mjs check --max-runs 1 --max-work 100
node drakon-4-code/examples/composition-js/cli.mjs replay counterexample.json
python3 drakon-4-code/examples/composition-js/verify.py
```

Replay принимает файл или stdin, объект `{input,schedule}` либо
report с `counterexample`; поддерживает `--max-work`. Коды выхода:
0 safe/ok, 1 violation/deadlock/cycle, 2 error, 3 incomplete. Проверка
одной успешной планировки не является доказательством всех планировок.
Оба сгенерированных модуля нужны при переносе; в каталоге можно вызвать
`validate()`, `check(maxRuns,maxWork)`, `replay(input,schedule,maxWork)`
экспортированного `composition.mjs`. Отдельный `--hub` или
`DRAKONHUB_DIR` указывает на установленный DrakonHub.

## Устройство

- Генератор сначала загружает настоящий `Composition` из DrakonHub
  (Machine, ConcurrentGroup, единственная native insertion, соответствие DSL,
  реальные one/two/flag1, права shared data, контракты входов/выходов).
- `generated/child.mjs` — результат **того же** компилятора
  [concurrent group](../concurrent-js/README.md), дополненный фиксированным
  списком экспортов проверенных функций. Это фактические отдельные
  обработчики рабочих машин, а не второй ручной граф. Переиспользуются
  child successors/terminal/failure/replay, canonical identity, lasso
  detector, домены и typed expression helpers.
- `generated/composition.mjs` содержит статический диспетчер mode и
  реальные node handlers родителя (не общий flattened switch). Встроенный
  composition adapter добавляет boundary invariant родителя и witness
  каждому terminal config к ребенку. Не переинтерпретирует его схемы.
- Родитель заморожен на insertion; видит модельные events после каждого
  атомарного шага группы, но не внутренние mode/data. Только при полном
  safe переборе группы каждое различимое terminal продолжение получает
  свой кадр родителя, итог координатора и явные typed outputs; локальное
  продолжение проверяет инварианты и post. Violation/deadlock/cycle/
  incomplete блокируют возврат. Передача результата и экспорт значений —
  копирование данных, не запись чужого управляющего состояния.
- Общий work budget соответствует исходной модели #19: записанные шаги
  родителя и принятые BFS child configs суммарно по всем входам и
  продолжениям. В replay конкретного пути — его фактические child steps.
  В шапках модулей SHA-256 provenance; parent digest включает исходные
  graph/model/manifest, байты generated child и runtime. Двойная
  генерация детерминирована, `--check` проверяет оба файла, синтаксис Node
  проверяется до замены каждого. Ошибка второго файла при замене может
  оставить неполный комплект, который обнаруживается drift check;
  это не файловая транзакция.

## Проверено независимо

8 входов, 169 child configs, 208 child transitions, 15 различимых
terminal continuations: 5 reported_shipped и 10 reported_cancelled.
Полный отчёт Python и JavaScript **включая 352 work units и examples**
совпал; через настоящий Node CLI replay всех 15 terminal continuations
сверены 225 строк parent trace и 117 полных child before/after шагов.
Оба порядка независимо дают один корректный итог; проверены переданное
число попыток, экспорт фактов, замороженный родитель и события.

Мутант родителя «успех только reserve-first» проходит корректную
reserve-first планировку и падает при payment-first; полный check
возвращает контрпример и точный replay. Также обнаруживаются:
parent invariant во время child step, мутация действительного WAIT-ребра
ребёнка на раннюю отгрузку, ошибочная компенсация. Cycle/deadlock/
неполное расписание удерживают родителя на вставке, общий предел
351 work units даёт incomplete, 352 — safe. Проверены ошибочные типы
входов/выходов, запрет записи results/чужого shared, overflow, строгая
JSON-лексика, drift обоих файлов и native-only изменение .drakon.
CI отдельным read-only job прогоняет оба drift checks и все сценарии.

**Ограничения.** Один вызов одной конечной группы без повторной активации,
произвольной вложенности, межавтоматных асинхронных очередей, реальных
потоков/таймеров/сетевых эффектов. Безопасные целые JavaScript, глубина
JSON до 32, CLI replay отвергает дробную/экспоненциальную запись,
небезопасные числа и повторные ключи (объектный JS API не получает
исходные лексемы). Это проверка конечной модели с объявленной
атомарностью, не доказательство реального production исполнения.
PHP, DrakonHub и прежние JS-профили не менялись.
