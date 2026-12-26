# Управление завершением заказа
  $ Управляющее состояние
    = NEW
      Принять заявку
      Переход: PROCESS
    = PROCESS
      + fulfillment
      ? Отгрузка состоялась?
        да:
          Переход: REPORT_SUCCESS
        нет:
          Переход: REPORT_CANCEL
    = REPORT_SUCCESS
      Зафиксировать число попыток
      Сообщить об отправке
      Переход: SUCCESS
    = REPORT_CANCEL
      Зафиксировать число попыток
      Сообщить об отказе
      Переход: CANCEL
    = SUCCESS
      Итог: reported_shipped
    = CANCEL
      Итог: reported_cancelled
