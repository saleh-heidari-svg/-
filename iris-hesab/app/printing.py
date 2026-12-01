# -*- coding: utf-8 -*-
"""چاپ فاکتور با سربرگ، لوگو و مهر فروشگاه (پیش‌نمایش چاپ + خروجی PDF)."""
import base64, html
from PySide6.QtCore import QUrl, QSizeF, QMarginsF, Qt
from PySide6.QtGui import QTextDocument, QImage, QPageLayout, QPageSize, QFont, QTextOption
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
import core

E = html.escape


def invoice_html(db, iid):
    inv = db.one("SELECT * FROM invoices WHERE id=?", (iid,))
    per = db.one("SELECT * FROM persons WHERE id=?", (inv["person_id"],))
    items = db.q("SELECT * FROM invoice_items WHERE invoice_id=?", (iid,))
    g = db.get
    cur = g("currency")
    title = {"sale": "فاکتور فروش", "purchase": "فاکتور خرید", "sale_return": "فاکتور برگشت از فروش"}[inv["kind"]]
    void = '<p style="color:#c0262d;font-size:16pt;font-weight:bold" align="center">*** باطل شده ***</p>' if inv["status"] != "ok" else ""
    logo = '<img src="mem://logo" height="78">' if g("logo_b64") else ""
    rows = ""
    for n, it in enumerate(items, 1):
        line = int(round(it["qty"] * it["price"])) - it["discount"]
        bg = "#f5f3ff" if n % 2 == 0 else "#ffffff"
        rows += (f'<tr style="background:{bg}"><td align="center">{n}</td><td>{E(it["name"])}</td>'
                 f'<td align="center">{it["qty"]:g} {E(it["unit"] or "")}</td><td align="left">{core.fmt(it["price"])}</td>'
                 f'<td align="left">{core.fmt(it["discount"])}</td><td align="center">{it["vat_rate"]:g}٪</td>'
                 f'<td align="left">{core.fmt(line)}</td></tr>')
    net = inv["subtotal"] - inv["discount"]
    remain = inv["total"] - inv["paid_cash"]
    stamp = '<img src="mem://stamp" height="95">' if g("stamp_b64") else ""
    buyer_label = "فروشنده" if inv["kind"] == "purchase" else "خریدار"
    return f"""
<html><body dir="rtl" style="font-size:10pt;color:#1f1d2e">
<table width="100%" cellspacing="0" cellpadding="8" style="background:#2e1065">
<tr>
 <td width="22%" align="right">{logo}</td>
 <td width="56%" align="center"><span style="font-size:19pt;font-weight:bold;color:#ffffff">{E(g('company_name'))}</span><br>
   <span style="color:#ddd6fe;font-size:9pt">{E(g('company_address'))}</span><br>
   <span style="color:#ddd6fe;font-size:9pt">تلفن: {E(g('company_phone'))}</span></td>
 <td width="22%" align="left" style="color:#ffffff;font-size:9pt">
   <b style="font-size:12pt;color:#c4b5fd">{title}</b><br>شماره: <b>{inv['number']}</b><br>تاریخ: <b>{inv['date']}</b></td>
</tr></table>
<table width="100%" cellspacing="0" cellpadding="3" style="background:#ede9fe;font-size:8.5pt;color:#4c1d95">
<tr><td>کد اقتصادی: {E(g('company_economic'))}</td><td>شناسه ملی: {E(g('company_national'))}</td><td>کد پستی: {E(g('company_postal'))}</td></tr></table>
{void}
<p style="font-weight:bold;color:#5b21b6;margin-top:10px">مشخصات {buyer_label}</p>
<table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-color:#ddd6fe;border-style:solid">
<tr><td>نام: <b>{E(per['name'])}</b></td><td>تلفن: {E(per['phone'] or '')}</td><td>کد/شناسه ملی: {E(per['national_id'] or '')}</td></tr>
<tr><td>کد اقتصادی: {E(per['economic_code'] or '')}</td><td colspan="2">نشانی: {E(per['address'] or '')}</td></tr></table>
<p style="font-weight:bold;color:#5b21b6;margin-top:10px">شرح کالا و خدمات</p>
<table width="100%" cellspacing="0" cellpadding="6" border="1" style="border-color:#ddd6fe;border-style:solid">
<tr style="background:#5b21b6;color:#ffffff;font-weight:bold">
<td align="center" width="5%">ردیف</td><td width="35%">شرح کالا</td><td align="center" width="11%">تعداد</td>
<td align="center" width="14%">فی ({cur})</td><td align="center" width="11%">تخفیف</td><td align="center" width="8%">مالیات</td>
<td align="center" width="16%">مبلغ کل ({cur})</td></tr>
{rows}
</table>
<table width="100%" cellspacing="0" cellpadding="6" style="margin-top:8px">
<tr><td width="58%" valign="top" style="font-size:9pt">
 <b>مبلغ قابل پرداخت به حروف:</b><br>{core.num_to_words(inv['total'])} {cur}<br><br>
 <b>توضیحات:</b> {E(inv['note'] or '')}</td>
<td width="42%">
 <table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-color:#ddd6fe;border-style:solid">
 <tr><td>جمع ردیف‌ها</td><td align="left">{core.fmt(inv['subtotal'])}</td></tr>
 <tr><td>تخفیف فاکتور</td><td align="left">{core.fmt(inv['discount'])}</td></tr>
 <tr><td>مبلغ پس از تخفیف</td><td align="left">{core.fmt(net)}</td></tr>
 <tr><td>مالیات و عوارض ارزش افزوده</td><td align="left">{core.fmt(inv['vat'])}</td></tr>
 <tr style="background:#5b21b6;color:#ffffff;font-weight:bold"><td>مبلغ کل</td><td align="left">{core.fmt(inv['total'])}</td></tr>
 <tr><td>پرداخت نقدی</td><td align="left">{core.fmt(inv['paid_cash'])}</td></tr>
 <tr><td><b>مانده</b></td><td align="left"><b>{core.fmt(remain)}</b></td></tr>
 </table></td></tr></table>
<table width="100%" cellpadding="10" style="margin-top:18px"><tr>
<td align="center" width="50%">مهر و امضای فروشنده<br>{stamp}</td><td align="center" width="50%">امضای خریدار</td></tr></table>
<p align="center" style="color:#7c3aed;font-size:9pt;margin-top:10px">{E(g('invoice_footer'))}</p>
</body></html>"""


