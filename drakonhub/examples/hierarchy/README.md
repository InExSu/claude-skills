# Заказ: четыре управляющих автомата, три уровня

Требование до проектирования: принять заявку, если товар доступен —
зарезервировать. Оплату пробовать максимум два раза всего; при успехе
подтвердить и отправить заказ. Если товара нет, отказать без оплаты. Если
оплата не прошла за две попытки, снять созданный резерв, отправить отказ.
При любом исходе — ровно один финальный результат. Ответы внешнего платёжного
сервиса моделируются массивом; отсутствующий ответ считается неуспешным.

```mermaid
flowchart TD
  O[order: заказ] -->|CHECKING / fulfillment| F[fulfillment: подготовка]
  F -->|NEW / stock| S[stock: резерв]
  F -->|PAYMENT / payment| P[payment: оплата]
```

| Автомат | Режимы | Нативная схема | Контракт |
|---|---:|---|---|
| Заказ | 6 | [order.drakon](order.drakon), [DSL](order.dsl) | [model](order.model.json) |
| Подготовка | 5 | [fulfillment.drakon](fulfillment.drakon), [DSL](fulfillment.dsl) | [model](fulfillment.model.json) |
| Резерв | 3 | [stock.drakon](stock.drakon), [DSL](stock.dsl) | [model](stock.model.json) |
| Оплата | 4 | [payment.drakon](payment.drakon), [DSL](payment.dsl) | [model](payment.model.json) |

Родитель знает исход `ready` / `rejected`, а не внутренний счётчик оплаты.
Один автомат можно заменять или совершенствовать, соблюдая его контракт.
Модельные данные и управляющее состояние не смешиваются. Всего 18 локальных
режимов; они не разворачиваются в одну громоздкую схему.

## Независимые ожидаемые цепочки

| Товар | Ответы оплаты | События |
|---|---|---|
| Нет | Любые | accepted → reject |
| Есть | true | accepted → reserve → attempt → paid → ship |
| Есть | false, true | accepted → reserve → attempt → attempt → paid → ship |
| Есть | пусто / false / false,false | accepted → reserve → attempt → attempt → release → reject |

Проверка описана в [reference/hierarchy.md](../../reference/hierarchy.md).
Точные ожидаемые события, негативные проверки и мутации — в
[tests/test_hierarchy.py](../../tests/test_hierarchy.py). Все 10 входов
перебраны: 2 отправки, 8 отказов, покрыты 18/18 режимов. Мутация реальной
схемы `order` (поменять местами ответы о готовности) приводит на входе без
товара к `accepted → ship`, нарушает инвариант корневой машины;
`run` с входом из контрпримера повторяет это нарушение. Мутация guard
дочернего резерва тоже обнаружена. При ограничении число шагов возвращает
`incomplete`, не ложный успех.

Сборка каждой из схем из DSL, обратное чтение, рендер и псевдокод настоящего
DrakonHub Desktop проверены отдельно (движок 8de7374b). Визуальный итог:
36, 35, 21 и 30 отрисованных объектов соответственно, во всех случаях OK.

```sh
# Из drakonhub
for machine in order fulfillment stock payment; do
  python3 scripts/drakon_build.py examples/hierarchy/$machine.dsl examples/hierarchy/$machine.drakon --engine
done
python3 scripts/drakon_hierarchy.py check examples/hierarchy/hierarchy.json
python3 scripts/drakon_hierarchy.py run examples/hierarchy/hierarchy.json examples/hierarchy/retry-input.json
```
