#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$PROJECT_DIR/.server.pid"
LOG_FILE="$PROJECT_DIR/.server.log"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

find_base_python() {
    for candidate in python3.10 python3.11 python3.12 python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

ensure_venv() {
    if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
        PYTHON="$PROJECT_DIR/.venv/bin/python"
        return 0
    fi

    local base_python
    base_python="$(find_base_python)" || {
        echo "Python 3 не найден. Установите Python 3.10+ и попробуйте снова."
        exit 1
    }

    echo "Создаю виртуальное окружение .venv ($("$base_python" --version))..."
    "$base_python" -m venv "$PROJECT_DIR/.venv"
    PYTHON="$PROJECT_DIR/.venv/bin/python"

    echo "Устанавливаю зависимости из mysite/requirements.txt..."
    "$PYTHON" -m pip install --upgrade pip >/dev/null 2>&1 || true
    "$PYTHON" -m pip install -r "$PROJECT_DIR/mysite/requirements.txt"
}

is_running() {
    if [[ ! -f "$PID_FILE" ]]; then
        return 1
    fi
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [[ -z "$pid" || ! "$pid" =~ ^[0-9]+$ ]]; then
        return 1
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
        return 1
    fi
    # Verify the PID actually belongs to our manage.py process
    local cmd
    cmd="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    [[ "$cmd" == *"manage.py"*"runserver"* ]]
}

start_server() {
    if is_running; then
        echo "Сервер уже запущен (PID: $(cat "$PID_FILE"), http://$HOST:$PORT)"
        return 0
    fi
    rm -f "$PID_FILE"
    ensure_venv

    nohup "$PYTHON" "$PROJECT_DIR/mysite/manage.py" runserver "$HOST:$PORT" --noreload \
        >"$LOG_FILE" 2>&1 </dev/null &
    local pid=$!
    echo "$pid" >"$PID_FILE"

    sleep 1
    if is_running; then
        echo "Сервер запущен (PID: $pid) -> http://$HOST:$PORT"
        echo "Лог: $LOG_FILE"
    else
        echo "Не удалось запустить сервер. Последние строки лога:"
        tail -n 20 "$LOG_FILE" 2>/dev/null || true
        rm -f "$PID_FILE"
        exit 1
    fi
}

stop_server() {
    if ! is_running; then
        rm -f "$PID_FILE"
        echo "Сервер не запущен."
        return 0
    fi

    local pid
    pid="$(cat "$PID_FILE")"
    kill "$pid" 2>/dev/null || true

    for _ in $(seq 1 25); do
        if ! kill -0 "$pid" 2>/dev/null; then
            break
        fi
        sleep 0.2
    done

    if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
    fi

    rm -f "$PID_FILE"
    echo "Сервер остановлен (PID: $pid)."
}

status_server() {
    if is_running; then
        echo "Сервер запущен (PID: $(cat "$PID_FILE"), http://$HOST:$PORT)"
    else
        rm -f "$PID_FILE"
        echo "Сервер остановлен."
    fi
}

ACTION="${1:-toggle}"
case "$ACTION" in
    toggle)
        if is_running; then
            stop_server
        else
            start_server
        fi
        ;;
    start)
        start_server
        ;;
    stop)
        stop_server
        ;;
    restart)
        stop_server
        start_server
        ;;
    status)
        status_server
        ;;
    *)
        echo "Использование: $0 [toggle|start|stop|restart|status]"
        exit 1
        ;;
esac
