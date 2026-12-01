# -*- coding: utf-8 -*-
"""
امنیت آیریس حساب:
  - شناسه سخت‌افزاری (MachineGuid + مادربرد + CPU + BIOS)
  - لایسنس امضاشده با Ed25519 (فقط صاحب کلید خصوصی می‌تواند لایسنس بسازد)
  - رمزنگاری AES-256-GCM دیتابیس (کلید وابسته به همین کامپیوتر)
  - رمزنگاری بک‌آپ با رمز جداگانه (قابل بازیابی روی سیستم جدید)
  - هش رمز کاربران با scrypt، تشخیص دیباگر، تشخیص عقب کشیدن ساعت
"""
import os, sys, base64, hashlib, json, struct, subprocess, zlib, datetime, hmac, secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature, InvalidTag

try:
    from pubkey import PUBLIC_KEY_B64
except Exception:  # pragma: no cover
    PUBLIC_KEY_B64 = None

# راز برنامه توسط «license_manager.py init» یک‌بار ساخته می‌شود و بعد از کامپایل با Nuitka داخل کد ماشین است.
# هرگز بعد از نصب نزد مشتری آن را عوض نکنید؛ دیتابیس مشتری‌ها دیگر باز نمی‌شود.
try:
    from appsecret import APP_SECRET_HEX
except Exception:  # pragma: no cover
    APP_SECRET_HEX = None
if not APP_SECRET_HEX:
    raise RuntimeError("ابتدا «python license_manager\\license_manager.py init» را اجرا کنید.")
_APP_SECRET = bytes.fromhex(APP_SECRET_HEX)

IS_WIN = os.name == "nt"


# ------------------------------------------------------------------ مسیرها
def data_dir():
    base = os.environ.get("PROGRAMDATA") if IS_WIN else os.path.expanduser("~/.local/share")
    d = os.path.join(base or os.path.expanduser("~"), "IrisHesab")
    os.makedirs(d, exist_ok=True)
    return d


# ------------------------------------------------------------------ ضد دیباگ
def anti_debug():
    if not IS_WIN:
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        if k32.IsDebuggerPresent():
            os._exit(3)
        flag = ctypes.c_int(0)
        k32.CheckRemoteDebuggerPresent(k32.GetCurrentProcess(), ctypes.byref(flag))
        if flag.value:
            os._exit(3)
    except Exception:
        pass


# ------------------------------------------------------------------ شناسه سخت‌افزار
def _ps(cmd):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
                           capture_output=True, text=True, timeout=20,
                           creationflags=0x08000000 if IS_WIN else 0)
        lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
        return lines[0] if lines else ""
    except Exception:
        return ""


_BAD = {"", "none", "default string", "to be filled by o.e.m.", "system serial number",
        "0", "00000000", "not applicable", "n/a"}


def _clean(v):
    v = (v or "").strip()
    return "" if v.lower() in _BAD else v


_HW_CACHE = None


def hardware_components():
    """چهار مؤلفه سخت‌افزاری. MachineGuid اجباری است."""
    global _HW_CACHE
    if _HW_CACHE:
        return _HW_CACHE
    if IS_WIN:
        guid = ""
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                               0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
            guid = winreg.QueryValueEx(k, "MachineGuid")[0]
        except Exception:
            pass
        board = _clean(_ps("(Get-CimInstance Win32_BaseBoard).SerialNumber"))
        cpu = _clean(_ps("(Get-CimInstance Win32_Processor | Select-Object -First 1).ProcessorId"))
        bios = _clean(_ps("(Get-CimInstance Win32_BIOS).SerialNumber"))
    else:  # برای تست روی لینوکس
        guid = ""
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            if os.path.exists(p):
                guid = open(p).read().strip()
                break
        def rd(p):
            try:
                return _clean(open(p).read())
            except Exception:
                return ""
        board = rd("/sys/class/dmi/id/board_serial")
        cpu = rd("/sys/class/dmi/id/product_uuid")
        bios = rd("/sys/class/dmi/id/product_serial")
    if not guid:
        raise RuntimeError("شناسه ماشین قابل خواندن نیست.")
    _HW_CACHE = {"guid": guid, "board": board, "cpu": cpu, "bios": bios}
    return _HW_CACHE


def _h8(name, value):
    if not value:
        return b"\x00" * 8
    return hashlib.sha256(b"IRIS|" + name.encode() + b"|" + value.encode()).digest()[:8]


def hardware_hashes():
    c = hardware_components()
    return {k: _h8(k, c[k]).hex() for k in ("guid", "board", "cpu", "bios")}


def request_code():
    """کدی که مشتری برای فعال‌سازی به پنل مدیریت لایسنس می‌دهد."""
    h = hardware_hashes()
    raw = b"\x01" + b"".join(bytes.fromhex(h[k]) for k in ("guid", "board", "cpu", "bios"))
    raw += struct.pack(">H", zlib.crc32(raw) & 0xFFFF)
    s = base64.b32encode(raw).decode().rstrip("=")
    return "-".join(s[i:i + 5] for i in range(0, len(s), 5))