def build_doc(db, iid, font_family):
    doc = QTextDocument()
    f = QFont(font_family); f.setPointSizeF(10)
    doc.setDefaultFont(f)
    opt = QTextOption(); opt.setTextDirection(Qt.RightToLeft)
    doc.setDefaultTextOption(opt)
    for key in ("logo", "stamp"):
        b64 = db.get(key + "_b64")
        if b64:
            img = QImage.fromData(base64.b64decode(b64))
            doc.addResource(QTextDocument.ImageResource, QUrl("mem://" + key), img)
    doc.setHtml(invoice_html(db, iid))
    return doc


def _printer(pdf_path=None):
    p = QPrinter(QPrinter.HighResolution)
    p.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter))
    if pdf_path:
        p.setOutputFormat(QPrinter.PdfFormat)
        p.setOutputFileName(pdf_path)
    return p


def export_pdf(db, iid, path, font_family):
    doc = build_doc(db, iid, font_family)
    p = _printer(path)
    doc.print_(p)


def preview(parent, db, iid, font_family):
    doc = build_doc(db, iid, font_family)
    dlg = QPrintPreviewDialog(_printer(), parent)
    dlg.setWindowTitle("پیش‌نمایش چاپ فاکتور")
    dlg.resize(900, 1000)
    dlg.paintRequested.connect(lambda pr: doc.print_(pr))
    dlg.exec()
