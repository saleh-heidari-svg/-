# -*- coding: utf-8 -*-
"""آیریس حساب — سیستم یکپارچه حسابداری، فاکتور فروش، انبار، بانک، چک‌یار و اسناد حسابداری
توسعه فناوری هوشمند حسابان آیریس"""
import os, sys, glob, datetime

import security
security.anti_debug()

from PySide6.QtCore import Qt, QTimer, QLockFile
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QLinearGradient, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
                               QStackedWidget, QDialog, QLineEdit, QPlainTextEdit, QButtonGroup, QFrame, QMessageBox,
                               QFileDialog, QInputDialog)
import core
from widgets import load_fonts, stylesheet, btn, err, info, res_path
import pages
from bale_bot import BaleBackupBot

APP_TITLE = "آیریس حساب"
VERSION = "1.0.0"

PERMS = {  # صفحه/عملیات ← نقش‌های مجاز
    "dashboard": {"admin", "accountant", "seller"}, "sale": {"admin", "accountant", "seller"},
    "sale_return": {"admin", "accountant", "seller"}, "purchase": {"admin", "accountant"},
    "products": {"admin", "accountant", "seller"}, "persons": {"admin", "accountant", "seller"},
    "bank": {"admin", "accountant"}, "cheques": {"admin", "accountant"}, "vouchers": {"admin", "accountant"},
    "reports": {"admin", "accountant"}, "admin": {"admin"}, "void": {"admin", "accountant"},
}


# ------------------------------------------------------------------ دیالوگ‌های ورود
class DarkDialog(QDialog):
    def __init__(self, title, w=480):
        super().__init__()
        self.setWindowTitle(f"{APP_TITLE} - {title}")
        self.setMinimumWidth(w)
        self.v = QVBoxLayout(self); self.v.setContentsMargins(32, 28, 32, 28); self.v.setSpacing(12)
        logo = QLabel("◆ آیریس حساب"); logo.setStyleSheet("font-size:26px;font-weight:bold;color:#c4b5fd")
        logo.setAlignment(Qt.AlignCenter); self.v.addWidget(logo)
        t = QLabel(title); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("color:#9ea1c7;font-size:14px"); self.v.addWidget(t)


class ActivationDialog(DarkDialog):
    def __init__(self, reason):
        super().__init__("فعال‌سازی نرم‌افزار", 620)
        self.payload = None
        r = QLabel(f"⚠️ {reason}"); r.setStyleSheet("color:#fda4af"); r.setWordWrap(True); self.v.addWidget(r)
        self.v.addWidget(QLabel("۱) کد زیر را کپی کنید و برای پشتیبانی حسابان آیریس بفرستید:"))
        code = QLineEdit(security.request_code()); code.setReadOnly(True); code.setLayoutDirection(Qt.LeftToRight)
        code.setStyleSheet("font-size:15px;font-weight:bold;color:#fde68a;letter-spacing:1px")
        self.v.addWidget(code)
        self.v.addWidget(btn("📋 کپی کد درخواست", slot=lambda: (QApplication.clipboard().setText(code.text()), info(self, "کپی شد."))))
        self.v.addWidget(QLabel("۲) کد فعال‌سازی دریافتی را اینجا وارد کنید:"))
        self.lic = QPlainTextEdit(); self.lic.setFixedHeight(110); self.lic.setLayoutDirection(Qt.LeftToRight); self.v.addWidget(self.lic)
        self.v.addWidget(btn("🔓 فعال‌سازی", "primary", self.activate))
        sup = QLabel("پشتیبانی: توسعه فناوری هوشمند حسابان آیریس — یزد"); sup.setStyleSheet("color:#6b6e95"); sup.setAlignment(Qt.AlignCenter)
        self.v.addWidget(sup)

    def activate(self):
        ok, res = security.save_license(self.lic.toPlainText())
        if ok:
            self.payload = res; info(self, f"نرم‌افزار برای «{res.get('cust')}» فعال شد."); self.accept()
        else:
            err(self, res)


class FirstAdminDialog(DarkDialog):
    def __init__(self, db):
        super().__init__("ساخت حساب مدیر سیستم (اولین اجرا)")
        self.db = db
        self.u, self.n, self.p, self.p2 = QLineEdit("admin"), QLineEdit(), QLineEdit(), QLineEdit()
        self.p.setEchoMode(QLineEdit.Password); self.p2.setEchoMode(QLineEdit.Password)
        self.store = QLineEdit(); self.store.setPlaceholderText("نام فروشگاه")
        for ph, w in (("نام کاربری", self.u), ("نام و نام خانوادگی", self.n), ("رمز عبور (حداقل ۶ کاراکتر)", self.p), ("تکرار رمز", self.p2)):
            w.setPlaceholderText(ph); self.v.addWidget(w)
        self.v.addWidget(self.store)
        self.v.addWidget(btn("ساخت حساب و ادامه", "primary", self.go))

    def go(self):
        if self.p.text() != self.p2.text():
            err(self, "تکرار رمز مطابقت ندارد."); return
        try:
            core.create_user(self.db, self.u.text(), self.p.text(), "admin", self.n.text())
            if self.store.text().strip():
                self.db.set_many({"company_name": self.store.text().strip()})
            self.accept()
        except Exception as e:
            err(self, e)


