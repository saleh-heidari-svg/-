# -*- coding: utf-8 -*-
"""ویجت‌ها و تم مشترک."""
import os, sys, csv
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QFont, QColor
from PySide6.QtWidgets import (QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
                               QMessageBox, QComboBox, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QPushButton,
                               QCompleter, QFileDialog, QDialog, QFormLayout, QDialogButtonBox, QWidget)
import core

ACCENT = "#7c3aed"


def res_path(*p):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *p)


def load_fonts():
    fam = "Tahoma"
    for f in ("Vazirmatn-Regular.ttf", "Vazirmatn-Bold.ttf"):
        i = QFontDatabase.addApplicationFont(res_path("fonts", f))
        if i >= 0:
            fam = QFontDatabase.applicationFontFamilies(i)[0]
    return fam


def stylesheet(fam):
    return f"""
* {{ font-family: "{fam}"; font-size: 13px; color: #e6e7f2; }}
QMainWindow, QDialog, QWidget#page {{ background: #0d0e1c; }}
QWidget#sidebar {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #17133a, stop:1 #0d0e1c);
                   border-left: 1px solid #262849; }}
QLabel#brand {{ font-size: 20px; font-weight: bold; color: #ffffff; }}
QLabel#brandsub {{ color: #a5a8c8; font-size: 11px; }}
QPushButton#nav {{ text-align: right; padding: 11px 16px; border: none; border-radius: 10px;
                   background: transparent; color: #b9bbd8; font-size: 14px; }}
QPushButton#nav:hover {{ background: #1f2045; color: #fff; }}
QPushButton#nav:checked {{ background: qlineargradient(x1:1,y1:0,x2:0,y2:0, stop:0 {ACCENT}, stop:1 #4c1d95);
                   color: #fff; font-weight: bold; }}
QLabel#title {{ font-size: 22px; font-weight: bold; color: #fff; }}
QLabel#subtitle {{ color: #9294b5; }}
QFrame#card {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #1b1c38, stop:1 #14152b);
               border: 1px solid #2a2c55; border-radius: 16px; }}
QLabel#cardTitle {{ color: #9ea1c7; font-size: 12px; }}
QLabel#cardValue {{ color: #fff; font-size: 21px; font-weight: bold; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: #161731; border: 1px solid #2f3160; border-radius: 9px; padding: 7px 9px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QComboBox QAbstractItemView {{ background: #161731; border: 1px solid #2f3160; selection-background-color: {ACCENT}; }}
QPushButton {{ background: #23244a; border: 1px solid #34366a; border-radius: 9px; padding: 8px 16px; }}
QPushButton:hover {{ background: #2d2f5e; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8b5cf6, stop:1 {ACCENT});
                       border: none; color: #fff; font-weight: bold; }}
QPushButton#primary:hover {{ background: #8b5cf6; }}
QPushButton#danger {{ background: #3b1424; border: 1px solid #7f1d3a; color: #fda4af; }}
QPushButton#success {{ background: #0f3326; border: 1px solid #166a4a; color: #86efac; }}
QTableWidget {{ background: #121327; alternate-background-color: #16172f; border: 1px solid #262849;
                border-radius: 12px; gridline-color: #22243f; selection-background-color: #3b2a78; }}
QHeaderView::section {{ background: #1c1d3b; color: #c4b5fd; border: none; padding: 8px; font-weight: bold; }}
QTableCornerButton::section {{ background: #1c1d3b; border: none; }}
QTabWidget::pane {{ border: 1px solid #262849; border-radius: 12px; top: -1px; background: #0f1022; }}
QTabBar::tab {{ background: #17183a; padding: 9px 18px; border-top-left-radius: 9px; border-top-right-radius: 9px; margin-left: 3px; color: #a5a8c8; }}
QTabBar::tab:selected {{ background: {ACCENT}; color: #fff; font-weight: bold; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #34366a; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QGroupBox {{ border: 1px solid #2a2c55; border-radius: 12px; margin-top: 14px; padding: 12px; font-weight: bold; color: #c4b5fd; }}
QGroupBox::title {{ subcontrol-origin: margin; right: 14px; padding: 0 6px; }}
QToolTip {{ background: #1c1d3b; color: #fff; border: 1px solid {ACCENT}; }}
QMessageBox {{ background: #121327; }}
"""


