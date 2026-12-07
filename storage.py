from locale_ui import tr
"""SQLite operations for the offline campus demonstration."""
import csv
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from forecast import CAPACITY, INITIAL_STOCK, STATIONS

DEMO_METHODS={"card":"Демо карта •••• 4242","wallet":"Apple Pay · демо әмиян"}


def pin_hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 180000)


def stamp(seconds):
    return datetime.fromtimestamp(seconds).strftime("%d.%m.%Y %H:%M")


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder/"campus.sqlite3", timeout=6, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, login TEXT NOT NULL UNIQUE,
          role TEXT NOT NULL CHECK(role IN ('member','admin')), salt BLOB NOT NULL, digest BLOB NOT NULL,
          full_name TEXT, email TEXT);
        CREATE TABLE IF NOT EXISTS stations(id INTEGER PRIMARY KEY, name TEXT NOT NULL, capacity INT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(code TEXT PRIMARY KEY, station INT REFERENCES stations(id),
          maintenance INT NOT NULL DEFAULT 0 CHECK(maintenance IN (0,1)));
        CREATE TABLE IF NOT EXISTS rentals(id INTEGER PRIMARY KEY, user INT NOT NULL REFERENCES users(id),
          code TEXT NOT NULL REFERENCES assets(code), origin INT NOT NULL REFERENCES stations(id),
          started INT NOT NULL, ended INT, destination INT REFERENCES stations(id),
          rate INT NOT NULL, amount INT);
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_user ON rentals(user) WHERE ended IS NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_asset ON rentals(code) WHERE ended IS NULL;
        CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY, origin INT, destination INT, qty INT, time INT);
        CREATE TABLE IF NOT EXISTS billing_methods(user INTEGER PRIMARY KEY REFERENCES users(id),
          kind TEXT NOT NULL CHECK(kind IN ('card','wallet')), consent_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS rain_alerts(user INTEGER PRIMARY KEY REFERENCES users(id),
          enabled INTEGER NOT NULL DEFAULT 0, last_event INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS phone_pairs(digest TEXT PRIMARY KEY, user INTEGER REFERENCES users(id), expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS password_resets(id INTEGER PRIMARY KEY, user INTEGER NOT NULL REFERENCES users(id),
          code_digest TEXT NOT NULL, expires INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0);
        """)
        with self.transaction():
            # Migrate databases created by the first demo version without losing data.
            user_columns={c["name"] for c in self.db.execute("PRAGMA table_info(users)")}
            if "full_name" not in user_columns:
                self.db.execute("ALTER TABLE users ADD COLUMN full_name TEXT")
            if "email" not in user_columns:
                self.db.execute("ALTER TABLE users ADD COLUMN email TEXT")
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email) WHERE email IS NOT NULL")
            if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='payments'").fetchone():
                self.db.execute("""CREATE TABLE payments(
                    rental_id INTEGER PRIMARY KEY REFERENCES rentals(id), paid_at INTEGER NOT NULL)""")
                # Older releases booked the demo payment immediately on return.
                self.db.execute("""INSERT INTO payments(rental_id,paid_at)
                    SELECT id,ended FROM rentals WHERE ended IS NOT NULL AND amount IS NOT NULL""")
            if "method" not in {c["name"] for c in self.db.execute("PRAGMA table_info(payments)")}:
                self.db.execute("ALTER TABLE payments ADD COLUMN method TEXT NOT NULL DEFAULT 'manual'")
            if not self.db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
                self._account("admin","742619","admin")
            serial = max(1042,self.db.execute("SELECT COALESCE(MAX(CAST(substr(code,4) AS INT)),0)+1 FROM assets").fetchone()[0])
            for sid, (name, cap, initial) in enumerate(zip(STATIONS,CAPACITY,INITIAL_STOCK),1):
                inserted=self.db.execute("INSERT OR IGNORE INTO stations VALUES(?,?,?)",(sid,name,cap))
                if inserted.rowcount:
                    for _ in range(initial):
                        self.db.execute("INSERT INTO assets VALUES(?,?,0)",(f"ZN-{serial}",sid))
                        serial += 1

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    @staticmethod
    def _email(value):
        value=unicodedata.normalize("NFKC",(value or "").strip()).casefold()
        if not value:
            return None
        if len(value)>254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",value):
            raise ValueError(tr('Электрондық пошта мекенжайын дұрыс енгізіңіз.'))
        return value

    def _account(self, login, pin, role, full_name=None, email=None):
        salt = os.urandom(16)
        return self.db.execute("INSERT INTO users(login,role,salt,digest,full_name,email) VALUES(?,?,?,?,?,?)",
                               (login,role,salt,pin_hash(pin,salt),full_name,email)).lastrowid

    def register(self, login, pin, repeat, full_name="", email=""):
        login = unicodedata.normalize("NFKC",login.strip()).casefold()
        if not re.fullmatch(r"[\w.-]{3,32}",login) or not any(c.isalnum() for c in login):
            raise ValueError(tr('Логинге 3–32 таңба енгізіңіз. Әріп, сан, нүкте, сызықша және астыңғы сызық қолдануға болады.'))
        if not 8 <= len(pin) <= 128 or not pin.strip():
            raise ValueError(tr('Құпиясөз 8–128 таңбадан тұруы керек.'))
        if pin != repeat:
            raise ValueError(tr('Құпиясөздер сәйкес келмеді.'))
        full_name=(full_name or "").strip()
        if full_name and len(full_name)>120:
            raise ValueError(tr('Аты-жөні 120 таңбадан аспауы керек.'))
        email=self._email(email)
        if email and self.db.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():
            raise ValueError(tr('Бұл электрондық пошта бұрын тіркелген. Басқа мекенжай енгізіңіз.'))
        try:
            with self.transaction():
                uid = self._account(login,pin,"member",full_name or None,email)
        except sqlite3.IntegrityError as error:
            message=tr('Бұл электрондық пошта бұрын тіркелген.') if email and self.db.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone() else tr('Бұл логин тіркелген. Басқа логин таңдаңыз.')
            raise ValueError(message) from error
        return self.profile(uid)

    def profile(self, uid):
        return self.db.execute("SELECT id,login,role,full_name,email FROM users WHERE id=?",(uid,)).fetchone()

    def update_profile(self, uid, full_name, email):
        profile=self.profile(uid)
        if not profile or profile["role"] not in ("member","admin"):
            raise ValueError(tr('Бұл әрекетке қолжетімділік жоқ.'))
        full_name=(full_name or "").strip()
        if not full_name:
            raise ValueError(tr('Аты-жөнін енгізіңіз.'))
        if len(full_name)>120:
            raise ValueError(tr('Аты-жөні 120 таңбадан аспауы керек.'))
        email=self._email(email)
        if not email:
            raise ValueError(tr('Электрондық пошта міндетті өріс.'))
        duplicate=self.db.execute("SELECT 1 FROM users WHERE email=? AND id<>?",(email,uid)).fetchone()
        if duplicate:
            raise ValueError(tr('Бұл электрондық пошта бұрын тіркелген.'))
        with self.transaction():
            self.db.execute("UPDATE users SET full_name=?,email=? WHERE id=?",(full_name,email,uid))
        return self.profile(uid)

    def change_password(self, uid, old_pin, new_pin, repeat):
        profile=self.profile(uid)
        if not profile or profile["role"] not in ("member","admin"):
            raise ValueError(tr('Бұл әрекетке қолжетімділік жоқ.'))
        row=self.db.execute("SELECT salt,digest FROM users WHERE id=?",(uid,)).fetchone()
        if not row or not hmac.compare_digest(pin_hash(old_pin,row["salt"]),row["digest"]):
            raise ValueError(tr('Ескі құпиясөз қате.'))
        self._validate_new_pin(new_pin,repeat)
        salt=os.urandom(16)
        with self.transaction():
            self.db.execute("UPDATE users SET salt=?,digest=? WHERE id=?",(salt,pin_hash(new_pin,salt),uid))

    @staticmethod
    def _validate_new_pin(pin, repeat):
        if not 8 <= len(pin) <= 128 or not pin.strip():
            raise ValueError(tr('Құпиясөз 8–128 таңбадан тұруы керек.'))
        if pin != repeat:
            raise ValueError(tr('Құпиясөздер сәйкес келмеді.'))

    def create_reset_code(self, email, ttl=600):
        email=self._email(email)
        row=self.db.execute("SELECT id FROM users WHERE email=? AND role='member'",(email,)).fetchone()
        if not row:
            raise ValueError(tr('Бұл поштаға тіркелген пайдаланушы табылмады.'))
        code=f"{secrets.randbelow(1000000):06d}"
        digest=hashlib.sha256(code.encode("ascii")).hexdigest()
        with self.transaction():
            self.db.execute("UPDATE password_resets SET used=1 WHERE user=? AND used=0",(row["id"],))
            self.db.execute("INSERT INTO password_resets(user,code_digest,expires) VALUES(?,?,?)",
                            (row["id"],digest,int(time.time())+ttl))
        return code

    def reset_password(self, email, code, new_pin, repeat):
        email=self._email(email)
        self._validate_new_pin(new_pin,repeat)
        row=self.db.execute("""SELECT pr.id,pr.user,pr.expires FROM password_resets pr
                 JOIN users u ON u.id=pr.user WHERE u.email=? AND pr.used=0
                 ORDER BY pr.id DESC LIMIT 1""",(email,)).fetchone()
        digest=hashlib.sha256((code or "").strip().encode("ascii",errors="ignore")).hexdigest()
        if not row or row["expires"]<int(time.time()) or not hmac.compare_digest(digest,self.db.execute("SELECT code_digest FROM password_resets WHERE id=?",(row["id"],)).fetchone()[0]):
            raise ValueError(tr('Растау коды қате немесе мерзімі аяқталған.'))
        salt=os.urandom(16)
        with self.transaction():
            self.db.execute("UPDATE users SET salt=?,digest=? WHERE id=?",(salt,pin_hash(new_pin,salt),row["user"]))
            self.db.execute("UPDATE password_resets SET used=1 WHERE id=?",(row["id"],))
        return self.profile(row["user"])

    def login(self, login, pin, role):
        login = unicodedata.normalize("NFKC",login.strip()).casefold()
        row = self.db.execute("SELECT * FROM users WHERE login=? AND role=?",(login,role)).fetchone()
        if not 1 <= len(pin) <= 128 or not row or not hmac.compare_digest(pin_hash(pin,row["salt"]),row["digest"]):
            raise ValueError(tr('Логин немесе құпиясөз қате.'))
        return self.profile(row["id"])

    def require(self, uid, role):
        profile = self.profile(uid)
        if not profile or profile["role"] != role:
            raise ValueError(tr('Бұл әрекетке қолжетімділік жоқ.'))

    def stocks(self):
        return self.db.execute("""SELECT s.*,COUNT(a.code) AS used,
          COUNT(CASE WHEN a.maintenance=0 THEN 1 END) AS available
          FROM stations s LEFT JOIN assets a ON s.id=a.station GROUP BY s.id ORDER BY s.id""").fetchall()

    def free_dock(self, sid):
        row = self.db.execute("""SELECT s.capacity-COUNT(a.code) AS room FROM stations s
             LEFT JOIN assets a ON a.station=s.id WHERE s.id=? GROUP BY s.id""",(sid,)).fetchone()
        if not row or row["room"] < 1:
            raise ValueError(tr('Бұл станцияда бос ұяшық жоқ. Басқа станцияны таңдаңыз.'))

    def active(self, uid):
        return self.db.execute("SELECT * FROM rentals WHERE ended IS NULL AND user=?",(uid,)).fetchone()

    def method(self,uid):
        r=self.db.execute("SELECT kind FROM billing_methods WHERE user=?",(uid,)).fetchone()
        return r["kind"] if r else None

    def link_method(self,uid,kind,consent=False):
        self.require(uid,"member")
        if kind not in DEMO_METHODS or not consent:
            raise ValueError(tr('Тәсілді таңдап, автоматты демо төлемге келісім беріңіз.'))
        with self.transaction():
            self.db.execute("""INSERT INTO billing_methods VALUES(?,?,?)
                    ON CONFLICT(user) DO UPDATE SET kind=excluded.kind, consent_at=excluded.consent_at""",
                    (uid,kind,int(time.time())))

    def unlink_method(self,uid):
        self.require(uid,"member")
        with self.transaction():
            self.db.execute("DELETE FROM billing_methods WHERE user=?",(uid,))

    def borrow(self, uid, sid):
        self.require(uid,"member")
        with self.transaction():
            if self.active(uid):
                raise ValueError(tr('Алдымен бұрынғы қолшатырды қайтарыңыз.'))
            if not self.method(uid):
                raise ValueError(tr('Жалға алу үшін алдымен демо төлем тәсілін байланыстырыңыз.'))
            asset = self.db.execute("SELECT code FROM assets WHERE station=? AND maintenance=0 ORDER BY code LIMIT 1",(sid,)).fetchone()
            if not asset:
                raise ValueError(tr('Станцияда бос қолшатыр қалмады.'))
            self.db.execute("UPDATE assets SET station=NULL WHERE code=?",(asset["code"],))
            self.db.execute("INSERT INTO rentals(user,code,origin,started,rate) VALUES(?,?,?,?,30)",
                            (uid,asset["code"],sid,int(time.time())))
        return asset["code"]

    def finish(self, uid, sid, expected_rental=None):
        self.require(uid,"member")
        with self.transaction():
            rental = self.active(uid)
            if not rental:
                raise ValueError(tr('Белсенді жалға алу жоқ.'))
            if expected_rental is not None and rental["id"] != expected_rental:
                raise ValueError(tr('Жалға алу өзгерді. Жеке кабинетті қайта ашыңыз.'))
            self.free_dock(sid)
            now = max(int(time.time()),rental["started"])
            minutes = max(1,(now-rental["started"]+59)//60)
            amount = minutes*rental["rate"]
            self.db.execute("UPDATE rentals SET ended=?,destination=?,amount=? WHERE id=?",(now,sid,amount,rental["id"]))
            self.db.execute("UPDATE assets SET station=? WHERE code=?",(sid,rental["code"]))
            method=self.method(uid)
            if method:
                self.db.execute("INSERT INTO payments(rental_id,paid_at,method) VALUES(?,?,?)",
                                (rental["id"],now,method))
        return minutes, amount

    def inventory(self):
        return self.db.execute("SELECT * FROM assets ORDER BY code").fetchall()

    def asset_edit(self, uid, code, sid, maintenance, create=False):
        self.require(uid,"admin")
        if not re.fullmatch(r"ZN-[0-9]{3,7}",code):
            raise ValueError(tr('ID форматы ZN-1042 түрінде болуы керек.'))
        with self.transaction():
            prev = self.db.execute("SELECT * FROM assets WHERE code=?",(code,)).fetchone()
            if create and prev:
                raise ValueError(tr('Бұл ID бұрын тіркелген.'))
            if not create and (not prev or prev["station"] is None):
                raise ValueError(tr('Бұл қолшатырды қазір өңдеу мүмкін емес.'))
            if not prev or prev["station"]!=sid:
                self.free_dock(sid)
            if create:
                self.db.execute("INSERT INTO assets VALUES(?,?,?)",(code,sid,int(maintenance)))
            else:
                self.db.execute("UPDATE assets SET station=?,maintenance=? WHERE code=?",(sid,int(maintenance),code))

    def remove_asset(self, uid, code):
        self.require(uid,"admin")
        with self.transaction():
            if self.db.execute("SELECT 1 FROM rentals WHERE code=?",(code,)).fetchone():
                raise ValueError(tr('Операциялар тарихы бар. Қолшатырды қызмет көрсету күйіне ауыстырыңыз.'))
            self.db.execute("DELETE FROM assets WHERE code=?",(code,))

    def apply_moves(self, uid, moves, snapshot):
        self.require(uid,"admin")
        with self.transaction():
            actual = [(r["available"],r["used"]) for r in self.stocks()]
            if snapshot != actual:
                raise ValueError(tr('Қор өзгерген. Болжамды жаңартып, жоспарды қайта қараңыз.'))
            for src,dst,qty in moves:
                if src==dst or qty<1:
                    raise ValueError(tr('Тасымалдау жоспары жарамсыз.'))
                assets = self.db.execute("SELECT code FROM assets WHERE station=? AND maintenance=0 ORDER BY code LIMIT ?",(src,qty)).fetchall()
                room = self.stocks()[dst-1]
                if len(assets)!=qty or room["capacity"]-room["used"]<qty:
                    raise ValueError(tr('Станция қорын қайта тексеріңіз.'))
                self.db.executemany("UPDATE assets SET station=? WHERE code=?",[(dst,r["code"]) for r in assets])
                self.db.execute("INSERT INTO transfers(origin,destination,qty,time) VALUES(?,?,?,?)",(src,dst,qty,int(time.time())))

    def history(self, uid=None):
        sql = "SELECT r.*,u.login FROM rentals r JOIN users u ON u.id=r.user"
        return self.db.execute(sql+(" WHERE r.user=?" if uid is not None else "")+" ORDER BY r.id DESC",
                               (uid,) if uid is not None else ()).fetchall()

    def invoices(self, uid):
        profile=self.profile(uid)
        if profile is None:
            raise ValueError(tr('Аккаунтқа кіріңіз.'))
        sql="""SELECT r.*,u.login,p.paid_at,p.method FROM rentals r JOIN users u ON u.id=r.user
               LEFT JOIN payments p ON p.rental_id=r.id WHERE r.ended IS NOT NULL"""
        args=()
        if profile["role"]!="admin":
            sql+=" AND r.user=?"
            args=(uid,)
        return self.db.execute(sql+" ORDER BY (p.paid_at IS NULL) DESC,r.id DESC",args).fetchall()

    def pay(self, uid, rental_id):
        self.require(uid,"member")
        with self.transaction():
            invoice=self.db.execute("""SELECT amount FROM rentals WHERE id=? AND user=?
                  AND ended IS NOT NULL AND amount IS NOT NULL""",(rental_id,uid)).fetchone()
            if invoice is None:
                raise ValueError(tr('Бұл аккаунтта мұндай төлем шоты жоқ.'))
            # Reopening a receipt or double-clicking cannot post a second payment.
            self.db.execute("INSERT OR IGNORE INTO payments(rental_id,paid_at) VALUES(?,?)",
                            (rental_id,int(time.time())))
        return invoice["amount"]

    def export_payments(self, uid, path):
        self.require(uid,"admin")
        with open(path,"w",newline="",encoding="utf-8-sig") as stream:
            writer=csv.writer(stream)
            writer.writerow((tr('Шот'),tr('Қолшатыр'),tr('Логин'),tr('Қайтарылды'),tr('Сомасы (₸)'),tr('Күйі'),tr('Төленген уақыт')))
            for r in self.invoices(uid):
                paid=r["paid_at"] is not None
                writer.writerow((r["id"],r["code"],r["login"],stamp(r["ended"]),r["amount"],
                                 tr('Төленді') if paid else tr('Төлем күтуде'),stamp(r["paid_at"]) if paid else ""))

    def export_payments_json(self, uid, path):
        import json
        self.require(uid,"admin")
        records=[]
        for r in self.invoices(uid):
            records.append({"invoice":r["id"],"umbrella":r["code"],"login":r["login"],
                            "returned":stamp(r["ended"]),"amount":r["amount"],
                            "status":tr('Төленді') if r["paid_at"] is not None else tr('Төлем күтуде'),
                            "paid_at":stamp(r["paid_at"]) if r["paid_at"] else None})
        with open(path,"w",encoding="utf-8") as stream:
            json.dump(records,stream,ensure_ascii=False,indent=2)