def parse_request_code(code):
    s = code.replace("-", "").replace(" ", "").strip().upper()
    s += "=" * (-len(s) % 8)
    raw = base64.b32decode(s)
    if len(raw) != 35 or raw[0] != 1:
        raise ValueError("کد درخواست نامعتبر است")
    body, crc = raw[:-2], struct.unpack(">H", raw[-2:])[0]
    if zlib.crc32(body) & 0xFFFF != crc:
        raise ValueError("کد درخواست اشتباه تایپ شده است")
    parts = [body[1 + i * 8: 9 + i * 8].hex() for i in range(4)]
    return dict(zip(("guid", "board", "cpu", "bios"), parts))


# ------------------------------------------------------------------ لایسنس
def _b64e(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def license_path():
    return os.path.join(data_dir(), "license.lic")


def verify_license(text=None):
    """خروجی: (True, payload) یا (False, پیام خطا)"""
    if not PUBLIC_KEY_B64:
        return False, "کلید عمومی در برنامه تنظیم نشده (license_manager را اجرا کنید)."
    if text is None:
        if not os.path.exists(license_path()):
            return False, "این سیستم فعال نشده است."
        text = open(license_path(), encoding="utf-8").read()
    try:
        text = "".join(text.split())
        p64, s64 = text.split(".")
        payload_b, sig = _b64d(p64), _b64d(s64)
        Ed25519PublicKey.from_public_bytes(_b64d(PUBLIC_KEY_B64)).verify(sig, payload_b)
        payload = json.loads(payload_b.decode())
    except (InvalidSignature, ValueError, KeyError, json.JSONDecodeError):
        return False, "کد فعال‌سازی معتبر نیست."
    except Exception:
        return False, "کد فعال‌سازی معتبر نیست."

    mine, lic = hardware_hashes(), payload.get("hw", {})
    if not hmac.compare_digest(mine["guid"], lic.get("guid", "")):
        return False, "این لایسنس برای کامپیوتر دیگری صادر شده است."
    zero = "0" * 16
    others = [k for k in ("board", "cpu", "bios") if lic.get(k, zero) != zero]
    if others and not any(hmac.compare_digest(mine[k], lic[k]) for k in others):
        return False, "سخت‌افزار این سیستم با لایسنس مطابقت ندارد."

    today = datetime.date.today()
    exp = payload.get("exp") or ""
    if exp and today > datetime.date.fromisoformat(exp):
        return False, f"اعتبار لایسنس در تاریخ {exp} تمام شده است."
    ok, err = _clock_guard()
    if not ok:
        return False, err
    return True, payload


def save_license(text):
    ok, info = verify_license(text)
    if ok:
        with open(license_path(), "w", encoding="utf-8") as f:
            f.write("".join(text.split()))
    return ok, info


# جلوگیری از دور زدن تاریخ انقضا با عقب کشیدن ساعت ویندوز
def _clock_guard():
    p = os.path.join(data_dir(), ".clk")
    key = machine_key(b"clock")
    now = int(datetime.datetime.now().timestamp())
    last = 0
    if os.path.exists(p):
        try:
            last = int(decrypt_blob(open(p, "rb").read(), key).decode())
        except Exception:
            return False, "فایل‌های امنیتی برنامه دستکاری شده‌اند."
    if last and now < last - 2 * 86400:
        return False, "ساعت/تاریخ سیستم به عقب برگردانده شده است. تاریخ را درست کنید."
    try:
        with open(p, "wb") as f:
            f.write(encrypt_blob(str(max(now, last)).encode(), key))
    except Exception:
        pass
    return True, ""


# ------------------------------------------------------------------ رمزنگاری
_MAGIC = b"IRB1"


def machine_key(purpose=b"db"):
    guid = hardware_components()["guid"].encode()
    return hashlib.scrypt(_APP_SECRET + guid + purpose, salt=b"iris-hesab-v1",
                          n=2 ** 14, r=8, p=1, dklen=32)


def encrypt_blob(data, key):
    nonce = secrets.token_bytes(12)
    return _MAGIC + nonce + AESGCM(key).encrypt(nonce, data, _MAGIC)


def decrypt_blob(blob, key):
    if blob[:4] != _MAGIC:
        raise ValueError("فرمت فایل نامعتبر است")
    return AESGCM(key).decrypt(blob[4:16], blob[16:], _MAGIC)


_BK = b"IRBK1"


def encrypt_backup(raw_db, password):
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    nonce = secrets.token_bytes(12)
    return _BK + salt + nonce + AESGCM(key).encrypt(nonce, zlib.compress(raw_db, 9), _BK)


def decrypt_backup(blob, password):
    if blob[:5] != _BK:
        raise ValueError("این فایل بک‌آپ آیریس حساب نیست.")
    salt, nonce, ct = blob[5:21], blob[21:33], blob[33:]
    key = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    try:
        return zlib.decompress(AESGCM(key).decrypt(nonce, ct, _BK))
    except InvalidTag:
        raise ValueError("رمز بک‌آپ اشتباه است یا فایل خراب شده.")


# ------------------------------------------------------------------ رمز کاربران
def hash_password(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + h.hex()


def check_password(pw, stored):
    try:
        s, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(s), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False