class LoginDialog(DarkDialog):
    def __init__(self, db):
        super().__init__("ورود به سیستم", 420)
        self.db, self.user, self.fails = db, None, 0
        self.u, self.p = QLineEdit(), QLineEdit()
        self.u.setPlaceholderText("👤 نام کاربری"); self.p.setPlaceholderText("🔑 رمز عبور"); self.p.setEchoMode(QLineEdit.Password)
        self.p.returnPressed.connect(self.go)
        self.v.addWidget(self.u); self.v.addWidget(self.p)
        self.v.addWidget(btn("ورود", "primary", self.go))
        s = QLabel(self.db.get("company_name")); s.setAlignment(Qt.AlignCenter); s.setStyleSheet("color:#6b6e95"); self.v.addWidget(s)

    def go(self):
        u = core.login(self.db, self.u.text(), self.p.text())
        if u:
            self.user = u; self.db.log(u["username"], "ورود به سیستم"); self.accept(); return
        self.fails += 1
        self.db.log(self.u.text() or "?", "ورود ناموفق", f"تلاش {self.fails}")
        if self.fails >= 5:
            err(self, "۵ بار رمز اشتباه وارد شد. برنامه بسته می‌شود."); self.reject(); return
        err(self, "نام کاربری یا رمز عبور اشتباه است.")


# ------------------------------------------------------------------ پنجره اصلی
NAV = [("dashboard", "🏠  داشبورد"), ("sale", "🧾  فاکتور فروش"), ("sale_return", "↩️  برگشت از فروش"),
       ("purchase", "🛒  فاکتور خرید"), ("products", "📦  کالا و انبار"), ("persons", "👥  اشخاص"),
       ("bank", "🏦  بانک و صندوق"), ("cheques", "📑  چک‌یار"), ("vouchers", "📚  اسناد حسابداری"),
       ("reports", "📊  گزارش‌ها"), ("admin", "⚙️  پنل مدیریت")]


class MainWindow(QMainWindow):
    def __init__(self, db, user, license_payload, font_family):
        super().__init__()
        self.db, self.user, self.license, self.font_family = db, user, license_payload, font_family
        self.setWindowTitle(f"{APP_TITLE} {VERSION} — {db.get('company_name')} — کاربر: {user['fullname'] or user['username']}")
        self.resize(1400, 860)
        self.bot = BaleBackupBot(db, self.make_backup)
        root = QWidget(); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)

        side = QWidget(); side.setObjectName("sidebar"); side.setFixedWidth(240)
        sv = QVBoxLayout(side); sv.setContentsMargins(14, 22, 14, 16); sv.setSpacing(4)
        b = QLabel("◆ آیریس حساب"); b.setObjectName("brand"); sv.addWidget(b)
        self.store_lbl = QLabel(db.get("company_name")); self.store_lbl.setObjectName("brandsub"); sv.addWidget(self.store_lbl)
        sv.addSpacing(18)
        self.stack = QStackedWidget()
        self.pages, self.navbtn = {}, {}
        group = QButtonGroup(self); group.setExclusive(True)
        cls = {"dashboard": pages.DashboardPage, "products": pages.ProductsPage, "persons": pages.PersonsPage,
               "bank": pages.BankPage, "cheques": pages.ChequePage, "vouchers": pages.VouchersPage,
               "reports": pages.ReportsPage, "admin": pages.AdminPage}
        for key, title in NAV:
            if not self.can(key):
                continue
            p = pages.InvoicePage(self, key) if key in ("sale", "purchase", "sale_return") else cls[key](self)
            self.pages[key] = p; self.stack.addWidget(p)
            nb = QPushButton(title); nb.setObjectName("nav"); nb.setCheckable(True); nb.setCursor(Qt.PointingHandCursor)
            nb.clicked.connect(lambda _=False, k=key: self.go(k))
            group.addButton(nb); sv.addWidget(nb); self.navbtn[key] = nb
        sv.addStretch()
        u = QLabel(f"👤 {user['fullname'] or user['username']}  ·  {core.ROLES[user['role']]}"); u.setObjectName("brandsub"); sv.addWidget(u)
        sv.addWidget(btn("🔒 خروج", slot=self.close))
        foot = QLabel("حسابان آیریس · یزد"); foot.setObjectName("brandsub"); sv.addWidget(foot)
        h.addWidget(side); h.addWidget(self.stack, 1)
        self.go("dashboard")
        self.bot.start()
        self.timer = QTimer(self); self.timer.timeout.connect(self.periodic); self.timer.start(60 * 60 * 1000)
        QTimer.singleShot(3000, self.alert_due)

    def can(self, key):
        return self.user["role"] in PERMS.get(key, {"admin"})

    def go(self, key):
        if key not in self.pages:
            return
        self.navbtn[key].setChecked(True)
        self.stack.setCurrentWidget(self.pages[key])
        try:
            self.pages[key].refresh()
        except Exception as e:
            err(self, e)

    def refresh_all(self):
        self.store_lbl.setText(self.db.get("company_name"))
        cur = self.stack.currentWidget()
        if cur:
            cur.refresh()

    def make_backup(self, tag="auto"):
        pw = self.db.get("backup_password")
        if not pw:
            raise RuntimeError("رمز بک‌آپ تعیین نشده است (پنل مدیریت ← بک‌آپ و بازیابی).")
        d = os.path.join(security.data_dir(), "backups"); os.makedirs(d, exist_ok=True)
        name = f"IrisHesab-{core.today().replace('/', '-')}-{datetime.datetime.now():%H%M%S}-{tag}.irisbak"
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(security.encrypt_backup(self.db.raw_bytes(), pw))
        for old in sorted(glob.glob(os.path.join(d, "*.irisbak")))[:-30]:
            try:
                os.remove(old)
            except Exception:
                pass
        return path

    def periodic(self):
        ok, res = security.verify_license()
        if not ok:
            QMessageBox.critical(self, "لایسنس", res); self.close_app()

    def alert_due(self):
        n = self.db.scalar("SELECT count(*) FROM cheques WHERE status='pending' AND due_date<=?", (core.today(),))
        if n and self.can("cheques"):
            QMessageBox.information(self, "یادآوری چک", f"⏰ {n} چک سررسید امروز یا معوق دارید. به بخش چک‌یار مراجعه کنید.")

    def close_app(self):
        self.bot.stop(); QApplication.quit()

    def closeEvent(self, e):
        self.bot.stop()
        try:
            self.db.log(self.user["username"], "خروج از سیستم")
            if self.db.get("backup_password"):
                self.make_backup("exit")
        except Exception:
            pass
        e.accept()


