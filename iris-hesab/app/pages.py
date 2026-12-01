# -*- coding: utf-8 -*-
"""صفحات برنامه."""
import os, base64
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QComboBox,
                               QTableWidgetItem, QTabWidget, QPlainTextEdit, QDoubleSpinBox, QCheckBox, QSpinBox,
                               QFileDialog, QGroupBox, QFormLayout, QSplitter, QInputDialog, QDialog, QDialogButtonBox,
                               QHeaderView, QAbstractItemView, QTableWidget)
import core, security, printing
from widgets import (Table, MoneyEdit, DateEdit, SearchCombo, FormDialog, btn, card, header, info, err, ask)


class Page(QWidget):
    def __init__(self, app):
        super().__init__()
        self.setObjectName("page")
        self.app, self.db = app, app.db
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(26, 22, 26, 22)
        self.lay.setSpacing(12)

    @property
    def user(self):
        return self.app.user["username"]

    def refresh(self):
        pass

    def persons_items(self, kind=None):
        rows = self.db.q("SELECT id,name,phone FROM persons WHERE active=1 ORDER BY name")
        return [(f"{r['name']}" + (f"  ({r['phone']})" if r["phone"] else ""), r["id"]) for r in rows]

    def target_items(self):
        out = [("💵 صندوق", "cash")]
        for b in self.db.q("SELECT * FROM bank_accounts WHERE active=1"):
            out.append((f"🏦 {b['bank']} - {b['number']}", b["id"]))
        return out

    def bank_items(self):
        return [(f"🏦 {b['bank']} - {b['number']}", b["id"]) for b in self.db.q("SELECT * FROM bank_accounts WHERE active=1")]


def row(*widgets, stretch=True):
    h = QHBoxLayout(); h.setSpacing(8)
    for w in widgets:
        if isinstance(w, str):
            l = QLabel(w); h.addWidget(l)
        else:
            h.addWidget(w)
    if stretch:
        h.addStretch()
    return h


