from locale_ui import tr
"""Physical sticker URLs and expiring phone pairing codes for the LAN demo."""
import hashlib
import ipaddress
import secrets
import socket
import time

PORT=8765

def lan_ip():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1",9))
            address=sock.getsockname()[0]
        except OSError:
            address=socket.gethostbyname(socket.gethostname())
    return address

def sticker_url(sid,host=None):
    ip=ipaddress.IPv4Address(host or lan_ip())
    return f"http://{ip}:{PORT}/b/BX-{sid:02}"

def make_pair(store,uid):
    store.require(uid,"member")
    code=secrets.token_hex(4).upper()
    digest=hashlib.sha256(code.encode("ascii")).hexdigest()
    with store.transaction():
        store.db.execute("DELETE FROM phone_pairs WHERE user=? OR expires<=?",(uid,time.time()))
        store.db.execute("INSERT INTO phone_pairs(digest,user,expires) VALUES(?,?,?)",(digest,uid,int(time.time()+300)))
    return code[:4]+"-"+code[4:]

def redeem(store,code):
    digest=hashlib.sha256(code.replace("-","").strip().upper().encode("utf8")).hexdigest()
    with store.transaction():
        row=store.db.execute("SELECT user FROM phone_pairs WHERE digest=? AND expires>?",(digest,time.time())).fetchone()
        if not row:raise ValueError(tr('Код қате немесе мерзімі аяқталған.'))
        store.db.execute("DELETE FROM phone_pairs WHERE digest=?",(digest,))
    return row["user"]

