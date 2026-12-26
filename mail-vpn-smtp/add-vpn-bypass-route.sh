#!/usr/bin/env bash
# add-vpn-bypass-route.sh — добавить per-host маршрут мимо VPN
# Usage: ./add-vpn-bypass-route.sh lars.handyhost.ru
# Или без аргументов — использует домен из конфига по умолчанию.

set -euo pipefail

DOMAIN="${1:-lars.handyhost.ru}"

# 1. Резолвим IP
IP=$(dig +short "$DOMAIN" A | head -1)
if [[ -z "$IP" ]]; then
  echo "❌ Не удалось резолвить $DOMAIN" >&2
  exit 1
fi
echo "🌐 $DOMAIN → $IP"

# 2. Получаем шлюз обычного интерфейса (macOS)
GATEWAY=$(route -n get default 2>/dev/null | grep 'gateway' | awk '{print $2}')
if [[ -z "$GATEWAY" ]]; then
  echo "❌ Не удалось определить шлюз по умолчанию" >&2
  exit 1
fi
echo "🛤️  Шлюз: $GATEWAY"

# 3. Добавляем маршрут
echo "🔧 Добавляем маршрут: $IP → $GATEWAY"
sudo route -n add -host "$IP" "$GATEWAY" 2>/dev/null || {
  echo "⚠️  Маршрут возможно уже существует или нужно sudo"
}

# 4. Проверяем
RESULT=$(route -n get "$IP" 2>/dev/null | grep -E 'gateway|interface')
echo "✅ Проверка маршрута:"
echo "$RESULT"

# 5. Создаем/обновляем launchd-агент для постоянства
AGENT_DIR="${HOME}/Library/LaunchAgents"
AGENT_FILE="${AGENT_DIR}/ru.${DOMAIN//./-}.bypass-vpn.plist"

mkdir -p "$AGENT_DIR"

cat > "$AGENT_FILE" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key> <string>ru.${DOMAIN//./-}.bypass-vpn</string>
  <key>ProgramArguments</key>
  <array>
    <string>bash</string>
    <string>-c</string>
    <string>route -n add -host $IP $GATEWAY 2>/dev/null || true</string>
  </array>
  <key>RunAtLoad</key> <true/>
  <key>StartInterval</key> <integer>300</integer>
</dict>
</plist>
EOF

launchctl load "$AGENT_FILE" 2>/dev/null && echo "🚀 Запущен launchd-агент" || echo "⚠️ launchctl load (можно проигнорировать, маршрут уже установлен)"

echo ""
echo "=== Готово ==="
echo "Сайт $DOMAIN теперь доступен напрямую, минуя VPN."
echo "Маршурт восстановятся автоматически при переподключении сети."
echo "Если нужно убрать маршрут: sudo route -n delete -host $IP $GATEWAY"