# ===================================================================== داشبورد
class DashboardPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("داشبورد", "نمای کلی امروز کسب‌وکار شما"))
        g = QGridLayout(); g.setSpacing(14)
        self.c = {
            "sales_today": card("فروش امروز", icon="🛒"), "sales_month": card("فروش این ماه", icon="📈"),
            "cash": card("موجودی صندوق", icon="💵"), "bank": card("موجودی بانک‌ها", icon="🏦"),
            "receivable": card("طلب از مشتریان", icon="📒"), "count_today": card("تعداد فاکتور امروز", icon="🧾"),
        }
        for i, k in enumerate(self.c):
            g.addWidget(self.c[k], i // 3, i % 3)
        self.lay.addLayout(g)
        h = QHBoxLayout(); h.setSpacing(14)
        v1, v2 = QVBoxLayout(), QVBoxLayout()
        v1.addWidget(QLabel("<b style='color:#c4b5fd;font-size:15px'>⏰ چک‌های سررسید (۷ روز آینده و معوق)</b>"))
        self.t_chq = Table(["سررسید", "نوع", "شماره", "شخص", "مبلغ"], stretch=3)
        v1.addWidget(self.t_chq)
        v2.addWidget(QLabel("<b style='color:#c4b5fd;font-size:15px'>📦 کالاهای زیر حد سفارش</b>"))
        self.t_low = Table(["کالا", "موجودی", "حد سفارش"], stretch=0)
        v2.addWidget(self.t_low)
        h.addLayout(v1, 3); h.addLayout(v2, 2)
        self.lay.addLayout(h, 1)

    def refresh(self):
        d = core.dashboard(self.db)
        cur = self.db.get("currency")
        for k, c in self.c.items():
            c.value_label.setText(str(d[k]) if k == "count_today" else f"{core.fmt(d[k])} <span style='font-size:12px;color:#9ea1c7'>{cur}</span>")
        t = core.today()
        self.t_chq.fill([(c["due_date"], "دریافتی" if c["kind"] == "received" else "پرداختی", c["number"], c["person"], c["amount"])
                         for c in d["chq_due"]], money_cols=(4,),
                        colors=["#3b1424" if c["due_date"] < t else ("#3a2a10" if c["due_date"] == t else None) for c in d["chq_due"]])
        self.t_low.fill([(r["name"], r["stock"], r["min_stock"]) for r in d["low_stock"]])


# ===================================================================== فاکتور
class InvoicePage(Page):
    def __init__(self, app, kind):
        super().__init__(app)
        self.kind = kind
        titles = {"sale": ("فاکتور فروش", "صدور فاکتور با سربرگ و لوگو، ثبت خودکار سند و کسر از انبار"),
                  "purchase": ("فاکتور خرید", "ورود کالا به انبار، محاسبه میانگین قیمت خرید و ثبت سند"),
                  "sale_return": ("برگشت از فروش", "بازگشت کالا به انبار و ثبت سند برگشت")}
        self.lay.addWidget(header(*titles[kind]))
        tabs = QTabWidget(); self.lay.addWidget(tabs, 1)

        # ---- صدور
        w = QWidget(); v = QVBoxLayout(w); tabs.addTab(w, "➕ صدور فاکتور")
        self.person = SearchCombo(placeholder="جستجوی نام مشتری/فروشنده...")
        self.person.setMinimumWidth(300)
        self.date = DateEdit()
        v.addLayout(row("طرف حساب:", self.person, btn("+ شخص جدید", slot=self.new_person), "   تاریخ:", self.date))
        self.barcode = QLineEdit(); self.barcode.setPlaceholderText("📷 بارکد یا کد کالا را اسکن/تایپ کنید و Enter بزنید")
        self.barcode.returnPressed.connect(self.add_by_barcode)
        self.prod = SearchCombo(placeholder="یا نام کالا را جستجو کنید..."); self.prod.setMinimumWidth(320)
        v.addLayout(row(self.barcode, self.prod, btn("افزودن ردیف", "primary", self.add_selected),
                        btn("حذف ردیف", "danger", self.del_row)))
        self.items = QTableWidget(0, 7)
        self.items.setHorizontalHeaderLabels(["کالا", "واحد", "تعداد", "فی", "تخفیف ردیف", "مالیات ٪", "جمع"])
        self.items.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.items.verticalHeader().setDefaultSectionSize(36)
        self.items.setAlternatingRowColors(True)
        self.items.itemChanged.connect(self.recalc)
        v.addWidget(self.items, 1)
        self.discount, self.paid = MoneyEdit(), MoneyEdit()
        self.discount.changed.connect(self.recalc); self.paid.changed.connect(self.recalc)
        self.note = QLineEdit(); self.note.setPlaceholderText("توضیحات فاکتور")
        self.lbl_total = QLabel(); self.lbl_total.setStyleSheet("font-size:16px;font-weight:bold;color:#c4b5fd")
        v.addLayout(row("تخفیف فاکتور:", self.discount, "دریافت/پرداخت نقدی:", self.paid, self.note, stretch=False))
        v.addLayout(row(self.lbl_total, btn("💾 ثبت فاکتور", "primary", lambda: self.save(False)),
                        btn("💾 ثبت و چاپ", "success", lambda: self.save(True)), btn("پاک کردن", slot=self.clear)))

        # ---- فهرست
        w2 = QWidget(); v2 = QVBoxLayout(w2); tabs.addTab(w2, "📄 فهرست فاکتورها")
        self.search = QLineEdit(); self.search.setPlaceholderText("جستجو در شماره، نام، تاریخ...")
        self.search.textChanged.connect(self.load_list)
        v2.addLayout(row(self.search, btn("🖨 پیش‌نمایش و چاپ", "primary", self.print_sel), btn("📄 خروجی PDF", slot=self.pdf_sel),
                         btn("⛔ ابطال فاکتور", "danger", self.void_sel)))
        self.list = Table(["شماره", "تاریخ", "طرف حساب", "مبلغ کل", "نقد", "وضعیت", "کاربر"], stretch=2)
        self.list.doubleClicked.connect(self.print_sel)
        v2.addWidget(self.list, 1)
        tabs.currentChanged.connect(lambda i: self.load_list() if i == 1 else None)

    def refresh(self):
        self.person.set_items(self.persons_items())
        self.products = {r["id"]: r for r in core.stock_report(self.db)}
        self.prod.set_items([(f"{p['name']}  [{p['code'] or ''}]  موجودی: {p['stock']:g}", p["id"]) for p in self.products.values()])
        self.recalc()
        self.load_list()

    def new_person(self):
        PersonsPage.edit_person(self, None)
        self.refresh()

    # -------- ردیف‌ها
    def add_by_barcode(self):
        t = self.barcode.text().strip()
        if not t:
            return
        r = self.db.one("SELECT id FROM products WHERE active=1 AND (barcode=? OR code=?)", (t, t))
        if not r:
            err(self, "کالایی با این بارکد/کد پیدا نشد."); return
        self.add_product(r["id"]); self.barcode.clear()

    def add_selected(self):
        pid = self.prod.value()
        if pid:
            self.add_product(pid); self.prod.setCurrentIndex(-1)

    def add_product(self, pid):
        p = self.products.get(pid) or self.db.one("SELECT *,0 stock FROM products WHERE id=?", (pid,))
        for r in range(self.items.rowCount()):  # اسکن دوباره = افزایش تعداد
            if self.items.item(r, 0).data(Qt.UserRole) == pid:
                q = self.items.item(r, 2); q.setText(f"{float(q.text() or 0) + 1:g}"); return
        price = p["buy_price"] if self.kind == "purchase" else p["sell_price"]
        self.items.blockSignals(True)
        r = self.items.rowCount(); self.items.insertRow(r)
        vals = [p["name"], p["unit"], "1", f"{price:,}", "0", f"{p['vat_rate']:g}", ""]
        for c, v in enumerate(vals):
            it = QTableWidgetItem(v)
            if c in (0, 1, 6):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.items.setItem(r, c, it)
        self.items.item(r, 0).setData(Qt.UserRole, pid)
        self.items.blockSignals(False)
        self.recalc()

    def del_row(self):
        r = self.items.currentRow()
        if r >= 0:
            self.items.removeRow(r); self.recalc()

    @staticmethod
    def _num(t):
        t = (t or "0").replace(",", "").translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789."))
        try:
            return float(t)
        except ValueError:
            return 0.0

    def collect(self):
        out = []
        for r in range(self.items.rowCount()):
            g = lambda c: self._num(self.items.item(r, c).text())
            out.append({"product_id": self.items.item(r, 0).data(Qt.UserRole), "qty": g(2), "price": int(g(3)),
                        "discount": int(g(4)), "vat_rate": g(5)})
        return out

    def recalc(self, *_):
        items = self.collect()
        self.items.blockSignals(True)
        for r, it in enumerate(items):
            self.items.item(r, 6).setText(core.fmt(round(it["qty"] * it["price"]) - it["discount"]))
        self.items.blockSignals(False)
        sub, net, vat, total = core.calc_invoice(items, self.discount.value())
        cur = self.db.get("currency")
        self.lbl_total.setText(f"جمع: {core.fmt(sub)}   |   مالیات: {core.fmt(vat)}   |   "
                               f"مبلغ کل: {core.fmt(total)} {cur}   |   مانده: {core.fmt(total - self.paid.value())}")

    def clear(self):
        self.items.setRowCount(0); self.discount.set(0); self.paid.set(0); self.note.clear()
        self.person.setCurrentIndex(-1); self.recalc()

    def save(self, do_print):
        try:
            iid = core.save_invoice(self.db, self.kind, self.date.value(), self.person.value(), self.collect(),
                                    self.discount.value(), self.paid.value(), self.note.text(), self.user)
        except Exception as e:
            err(self, e); return
        self.clear(); self.refresh(); self.app.refresh_all()
        if do_print:
            printing.preview(self, self.db, iid, self.app.font_family)
        else:
            info(self, "فاکتور با موفقیت ثبت شد و سند حسابداری آن صادر گردید.")

    # -------- فهرست
    def load_list(self, *_):
        s = f"%{self.search.text().strip()}%"
        rows = self.db.q("""SELECT i.*, p.name pname FROM invoices i LEFT JOIN persons p ON p.id=i.person_id
                            WHERE i.kind=? AND (p.name LIKE ? OR i.date LIKE ? OR CAST(i.number AS TEXT) LIKE ?)
                            ORDER BY i.id DESC LIMIT 1000""", (self.kind, s, s, s))
        self.list.fill([(r["number"], r["date"], r["pname"], r["total"], r["paid_cash"],
                         "معتبر" if r["status"] == "ok" else "باطل", r["created_by"]) for r in rows],
                       ids=[r["id"] for r in rows], money_cols=(3, 4),
                       colors=[None if r["status"] == "ok" else "#2a1020" for r in rows])

    def print_sel(self, *_):
        iid = self.list.current_id()
        if iid:
            printing.preview(self, self.db, iid, self.app.font_family)

    def pdf_sel(self):
        iid = self.list.current_id()
        if not iid:
            return
        n = self.db.scalar("SELECT number FROM invoices WHERE id=?", (iid,))
        p, _ = QFileDialog.getSaveFileName(self, "ذخیره PDF", f"invoice-{n}.pdf", "PDF (*.pdf)")
        if p:
            printing.export_pdf(self.db, iid, p, self.app.font_family); info(self, "PDF ذخیره شد.")

    def void_sel(self):
        iid = self.list.current_id()
        if not iid or not self.app.can("void"):
            return
        if ask(self, "این فاکتور باطل شود؟ سند برگشت صادر و موجودی انبار اصلاح می‌شود."):
            try:
                core.void_invoice(self.db, iid, self.user); self.refresh(); self.app.refresh_all()
            except Exception as e:
                err(self, e)


# ===================================================================== کالا و انبار
class ProductsPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("کالا و انبار", "تعریف کالا، بارکد، قیمت، حد سفارش و موجودی لحظه‌ای"))
        self.search = QLineEdit(); self.search.setPlaceholderText("جستجوی کالا...")
        self.search.textChanged.connect(self.refresh)
        self.lay.addLayout(row(self.search, btn("➕ کالای جدید", "primary", lambda: self.edit(None)),
                               btn("✏️ ویرایش", slot=lambda: self.edit(self.t.current_id())),
                               btn("📦 موجودی اول دوره / تعدیل", slot=self.adjust),
                               btn("🗑 غیرفعال", "danger", self.deactivate), btn("📤 خروجی اکسل", slot=lambda: self.t.export_csv(self, "stock"))))
        self.t = Table(["کد", "بارکد", "نام کالا", "واحد", "قیمت خرید (میانگین)", "قیمت فروش", "مالیات٪", "موجودی", "حد سفارش", "ارزش موجودی"], stretch=2)
        self.t.doubleClicked.connect(lambda: self.edit(self.t.current_id()))
        self.lay.addWidget(self.t, 1)
        self.sum = QLabel(); self.lay.addWidget(self.sum)

    def refresh(self, *_):
        s = self.search.text().strip()
        rows = [r for r in core.stock_report(self.db) if not s or s in (r["name"] or "") or s in (r["code"] or "") or s in (r["barcode"] or "")]
        self.t.fill([(r["code"], r["barcode"], r["name"], r["unit"], r["buy_price"], r["sell_price"], r["vat_rate"],
                      r["stock"], r["min_stock"], r["stock"] * r["buy_price"]) for r in rows],
                    ids=[r["id"] for r in rows], money_cols=(4, 5, 9),
                    colors=["#3a2a10" if r["min_stock"] and r["stock"] <= r["min_stock"] else None for r in rows])
        self.sum.setText(f"ارزش کل موجودی انبار: <b>{core.fmt(sum(r['stock'] * r['buy_price'] for r in rows))}</b> {self.db.get('currency')}")

    def edit(self, pid):
        p = self.db.one("SELECT * FROM products WHERE id=?", (pid,)) if pid else None
        code = QLineEdit(p["code"] if p else str(self.db.scalar("SELECT COALESCE(MAX(id),0)+1001 FROM products")))
        bc, name, unit = QLineEdit(p["barcode"] if p else ""), QLineEdit(p["name"] if p else ""), QComboBox()
        unit.setEditable(True); unit.addItems(["عدد", "کیلوگرم", "گرم", "لیتر", "متر", "بسته", "کارتن", "جفت", "دست"])
        if p:
            unit.setCurrentText(p["unit"])
        buy, sell = MoneyEdit(p["buy_price"] if p else 0), MoneyEdit(p["sell_price"] if p else 0)
        vat = QDoubleSpinBox(); vat.setRange(0, 100); vat.setValue(p["vat_rate"] if p else float(self.db.get("default_vat") or 10))
        mn = QDoubleSpinBox(); mn.setRange(0, 1e9); mn.setValue(p["min_stock"] if p else 0)
        d = FormDialog(self, "کالا", [("code", "کد کالا", code), ("barcode", "بارکد", bc), ("name", "نام کالا *", name),
                                       ("unit", "واحد", unit), ("buy", "قیمت خرید", buy), ("sell", "قیمت فروش", sell),
                                       ("vat", "نرخ مالیات ارزش افزوده ٪", vat), ("min", "حد سفارش (هشدار)", mn)])
        if not d.exec():
            return
        if not name.text().strip():
            err(self, "نام کالا الزامی است."); return
        vals = (code.text().strip() or None, bc.text().strip(), name.text().strip(), unit.currentText(),
                buy.value(), sell.value(), vat.value(), mn.value())
        try:
            with self.db.tx() as c:
                if p:
                    c.execute("UPDATE products SET code=?,barcode=?,name=?,unit=?,buy_price=?,sell_price=?,vat_rate=?,min_stock=? WHERE id=?", vals + (pid,))
                else:
                    c.execute("INSERT INTO products(code,barcode,name,unit,buy_price,sell_price,vat_rate,min_stock) VALUES(?,?,?,?,?,?,?,?)", vals)
        except Exception as e:
            err(self, "کد کالا تکراری است." if "UNIQUE" in str(e) else e); return
        self.app.refresh_all()

    def adjust(self):
        pid = self.t.current_id()
        if not pid:
            err(self, "ابتدا یک کالا را انتخاب کنید."); return
        q, ok = QInputDialog.getDouble(self, "تعدیل موجودی", "مقدار (+ افزایش / − کاهش):", 0, -1e9, 1e9, 2)
        if ok and q:
            core.adjust_stock(self.db, pid, q, core.today(), "تعدیل دستی", self.user); self.app.refresh_all()

    def deactivate(self):
        pid = self.t.current_id()
        if pid and ask(self, "کالا غیرفعال شود؟ (سوابق حذف نمی‌شود)"):
            with self.db.tx() as c:
                c.execute("UPDATE products SET active=0 WHERE id=?", (pid,))
            self.app.refresh_all()


