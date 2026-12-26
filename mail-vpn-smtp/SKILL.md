---
name: mail-vpn-smtp
license: MIT
description: >
  Fix "не удалось установить соединение с SMTP" in Thunderbird (or another mail client)
  when a VPN is on and MUST stay on. Diagnose route vs. firewall vs. wrong port,
  prove each hypothesis with socket tests, then send only the mail host around the
  tunnel with a per-host route and switch to a working STARTTLS port. Covers AmneziaWG /
  WireGuard split-tunnel pitfalls and the "0.0.0.0/0" AllowedIPs trap.
  Use when «Thunderbird ругается на SMTP», «почта не отправляется при VPN»,
  «SMTP таймаутит», «нужно отправлять почту при включённом VPN»,
  «mail.ru / gmail SMTP connection failed».
  Do NOT use for authentication/OAuth2/password errors, spam rejection or bounces —
  those are server-side errors after a successful TCP connection.
---

# Mail + VPN: SMTP через туннель

Сценарий: VPN включён и его нельзя отключать, а почтовый клиент пишет
«Сообщение не может быть отправлено, так как не удалось установить соединение с SMTP».
Задача — пустить **только SMTP-хост** мимо туннеля, не поднимая и не роняя VPN.

## Главный принцип

Сначала **доказываем**, где рвётся соединение, и только потом меняем настройки.
Порядок проверок дешёвый → дорогой:

1. DNS резолвится?
2. Какой интерфейс inducates маршрут к SMTP-хосту?
3. Отвечает ли TCP-порт **через VPN**?
4. Отвечает ли тот же порт **напрямую**?
5. Отвечает ли альтернативный порт (465 vs 587 vs 2525)?

Никогда не «просто переключаем порт» и не отключаем VPN «для проверки», пока
нет данных 3–5.

## Шаг 1. Прочитать текущий SMTP-конфиг клиента

Для Thunderbird конфиг лежит в `~/Library/Thunderbird/Profiles/*/prefs.js`
(macOS), `~/.thunderbird/*/prefs.js` (Linux), `%APPDATA%\Thunderbird\Profiles\*`
(Windows). Ищем identity → smtpServer → параметры сервера:

```sh
grep -iE 'mail\.identity\..*smtpServer|mail\.smtpserver\.|mail\.smtp\.defaultserver' \
  ~/Library/Thunderbird/Profiles/*/prefs.js
```

Ключевые поля (значения `try_ssl`):

| `try_ssl` |Meaning |
| --- | --- |
| `1` | STARTTLS обязателен |
| `2` | STARTTLS, если предлагается |
| `3` | SSL/TLS с первого байта (Implicit TLS) |

`port 465 + try_ssl 3` — классика, но именно 465 чаще всего режется провайдером
или VPN.

## Шаг 2. Маршрут и интерфейс

```sh
route -n get smtp.mail.ru
ifconfig | grep -E '^[a-z0-9]+:.*flags|inet '
ps aux | grep -iE 'vpn|wireguard|openvpn|amnezia' | grep -v grep
```

Если `interface: utun*` — трафик идёт через VPN. Это ещё не причина ошибки,
но объясняет, почему «напрямую всё работает».

## Шаг 3. Проверить порты (Python, жёсткий таймаут)

`nc` на macOS часто висит дольше.SH Используем сокеты с таймаутом:

```python
import socket
for host, port in [('smtp.mail.ru', 465), ('smtp.mail.ru', 587),
                   ('smtp.mail.ru', 2525), ('smtp.gmail.com', 465)]:
    try:
        s = socket.create_connection((host, port), timeout=5)
        banner = s.recv(200).decode(errors='replace').strip()
        print(f'{host}:{port} OK {banner[:80]}')
        s.close()
    except Exception as e:
        print(f'{host}:{port} FAIL {type(e).__name__}')
```

Если **все** SMTP-порты таймаутит — VPN-провайдер блокирует почту. Переходим
к обходу. Если отвечает только 587 — меняем порт и шифрование, маршрут можно
не трогать.

## Шаг 4. Обход: per-host маршрут мимо VPN

Нужны IP SMTP-хоста и IP шлюза обычного интерфейса:

```sh
dig +short smtp.mail.ru A
ipconfig getifaddr en1                 # macOS; Linux: ip -4 addr
route -n get default | grep gateway    # если пусто — смотрим netstat -rn
```

