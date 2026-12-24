import os
import re
import secrets
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).parent
DATA = Path(os.getenv("KSHOP_DATA", ROOT / "instance"))
DATA.mkdir(parents=True, exist_ok=True)
key = DATA / "session.key"
if not key.exists():
    key.write_bytes(secrets.token_bytes(32))

app = Flask(__name__, static_folder=None, template_folder=str(ROOT.resolve()))
app.config.update(SECRET_KEY=key.read_bytes(), SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=16384, SESSION_COOKIE_NAME="kshop")


def connect():
    db = sqlite3.connect(DATA / "shop.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def initialize():
    db = connect()
    with db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password_hash TEXT);
        CREATE TABLE IF NOT EXISTS products(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER CHECK(price>0),
          category TEXT, description TEXT, image TEXT, owner INTEGER REFERENCES users);
        CREATE TABLE IF NOT EXISTS cart(
          basket TEXT, product INTEGER REFERENCES products ON DELETE CASCADE,
          qty INTEGER CHECK(qty BETWEEN 1 AND 99), PRIMARY KEY(basket,product));
        CREATE TABLE IF NOT EXISTS orders(
          id INTEGER PRIMARY KEY, customer INTEGER REFERENCES users,
          created TEXT DEFAULT CURRENT_TIMESTAMP, total INTEGER);
        CREATE TABLE IF NOT EXISTS items(
          order_id INTEGER REFERENCES orders, title TEXT, price INTEGER, qty INTEGER);
        """)
        db.executemany("INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,NULL)", [
            (1, "Наушники AirSound", 3490, "Электроника",
             "Беспроводные наушники с шумоподавлением", "/img/1.webp"),
            (2, "Кружка «Код»", 590, "Посуда",
             "Керамическая кружка, 350 мл", "/img/2.webp"),
            (3, "Рюкзак Urban", 2790, "Аксессуары",
             "Городской рюкзак для ноутбука до 15″", "/img/3.webp")])
    db.close()


initialize()


@app.get("/")
def home():
    session.setdefault("guest", secrets.token_hex(16))
    session.setdefault("csrf", secrets.token_urlsafe())
    return render_template("index.html", token=session["csrf"])


@app.get("/<folder>/<name>")
def asset(folder, name):
    from flask import send_from_directory
    if folder not in ("css", "js", "img"):
        abort(404)
    return send_from_directory(ROOT.resolve() / folder, name)


@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https:; style-src 'self' 'unsafe-inline'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return response


@app.teardown_appcontext
def close_db(error):
    if "db" in g:
        g.db.close()


def basket():
    return "u" + str(session["uid"]) if "uid" in session else session["guest"]


def contents():
    return [dict(row) for row in g.db.execute("""
        SELECT p.*, c.qty FROM cart c JOIN products p ON p.id=c.product
        WHERE c.basket=? ORDER BY p.id""", (basket(),))]


def snapshot():
    uid = session.get("uid")
    user = g.db.execute("SELECT id,name,email FROM users WHERE id=?", (uid,)).fetchone()
    orders = []
    for row in g.db.execute("SELECT * FROM orders WHERE customer=? ORDER BY id DESC", (uid,)):
        items = g.db.execute("SELECT * FROM items WHERE order_id=?", (row["id"],))
        orders.append(dict(row, items=[dict(x) for x in items]))
    products = [dict(x) for x in g.db.execute("SELECT * FROM products ORDER BY id")]
    return jsonify(user=dict(user) if user else None, products=products, cart=contents(),
                   orders=orders, token=session["csrf"], limited=getattr(g, "limited", []))


def field(name, limit, required=True):
    value = request.form.get(name, "").strip()
    if (required and not value) or len(value) > limit:
        raise ValueError("Проверьте заполнение полей.")
    return value


def merge_cart(db, guest, account):
    """Return only the products whose combined quantity exceeds the cap."""
    limit = 99
    rows = db.execute("""
        SELECT p.title FROM cart a
        JOIN cart b ON a.product = b.product
        JOIN products p ON p.id = a.product
        WHERE a.basket = ? AND b.basket = ? AND a.qty + b.qty > ?
        ORDER BY p.id""", (guest, account, limit)).fetchall()
    db.execute("""INSERT INTO cart SELECT ?,product,qty FROM cart WHERE basket=?
                  ON CONFLICT(basket,product) DO UPDATE SET qty=min(?,qty+excluded.qty)""",
               (account, guest, limit))
    db.execute("DELETE FROM cart WHERE basket=?", (guest,))
    return [row["title"] for row in rows]


def authenticate(action):
    db = g.db
    email = field("email", 254).lower()
    password = request.form.get("password", "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Проверьте адрес электронной почты.")
    if not 8 <= len(password) <= 128:
        raise ValueError("Пароль должен содержать от 8 до 128 символов.")
    if action == "signup":
        try:
            uid = db.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                             (field("name", 50), email, generate_password_hash(password))).lastrowid
        except sqlite3.IntegrityError:
            raise ValueError("Этот адрес уже зарегистрирован.")
    else:
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            raise ValueError("Неверная почта или пароль.")
        uid = user["id"]
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    g.limited = merge_cart(db, session["guest"], "u" + str(uid))
    session.clear()
    session.update(uid=uid, csrf=secrets.token_urlsafe(), guest=secrets.token_hex(16))


def mutate(action):
    db = g.db
    uid = session.get("uid")
    if action in ("login", "signup") and not uid:
        return authenticate(action)
    if action == "logout":
        session.clear()
        session.update(guest=secrets.token_hex(16), csrf=secrets.token_urlsafe())
        return
    db.execute("BEGIN IMMEDIATE")
    if action == "cart":
        pid = field("id", 12)
        delta = field("delta", 2)
        if delta not in ("1", "-1", "0") or not db.execute(
                "SELECT 1 FROM products WHERE id=?", (pid,)).fetchone():
            raise ValueError("Проверьте товар и обновите страницу.")
        row = db.execute("SELECT qty FROM cart WHERE basket=? AND product=?", (basket(), pid)).fetchone()
        qty = (row[0] if row else 0) + int(delta)
        if qty > 99:
            raise ValueError("Максимум 99 штук.")
        if qty <= 0 or delta == "0":
            db.execute("DELETE FROM cart WHERE basket=? AND product=?", (basket(), pid))
        else:
            db.execute("INSERT OR REPLACE INTO cart VALUES(?,?,?)", (basket(), pid, qty))
        return
    if not uid:
        raise ValueError("Сначала войдите в аккаунт.")
    if action == "checkout":
        rows = contents()
        if not rows:
            raise ValueError("Корзина пуста.")
        total = sum(x["qty"] * x["price"] for x in rows)
        if request.form.get("summary") != ",".join(f"{x['id']}x{x['qty']}" for x in rows):
            raise ValueError("Корзина изменилась. Обновите страницу.")
        oid = db.execute("INSERT INTO orders(customer,total) VALUES(?,?)", (uid, total)).lastrowid
        db.executemany("INSERT INTO items VALUES(?,?,?,?)",
                       [(oid, x["title"], x["price"], x["qty"]) for x in rows])
        db.execute("DELETE FROM cart WHERE basket=?", (basket(),))
    elif action == "add":
        price = field("price", 7)
        if not re.fullmatch("[1-9][0-9]{0,6}", price):
            raise ValueError("Введите целую цену от 1 до 9 999 999 ₽.")
        image = field("image", 1024, False)
        if image and (not image.startswith("https://") or not urlsplit(image).hostname):
            raise ValueError("Укажите ссылку HTTPS.")
        db.execute("INSERT INTO products VALUES(NULL,?,?,?,?,?,?)",
                   (field("title", 70), int(price), field("category", 30),
                    field("description", 250, False), image, uid))
    elif action == "remove":
        if not db.execute("DELETE FROM products WHERE id=? AND owner=?",
                          (field("id", 12), uid)).rowcount:
            raise ValueError("Можно удалить только свой товар.")
    else:
        abort(400)


@app.post("/api/<action>")
def api(action):
    if not session.get("csrf") or request.headers.get("X-CSRF") != session["csrf"]:
        return jsonify(error="Сессия изменилась. Обновите страницу."), 403
    g.db = connect()
    try:
        with g.db:
            if action != "state":
                mutate(action)
            return snapshot()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


if __name__ == "__main__":
    if os.getenv("KSHOP_OPEN") == "1":
        import threading
        import webbrowser
        threading.Timer(1, webbrowser.open, args=("http://127.0.0.1:5000",)).start()
    app.run(host="127.0.0.1", port=5000)
