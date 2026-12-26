# Управление резервом
  $ Управляющее состояние
    = CHECK
      ? Товар доступен?
        да:
          Создать резерв
          Переход: RESERVED
        нет:
          Переход: REJECTED
    = RESERVED
      Итог: reserved
    = REJECTED
      Итог: rejected