# ===================================================================== اشخاص
class PersonsPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("اشخاص", "مشتریان و تأمین‌کنندگان با مانده حساب و چک‌های در جریان"))
        self.search = QLineEdit(); self.search.setPlaceholderText("جستجو...")
        self.search.textChanged.connect(self.refresh)
        self.lay.addLayout(row(self.search, btn("➕ شخص جدید", "primary", lambda: (self.edit_person(self, None), self.app.refresh_all())),
                               btn("✏️ ویرایش", slot=lambda: (self.edit_person(self, self.t.current_id()), self.app.refresh_all())),
                               btn("📒 گردش حساب", slot=self.statement), btn("📤 خروجی اکسل", slot=lambda: self.t.export_csv(self, "persons"))))
        self.t = Table(["نام", "تلفن", "طلب ما (دریافتنی)", "بدهی ما (پرداختنی)", "چک دریافتی در جریان", "چک پرداختی در جریان", "مانده خالص"], stretch=0)
        self.t.doubleClicked.connect(self.statement)
        self.lay.addWidget(self.t, 1)

    def refresh(self, *_):
        s = self.search.text().strip()
        rows = [r for r in core.person_summary(self.db) if not s or s in r[1] or s in r[2]]
        self.t.fill([r[1:] for r in rows], ids=[r[0] for r in rows], money_cols=(2, 3, 4, 5, 6))

    @staticmethod
    def edit_person(page, pid):
        db = page.db
        p = db.one("SELECT * FROM persons WHERE id=?", (pid,)) if pid else None
        g = lambda k: (p[k] or "") if p else ""
        kind = QComboBox()
        for t, k in (("مشتری", "customer"), ("تأمین‌کننده", "supplier"), ("هر دو", "both")):
            kind.addItem(t, k)
        if p:
            kind.setCurrentIndex(kind.findData(p["kind"]))
        f = {k: QLineEdit(g(k)) for k in ("name", "phone", "national_id", "economic_code", "postal_code", "address")}
        d = FormDialog(page, "شخص", [("name", "نام / نام شرکت *", f["name"]), ("kind", "نوع", kind), ("phone", "تلفن", f["phone"]),
                                      ("national_id", "کد/شناسه ملی", f["national_id"]), ("economic_code", "کد اقتصادی", f["economic_code"]),
                                      ("postal_code", "کد پستی", f["postal_code"]), ("address", "نشانی", f["address"])])
        if not d.exec():
            return
        if not f["name"].text().strip():
            err(page, "نام الزامی است."); return
        vals = [f[k].text().strip() for k in ("name", "phone", "national_id", "economic_code", "postal_code", "address")] + [kind.currentData()]
        with db.tx() as c:
            if p:
                c.execute("UPDATE persons SET name=?,phone=?,national_id=?,economic_code=?,postal_code=?,address=?,kind=? WHERE id=?", vals + [pid])
            else:
                c.execute("INSERT INTO persons(name,phone,national_id,economic_code,postal_code,address,kind) VALUES(?,?,?,?,?,?,?)", vals)

    def statement(self, *_):
        pid = self.t.current_id()
        if not pid:
            return
        self.app.go("reports"); self.app.pages["reports"].show_person(pid)


