# -*- coding: utf-8 -*-
"""هسته حسابداری آیریس حساب: دیتابیس رمزنگاری‌شده، اسناد دوطرفه، فاکتور، انبار، بانک، چک."""
import os, sqlite3, threading, datetime
from contextlib import contextmanager
import jdatetime
import security

# ------------------------------------------------------------------ تاریخ و عدد
def today():
    return jdatetime.date.today().strftime("%Y/%m/%d")


def jdate_after(days):
    return (jdatetime.date.today() + datetime.timedelta(days=days)).strftime("%Y/%m/%d")


def valid_jdate(s):
    try:
        y, m, d = (int(x) for x in s.split("/"))
        jdatetime.date(y, m, d)
        return f"{y:04d}/{m:02d}/{d:02d}"
    except Exception:
        return None


def fmt(n):
    try:
        n = int(round(float(n or 0)))
    except Exception:
        return str(n)
    return f"{n:,}" if n >= 0 else f"({-n:,})"


_ONES = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه"]
_TENS10 = ["ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"]
_TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
_HUND = ["", "یکصد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"]
_BIG = ["", "هزار", "میلیون", "میلیارد", "هزار میلیارد"]


def _three(n):
    parts = []
    h, r = divmod(n, 100)
    if h:
        parts.append(_HUND[h])
    if 10 <= r < 20:
        parts.append(_TENS10[r - 10])
    else:
        t, o = divmod(r, 10)
        if t:
            parts.append(_TENS[t])
        if o:
            parts.append(_ONES[o])
    return " و ".join(parts)


def num_to_words(n):
    n = int(n)
    if n == 0:
        return "صفر"
    out, i = [], 0
    while n > 0 and i < len(_BIG):
        n, chunk = divmod(n, 1000)
        if chunk:
            out.insert(0, (_three(chunk) + (" " + _BIG[i] if _BIG[i] else "")).strip())
        i += 1
    return " و ".join(out)