Добавляем маршрут **на каждый IP** через gateway (не `-interface` — macOS
в этом случае строит link#-маршрут без шлюза и пакеты уходят в никуда):

```sh
sudo route -n add -host 217.69.139.160 192.168.0.1
sudo route -n add -host 94.100.180.160 192.168.0.1
route -n get 217.69.139.160 | grep -E 'interface|gateway'
# должно быть: gateway: 192.168.0.1 / interface: en1
```

VPN остаётся включённым: `utun*` по-прежнему default, но два SMTP-IP идут
через `en1`.

⚠️ Такие маршруты живут до перезагрузки/переподключения сети. Для постоянства
прописывайте их в `launchd`- агенте, `pf.conf` или сетевой скрипт ОС.

### Сделать маршрутPersistent через launchd-агент

Самый ненавязчивый способ — создать `launchd` агент, который будет
автоматически восстанавливать маршрут при переподключении VPN или
перезагрузке системы. Создайте файл `~/Library/LaunchAgents/ru.<domain>.bypass-vpn.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key> <string>ru.lars-bypass-vpn</string>
  <key>ProgramArguments</key>
  <array>
    <string>bash</string>
    <string>-c</string>
    <string>route -n add -host 109.95.210.216 192.168.1.1 2>/dev/null || true</string>
  </array>
  <key>RunAtLoad</key> <true/>
  <key>StartInterval</key> <integer>300</integer>
</dict>
</plist>
```

Загрузите агент:
```sh
launchctl load ~/Library/LaunchAgents/ru.lars-bypass-vpn.plist
```

> **Важно**: маршрут прописывается через `route -n add -host` к IP-адресу,
> а не через доменное имя. Сначала резолвите домен (`dig +short`), затем
> добавляйте маршрут. Agent проверяет каждые 300 сек (StartInterval), чтобы
> маршрут не исчез после сети.

## Шаг 5. Переключить клиент на рабочий порт

В `prefs.js` (только при закрытом Thunderbird — иначе перезапишется):

```js
user_pref("mail.smtpserver.smtp2.port", 587);
user_pref("mail.smtpserver.smtp2.try_ssl", 2);  // STARTTLS
```

Проверить хендшейк до перезапуска клиента:

```python
import smtplib
s = smtplib.SMTP('smtp.mail.ru', 587, timeout=10)
s.ehlo(); s.starttls(); s.ehlo(); print('STARTTLS OK'); s.quit()
```

Затем корректно перезапустить клиент:

```sh
osascript -e 'tell application "Thunderbird" to quit'
open -a /Applications/Thunderbird.app
```

## Ловушка AmneziaWG / WireGuard

В конфиге туннеля `AllowedIPs = 0.0.0.0/0, ::/0` означает **весь трафик в туннель**.
«Исключить частные IP-адреса» помогает только для RFC1918, не для публичного SMTP.

Исключение в `AllowedIPs` делается только перечислением подсетей: нельзя написать
«всё, кроме X». генерируем список, исключающий IP SMTP **и** IP endpoint'а VPN
(иначе handshake пойдёт через сам туннель):

```python
import ipaddress
excluded = [ipaddress.ip_address(x) for x in
            ('217.69.139.160', '94.100.180.160', '109.235.49.20')]
out = []
def split(net):
    if any(a in net for a in excluded):
        if net.prefixlen == 32:
            return
        for sub in net.subnets():
            split(sub)
    else:
        out.append(str(net))
split(ipaddress.ip_network('0.0.0.0/0'))
print(', '.join(out) + ', ::/0')
```

Но **системный per-host маршрут из шага 4 надёжнее и проще**: он не зависит от
того, принял ли network extension новый `AllowedIPs`. Если маршрут работает —
 configs VPN лучше вернуть к исходному, чтобы не держать 60+ подсетей.

## Правила безопасности

- Не отключать VPN «на время проверки», если пользователь сказал, что VPN
  обязателен: агент может потерять связь. Все проверки — через чтение маршрутов
  и сокеты.
- Не просить пароль sudo заранее «на всякий случай» — только под конкретную
  команду изменения маршрута. Не сохранять пароль в файлы/историю.
- Пароль в `sudo -S` передаётся только в рамках одной команды; не логировать его.
- `prefs.js` править только при закрытом клиенте.
- Проверка успеха — не «настройки записаны», а реальный `220 ... ESMTP ready`
  и/или отправленное письмо.

## Чек-лист готового решения

- [ ] `route -n get <smtp-ip>` показывает gateway обычного интерфейса.
- [ ] `smtp.mail.ru:587` отвечает баннером `220`.
- [ ] `smtplib.starttls()` проходит.
- [ ] `prefs.js`: порт 587, `try_ssl=2`.
- [ ] Клиент перезапущен после правки prefs.
- [ ] Тестовое письмо ушло до получателя.
- [ ] VPN остался включённым (`utun*` всё ещё default).