def app_icon():
    pm = QPixmap(128, 128); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 128, 128); g.setColorAt(0, QColor("#a78bfa")); g.setColorAt(1, QColor("#4c1d95"))
    p.setBrush(g); p.setPen(Qt.NoPen); p.drawRoundedRect(4, 4, 120, 120, 28, 28)
    p.setPen(QColor("white")); f = QFont("Arial", 54, QFont.Bold); p.setFont(f); p.drawText(pm.rect(), Qt.AlignCenter, "IR")
    p.end()
    ico = res_path("icon.ico")
    return QIcon(ico) if os.path.exists(ico) else QIcon(pm)


def main():
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    fam = load_fonts()
    app.setStyleSheet(stylesheet(fam))
    app.setWindowIcon(app_icon())

    lock = QLockFile(os.path.join(security.data_dir(), "app.lock"))
    if not lock.tryLock(100):
        QMessageBox.warning(None, APP_TITLE, "برنامه از قبل باز است."); return

    try:
        ok, lic = security.verify_license()
    except Exception as e:
        QMessageBox.critical(None, APP_TITLE, str(e)); return
    if not ok:
        d = ActivationDialog(lic)
        if not d.exec():
            return
        lic = d.payload

    try:
        db = core.DB()
    except Exception:
        # دیتابیس با کلید این سیستم باز نمی‌شود (کپی از سیستم دیگر یا دستکاری) → فقط بازیابی از بک‌آپ
        QMessageBox.critical(None, APP_TITLE, "فایل اطلاعات روی این سیستم قابل باز شدن نیست (منتقل یا دستکاری شده).\n"
                                              "برای ادامه، فایل بک‌آپ و رمز آن را انتخاب کنید.")
        p, _ = QFileDialog.getOpenFileName(None, "فایل بک‌آپ", "", "Iris Backup (*.irisbak)")
        pw, okp = QInputDialog.getText(None, "رمز بک‌آپ", "رمز:", QLineEdit.Password)
        if not p or not okp:
            return
        try:
            raw = security.decrypt_backup(open(p, "rb").read(), pw)
            path = os.path.join(security.data_dir(), "iris.db.enc")
            for x in (path, path + ".prev"):
                if os.path.exists(x):
                    os.replace(x, x + f".broken-{datetime.datetime.now():%Y%m%d%H%M%S}")
            db = core.DB(); db.replace_with(raw)
        except Exception as e:
            QMessageBox.critical(None, APP_TITLE, str(e)); return

    if not db.scalar("SELECT count(*) FROM users"):
        if not FirstAdminDialog(db).exec():
            return
    ld = LoginDialog(db)
    if not ld.exec() or not ld.user:
        return
    w = MainWindow(db, ld.user, lic, fam)
    w.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