# ===================================================================== بانک و صندوق
class BankPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("بانک و صندوق", "حساب‌های بانکی، دریافت و پرداخت، هزینه‌ها و انتقال وجه"))
        g = QHBoxLayout(); self.c_cash, self.c_bank = card("صندوق", icon="💵"), card("جمع بانک‌ها", icon="🏦")
        g.addWidget(self.c_cash); g.addWidget(self.c_bank); self.lay.addLayout(g)
        self.lay.addLayout(row(btn("➕ حساب بانکی جدید", "primary", self.new_bank), btn("⬇️ دریافت از شخص", "success", lambda: self.op("receive")),
                               btn("⬆️ پرداخت به شخص", slot=lambda: self.op("pay")), btn("🧾 پرداخت هزینه", slot=lambda: self.op("expense")),
                               btn("💰 درآمد متفرقه", slot=lambda: self.op("income")), btn("🔁 انتقال وجه", slot=self.transfer)))
        self.t = Table(["بانک", "شعبه", "شماره حساب", "شبا", "کارت", "موجودی"], stretch=3)
        self.lay.addWidget(self.t, 1)

    def refresh(self):
        cur = self.db.get("currency")
        self.c_cash.value_label.setText(f"{core.fmt(core.account_balance(self.db, '1101'))} {cur}")
        self.c_bank.value_label.setText(f"{core.fmt(core.account_balance(self.db, '1102'))} {cur}")
        rows = self.db.q("""SELECT b.*, (SELECT COALESCE(SUM(debit-credit),0) FROM voucher_lines WHERE account_id=b.account_id) bal
                            FROM bank_accounts b WHERE active=1""")
        self.t.fill([(r["bank"], r["branch"], r["number"], r["sheba"], r["card"], r["bal"]) for r in rows], ids=[r["id"] for r in rows], money_cols=(5,))

    def new_bank(self):
        f = {k: QLineEdit() for k in ("bank", "branch", "number", "sheba", "card")}
        op = MoneyEdit()
        d = FormDialog(self, "حساب بانکی", [("bank", "نام بانک *", f["bank"]), ("branch", "شعبه", f["branch"]), ("number", "شماره حساب *", f["number"]),
                                             ("sheba", "شبا", f["sheba"]), ("card", "شماره کارت", f["card"]), ("op", "موجودی اول دوره", op)])
        if d.exec():
            if not f["bank"].text().strip() or not f["number"].text().strip():
                err(self, "نام بانک و شماره حساب الزامی است."); return
            core.create_bank_account(self.db, *[f[k].text().strip() for k in ("bank", "branch", "number", "sheba", "card")], op.value(), self.user)
            self.app.refresh_all()

    def op(self, kind):
        titles = {"receive": "دریافت وجه از شخص", "pay": "پرداخت وجه به شخص", "expense": "پرداخت هزینه", "income": "درآمد متفرقه"}
        person = SearchCombo(self.persons_items())
        target = QComboBox()
        for t, dta in self.target_items():
            target.addItem(t, dta)
        amount, date, desc = MoneyEdit(), DateEdit(), QLineEdit()
        exp = QComboBox()
        for a in self.db.q("SELECT code,name FROM accounts WHERE type='expense' ORDER BY code"):
            exp.addItem(a["name"], a["code"])
        fields = []
        if kind in ("receive", "pay"):
            fields.append(("person", "شخص", person))
        if kind == "expense":
            fields.append(("exp", "نوع هزینه", exp))
        fields += [("target", "از/به", target), ("amount", "مبلغ", amount), ("date", "تاریخ", date), ("desc", "شرح", desc)]
        d = FormDialog(self, titles[kind], fields)
        if d.exec():
            try:
                core.cash_operation(self.db, kind, amount.value(), target.currentData(), date.value(),
                                    desc.text() or titles[kind], self.user, person.value(), exp.currentData())
                self.app.refresh_all(); info(self, "ثبت شد.")
            except Exception as e:
                err(self, e)

    def transfer(self):
        a, b = QComboBox(), QComboBox()
        for t, dta in self.target_items():
            a.addItem(t, dta); b.addItem(t, dta)
        amount, date = MoneyEdit(), DateEdit()
        d = FormDialog(self, "انتقال وجه", [("a", "از", a), ("b", "به", b), ("amount", "مبلغ", amount), ("date", "تاریخ", date)])
        if d.exec():
            try:
                if a.currentData() == b.currentData():
                    raise ValueError("مبدأ و مقصد یکی است.")
                core.transfer(self.db, a.currentData(), b.currentData(), amount.value(), date.value(), f"انتقال از {a.currentText()} به {b.currentText()}", self.user)
                self.app.refresh_all()
            except Exception as e:
                err(self, e)


