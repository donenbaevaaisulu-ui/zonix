from locale_ui import LANGUAGES,localized_point,set_language,tr
"""Native Flet companion served to nearby Android and iOS devices for the contest demo."""
import asyncio
import html
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote
import flet as ft
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import HTMLResponse
from flet_web.fastapi import FletApp, app_manager
from phone_link import PORT, redeem
from almaty import point
from storage import Store
from forecast import SITES

ASSETS=Path(__file__).parent
APPLE="https://apps.apple.com/app/flet/id1624979699"
ANDROID="https://play.google.com/store/apps/details?id=com.appveyor.flet"

def mobile_view(page, sid, folder):
    # Only async callbacks touch this connection, on the same Flet event-loop thread.
    db=Store(folder)
    uid=None
    language="kk"
    typed_code=""
    status=""
    page.title=tr('ZONIX · Алматы')
    page.theme_mode=ft.ThemeMode.LIGHT
    page.bgcolor="#F1F6FA"
    page.padding=24
    page.scroll=ft.ScrollMode.AUTO
    async def close_db(e):db.db.close()
    page.on_close=close_db
    def render():
        set_language(language)
        page.title=tr('ZONIX · Алматы')
        p=localized_point(sid)
        s=db.stocks()[sid-1]
        active=db.active(uid) if uid else None
        station_name=f"BX-{sid:02} · {p['name']}"
        pair=ft.TextField(label=tr('Бір реттік қосу коды'),value=typed_code,max_length=9,autocorrect=False)
        async def switch(e):
            nonlocal language,typed_code,status
            language=e.control.data
            typed_code=pair.value or ""
            status=""
            render()
        controls=[
            ft.Row([ft.Image(src=(ASSETS/"emblem.png").read_bytes(),width=56,height=56),
                    ft.Text("ZONIX",size=30,weight=ft.FontWeight.BOLD,color="#102A43")]),
            ft.Text("ZONIX — Take. Use. Return.",size=17,color="#315B78"),
            ft.Row([ft.TextButton(name,data=code,on_click=switch,disabled=code==language) for code,name in LANGUAGES.items()],wrap=True),
            ft.Text(station_name,size=26,weight=ft.FontWeight.BOLD),
            ft.Text(p["address"]+"\n"+tr(SITES[sid-1][1])),
            ft.Container(content=ft.Text(tr('Бос қолшатыр   {0}     ·     Бос ұяшық   {1}').format(s['available'], s['capacity'] - s['used']),size=17,weight=ft.FontWeight.BOLD),bgcolor="#DAEDFA",padding=16,border_radius=16),
        ]
        async def act(callback):
            nonlocal status
            set_language(language)
            try:status=callback()
            except (ValueError,sqlite3.Error) as err:status=str(err)
            render()
        async def pair_phone(e):
            nonlocal uid
            def linked():
                nonlocal uid
                uid=redeem(db,pair.value or "")
                return tr('Телефон аккаунтыңызға қосылды.')
            await act(linked)
        async def borrow(e):
            await act(lambda:db.borrow(uid,sid)+tr(' · Қолшатыр жалға алынды.'))
        async def finish(e):
            def settle():
                minutes,amount=db.finish(uid,sid,active["id"])
                return tr('Қолшатыр қайтарылды. Түбіртек · {0} мин · {1} ₸.').format(minutes, amount)
            await act(settle)
        async def refresh(e):render()
        if uid is None:
            controls += [ft.Text(tr('Жалға алу үшін компьютердегі жеке кабинеттен «Телефонды қосу» кодын алыңыз.')),pair,ft.Button(tr('Телефонды қосу'),on_click=pair_phone)]
        else:
            controls.append(ft.Text(tr('Аккаунт · ')+db.profile(uid)["login"]))
            if not active and not db.method(uid):
                controls.append(ft.Text(tr('Компьютердегі «Төлем тәсілі» бөлімінен демо картаңызды немесе әмияныңызды байланыстырыңыз.')))
            else:
                controls.append(ft.Text(tr('Қолшатыр {0} · 30 ₸/мин').format(active['code']) if active else tr('Әр басталған минут · 30 ₸. Қайтарғанда демо автотөлем орындалады.')))
                controls.append(ft.Button(tr('Осы боксқа қайтаруды растау') if active else tr('Осы бокстан жалға алуды растау'),on_click=finish if active else borrow,disabled=(s["used"]>=s["capacity"] if active else s["available"]==0)))
        if status:controls.append(ft.Text(status,color="#155B4B",weight=ft.FontWeight.BOLD))
        controls.append(ft.Button(tr('Қорды жаңарту'),on_click=refresh))
        page.controls.clear()
        page.add(*controls)
    render()

