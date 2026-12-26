# Родительская схема вызывает параллельную подготовку заказа

Независимые требования: принять заявку. Дождаться всех результатов
подготовки, которая может резервировать товар и оплачивать его в любом
порядке. Сообщить ровно один раз об отправке или отказе, согласно
реальному результату координатора, передать число попыток оплаты.
Если подготовка не завершилась корректно, не сообщать о завершении.
Компенсацию делает исходная дочерняя группа.

Новая схема [pipeline.drakon](pipeline.drakon) и
[DSL](pipeline.dsl) содержит 6 режимов и одну вставку fulfillment.
Она привязана [manifest](../composed-order.json) к существующему
[concurrent-order](../concurrent-order/README.md), без копирования
трёх дочерних схем. Экспортируются именованный итог координатора,
попытки и два предметных факта. Родитель не читает внутренние mode/data
работников.

Из `drakonhub`:

```sh
python3 scripts/drakon_build.py examples/composed-order/pipeline.dsl examples/composed-order/pipeline.drakon
python3 scripts/drakon_compose.py validate examples/composed-order.json
python3 scripts/drakon_compose.py check examples/composed-order.json
python3 -m unittest discover -s tests -p 'test_compose.py'
```

- При доступном товаре и успешной оплате оба допустимых порядка дают
  одинаковый именованный итог: accepted, reserve/attempt/paid (либо
  attempt/paid/reserve), ship, notify-shipped.
- При отказе итог сообщается только после compensation и полного
  завершения группы. Переданное родителю число попыток соответствует
  результату payment.
- Всего 8 входов, 169 child configs, 208 transitions, 15 различных
  terminal continuations родителя (5 reported_shipped, 10 reported_cancelled),
  352 work units. Каждое terminal continuation воспроизведено через CLI.
- Мутация родительского guard «успех только если сначала резерв» проходит
  один reserve-first путь, но падает при payment-first. Полный перебор
  обнаруживает эту ошибку. Мутация инварианта родителя обнаруживается
  **на промежуточном child step**, до child_return.
- Мутация фактического WAIT-ребра группы даёт раннюю доставку;
  родитель не продолжает, CLI повторяет контрпример.
- Deadlock, cycle, неполный общий бюджет и частичное расписание не
  разрешают возврат; тест точной границы 351/352 work units.
- Проверены тип аргумента/экспорта, отказ при drift DSL/.drakon,
  повторной активации, выходе пути за каталог; прежний report
  ControlModel без опционального режима сохраняется.

Подробный [контракт композиции](../../reference/composition.md)
отделяет наблюдаемую конечную модель от асинхронных реальных сервисов.