# ===================================================================== چک‌یار
class ChequePage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("چک‌یار", "مدیریت چک‌های دریافتی و پرداختی، سررسید، وصول، برگشت و خرج چک"))
        g = QHBoxLayout()
        self.c_in, self.c_out, self.c_due = card("چک‌های دریافتی در جریان", icon="📥"), card("چک‌های پرداختی در جریان", icon="📤"), card("سررسید امروز و معوق", icon="⏰")
        for c in (self.c_in, self.c_out, self.c_due):
            g.addWidget(c)
        self.lay.addLayout(g)
        self.f_kind, self.f_status = QComboBox(), QComboBox()
        for t, k in (("همه", None), ("دریافتی", "received"), ("پرداختی", "paid")):
            self.f_kind.addItem(t, k)
        self.f_status.addItem("همه وضعیت‌ها", None)
        for k, t in core.CHEQUE_STATUS.items():
            self.f_status.addItem(t, k)
        self.f_status.setCurrentIndex(1)
        self.f_kind.currentIndexChanged.connect(self.refresh); self.f_status.currentIndexChanged.connect(self.refresh)
        self.lay.addLayout(row(btn("📥 ثبت چک دریافتی", "primary", lambda: self.add("received")), btn("📤 ثبت چک پرداختی", "primary", lambda: self.add("paid")),
                               "   فیلتر:", self.f_kind, self.f_status))
        self.lay.addLayout(row(btn("✅ وصول / پاس شد", "success", lambda: self.status("cleared")), btn("❌ برگشت خورد", "danger", lambda: self.status("bounced")),
                               btn("↩️ عودت", slot=lambda: self.status("returned")), btn("🔄 خرج چک (انتقال به شخص دیگر)", slot=lambda: self.status("spent")),
                               btn("🕘 سابقه چک", slot=self.history), btn("📤 خروجی اکسل", slot=lambda: self.t.export_csv(self, "cheques"))))
        self.t = Table(["سررسید", "نوع", "شماره چک", "شناسه صیادی", "بانک", "شخص", "مبلغ", "وضعیت", "روز مانده", "توضیحات"], stretch=9)
        self.lay.addWidget(self.t, 1)

    def refresh(self, *_):
        t = core.today()
        self.c_in.value_label.setText(core.fmt(self.db.scalar("SELECT COALESCE(SUM(amount),0) FROM cheques WHERE kind='received' AND status='pending'")))
        self.c_out.value_label.setText(core.fmt(self.db.scalar("SELECT COALESCE(SUM(amount),0) FROM cheques WHERE kind='paid' AND status='pending'")))
        self.c_due.value_label.setText(str(self.db.scalar("SELECT count(*) FROM cheques WHERE status='pending' AND due_date<=?", (t,))))
        sql, p = "SELECT c.*, p.name pname FROM cheques c LEFT JOIN persons p ON p.id=c.person_id WHERE 1=1", []
        if self.f_kind.currentData():
            sql += " AND c.kind=?"; p.append(self.f_kind.currentData())
        if self.f_status.currentData():
            sql += " AND c.status=?"; p.append(self.f_status.currentData())
        rows = self.db.q(sql + " ORDER BY c.due_date", p)
        import jdatetime
        def days(d):
            try:
                y, m, dd = map(int, d.split("/"))
                return (jdatetime.date(y, m, dd) - jdatetime.date.today()).days
            except Exception:
                return ""
        cols = []
        for r in rows:
            dl = days(r["due_date"])
            cols.append(None if r["status"] != "pending" else ("#3b1424" if dl != "" and dl < 0 else "#3a2a10" if dl != "" and dl <= 3 else None))
        self.t.fill([(r["due_date"], "دریافتی" if r["kind"] == "received" else "پرداختی", r["number"], r["sayad"], r["bank_name"], r["pname"],
                      r["amount"], core.CHEQUE_STATUS[r["status"]], days(r["due_date"]) if r["status"] == "pending" else "", r["note"])
                     for r in rows], ids=[r["id"] for r in rows], money_cols=(6,), colors=cols)

    def add(self, kind):
        person = SearchCombo(self.persons_items())
        number, sayad, bank_name, note = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        amount, issue, due = MoneyEdit(), DateEdit(), DateEdit(core.jdate_after(30))
        fields = [("person", "از شخص" if kind == "received" else "در وجه", person), ("number", "شماره چک *", number),
                  ("sayad", "شناسه صیادی (۱۶ رقمی)", sayad), ("amount", "مبلغ *", amount), ("issue", "تاریخ ثبت", issue), ("due", "تاریخ سررسید *", due)]
        bank = QComboBox()
        if kind == "received":
            fields.insert(3, ("bank_name", "بانک صادرکننده", bank_name))
        else:
            for t, d in self.bank_items():
                bank.addItem(t, d)
            fields.insert(3, ("bank", "از حساب بانکی", bank))
        fields.append(("note", "توضیحات", note))
        d = FormDialog(self, "چک دریافتی" if kind == "received" else "چک پرداختی", fields)
        if d.exec():
            try:
                bname = bank_name.text() if kind == "received" else bank.currentText().replace("🏦 ", "")
                core.add_cheque(self.db, kind, number.text().strip(), sayad.text().strip(), bname, amount.value(), issue.value(), due.value(),
                                person.value(), bank.currentData() if kind == "paid" else None, note.text(), self.user)
                self.app.refresh_all()
            except Exception as e:
                err(self, e)

    def status(self, st):
        cid = self.t.current_id()
        if not cid:
            err(self, "یک چک را انتخاب کنید."); return
        ch = self.db.one("SELECT * FROM cheques WHERE id=?", (cid,))
        date = DateEdit()
        fields, bank, spent = [("date", "تاریخ", date)], QComboBox(), SearchCombo(self.persons_items())
        if st == "cleared" and ch["kind"] == "received":
            for t, d in self.bank_items():
                bank.addItem(t, d)
            fields.append(("bank", "واریز به حساب", bank))
        if st == "spent":
            if ch["kind"] != "received":
                err(self, "فقط چک دریافتی قابل خرج کردن است."); return
            fields.append(("spent", "تحویل به", spent))
        d = FormDialog(self, f"چک {ch['number']} ← {core.CHEQUE_STATUS[st]}", fields)
        if d.exec():
            try:
                core.change_cheque(self.db, cid, st, date.value(), self.user, bank.currentData(), spent.value())
                self.app.refresh_all()
            except Exception as e:
                err(self, e)

    def history(self):
        cid = self.t.current_id()
        if not cid:
            return
        rows = self.db.q("SELECT h.*, v.number vn FROM cheque_history h LEFT JOIN vouchers v ON v.id=h.voucher_id WHERE cheque_id=? ORDER BY h.id", (cid,))
        info(self, "\n".join(f"{r['date']}  —  {core.CHEQUE_STATUS[r['status']]}  —  سند {r['vn']}  —  {r['user']}" for r in rows))