def create_service(folder, host):
    @asynccontextmanager
    async def lifespan(app):
        await app_manager.start()
        try:yield
        finally:await app_manager.shutdown()
    api=FastAPI(lifespan=lifespan,openapi_url=None,docs_url=None,redoc_url=None)
    @api.get("/b/{code}",response_class=HTMLResponse)
    async def launch(code:str,request:Request):
        if code not in {f"BX-{i:02}" for i in range(1,9)}:raise HTTPException(404)
        base=f"{host}:{PORT}/station/{code}"
        ios="flet://flet-host/"+quote("http://"+base,safe="")
        android="https://android.flet.dev/"+quote(base,safe="/")
        supported=[item.split(";")[0].strip().split("-")[0].lower() for item in request.headers.get("accept-language","").split(",")]
        language=next((lang for lang in supported if lang in LANGUAGES),"kk")
        name=html.escape(localized_point(int(code[-2:]),language)["name"])
        action=tr("ZONIX қолданбасында ашу",language)
        help_text=tr("Телефонға Flet орнатып, компьютермен бір Wi-Fi желісіне қосылыңыз.",language)
        # A user-initiated tap works even on phones that suppress automatic app launches.
        return f"""<!doctype html><html lang="{language}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ZONIX · {code}</title>
        <style>*{{box-sizing:border-box}}body{{background:#eef4f8;color:#102a43;font:17px system-ui;margin:0}}main{{max-width:460px;margin:10vh auto;background:white;padding:32px;border-radius:22px}}img{{width:76px}}a{{color:#185b87}}.open{{background:#163f60;color:white;padding:15px;display:block;border-radius:12px;text-align:center;text-decoration:none}}</style>
        <main><img src="/emblem.png" alt="ZONIX"><p>ZONIX — Take. Use. Return.</p><h1>{name}</h1><p>{code} · {tr("Алматы",language)}</p><a class="open" id="launch" href="{android}">{action}</a><p>{help_text}</p><a href="{APPLE}">App Store</a> · <a href="{ANDROID}">Google Play</a></main>
        <script>const ios=/iPhone|iPad|iPod/.test(navigator.userAgent);const u=ios?'{ios}':'{android}';document.getElementById('launch').href=u;if(ios||/Android/.test(navigator.userAgent))setTimeout(()=>location.assign(u),300);</script></html>"""
    @api.get("/emblem.png")
    async def logo():
        from fastapi.responses import FileResponse
        return FileResponse(ASSETS/"emblem.png")
    @api.websocket("/station/{code}/ws")
    async def session(ws:WebSocket,code:str):
        if code not in {f"BX-{i:02}" for i in range(1,9)}:
            await ws.close(code=1008)
            return
        async def open_page(page):mobile_view(page,int(code[-2:]),folder)
        await FletApp(loop=asyncio.get_running_loop(),executor=app_manager.executor,main=open_page,before_main=None,session_timeout_seconds=600).handle(ws)
    return api

def server_for(folder,host):
    import uvicorn
    return uvicorn.Server(uvicorn.Config(create_service(folder,host),host=host,port=PORT,ws="websockets-sansio",loop="asyncio",http="h11",log_config=None,access_log=False))

def serve(folder,host):
    server_for(folder,host).run()

