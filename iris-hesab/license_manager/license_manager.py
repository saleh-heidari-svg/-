# -*- coding: utf-8 -*-
"""
پنل مدیریت لایسنس آیریس حساب (فقط برای شرکت حسابان آیریس — هرگز به مشتری داده نشود)

  python license_manager.py init     → ساخت جفت‌کلید (یک‌بار برای همیشه) و نوشتن app/pubkey.py
  python license_manager.py          → پنل گرافیکی صدور کد فعال‌سازی
"""
import os, sys, json, base64, csv, datetime
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
# در نسخه exe، کلید خصوصی و لاگ کنار خود exe هستند
KEYDIR = os.path.dirname(os.path.abspath(sys.argv[0])) if (getattr(sys, "frozen", False) or "__compiled__" in globals()) else HERE
PRIV = os.path.join(KEYDIR, "developer_private.key")
LOG = os.path.join(KEYDIR, "issued_licenses.csv")

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization


def b64e(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def init_keys(force=False):
    if os.path.exists(PRIV) and not force:
        print("کلید خصوصی از قبل وجود دارد:", PRIV)
    else:
        k = Ed25519PrivateKey.generate()
        open(PRIV, "wb").write(k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                               serialization.NoEncryption()))
        print("کلید خصوصی ساخته شد:", PRIV, "\n!!! از این فایل نسخه پشتیبان امن بگیرید؛ گم شود، دیگر نمی‌توانید لایسنس صادر کنید.")
    k = Ed25519PrivateKey.from_private_bytes(open(PRIV, "rb").read())
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    path = os.path.join(HERE, "..", "app", "pubkey.py")
    open(path, "w", encoding="utf-8").write(f'# ساخته‌شده توسط license_manager.py init\nPUBLIC_KEY_B64 = "{b64e(pub)}"\n')
    print("کلید عمومی در app/pubkey.py نوشته شد.")
    sp = os.path.join(HERE, "..", "app", "appsecret.py")
    if not os.path.exists(sp):
        import secrets
        open(sp, "w", encoding="utf-8").write(f'# ساخته‌شده توسط license_manager.py init — هرگز تغییر ندهید\nAPP_SECRET_HEX = "{secrets.token_hex(32)}"\n')
        print("راز برنامه در app/appsecret.py ساخته شد (از آن هم نسخه امن نگه دارید).")


def issue(request_code, customer, exp="", max_users=5, plan="full"):
    import security
    hw = security.parse_request_code(request_code)
    payload = {"v": 1, "cust": customer, "hw": hw, "issued": datetime.date.today().isoformat(),
               "exp": exp, "max_users": int(max_users), "plan": plan}
    pb = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    k = Ed25519PrivateKey.from_private_bytes(open(PRIV, "rb").read())
    lic = b64e(pb) + "." + b64e(k.sign(pb))
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["تاریخ", "مشتری", "کد درخواست", "انقضا", "کاربران", "لایسنس"])
        w.writerow([payload["issued"], customer, request_code, exp or "دائمی", max_users, lic])
    return lic


def gui():
    from PySide6.QtWidgets import (QApplication, QWidget, QFormLayout, QLineEdit, QPlainTextEdit, QPushButton,
                                   QSpinBox, QCheckBox, QDateEdit, QMessageBox, QVBoxLayout, QLabel)
    from PySide6.QtCore import Qt, QDate
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    if not os.path.exists(PRIV):
        QMessageBox.critical(None, "خطا", "ابتدا دستور  python license_manager.py init  را اجرا کنید.")
        return
    w = QWidget(); w.setWindowTitle("پنل مدیریت لایسنس - آیریس حساب"); w.resize(620, 520)
    w.setStyleSheet("""QWidget{background:#0f1020;color:#e8e8f0;font-family:Tahoma;font-size:13px}
        QLineEdit,QPlainTextEdit,QSpinBox,QDateEdit{background:#1a1b33;border:1px solid #3b3d6b;border-radius:8px;padding:6px}
        QPushButton{background:#7c3aed;border:none;border-radius:8px;padding:10px;font-weight:bold}
        QPushButton:hover{background:#8b5cf6}""")
    v = QVBoxLayout(w)
    t = QLabel("🔑 صدور کد فعال‌سازی"); t.setStyleSheet("font-size:20px;font-weight:bold;color:#c4b5fd")
    v.addWidget(t)
    f = QFormLayout(); v.addLayout(f)
    req, cust = QLineEdit(), QLineEdit()
    req.setPlaceholderText("کد درخواستی که مشتری از صفحه فعال‌سازی برایتان فرستاده")
    users = QSpinBox(); users.setRange(1, 100); users.setValue(5)
    perm = QCheckBox("دائمی (بدون تاریخ انقضا)"); perm.setChecked(True)
    exp = QDateEdit(QDate.currentDate().addYears(1)); exp.setCalendarPopup(True); exp.setDisplayFormat("yyyy-MM-dd")
    exp.setEnabled(False); perm.toggled.connect(lambda c: exp.setEnabled(not c))
    f.addRow("کد درخواست:", req); f.addRow("نام مشتری:", cust); f.addRow("حداکثر کاربر:", users)
    f.addRow("", perm); f.addRow("تاریخ انقضا (میلادی):", exp)
    out = QPlainTextEdit(); out.setReadOnly(True)
    btn = QPushButton("صدور کد فعال‌سازی"); v.addWidget(btn); v.addWidget(QLabel("کد فعال‌سازی (برای مشتری بفرستید):")); v.addWidget(out)
    cp = QPushButton("کپی"); v.addWidget(cp)

    def go():
        try:
            lic = issue(req.text(), cust.text().strip() or "مشتری", "" if perm.isChecked() else exp.date().toString("yyyy-MM-dd"),
                        users.value())
            out.setPlainText(lic)
        except Exception as e:
            QMessageBox.warning(w, "خطا", str(e))
    btn.clicked.connect(go)
    cp.clicked.connect(lambda: (QApplication.clipboard().setText(out.toPlainText())))
    w.show(); app.exec()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "init":
        init_keys("--force" in sys.argv)
    else:
        gui()