# ===================================================================== اسناد حسابداری
class VouchersPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("اسناد حسابداری", "اسناد خودکار (فاکتور، چک، بانک) و اسناد دستی دوطرفه"))
        self.search = QLineEdit(); self.search.setPlaceholderText("جستجو در شرح یا شماره سند...")
        self.search.textChanged.connect(self.refresh)
        self.lay.addLayout(row(self.search, btn("➕ سند دستی جدید", "primary", self.new), btn("⛔ ابطال سند دستی", "danger", self.void),
                               btn("📤 خروجی اکسل", slot=lambda: self.t.export_csv(self, "vouchers"))))
        sp = QSplitter(Qt.Vertical)
        self.t = Table(["شماره", "تاریخ", "شرح", "نوع", "مبلغ", "وضعیت", "کاربر"], stretch=2)
        self.t.itemSelectionChanged.connect(self.show_lines)
        self.l = Table(["کد", "حساب", "شخص", "شرح", "بدهکار", "بستانکار"], stretch=3)
        sp.addWidget(self.t); sp.addWidget(self.l); sp.setSizes([400, 220])
        self.lay.addWidget(sp, 1)

    def refresh(self, *_):
        s = f"%{self.search.text().strip()}%"
        rows = self.db.q("""SELECT v.*, (SELECT SUM(debit) FROM voucher_lines WHERE voucher_id=v.id) amt FROM vouchers v
                            WHERE v.description LIKE ? OR CAST(v.number AS TEXT) LIKE ? ORDER BY v.number DESC LIMIT 2000""", (s, s))
        self.t.fill([(r["number"], r["date"], r["description"], "دستی" if r["kind"] == "manual" else "خودکار", r["amt"],
                      "معتبر" if r["status"] == "ok" else "باطل", r["created_by"]) for r in rows], ids=[r["id"] for r in rows], money_cols=(4,))
        self.l.setRowCount(0)

    def show_lines(self):
        vid = self.t.current_id()
        if not vid:
            return
        rows = self.db.q("""SELECT a.code,a.name,p.name pn,l.description,l.debit,l.credit FROM voucher_lines l JOIN accounts a ON a.id=l.account_id
                            LEFT JOIN persons p ON p.id=l.person_id WHERE voucher_id=?""", (vid,))
        self.l.fill([(r["code"], r["name"], r["pn"], r["description"], r["debit"], r["credit"]) for r in rows], money_cols=(4, 5))

    def new(self):
        d = QDialog(self); d.setWindowTitle("سند حسابداری دستی"); d.resize(950, 520)
        v = QVBoxLayout(d)
        date, desc = DateEdit(), QLineEdit(); desc.setPlaceholderText("شرح سند")
        v.addLayout(row("تاریخ:", date, "شرح:", desc, stretch=False))
        accs = [(f"{a['code']} - {a['name']}", a["id"]) for a in self.db.q("SELECT * FROM accounts ORDER BY code")]
        pers = [("—", None)] + self.persons_items()
        t = QTableWidget(0, 5); t.setHorizontalHeaderLabels(["حساب", "شخص (تفصیلی)", "بدهکار", "بستانکار", "شرح ردیف"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); t.verticalHeader().setDefaultSectionSize(40)
        bal = QLabel()

        def upd():
            dsum = sum(t.cellWidget(r, 2).value() for r in range(t.rowCount()))
            csum = sum(t.cellWidget(r, 3).value() for r in range(t.rowCount()))
            ok = dsum == csum and dsum > 0
            bal.setText(f"<b style='color:{'#86efac' if ok else '#fb7185'}'>بدهکار: {core.fmt(dsum)}  |  بستانکار: {core.fmt(csum)}  |  "
                        f"{'تراز ✓' if ok else 'اختلاف: ' + core.fmt(dsum - csum)}</b>")

        def add():
            r = t.rowCount(); t.insertRow(r)
            t.setCellWidget(r, 0, SearchCombo(accs)); t.setCellWidget(r, 1, SearchCombo(pers))
            for c in (2, 3):
                m = MoneyEdit(); m.changed.connect(upd); t.setCellWidget(r, c, m)
            t.setCellWidget(r, 4, QLineEdit())
        add(); add()
        v.addWidget(t, 1)
        v.addLayout(row(btn("+ ردیف", slot=add), btn("- حذف ردیف", slot=lambda: (t.removeRow(t.currentRow()), upd())), bal))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText("ثبت سند")
        bb.rejected.connect(d.reject); v.addWidget(bb)

        def ok():
            try:
                lines = []
                for r in range(t.rowCount()):
                    acc = t.cellWidget(r, 0).value()
                    if acc is None:
                        continue
                    lines.append({"acc": acc, "person": t.cellWidget(r, 1).value(), "debit": t.cellWidget(r, 2).value(),
                                  "credit": t.cellWidget(r, 3).value(), "desc": t.cellWidget(r, 4).text() or desc.text()})
                core.manual_voucher(self.db, date.value(), desc.text() or "سند دستی", lines, self.user)
                d.accept(); self.app.refresh_all()
            except Exception as e:
                err(d, e)
        bb.accepted.connect(ok); upd()
        d.exec()

    def void(self):
        vid = self.t.current_id()
        if vid and self.app.can("void") and ask(self, "سند دستی باطل شود؟ (سند معکوس صادر می‌شود)"):
            try:
                core.void_voucher(self.db, vid, self.user); self.app.refresh_all()
            except Exception as e:
                err(self, e)


# ===================================================================== گزارش‌ها
class ReportsPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("گزارش‌ها", "تراز آزمایشی، دفتر حساب، گردش اشخاص، سود و زیان"))
        self.tabs = QTabWidget(); self.lay.addWidget(self.tabs, 1)
        # تراز
        w = QWidget(); v = QVBoxLayout(w)
        self.tb = Table(["کد", "حساب", "گردش بدهکار", "گردش بستانکار", "مانده بدهکار", "مانده بستانکار"], stretch=1)
        self.tb_sum = QLabel()
        v.addLayout(row(btn("📤 خروجی اکسل", slot=lambda: self.tb.export_csv(self, "trial_balance")), self.tb_sum)); v.addWidget(self.tb)
        self.tabs.addTab(w, "⚖️ تراز آزمایشی")
        # دفتر حساب
        w = QWidget(); v = QVBoxLayout(w)
        self.acc = SearchCombo(placeholder="حساب"); self.acc.setMinimumWidth(280)
        self.per = SearchCombo(placeholder="شخص (اختیاری)"); self.per.setMinimumWidth(240)
        v.addLayout(row("حساب:", self.acc, "شخص:", self.per, btn("نمایش", "primary", self.show_ledger),
                        btn("📤 خروجی اکسل", slot=lambda: self.lg.export_csv(self, "ledger"))))
        self.lg = Table(["تاریخ", "سند", "حساب", "شخص", "شرح", "بدهکار", "بستانکار", "مانده"], stretch=4)
        v.addWidget(self.lg); self.tabs.addTab(w, "📒 دفتر حساب / گردش شخص")
        # سود و زیان
        w = QWidget(); v = QVBoxLayout(w)
        self.pl = QLabel(); self.pl.setTextFormat(Qt.RichText); self.pl.setAlignment(Qt.AlignTop | Qt.AlignRight)
        v.addWidget(self.pl); self.tabs.addTab(w, "💹 سود و زیان")

    def refresh(self):
        rows = core.trial_balance(self.db)
        rows = [r for r in rows if r["d"] or r["c"]]
        self.tb.fill([(r["code"], r["name"], r["d"], r["c"], max(r["d"] - r["c"], 0), max(r["c"] - r["d"], 0)) for r in rows], money_cols=(2, 3, 4, 5))
        td, tc = sum(r["d"] for r in rows), sum(r["c"] for r in rows)
        self.tb_sum.setText(f"<b>جمع بدهکار: {core.fmt(td)}   |   جمع بستانکار: {core.fmt(tc)}   {'✅ تراز است' if td == tc else '⚠️ تراز نیست'}</b>")
        self.acc.set_items([("همه حساب‌ها", None)] + [(f"{a['code']} - {a['name']}", a["id"]) for a in self.db.q("SELECT * FROM accounts ORDER BY code")])
        self.per.set_items([("همه", None)] + self.persons_items())
        b = lambda p: core.account_balance(self.db, p)
        sales, ret, other = -b("4101"), b("4102"), -b("4103")
        cogs = b("5101")
        exps = [(a["name"], core.account_balance(self.db, a["code"])) for a in self.db.q("SELECT * FROM accounts WHERE type='expense' AND code!='5101' AND parent_id IS NULL")]
        gross = sales - ret - cogs
        net = gross + other - sum(x for _, x in exps)
        cur = self.db.get("currency")
        L = lambda t, v, bold=False: f"<tr><td style='padding:6px 14px'>{'<b>' if bold else ''}{t}</td><td style='padding:6px 14px' align='left'>{'<b>' if bold else ''}{core.fmt(v)}</td></tr>"
        self.pl.setText(f"<table style='font-size:15px'>{L('فروش', sales)}{L('برگشت از فروش', -ret)}{L('بهای تمام‌شده کالای فروش‌رفته', -cogs)}"
                        f"{L('سود ناخالص', gross, True)}{L('درآمدهای متفرقه', other)}" + "".join(L(n, -v) for n, v in exps) +
                        f"<tr><td colspan=2><hr></td></tr>{L('سود (زیان) خالص ' + cur, net, True)}</table>")

    def show_ledger(self):
        rows = core.ledger(self.db, self.acc.value(), self.per.value())
        self.lg.fill(rows, money_cols=(5, 6, 7))

    def show_person(self, pid):
        self.tabs.setCurrentIndex(1); self.refresh()
        self.acc.setCurrentIndex(0); self.per.select(pid); self.show_ledger()


