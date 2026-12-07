"""Offline interface translations. A phone session has its own language context."""
import json
from contextvars import ContextVar
from pathlib import Path

LANGUAGES={"kk":"Қазақша","ru":"Русский","en":"English"}
_language=ContextVar("zonix_language",default="kk")
_catalog=json.loads(Path(__file__).with_name("translations.json").read_text("utf-8"))

def set_language(code):
    _language.set(code if code in LANGUAGES else "kk")

def tr(source,lang=None):
    selected=lang or _language.get()
    if selected=="kk":return source
    row=_catalog.get(source)
    return row[selected] if row else source

def localized_point(station,lang=None):
    from almaty import point
    result=dict(point(station))
    for key in ("name","address"):result[key]=tr(result[key],lang)
    return result

