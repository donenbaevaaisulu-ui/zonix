"""Personal OpenAI connection for the local Windows ZIA client."""
import ctypes
from ctypes import wintypes
import json
import os
import re
from PySide6.QtCore import QObject, QUrl, Signal, QTimer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from assistant_logic import Answer

MODEL = "gpt-5-mini"
ENDPOINT = "https://api.openai.com/v1/responses"
KEY_RE = re.compile(r"sk-[A-Za-z0-9_-]{16,}")

class Blob(ctypes.Structure):
    _fields_ = [("size",wintypes.DWORD),("data",ctypes.POINTER(ctypes.c_ubyte))]

def protect(data,decrypt=False):
    if os.name!="nt": raise OSError("Windows DPAPI unavailable")
    buf=ctypes.create_string_buffer(data)
    src=Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte))); out=Blob()
    fn=ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):
        raise OSError("Windows DPAPI unavailable")
    try:return ctypes.string_at(out.data,out.size)
    finally:
        ctypes.memset(out.data,0,out.size)
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.data,ctypes.c_void_p))

class KeyVault:
    def __init__(self,db):
        self.db=db
        db.execute("CREATE TABLE IF NOT EXISTS zia_keys(owner INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, sealed BLOB NOT NULL)")
    def get(self,uid):
        row=self.db.execute("SELECT sealed FROM zia_keys WHERE owner=?",(uid,)).fetchone()
        if not row:return ""
        try:return protect(row[0],True).decode("ascii")
        except (OSError,ValueError):return ""
    def set(self,uid,key,remember):
        if remember:
            sealed=protect(key.encode("ascii"))
            self.db.execute("INSERT OR REPLACE INTO zia_keys VALUES(?,?)",(uid,sealed))
        else:self.db.execute("DELETE FROM zia_keys WHERE owner=?",(uid,))

def request_body(question,context,lang,history):
    schema={"type":"object","properties":{"answer":{"type":"string"},"station":{"type":["integer","null"]},
             "needs_origin":{"type":"boolean"}},"required":["answer","station","needs_origin"],"additionalProperties":False}
    rules=("You are ZIA, the ZONIX Intelligent Assistant for the Almaty umbrella rental pilot. "
           "Respond warmly and briefly in "+{"kk":"Kazakh","ru":"Russian","en":"English"}[lang]+". "
           "Use only the current facts below for stock, free docks, route ranking, weather and fees. "
           "These are proposed demo stations, not confirmed real installations. Do not invent weather, distances or availability. "
           "Never claim to execute rentals, payment, reservations, or notifications. Payments in the app are simulated. "
           "You can explain how to use the app and answer follow-ups. Do not ask for passwords, card data or API keys. "
           "If location is needed but missing, ask to select the location or press GPS and set needs_origin=true. "
           "station is a single relevant station ID between 1 and 8, otherwise null. "
           "Current local application data: "+json.dumps(context,ensure_ascii=False,separators=(",",":")))
    turns=[{"role":role,"content":content} for role,content in history[-6:]]
    turns.append({"role":"user","content":question})
    return {"model":MODEL,"store":False,"instructions":rules,"input":turns,"max_output_tokens":1400,
            "reasoning":{"effort":"low"},"text":{"format":{"type":"json_schema","name":"zia_answer","strict":True,"schema":schema}}}

def decode_answer(data):
    if data.get("status")!="completed":raise ValueError("incomplete")
    parts=[p["text"] for it in data.get("output",[]) if it.get("type")=="message" for p in it.get("content",[]) if p.get("type")=="output_text"]
    obj=json.loads("".join(parts)); answer=obj["answer"];sid=obj["station"]
    if not isinstance(answer,str) or not answer.strip():raise ValueError("empty")
    return Answer(answer.strip()[:4000],sid if type(sid) is int and 1<=sid<=8 else None,obj.get("needs_origin") is True)

class OpenAIChat(QObject):
    finished=Signal(object,str)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.net=QNetworkAccessManager(self);self.pending=None
        self.deadline=QTimer(self);self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self._timeout)
    def _timeout(self):
        if self.pending:self.pending.abort()
    def cancel(self):
        p,self.pending=self.pending,None;self.deadline.stop()
        if p:p.abort()
    def send(self,key,body):
        if self.pending is not None:raise RuntimeError("busy")
        req=QNetworkRequest(QUrl(ENDPOINT))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        req.setRawHeader(b"Authorization",b"Bearer "+key.encode("ascii"));req.setRawHeader(b"Content-Type",b"application/json")
        req.setTransferTimeout(45000)
        p=self.pending=self.net.post(req,json.dumps(body,ensure_ascii=False).encode("utf-8"));self.deadline.start(50000)
        def done():
            active=self.pending is p
            if active:self.pending=None;self.deadline.stop()
            try:
                if not active:return
                status=p.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
                if status!=200 or p.error()!=QNetworkReply.NetworkError.NoError:
                    err={401:"key",403:"access",404:"access",429:"limit"}.get(status,"network" if not status or status>=500 else "request")
                    self.finished.emit(None,err);return
                ans=decode_answer(json.loads(bytes(p.readAll())))
                self.finished.emit(ans,"")
            except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):
                if active:self.finished.emit(None,"reply")
            finally:p.deleteLater()
        p.finished.connect(done)
