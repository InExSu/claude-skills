#!/usr/bin/env bash
# Проверка всех .drakon схем реальным движком DrakonHub.
# Использование: check_schemes.sh [dir]   (по умолчанию DRAKON/schemes_ns)
# Путь к drakon_try.py можно задать переменной DRAKONHUB_TRY.
set -euo pipefail

s_Dir="${1:-DRAKON/schemes_ns}"
s_Try="${DRAKONHUB_TRY:-$HOME/.claude/skills/drakonhub/scripts/drakon_try.py}"

if [[ ! -f "$s_Try" ]]; then
    echo "DrakonHub drakon_try.py не найден: $s_Try (задайте DRAKONHUB_TRY)" >&2
    exit 2
fi

i_Fail=0
for f in "$s_Dir"/*.drakon; do
    [[ -e "$f" ]] || continue
    s_Out="$(python3 "$s_Try" render "$f" 2>&1 | head -1)"
    printf '%-28s %s\n' "$(basename "$f")" "$s_Out"
    [[ "$s_Out" == OK* ]] || i_Fail=$((i_Fail + 1))
done

if (( i_Fail > 0 )); then
    echo "FAIL: $i_Fail schemas failed" >&2
    exit 1
fi
echo "OK: all schemas rendered"
