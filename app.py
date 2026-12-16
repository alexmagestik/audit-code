"""Демонстрационное Flask-приложение для учёта пользователей в SQLite.

Эндпоинты:
    POST /add           — добавить пользователя, тело запроса {"name": "..."}
    GET  /user/<id>     — получить пользователя по id
    GET  /search?q=...  — поиск пользователей по подстроке имени
    GET  /slow           — счётчик запросов (демонстрация блокирующего вызова)
    GET  /wrong          — демонстрация корректной обработки ошибки

Запуск:
    python app.py
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from contextlib import closing

from flask import Flask, g, jsonify, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "users.db"))

app = Flask(__name__)
app.json.ensure_ascii = False

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

_counter_lock = threading.Lock()
_request_counter = 0


# --- Работа с базой данных -------------------------------------------------


def init_db() -> None:
    """Создаёт файл БД и таблицу users, если их ещё нет."""
    with closing(sqlite3.connect(DATABASE)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "name TEXT NOT NULL)"
        )
        db.commit()


def get_db() -> sqlite3.Connection:
    """Возвращает соединение с БД, привязанное к текущему запросу."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception: BaseException | None = None) -> None:
    """Закрывает соединение с БД после завершения запроса."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --- Валидация -------------------------------------------------------------


def parse_name() -> str:
    """Извлекает и проверяет поле name из JSON-тела запроса.

    Raises:
        TypeError: если тело запроса не является JSON-объектом.
        ValueError: если поле name отсутствует или пустое.
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise TypeError("Тело запроса должно быть JSON-объектом")
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Поле 'name' обязательно и должно быть непустой строкой")
    return name.strip()


# --- Эндпоинты -------------------------------------------------------------


@app.post("/add")
def add():
    """Добавляет пользователя. Возвращает 201 и созданную запись."""
    try:
        name = parse_name()
    except (TypeError, ValueError) as exc:
        return jsonify(error=str(exc)), 400

    db = get_db()
    try:
        cursor = db.execute("INSERT INTO users (name) VALUES (?)", (name,))
        db.commit()
    except sqlite3.Error:
        db.rollback()
        logger.exception("Не удалось добавить пользователя")
        return jsonify(error="Ошибка базы данных"), 500

    return jsonify(id=cursor.lastrowid, name=name), 201


@app.get("/user/<int:user_id>")
def get_user(user_id: int):
    """Возвращает пользователя по id или 404, если его нет."""
    row = (
        get_db()
        .execute("SELECT id, name FROM users WHERE id = ?", (user_id,))
        .fetchone()
    )
    if row is None:
        return jsonify(error="Пользователь не найден"), 404
    return jsonify(id=row["id"], name=row["name"])


@app.get("/search")
def search():
    """Ищет пользователей по подстроке имени. Пустой q — все записи."""
    query = (request.args.get("q") or "").strip()
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = (
        get_db()
        .execute(
            "SELECT id, name FROM users WHERE name LIKE ? ESCAPE '\\' ORDER BY id",
            (f"%{escaped}%",),
        )
        .fetchall()
    )
    return jsonify([{"id": row["id"], "name": row["name"]} for row in rows])


@app.get("/slow")
def slow():
    """Считает обращения и отвечает через 3 секунды.

    Оставлен как демонстрация блокирующего вызова: в production такой
    эндпоинт занимает рабочий поток и легко превращается в точку отказа.
    """
    global _request_counter
    with _counter_lock:
        _request_counter += 1
        current = _request_counter

    time.sleep(3)
    return jsonify(requests=current)


@app.get("/wrong")
def wrong():
    """Демонстрирует обработку деления на ноль без «голого» except."""
    a, b = 10, 0
    try:
        result = a / b
    except ZeroDivisionError:
        logger.warning("Деление на ноль в /wrong")
        return jsonify(error="Деление на ноль"), 400
    return jsonify(result=result)


# --- Обработчики ошибок ----------------------------------------------------


@app.errorhandler(404)
def handle_not_found(error):
    return jsonify(error="Ресурс не найден"), 404


@app.errorhandler(405)
def handle_method_not_allowed(error):
    return jsonify(error="Метод не поддерживается"), 405


@app.errorhandler(500)
def handle_internal_error(error):
    logger.exception("Внутренняя ошибка сервера")
    return jsonify(error="Внутренняя ошибка сервера"), 500


init_db()


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
