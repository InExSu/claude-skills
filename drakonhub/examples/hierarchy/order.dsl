# Управление заказом
  $ Управляющее состояние
    = NEW
      Принять заказ
      Переход: CHECKING
    = CHECKING
      + fulfillment
      ? Подготовка успешна?
        да:
          Переход: SHIP
        нет:
          Переход: REJECT
    = SHIP
      Оформить доставку
      Переход: SUCCESS
    = REJECT
      Отправить отказ
      Переход: FAILURE
    = SUCCESS
      Итог: shipped
    = FAILURE
      Итог: rejected
