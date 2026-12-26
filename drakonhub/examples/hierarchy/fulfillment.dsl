# Управление подготовкой
  $ Управляющее состояние
    = NEW
      + stock
      ? Товар зарезервирован?
        да:
          Переход: PAYMENT
        нет:
          Переход: FAILURE
    = PAYMENT
      + payment
      ? Платёж подтверждён?
        да:
          Переход: SUCCESS
        нет:
          Переход: CANCEL
    = CANCEL
      Снять резерв
      Переход: FAILURE
    = SUCCESS
      Итог: ready
    = FAILURE
      Итог: rejected