# ------------------------------------------------------------------ دیتابیس
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, fullname TEXT,
    pw TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'seller', active INTEGER DEFAULT 1, created TEXT);
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    type TEXT NOT NULL, parent_id INTEGER REFERENCES accounts(id), system INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS persons(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT DEFAULT 'customer',
    phone TEXT, national_id TEXT, economic_code TEXT, postal_code TEXT, address TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, code TEXT UNIQUE, barcode TEXT, name TEXT NOT NULL,
    unit TEXT DEFAULT 'عدد', buy_price INTEGER DEFAULT 0, sell_price INTEGER DEFAULT 0, vat_rate REAL DEFAULT 10,
    min_stock REAL DEFAULT 0, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS stock_moves(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
    qty REAL NOT NULL, ref_type TEXT, ref_id INTEGER, date TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, number INTEGER NOT NULL,
    date TEXT NOT NULL, person_id INTEGER REFERENCES persons(id), subtotal INTEGER, discount INTEGER DEFAULT 0,
    vat INTEGER DEFAULT 0, total INTEGER, paid_cash INTEGER DEFAULT 0, note TEXT, voucher_id INTEGER,
    status TEXT DEFAULT 'ok', created_by TEXT, UNIQUE(kind, number));
CREATE TABLE IF NOT EXISTS invoice_items(id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    product_id INTEGER REFERENCES products(id), name TEXT, unit TEXT, qty REAL, price INTEGER, discount INTEGER DEFAULT 0,
    vat_rate REAL DEFAULT 0, cost INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS bank_accounts(id INTEGER PRIMARY KEY, bank TEXT NOT NULL, branch TEXT, number TEXT,
    sheba TEXT, card TEXT, account_id INTEGER REFERENCES accounts(id), active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS cheques(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, number TEXT NOT NULL, sayad TEXT,
    bank_name TEXT, amount INTEGER NOT NULL, issue_date TEXT, due_date TEXT NOT NULL, person_id INTEGER REFERENCES persons(id),
    bank_account_id INTEGER REFERENCES bank_accounts(id), status TEXT DEFAULT 'pending', note TEXT,
    spent_to INTEGER REFERENCES persons(id), created_by TEXT);
CREATE TABLE IF NOT EXISTS cheque_history(id INTEGER PRIMARY KEY, cheque_id INTEGER, date TEXT, status TEXT,
    voucher_id INTEGER, user TEXT);
CREATE TABLE IF NOT EXISTS vouchers(id INTEGER PRIMARY KEY, number INTEGER UNIQUE NOT NULL, date TEXT NOT NULL,
    description TEXT, kind TEXT DEFAULT 'manual', created_by TEXT, status TEXT DEFAULT 'ok');
CREATE TABLE IF NOT EXISTS voucher_lines(id INTEGER PRIMARY KEY, voucher_id INTEGER NOT NULL REFERENCES vouchers(id),
    account_id INTEGER NOT NULL REFERENCES accounts(id), person_id INTEGER REFERENCES persons(id),
    debit INTEGER DEFAULT 0, credit INTEGER DEFAULT 0, description TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, ts TEXT, user TEXT, action TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS ix_vl_acc ON voucher_lines(account_id);
CREATE INDEX IF NOT EXISTS ix_vl_person ON voucher_lines(person_id);
CREATE INDEX IF NOT EXISTS ix_sm_prod ON stock_moves(product_id);
"""

CHART = [  # code, name, type
    ("1101", "صندوق", "asset"), ("1102", "بانک‌ها", "asset"), ("1103", "حساب‌های دریافتنی", "asset"),
    ("1104", "اسناد دریافتنی (چک‌های دریافتی)", "asset"), ("1105", "موجودی کالا", "asset"),
    ("1106", "مالیات بر ارزش افزوده خرید", "asset"), ("1201", "دارایی‌های ثابت", "asset"),
    ("2101", "حساب‌های پرداختنی", "liability"), ("2102", "اسناد پرداختنی (چک‌های پرداختی)", "liability"),
    ("2103", "مالیات بر ارزش افزوده فروش", "liability"), ("3101", "سرمایه", "equity"),
    ("3102", "سود و زیان انباشته", "equity"), ("4101", "فروش کالا", "revenue"),
    ("4102", "برگشت از فروش", "revenue"), ("4103", "درآمدهای متفرقه", "revenue"),
    ("5101", "بهای تمام‌شده کالای فروش‌رفته", "expense"), ("5102", "هزینه‌های عمومی و اداری", "expense"),
    ("5103", "هزینه کارمزد بانکی", "expense"), ("5104", "هزینه حقوق و دستمزد", "expense"),
    ("5105", "هزینه اجاره", "expense"),
]

DEFAULT_SETTINGS = {
    "company_name": "فروشگاه من", "company_phone": "", "company_address": "", "company_economic": "",
    "company_national": "", "company_postal": "", "invoice_footer": "با تشکر از خرید شما",
    "default_vat": "10", "currency": "ریال", "allow_negative_stock": "0",
    "bale_enabled": "0", "bale_token": "", "bale_chats": "", "bale_hour": "23", "bale_last_auto": "",
    "backup_password": "",
}

ROLES = {"admin": "مدیر", "accountant": "حسابدار", "seller": "فروشنده"}
CHEQUE_STATUS = {"pending": "در جریان", "cleared": "وصول/پاس شده", "bounced": "برگشتی",
                 "returned": "عودت داده شده", "spent": "خرج شده"}
INVOICE_KINDS = {"sale": "فروش", "purchase": "خرید", "sale_return": "برگشت از فروش"}


class DB:
    """SQLite در حافظه؛ روی دیسک فقط نسخه رمزنگاری‌شده (AES-256-GCM) ذخیره می‌شود."""

    def __init__(self, path=None, key=None):
        self.path = path or os.path.join(security.data_dir(), "iris.db.enc")
        self.key = key or security.machine_key(b"db")
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        src = self.path if os.path.exists(self.path) else (self.path + ".prev" if os.path.exists(self.path + ".prev") else None)
        if src:
            raw = security.decrypt_blob(open(src, "rb").read(), self.key)
            self.conn.deserialize(raw)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    # -------------------------------------------- پایه
    def save(self):
        with self.lock:
            blob = security.encrypt_blob(self.conn.serialize(), self.key)
            tmp = self.path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".prev")
            os.replace(tmp, self.path)

    @contextmanager
    def tx(self):
        with self.lock:
            self.conn.execute("BEGIN")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
            self.save()

    def q(self, sql, p=()):
        with self.lock:
            return self.conn.execute(sql, p).fetchall()

    def one(self, sql, p=()):
        with self.lock:
            return self.conn.execute(sql, p).fetchone()

    def scalar(self, sql, p=(), default=0):
        r = self.one(sql, p)
        return default if r is None or r[0] is None else r[0]

    def raw_bytes(self):
        with self.lock:
            return self.conn.serialize()

    def replace_with(self, raw):
        with self.lock:
            test = sqlite3.connect(":memory:")
            test.deserialize(raw)
            test.execute("SELECT count(*) FROM settings").fetchone()
            test.close()
            self.conn.deserialize(raw)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()
            self.save()

    def _migrate(self):
        with self.lock:
            self.conn.executescript(SCHEMA)
            for k, v in DEFAULT_SETTINGS.items():
                self.conn.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
            for code, name, typ in CHART:
                self.conn.execute("INSERT OR IGNORE INTO accounts(code,name,type,system) VALUES(?,?,?,1)", (code, name, typ))

    # -------------------------------------------- تنظیمات و لاگ
    def get(self, key, default=""):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r[0] if r else default

    def set_many(self, d):
        with self.tx() as c:
            for k, v in d.items():
                c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, str(v)))

    def log(self, user, action, detail=""):
        with self.lock:
            self.conn.execute("INSERT INTO audit_log(ts,user,action,detail) VALUES(?,?,?,?)",
                              (jdatetime.datetime.now().strftime("%Y/%m/%d %H:%M"), user, action, detail))
        self.save()


# ------------------------------------------------------------------ کاربران
def create_user(db, username, pw, role, fullname="", max_users=None):
    if len(pw) < 6:
        raise ValueError("رمز عبور باید حداقل ۶ کاراکتر باشد.")
    if max_users and db.scalar("SELECT count(*) FROM users WHERE active=1") >= max_users:
        raise ValueError(f"لایسنس شما حداکثر {max_users} کاربر فعال را مجاز می‌داند.")
    with db.tx() as c:
        c.execute("INSERT INTO users(username,fullname,pw,role,created) VALUES(?,?,?,?,?)",
                  (username.strip(), fullname, security.hash_password(pw), role, today()))


def login(db, username, pw):
    u = db.one("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),))
    if u and security.check_password(pw, u["pw"]):
        return dict(u)
    return None


def set_password(db, uid, pw):
    if len(pw) < 6:
        raise ValueError("رمز عبور باید حداقل ۶ کاراکتر باشد.")
    with db.tx() as c:
        c.execute("UPDATE users SET pw=? WHERE id=?", (security.hash_password(pw), uid))


# ------------------------------------------------------------------ اسناد حسابداری
def _acc(c, a):
    if isinstance(a, int):
        return a
    r = c.execute("SELECT id FROM accounts WHERE code=?", (a,)).fetchone()
    if not r:
        raise ValueError(f"حساب {a} پیدا نشد")
    return r[0]


def post_voucher(c, date, desc, lines, kind="auto", user=""):
    """lines: [{'acc': code|id, 'person': id, 'debit': n, 'credit': n, 'desc': ''}]"""
    lines = [l for l in lines if int(l.get("debit", 0) or 0) or int(l.get("credit", 0) or 0)]
    d = sum(int(l.get("debit", 0) or 0) for l in lines)
    cr = sum(int(l.get("credit", 0) or 0) for l in lines)
    if not lines or d != cr:
        raise ValueError(f"سند تراز نیست (بدهکار {fmt(d)} / بستانکار {fmt(cr)})")
    num = c.execute("SELECT COALESCE(MAX(number),0)+1 FROM vouchers").fetchone()[0]
    vid = c.execute("INSERT INTO vouchers(number,date,description,kind,created_by) VALUES(?,?,?,?,?)",
                    (num, date, desc, kind, user)).lastrowid
    for l in lines:
        c.execute("INSERT INTO voucher_lines(voucher_id,account_id,person_id,debit,credit,description) VALUES(?,?,?,?,?,?)",
                  (vid, _acc(c, l["acc"]), l.get("person"), int(l.get("debit", 0) or 0),
                   int(l.get("credit", 0) or 0), l.get("desc", desc)))
    return vid


def reverse_voucher(c, vid, date, desc, user=""):
    lines = c.execute("SELECT * FROM voucher_lines WHERE voucher_id=?", (vid,)).fetchall()
    return post_voucher(c, date, desc, [{"acc": l["account_id"], "person": l["person_id"],
                                         "debit": l["credit"], "credit": l["debit"], "desc": desc} for l in lines],
                        "auto", user)


def manual_voucher(db, date, desc, lines, user):
    with db.tx() as c:
        return post_voucher(c, date, desc, lines, "manual", user)


def void_voucher(db, vid, user):
    v = db.one("SELECT * FROM vouchers WHERE id=?", (vid,))
    if not v or v["kind"] != "manual" or v["status"] != "ok":
        raise ValueError("فقط اسناد دستی معتبر قابل ابطال هستند (اسناد خودکار را از فاکتور/چک باطل کنید).")
    with db.tx() as c:
        reverse_voucher(c, vid, today(), f"ابطال سند {v['number']}", user)
        c.execute("UPDATE vouchers SET status='void' WHERE id=?", (vid,))


# ------------------------------------------------------------------ انبار
def stock_of(c_or_db, pid):
    conn = c_or_db.conn if isinstance(c_or_db, DB) else c_or_db
    r = conn.execute("SELECT COALESCE(SUM(qty),0) FROM stock_moves WHERE product_id=?", (pid,)).fetchone()
    return r[0] or 0


def adjust_stock(db, pid, qty, date, note, user):
    """تعدیل/موجودی اول دوره به قیمت خرید کالا."""
    with db.tx() as c:
        p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        c.execute("INSERT INTO stock_moves(product_id,qty,ref_type,date,note) VALUES(?,?,?,?,?)",
                  (pid, qty, "adjust", date, note))
        amount = int(round(abs(qty) * p["buy_price"]))
        if amount:
            desc = f"تعدیل موجودی {p['name']} ({qty:g})"
            if qty > 0:
                post_voucher(c, date, desc, [{"acc": "1105", "debit": amount}, {"acc": "3101", "credit": amount}], "auto", user)
            else:
                post_voucher(c, date, desc, [{"acc": "5102", "debit": amount}, {"acc": "1105", "credit": amount}], "auto", user)


# ------------------------------------------------------------------ فاکتور
def calc_invoice(items, discount):
    sub = sum(int(round(i["qty"] * i["price"])) - int(i.get("discount", 0) or 0) for i in items)
    discount = int(discount or 0)
    net = sub - discount
    ratio = (net / sub) if sub else 0
    vat = int(round(sum((int(round(i["qty"] * i["price"])) - int(i.get("discount", 0) or 0)) * float(i.get("vat_rate", 0) or 0) / 100
                        for i in items) * ratio))
    return sub, net, vat, net + vat


def save_invoice(db, kind, date, person_id, items, discount=0, paid_cash=0, note="", user=""):
    if not items:
        raise ValueError("فاکتور هیچ ردیفی ندارد.")
    if not person_id:
        raise ValueError("طرف حساب را انتخاب کنید.")
    sub, net, vat, total = calc_invoice(items, discount)
    if net < 0:
        raise ValueError("تخفیف از مبلغ فاکتور بیشتر است.")
    paid_cash = min(int(paid_cash or 0), total)
    allow_neg = db.get("allow_negative_stock") == "1"
    with db.tx() as c:
        number = c.execute("SELECT COALESCE(MAX(number),0)+1 FROM invoices WHERE kind=?", (kind,)).fetchone()[0]
        iid = c.execute("""INSERT INTO invoices(kind,number,date,person_id,subtotal,discount,vat,total,paid_cash,note,created_by)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (kind, number, date, person_id, sub, int(discount or 0), vat, total, paid_cash, note, user)).lastrowid
        cost_total = 0
        for it in items:
            p = c.execute("SELECT * FROM products WHERE id=?", (it["product_id"],)).fetchone()
            if not p:
                raise ValueError("کالا پیدا نشد")
            qty = float(it["qty"])
            if qty <= 0:
                raise ValueError(f"تعداد «{p['name']}» باید بیشتر از صفر باشد.")
            cost = int(round(qty * p["buy_price"]))
            if kind == "sale":
                have = stock_of(c, p["id"])
                if not allow_neg and have < qty:
                    raise ValueError(f"موجودی «{p['name']}» کافی نیست (موجودی: {have:g}).")
                sign = -1
            elif kind == "purchase":
                have = stock_of(c, p["id"])
                new_cost = it["price"] - (int(it.get("discount", 0) or 0) / qty)
                if have + qty > 0:
                    avg = int(round((max(have, 0) * p["buy_price"] + qty * new_cost) / (max(have, 0) + qty)))
                    c.execute("UPDATE products SET buy_price=? WHERE id=?", (avg, p["id"]))
                sign = 1
            else:
                sign = 1
            cost_total += cost
            c.execute("""INSERT INTO invoice_items(invoice_id,product_id,name,unit,qty,price,discount,vat_rate,cost)
                         VALUES(?,?,?,?,?,?,?,?,?)""",
                      (iid, p["id"], p["name"], p["unit"], qty, int(it["price"]), int(it.get("discount", 0) or 0),
                       float(it.get("vat_rate", 0) or 0), cost))
            c.execute("INSERT INTO stock_moves(product_id,qty,ref_type,ref_id,date) VALUES(?,?,?,?,?)",
                      (p["id"], sign * qty, kind, iid, date))

        pname = c.execute("SELECT name FROM persons WHERE id=?", (person_id,)).fetchone()[0]
        desc = f"فاکتور {INVOICE_KINDS[kind]} شماره {number} - {pname}"
        if kind == "sale":
            lines = [{"acc": "1103", "person": person_id, "debit": total},
                     {"acc": "4101", "credit": net}, {"acc": "2103", "credit": vat},
                     {"acc": "5101", "debit": cost_total}, {"acc": "1105", "credit": cost_total}]
            if paid_cash:
                lines += [{"acc": "1101", "debit": paid_cash}, {"acc": "1103", "person": person_id, "credit": paid_cash}]
        elif kind == "purchase":
            lines = [{"acc": "1105", "debit": net}, {"acc": "1106", "debit": vat},
                     {"acc": "2101", "person": person_id, "credit": total}]
            if paid_cash:
                lines += [{"acc": "2101", "person": person_id, "debit": paid_cash}, {"acc": "1101", "credit": paid_cash}]
        else:  # sale_return
            lines = [{"acc": "4102", "debit": net}, {"acc": "2103", "debit": vat},
                     {"acc": "1103", "person": person_id, "credit": total},
                     {"acc": "1105", "debit": cost_total}, {"acc": "5101", "credit": cost_total}]
            if paid_cash:
                lines += [{"acc": "1103", "person": person_id, "debit": paid_cash}, {"acc": "1101", "credit": paid_cash}]
        vid = post_voucher(c, date, desc, lines, "auto", user)
        c.execute("UPDATE invoices SET voucher_id=? WHERE id=?", (vid, iid))
        c.execute("INSERT INTO audit_log(ts,user,action,detail) VALUES(?,?,?,?)",
                  (jdatetime.datetime.now().strftime("%Y/%m/%d %H:%M"), user, "ثبت فاکتور", desc + f" مبلغ {fmt(total)}"))
    return iid


def void_invoice(db, iid, user):
    inv = db.one("SELECT * FROM invoices WHERE id=?", (iid,))
    if not inv or inv["status"] != "ok":
        raise ValueError("فاکتور قبلاً باطل شده است.")
    with db.tx() as c:
        reverse_voucher(c, inv["voucher_id"], today(), f"ابطال فاکتور {INVOICE_KINDS[inv['kind']]} {inv['number']}", user)
        c.execute("DELETE FROM stock_moves WHERE ref_type=? AND ref_id=?", (inv["kind"], iid))
        c.execute("UPDATE invoices SET status='void' WHERE id=?", (iid,))
        c.execute("INSERT INTO audit_log(ts,user,action,detail) VALUES(?,?,?,?)",
                  (jdatetime.datetime.now().strftime("%Y/%m/%d %H:%M"), user, "ابطال فاکتور", f"{inv['kind']} {inv['number']}"))


# ------------------------------------------------------------------ بانک و صندوق
def create_bank_account(db, bank, branch, number, sheba, card, opening, user):
    with db.tx() as c:
        parent = c.execute("SELECT id FROM accounts WHERE code='1102'").fetchone()[0]
        n = c.execute("SELECT count(*) FROM accounts WHERE parent_id=?", (parent,)).fetchone()[0] + 1
        code = f"1102{n:03d}"
        aid = c.execute("INSERT INTO accounts(code,name,type,parent_id) VALUES(?,?,?,?)",
                        (code, f"بانک {bank} - {number}", "asset", parent)).lastrowid
        bid = c.execute("INSERT INTO bank_accounts(bank,branch,number,sheba,card,account_id) VALUES(?,?,?,?,?,?)",
                        (bank, branch, number, sheba, card, aid)).lastrowid
        if int(opening or 0):
            post_voucher(c, today(), f"موجودی اول دوره بانک {bank}",
                         [{"acc": aid, "debit": int(opening)}, {"acc": "3101", "credit": int(opening)}], "auto", user)
    return bid


def _target_acc(c, target):
    """target: 'cash' یا id حساب بانکی"""
    if target == "cash":
        return _acc(c, "1101")
    r = c.execute("SELECT account_id FROM bank_accounts WHERE id=?", (target,)).fetchone()
    if not r:
        raise ValueError("حساب بانکی انتخاب نشده")
    return r[0]


def cash_operation(db, op, amount, target, date, desc, user, person_id=None, expense_code="5102"):
    """op: receive (دریافت از شخص)، pay (پرداخت به شخص)، expense (پرداخت هزینه)، income (درآمد متفرقه)"""
    amount = int(amount)
    if amount <= 0:
        raise ValueError("مبلغ نامعتبر است.")
    with db.tx() as c:
        t = _target_acc(c, target)
        if op == "receive":
            lines = [{"acc": t, "debit": amount}, {"acc": "1103", "person": person_id, "credit": amount}]
        elif op == "pay":
            lines = [{"acc": "2101", "person": person_id, "debit": amount}, {"acc": t, "credit": amount}]
        elif op == "expense":
            lines = [{"acc": expense_code, "debit": amount}, {"acc": t, "credit": amount}]
        elif op == "income":
            lines = [{"acc": t, "debit": amount}, {"acc": "4103", "credit": amount}]
        else:
            raise ValueError(op)
        if op in ("receive", "pay") and not person_id:
            raise ValueError("شخص را انتخاب کنید.")
        return post_voucher(c, date, desc, lines, "auto", user)


def transfer(db, src, dst, amount, date, desc, user):
    with db.tx() as c:
        return post_voucher(c, date, desc, [{"acc": _target_acc(c, dst), "debit": int(amount)},
                                            {"acc": _target_acc(c, src), "credit": int(amount)}], "auto", user)


# ------------------------------------------------------------------ چک‌یار
def add_cheque(db, kind, number, sayad, bank_name, amount, issue_date, due_date, person_id, bank_account_id, note, user):
    amount = int(amount)
    if amount <= 0 or not number or not person_id:
        raise ValueError("شماره چک، مبلغ و شخص الزامی است.")
    if kind == "paid" and not bank_account_id:
        raise ValueError("برای چک پرداختی، حساب بانکی خودتان را انتخاب کنید.")
    with db.tx() as c:
        cid = c.execute("""INSERT INTO cheques(kind,number,sayad,bank_name,amount,issue_date,due_date,person_id,
                           bank_account_id,note,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                        (kind, number, sayad, bank_name, amount, issue_date, due_date, person_id,
                         bank_account_id, note, user)).lastrowid
        pname = c.execute("SELECT name FROM persons WHERE id=?", (person_id,)).fetchone()[0]
        if kind == "received":
            desc = f"دریافت چک {number} سررسید {due_date} از {pname}"
            lines = [{"acc": "1104", "person": person_id, "debit": amount}, {"acc": "1103", "person": person_id, "credit": amount}]
        else:
            desc = f"صدور چک {number} سررسید {due_date} به {pname}"
            lines = [{"acc": "2101", "person": person_id, "debit": amount}, {"acc": "2102", "person": person_id, "credit": amount}]
        vid = post_voucher(c, issue_date or today(), desc, lines, "auto", user)
        c.execute("INSERT INTO cheque_history(cheque_id,date,status,voucher_id,user) VALUES(?,?,?,?,?)",
                  (cid, issue_date or today(), "pending", vid, user))
    return cid


def change_cheque(db, cid, new_status, date, user, bank_account_id=None, spent_to=None):
    ch = db.one("SELECT * FROM cheques WHERE id=?", (cid,))
    if not ch:
        raise ValueError("چک پیدا نشد")
    if ch["status"] != "pending":
        raise ValueError(f"وضعیت این چک «{CHEQUE_STATUS[ch['status']]}» است و قابل تغییر نیست.")
    a, p = ch["amount"], ch["person_id"]
    with db.tx() as c:
        if ch["kind"] == "received":
            if new_status == "cleared":
                lines = [{"acc": _target_acc(c, bank_account_id), "debit": a}, {"acc": "1104", "person": p, "credit": a}]
                c.execute("UPDATE cheques SET bank_account_id=? WHERE id=?", (bank_account_id, cid))
            elif new_status in ("bounced", "returned"):
                lines = [{"acc": "1103", "person": p, "debit": a}, {"acc": "1104", "person": p, "credit": a}]
            elif new_status == "spent":
                if not spent_to:
                    raise ValueError("شخص دریافت‌کننده چک را انتخاب کنید.")
                lines = [{"acc": "2101", "person": spent_to, "debit": a}, {"acc": "1104", "person": p, "credit": a}]
                c.execute("UPDATE cheques SET spent_to=? WHERE id=?", (spent_to, cid))
            else:
                raise ValueError(new_status)
        else:
            if new_status == "cleared":
                lines = [{"acc": "2102", "person": p, "debit": a}, {"acc": _target_acc(c, ch["bank_account_id"]), "credit": a}]
            elif new_status in ("bounced", "returned"):
                lines = [{"acc": "2102", "person": p, "debit": a}, {"acc": "2101", "person": p, "credit": a}]
            else:
                raise ValueError("این عملیات برای چک پرداختی مجاز نیست.")
        vid = post_voucher(c, date, f"چک {ch['number']}: {CHEQUE_STATUS[new_status]}", lines, "auto", user)
        c.execute("UPDATE cheques SET status=? WHERE id=?", (new_status, cid))
        c.execute("INSERT INTO cheque_history(cheque_id,date,status,voucher_id,user) VALUES(?,?,?,?,?)",
                  (cid, date, new_status, vid, user))


# ------------------------------------------------------------------ گزارش‌ها
def account_balance(db, code_prefix, person_id=None):
    sql = """SELECT COALESCE(SUM(l.debit-l.credit),0) FROM voucher_lines l JOIN accounts a ON a.id=l.account_id
             WHERE a.code LIKE ?"""
    p = [code_prefix + "%"]
    if person_id:
        sql += " AND l.person_id=?"
        p.append(person_id)
    return db.scalar(sql, p)


def trial_balance(db):
    return db.q("""SELECT a.id,a.code,a.name,a.type, COALESCE(SUM(l.debit),0) d, COALESCE(SUM(l.credit),0) c
                   FROM accounts a LEFT JOIN voucher_lines l ON l.account_id=a.id
                   GROUP BY a.id ORDER BY a.code""")


def ledger(db, account_id=None, person_id=None, code_prefix=None):
    sql = """SELECT v.date,v.number,l.description,l.debit,l.credit,a.name acc, p.name person
             FROM voucher_lines l JOIN vouchers v ON v.id=l.voucher_id JOIN accounts a ON a.id=l.account_id
             LEFT JOIN persons p ON p.id=l.person_id WHERE 1=1"""
    prm = []
    if account_id:
        sql += " AND l.account_id=?"; prm.append(account_id)
    if code_prefix:
        sql += " AND a.code LIKE ?"; prm.append(code_prefix + "%")
    if person_id:
        sql += " AND l.person_id=?"; prm.append(person_id)
    rows, bal, out = db.q(sql + " ORDER BY v.date, v.number, l.id", prm), 0, []
    for r in rows:
        bal += r["debit"] - r["credit"]
        out.append((r["date"], r["number"], r["acc"], r["person"] or "", r["description"], r["debit"], r["credit"], bal))
    return out


def person_summary(db):
    rows = db.q("SELECT * FROM persons WHERE active=1 ORDER BY name")
    out = []
    for p in rows:
        recv = account_balance(db, "1103", p["id"])
        pay = -account_balance(db, "2101", p["id"])
        chq_in = account_balance(db, "1104", p["id"])
        chq_out = -account_balance(db, "2102", p["id"])
        out.append((p["id"], p["name"], p["phone"] or "", recv, pay, chq_in, chq_out, recv - pay))
    return out


def stock_report(db):
    return db.q("""SELECT p.*, COALESCE((SELECT SUM(qty) FROM stock_moves m WHERE m.product_id=p.id),0) stock
                   FROM products p WHERE p.active=1 ORDER BY p.name""")


def dashboard(db):
    t = today()
    m = t[:8]
    return {
        "sales_today": db.scalar("SELECT COALESCE(SUM(total),0) FROM invoices WHERE kind='sale' AND status='ok' AND date=?", (t,)),
        "sales_month": db.scalar("SELECT COALESCE(SUM(total),0) FROM invoices WHERE kind='sale' AND status='ok' AND date LIKE ?", (m + "%",)),
        "count_today": db.scalar("SELECT count(*) FROM invoices WHERE kind='sale' AND status='ok' AND date=?", (t,)),
        "cash": account_balance(db, "1101"),
        "bank": account_balance(db, "1102"),
        "receivable": account_balance(db, "1103"),
        "chq_due": db.q("""SELECT c.*, p.name person FROM cheques c LEFT JOIN persons p ON p.id=c.person_id
                           WHERE c.status='pending' AND c.due_date<=? ORDER BY c.due_date""", (jdate_after(7),)),
        "low_stock": [r for r in stock_report(db) if r["min_stock"] and r["stock"] <= r["min_stock"]],
    }
