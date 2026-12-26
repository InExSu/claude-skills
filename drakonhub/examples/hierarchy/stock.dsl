# Управление резервом
  $ Управляющее состояние
    = NEW
      ? Товар доступен?
        да:
          Создать резерв
          Переход: RESERVED
        нет:
          Переход: MISSING
    = RESERVED
      Итог: reserved
    = MISSING
      Итог: missing