# ------------------------------------------------------------------ ورودی‌ها
class MoneyEdit(QLineEdit):
    changed = Signal()

    def __init__(self, v=0):
        super().__init__()
        self.setAlignment(Qt.AlignLeft)
        self.setLayoutDirection(Qt.LeftToRight)
        self.textEdited.connect(self._re)
        self.set(v)

    def _re(self, t):
        digits = "".join(ch for ch in t.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")) if ch.isdigit())
        self.setText(f"{int(digits):,}" if digits else "")
        self.changed.emit()

    def value(self):
        d = self.text().replace(",", "")
        return int(d) if d.isdigit() else 0

    def set(self, v):
        self.setText(f"{int(v):,}" if v else "")


class DateEdit(QLineEdit):
    def __init__(self, v=None):
        super().__init__(v or core.today())
        self.setInputMask("0000/00/00")
        self.setLayoutDirection(Qt.LeftToRight)
        self.setFixedWidth(120)

    def value(self):
        d = core.valid_jdate(self.text())
        if not d:
            raise ValueError("تاریخ شمسی نامعتبر است (نمونه: 1405/09/10)")
        return d


class SearchCombo(QComboBox):
    """کمبوی قابل جستجو؛ data = id"""

    def __init__(self, items=(), placeholder="انتخاب..."):
        super().__init__()
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.lineEdit().setPlaceholderText(placeholder)
        self.set_items(items)

    def set_items(self, items):
        cur = self.currentData()
        self.clear()
        for text, data in items:
            self.addItem(text, data)
        comp = QCompleter([t for t, _ in items], self)
        comp.setFilterMode(Qt.MatchContains)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        self.setCompleter(comp)
        self.setCurrentIndex(-1)
        if cur is not None:
            self.select(cur)

    def select(self, data):
        i = self.findData(data)
        self.setCurrentIndex(i)

    def value(self):
        i = self.findText(self.currentText())
        return self.itemData(i) if i >= 0 else None


# ------------------------------------------------------------------ جدول
class Table(QTableWidget):
    def __init__(self, headers=(), stretch=None):
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(36)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        if stretch is not None:
            h.setSectionResizeMode(stretch, QHeaderView.Stretch)
        else:
            h.setStretchLastSection(True)
        self.setShowGrid(False)

    def fill(self, rows, ids=None, money_cols=(), colors=None):
        self.setSortingEnabled(False)
        self.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                txt = core.fmt(v) if c in money_cols else ("" if v is None else (f"{v:g}" if isinstance(v, float) else str(v)))
                it = QTableWidgetItem(txt)
                if c in money_cols:
                    it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                    if isinstance(v, (int, float)) and v < 0:
                        it.setForeground(QColor("#fb7185"))
                if colors and colors[r]:
                    it.setBackground(QColor(colors[r]))
                if c == 0 and ids is not None:
                    it.setData(Qt.UserRole, ids[r])
                self.setItem(r, c, it)

    def current_id(self):
        r = self.currentRow()
        if r < 0:
            return None
        it = self.item(r, 0)
        return it.data(Qt.UserRole) if it else None

    def export_csv(self, parent, name="report"):
        p, _ = QFileDialog.getSaveFileName(parent, "ذخیره خروجی اکسل", f"{name}.csv", "CSV (*.csv)")
        if not p:
            return
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([self.horizontalHeaderItem(i).text() for i in range(self.columnCount())])
            for r in range(self.rowCount()):
                w.writerow([self.item(r, c).text() if self.item(r, c) else "" for c in range(self.columnCount())])
        info(parent, "فایل ذخیره شد و در اکسل باز می‌شود.")


# ------------------------------------------------------------------ کمکی‌ها
def info(p, t):
    QMessageBox.information(p, "آیریس حساب", t)


def err(p, t):
    QMessageBox.warning(p, "خطا", str(t))


def ask(p, t):
    return QMessageBox.question(p, "تأیید", t, QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes


def btn(text, kind=None, slot=None):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(slot)
    b.setCursor(Qt.PointingHandCursor)
    return b


def card(title, value="0", icon=""):
    f = QFrame(); f.setObjectName("card")
    v = QVBoxLayout(f); v.setContentsMargins(18, 14, 18, 14)
    t = QLabel(f"{icon}  {title}"); t.setObjectName("cardTitle")
    val = QLabel(value); val.setObjectName("cardValue")
    v.addWidget(t); v.addWidget(val)
    f.value_label = val
    return f


def header(title, sub=""):
    w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 6); v.setSpacing(2)
    a = QLabel(title); a.setObjectName("title"); v.addWidget(a)
    if sub:
        b = QLabel(sub); b.setObjectName("subtitle"); v.addWidget(b)
    return w


class FormDialog(QDialog):
    """فرم عمومی: fields = [(key, label, widget)]"""

    def __init__(self, parent, title, fields, width=440):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.w = {}
        lay = QFormLayout(self); lay.setSpacing(10)
        for key, label, widget in fields:
            self.w[key] = widget
            lay.addRow(label, widget)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("ذخیره"); bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText("انصراف")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def val(self, key):
        w = self.w[key]
        if isinstance(w, (MoneyEdit, DateEdit, SearchCombo)):
            return w.value()
        if isinstance(w, QComboBox):
            return w.currentData()
        if hasattr(w, "isChecked"):
            return w.isChecked()
        if hasattr(w, "toPlainText"):
            return w.toPlainText()
        if hasattr(w, "value"):
            return w.value()
        return w.text().strip()