# ===================================================================== پنل مدیریت
class AdminPage(Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.addWidget(header("پنل مدیریت", "اطلاعات فروشگاه، سربرگ و لوگو، کاربران، ربات بله، بک‌آپ و لایسنس"))
        tabs = QTabWidget(); self.lay.addWidget(tabs, 1)

        # ---- فروشگاه
        w = QWidget(); h = QHBoxLayout(w); f = QFormLayout(); h.addLayout(f, 3)
        self.s = {k: QLineEdit() for k in ("company_name", "company_phone", "company_address", "company_economic",
                                          "company_national", "company_postal", "invoice_footer", "default_vat", "currency")}
        labels = {"company_name": "نام فروشگاه/شرکت", "company_phone": "تلفن", "company_address": "نشانی", "company_economic": "کد اقتصادی",
                  "company_national": "شناسه ملی", "company_postal": "کد پستی", "invoice_footer": "متن پایین فاکتور",
                  "default_vat": "نرخ پیش‌فرض مالیات ٪", "currency": "واحد پول"}
        for k, wdg in self.s.items():
            f.addRow(labels[k] + ":", wdg)
        self.neg = QCheckBox("اجازه فروش بیش از موجودی انبار"); f.addRow("", self.neg)
        f.addRow(btn("💾 ذخیره تنظیمات", "primary", self.save_settings))
        v = QVBoxLayout(); h.addLayout(v, 2)
        self.logo, self.stamp = QLabel(), QLabel()
        for lb in (self.logo, self.stamp):
            lb.setFixedSize(220, 150); lb.setAlignment(Qt.AlignCenter)
            lb.setStyleSheet("border:2px dashed #3b3d6b;border-radius:14px;background:#121327")
        v.addWidget(QLabel("<b>لوگوی فروشگاه (سربرگ فاکتور)</b>")); v.addWidget(self.logo)
        v.addLayout(row(btn("انتخاب لوگو", slot=lambda: self.pick_img("logo")), btn("حذف", "danger", lambda: self.clear_img("logo"))))
        v.addWidget(QLabel("<b>مهر و امضا</b>")); v.addWidget(self.stamp)
        v.addLayout(row(btn("انتخاب مهر", slot=lambda: self.pick_img("stamp")), btn("حذف", "danger", lambda: self.clear_img("stamp"))))
        v.addStretch()
        tabs.addTab(w, "🏪 فروشگاه و سربرگ")

        # ---- کاربران
        w = QWidget(); v = QVBoxLayout(w)
        v.addLayout(row(btn("➕ کاربر جدید", "primary", self.new_user), btn("🔑 تغییر رمز", slot=self.reset_pw),
                        btn("🔒 فعال/غیرفعال", "danger", self.toggle_user)))
        self.tu = Table(["نام کاربری", "نام", "نقش", "وضعیت", "تاریخ ایجاد"], stretch=1); v.addWidget(self.tu)
        tabs.addTab(w, "👥 کاربران")

        # ---- ربات بله
        w = QWidget(); f = QFormLayout(w)
        self.b_en = QCheckBox("ربات بک‌آپ فعال باشد")
        self.b_tok = QLineEdit(); self.b_tok.setEchoMode(QLineEdit.Password); self.b_tok.setPlaceholderText("توکن از @BotFather در بله")
        self.b_chat = QLineEdit(); self.b_chat.setPlaceholderText("شناسه‌های چت مجاز، جدا با کاما (با /start در ربات بگیرید)")
        self.b_hour = QSpinBox(); self.b_hour.setRange(0, 23)
        self.b_stat = QLabel()
        f.addRow("", self.b_en); f.addRow("توکن ربات:", self.b_tok); f.addRow("چت‌های مجاز:", self.b_chat)
        f.addRow("ساعت بک‌آپ خودکار روزانه:", self.b_hour)
        f.addRow(row(btn("💾 ذخیره", "primary", self.save_bale), btn("📨 تست پیام", slot=self.test_bale),
                     btn("🗄 ارسال بک‌آپ همین حالا", "success", self.bale_now)))
        f.addRow("وضعیت:", self.b_stat)
        f.addRow(QLabel("<span style='color:#9294b5'>دستورات ربات: /start (نمایش شناسه چت) — /backup (بک‌آپ فوری) — /status (خلاصه فروش و موجودی)<br>"
                        "بک‌آپ‌ها با «رمز بک‌آپ» رمزنگاری می‌شوند؛ حتی اگر فایل در بله دست کسی بیفتد قابل باز شدن نیست.</span>"))
        tabs.addTab(w, "🤖 ربات بله")

        # ---- بک‌آپ
        w = QWidget(); f = QFormLayout(w)
        self.bk_pw = QLineEdit(); self.bk_pw.setEchoMode(QLineEdit.Password); self.bk_pw.setPlaceholderText("حداقل ۸ کاراکتر — حتماً جایی امن یادداشت کنید")
        f.addRow("رمز بک‌آپ:", self.bk_pw)
        f.addRow(row(btn("💾 ذخیره رمز", "primary", self.save_bkpw), btn("🗄 تهیه بک‌آپ روی فایل", "success", self.backup_file),
                     btn("♻️ بازیابی از بک‌آپ", "danger", self.restore)))
        f.addRow(QLabel("<span style='color:#9294b5'>بک‌آپ‌های خودکار در پوشه برنامه هم نگهداری می‌شوند (۳۰ نسخه آخر).<br>"
                        "برای انتقال به کامپیوتر جدید: روی سیستم جدید فعال‌سازی کنید، سپس از همین‌جا بک‌آپ را بازیابی کنید.</span>"))
        tabs.addTab(w, "🗄 بک‌آپ و بازیابی")

        # ---- لایسنس و لاگ
        w = QWidget(); v = QVBoxLayout(w)
        self.lic = QLabel(); self.lic.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.lic)
        v.addWidget(QLabel("<b style='color:#c4b5fd'>گزارش فعالیت کاربران</b>"))
        self.tl = Table(["زمان", "کاربر", "عملیات", "جزئیات"], stretch=3); v.addWidget(self.tl, 1)
        tabs.addTab(w, "🔐 لایسنس و گزارش امنیتی")

    def refresh(self):
        for k, w in self.s.items():
            w.setText(self.db.get(k))
        self.neg.setChecked(self.db.get("allow_negative_stock") == "1")
        for key, lb in (("logo", self.logo), ("stamp", self.stamp)):
            b = self.db.get(key + "_b64")
            if b:
                pm = QPixmap(); pm.loadFromData(base64.b64decode(b))
                lb.setPixmap(pm.scaled(200, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                lb.setText("بدون تصویر")
        rows = self.db.q("SELECT * FROM users ORDER BY id")
        self.tu.fill([(r["username"], r["fullname"], core.ROLES.get(r["role"]), "فعال" if r["active"] else "غیرفعال", r["created"]) for r in rows], ids=[r["id"] for r in rows])
        self.b_en.setChecked(self.db.get("bale_enabled") == "1"); self.b_tok.setText(self.db.get("bale_token"))
        self.b_chat.setText(self.db.get("bale_chats")); self.b_hour.setValue(int(self.db.get("bale_hour") or 23))
        bot = self.app.bot
        self.b_stat.setText(("🟢 فعال" if self.db.get("bale_enabled") == "1" else "⚪ غیرفعال") +
                            (f"  — آخرین بک‌آپ خودکار: {self.db.get('bale_last_auto')}" if self.db.get("bale_last_auto") else "") +
                            (f"  — خطا: {bot.last_error}" if bot and bot.last_error else ""))
        self.bk_pw.setText(self.db.get("backup_password"))
        lic = self.app.license
        self.lic.setText(f"<div style='font-size:14px;line-height:170%'>🔐 <b>وضعیت لایسنس:</b> فعال<br>مشتری: <b>{lic.get('cust')}</b><br>"
                         f"تاریخ صدور: {lic.get('issued')}<br>انقضا: {lic.get('exp') or 'دائمی'}<br>حداکثر کاربر: {lic.get('max_users')}<br>"
                         f"کد سخت‌افزار این سیستم: <span dir='ltr'>{security.request_code()}</span><br>"
                         f"رمزنگاری دیتابیس: AES-256-GCM (قفل به همین کامپیوتر)</div>")
        logs = self.db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 500")
        self.tl.fill([(r["ts"], r["user"], r["action"], r["detail"]) for r in logs])

    def save_settings(self):
        d = {k: w.text().strip() for k, w in self.s.items()}
        d["allow_negative_stock"] = "1" if self.neg.isChecked() else "0"
        self.db.set_many(d); self.db.log(self.user, "تغییر تنظیمات"); self.app.refresh_all(); info(self, "ذخیره شد.")

    def pick_img(self, key):
        p, _ = QFileDialog.getOpenFileName(self, "انتخاب تصویر", "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if not p:
            return
        pm = QPixmap(p)
        if pm.isNull():
            err(self, "تصویر قابل خواندن نیست."); return
        if pm.width() > 600:
            pm = pm.scaledToWidth(600, Qt.SmoothTransformation)
        from PySide6.QtCore import QBuffer, QByteArray
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QBuffer.WriteOnly); pm.save(buf, "PNG")
        self.db.set_many({key + "_b64": base64.b64encode(bytes(ba)).decode()}); self.refresh()

    def clear_img(self, key):
        self.db.set_many({key + "_b64": ""}); self.refresh()

    def new_user(self):
        u, n, p = QLineEdit(), QLineEdit(), QLineEdit(); p.setEchoMode(QLineEdit.Password)
        role = QComboBox()
        for k, t in core.ROLES.items():
            role.addItem(t, k)
        d = FormDialog(self, "کاربر جدید", [("u", "نام کاربری", u), ("n", "نام و نام خانوادگی", n), ("p", "رمز عبور", p), ("r", "نقش", role)])
        if d.exec():
            try:
                core.create_user(self.db, u.text(), p.text(), role.currentData(), n.text(), self.app.license.get("max_users"))
                self.db.log(self.user, "ایجاد کاربر", u.text()); self.refresh()
            except Exception as e:
                err(self, "این نام کاربری وجود دارد." if "UNIQUE" in str(e) else e)

    def reset_pw(self):
        uid = self.tu.current_id()
        if not uid:
            return
        p, ok = QInputDialog.getText(self, "تغییر رمز", "رمز جدید:", QLineEdit.Password)
        if ok:
            try:
                core.set_password(self.db, uid, p); self.db.log(self.user, "تغییر رمز کاربر", str(uid)); info(self, "رمز تغییر کرد.")
            except Exception as e:
                err(self, e)

    def toggle_user(self):
        uid = self.tu.current_id()
        if not uid or uid == self.app.user["id"]:
            err(self, "نمی‌توانید حساب خودتان را غیرفعال کنید."); return
        with self.db.tx() as c:
            c.execute("UPDATE users SET active=1-active WHERE id=?", (uid,))
        self.db.log(self.user, "تغییر وضعیت کاربر", str(uid)); self.refresh()

    def save_bale(self):
        self.db.set_many({"bale_enabled": "1" if self.b_en.isChecked() else "0", "bale_token": self.b_tok.text().strip(),
                          "bale_chats": self.b_chat.text().strip(), "bale_hour": self.b_hour.value()})
        self.db.log(self.user, "تنظیم ربات بله"); self.app.bot.start(); self.refresh(); info(self, "ذخیره شد.")

    def test_bale(self):
        import bale_bot
        try:
            for ch in [c.strip() for c in self.b_chat.text().split(",") if c.strip()]:
                bale_bot.send_text(self.b_tok.text().strip(), ch, f"✅ اتصال ربات بک‌آپ آیریس حساب ({self.db.get('company_name')}) برقرار است.")
            info(self, "پیام تست ارسال شد.")
        except Exception as e:
            err(self, f"ارسال ناموفق: {e}")

    def bale_now(self):
        if not self.db.get("backup_password"):
            err(self, "ابتدا در تب «بک‌آپ و بازیابی» رمز بک‌آپ را تعیین کنید."); return
        try:
            self.app.bot.backup_to_all("دستی از پنل"); self.db.log(self.user, "ارسال بک‌آپ به بله"); info(self, "بک‌آپ به بله ارسال شد.")
        except Exception as e:
            err(self, e)

    def save_bkpw(self):
        if len(self.bk_pw.text()) < 8:
            err(self, "رمز بک‌آپ باید حداقل ۸ کاراکتر باشد."); return
        self.db.set_many({"backup_password": self.bk_pw.text()}); self.db.log(self.user, "تغییر رمز بک‌آپ"); info(self, "ذخیره شد.")

    def backup_file(self):
        try:
            src = self.app.make_backup()
        except Exception as e:
            err(self, e); return
        p, _ = QFileDialog.getSaveFileName(self, "ذخیره بک‌آپ", os.path.basename(src), "Iris Backup (*.irisbak)")
        if p:
            import shutil; shutil.copy2(src, p); info(self, "بک‌آپ ذخیره شد.")

    def restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل بک‌آپ", "", "Iris Backup (*.irisbak)")
        if not p:
            return
        pw, ok = QInputDialog.getText(self, "رمز بک‌آپ", "رمز بک‌آپ این فایل:", QLineEdit.Password)
        if not ok or not ask(self, "همه اطلاعات فعلی با اطلاعات بک‌آپ جایگزین می‌شود. ادامه می‌دهید؟"):
            return
        try:
            self.app.make_backup(tag="before-restore")
        except Exception:
            pass
        try:
            raw = security.decrypt_backup(open(p, "rb").read(), pw)
            self.db.replace_with(raw); self.db.log(self.user, "بازیابی بک‌آپ", os.path.basename(p))
            info(self, "بازیابی انجام شد. برنامه بسته می‌شود؛ دوباره وارد شوید."); self.app.close_app()
        except Exception as e:
            err(self, e)
