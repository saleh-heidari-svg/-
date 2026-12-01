# -*- coding: utf-8 -*-
"""ربات بله برای بک‌آپ خودکار و دستی.
دستورات (فقط برای چت‌های مجاز):  /backup  /status  /help
/start برای همه آزاد است و فقط شناسه چت را نشان می‌دهد تا مدیر آن را در پنل مدیریت ثبت کند.
"""
import os, threading, time, datetime
import requests
import core

API = "https://tapi.bale.ai/bot{token}/{method}"


def call(token, method, _timeout=40, files=None, **params):
    r = requests.post(API.format(token=token, method=method), data=params, files=files, timeout=_timeout)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(j.get("description", "خطای ناشناخته از بله"))
    return j.get("result")


def send_text(token, chat_id, text):
    return call(token, "sendMessage", chat_id=chat_id, text=text)


def send_file(token, chat_id, path, caption=""):
    with open(path, "rb") as f:
        return call(token, "sendDocument", _timeout=300, files={"document": (os.path.basename(path), f)},
                    chat_id=chat_id, caption=caption)


class BaleBackupBot:
    def __init__(self, db, make_backup):
        """make_backup() -> مسیر فایل بک‌آپ رمزنگاری‌شده"""
        self.db, self.make_backup = db, make_backup
        self._stop = threading.Event()
        self._offset = 0
        self.last_error = ""
        self.thread = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    # --------------------------------------------------------
    def _cfg(self):
        chats = [c.strip() for c in self.db.get("bale_chats").replace("،", ",").split(",") if c.strip()]
        return self.db.get("bale_enabled") == "1", self.db.get("bale_token").strip(), chats

    def backup_to_all(self, reason="دستی"):
        enabled, token, chats = self._cfg()
        if not token or not chats:
            raise RuntimeError("توکن یا شناسه چت ربات بله تنظیم نشده است.")
        path = self.make_backup()
        name = self.db.get("company_name")
        cap = (f"🗄 بک‌آپ آیریس حساب ({reason})\n🏪 {name}\n📅 {core.today()}  "
               f"{datetime.datetime.now():%H:%M}\n🔒 فایل با رمز بک‌آپ رمزنگاری شده است.")
        errs = []
        for ch in chats:
            try:
                send_file(token, ch, path, cap)
            except Exception as e:
                errs.append(f"{ch}: {e}")
        if errs:
            raise RuntimeError(" | ".join(errs))
        return path

    def _loop(self):
        while not self._stop.is_set():
            enabled, token, chats = self._cfg()
            if not enabled or not token:
                self._stop.wait(20)
                continue
            try:
                self._scheduled()
                upd = call(token, "getUpdates", _timeout=40, offset=self._offset, timeout=25) or []
                for u in upd:
                    self._offset = u["update_id"] + 1
                    self._handle(token, chats, u)
                self.last_error = ""
            except Exception as e:
                self.last_error = str(e)
                self._stop.wait(15)

    def _scheduled(self):
        try:
            hour = int(self.db.get("bale_hour") or 23)
        except ValueError:
            hour = 23
        now = datetime.datetime.now()
        if now.hour >= hour and self.db.get("bale_last_auto") != core.today():
            self.backup_to_all("خودکار روزانه")
            self.db.set_many({"bale_last_auto": core.today()})
            self.db.log("ربات بله", "بک‌آپ خودکار", "ارسال شد")

    def _handle(self, token, chats, u):
        msg = u.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        if not chat_id or not text:
            return
        if text.startswith("/start"):
            send_text(token, chat_id, f"سلام 👋\nشناسه چت شما: {chat_id}\n"
                                      "این شناسه را در «پنل مدیریت ← ربات بله» ثبت کنید.")
            return
        if chat_id not in chats:
            send_text(token, chat_id, "⛔ شما مجاز به استفاده از این ربات نیستید.")
            return
        if text.startswith("/backup"):
            send_text(token, chat_id, "⏳ در حال تهیه بک‌آپ...")
            path = self.make_backup()
            send_file(token, chat_id, path, f"🗄 بک‌آپ درخواستی - {core.today()} {datetime.datetime.now():%H:%M}")
            self.db.log("ربات بله", "بک‌آپ درخواستی", chat_id)
        elif text.startswith("/status"):
            d = core.dashboard(self.db)
            cur = self.db.get("currency")
            send_text(token, chat_id,
                      f"📊 وضعیت {self.db.get('company_name')} - {core.today()}\n"
                      f"فروش امروز: {core.fmt(d['sales_today'])} {cur} ({d['count_today']} فاکتور)\n"
                      f"فروش این ماه: {core.fmt(d['sales_month'])} {cur}\n"
                      f"صندوق: {core.fmt(d['cash'])}  |  بانک: {core.fmt(d['bank'])}\n"
                      f"چک‌های سررسید ۷ روز آینده: {len(d['chq_due'])}\n"
                      f"کالاهای زیر حد سفارش: {len(d['low_stock'])}")
        else:
            send_text(token, chat_id, "دستورات:\n/backup  تهیه و ارسال بک‌آپ\n/status  خلاصه وضعیت")
