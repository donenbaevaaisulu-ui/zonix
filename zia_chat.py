"""Language selection, live weather and multilingual ZIA station recommendations."""
import re
from almaty import point, resolve_code
from assistant_logic import ALIASES, Answer, EXAMPLES, distances, intent_model, kazakh_reply, named_station
from zia_services import weather_text

EN = {
    "near":["nearest umbrella station", "what box is closest to me", "find a station nearby"],
    "stock":["where are umbrellas available", "how many umbrellas are available at the mall", "show available umbrellas", "umbrellas in stock"],
    "return":["where can I return an umbrella", "free slots for returns", "where can I drop it off"],
    "empty":["which stations are empty", "no umbrellas left", "stations out of umbrellas"],
    "best":["which option is best", "recommend the most convenient station", "which is better"],
    "forecast":["forecast umbrella demand", "which box will run out", "expected demand"],
    "location":["where is the box inside the mall", "what is the address", "where is the bus stop station"],
    "price":["how much does it cost", "what is the price", "how do I pay", "can I use Apple Pay"],
    "hello":["hello", "hi", "how can you help", "what can you do"],
    "weather":["will it rain", "weather in Almaty", "when will it rain", "is it raining now",
               "жаңбыр жауа ма", "Алматыда ауа райы қандай", "жауын қашан басталады",
               "будет ли дождь", "какая погода", "когда начнётся дождь"],
}
for intent, phrases in EN.items():
    EXAMPLES.setdefault(intent, []).extend(phrases)
EXAMPLES["price"] += ["Картаны қалай байланыстырамын","Как привязать карту","Как работает Apple Pay"]
intent_model.cache_clear()

NAMES = {
    "kk":["Бас корпус","Кітапхана","Зертхана корпусы","Жатақхана","Сауда орталығы","Аялдама","Көрме павильоны","Қалалық емхана"],
    "ru":["Главный корпус","Библиотека","Лабораторный корпус","Общежитие","Atakent Mall","Остановка КазНУ","Атакент-Экспо","Городская поликлиника"],
    "en":["Main building","Library","Laboratory","Residence hall","Atakent Mall","KazNU bus stop","Atakent Expo","City clinic"],
}
ALIASES_EN = ("main building","library","laboratory","dorm|residence hall","mall|shopping cent(?:er|re)","bus stop","expo","clinic")
def specific_station(message):
    return named_station(message) or next((i for i,a in enumerate(ALIASES_EN,1) if re.search(r"\b(?:"+a+r")\b",message,re.I)), None)

def choose_language(message):
    t=message.casefold()
    if re.search("[әіңғүұқөһ]",t) or re.search(r"\b(салем|жакын|бос|кайда|ауа|жауын|аялдама|жок|бар|бер|боксым)\b",t):return "kk"
    if re.search("[а-яё]",t):return "ru"
    if re.search("[a-z]",t):return "en"
    return "kk"

def reply(message, origin, stocks, demand, scenario, has_rental, *, language="auto", gps=None, weather=None):
    lang=choose_language(message) if language=="auto" else language
    def tr(kk,ru,en):return {"kk":kk,"ru":ru,"en":en}[lang]
    intent=intent_model().classify(message)
    t=message.casefold()
    if re.search(r"\b(?:weather|rain(?:ing|y)?|погод\w*|дожд\w*|жаңбыр\w*|жауын\w*|ауа\s*рай\w*)\b",t) and not re.search(r"сұраныс|спрос|demand",t):
        intent="weather"
    if intent=="weather":return Answer(weather_text(weather,lang))
    if lang=="kk" and gps is None:
        return kazakh_reply(message,origin,stocks,demand,scenario,has_rental)
    available={r["id"]:r["available"] for r in stocks}
    docks={r["id"]:r["capacity"]-r["used"] for r in stocks}
    def name(s):return f"BX-{s:02} · {NAMES[lang][s-1]}"
    code=resolve_code(message)
    specific=code or specific_station(message)
    if code or intent=="location" or (intent=="stock" and specific):
        s=specific or origin
        if not s:return Answer(tr("Қай боксты іздейсіз?","Какую станцию вы ищете?","Which station are you looking for?"))
        p=point(s)
        return Answer(f"{name(s)} · {p['address']}\n"+tr(f"{available[s]} қолшатыр, {docks[s]} бос ұяшық.",f"Зонтов в наличии — {available[s]}, свободных ячеек — {docks[s]}.",f"Available umbrellas: {available[s]}. Free return slots: {docks[s]}."),s)
    if intent=="price":return Answer(tr("Әр басталған минут 30 ₸. Төлемді қайтарғанда демо картадан немесе әмияннан аламыз.","Каждая начатая минута стоит 30 ₸. При возврате сумма автоматически списывается с привязанной демо-карты или кошелька.","Each started minute costs ₸30. On return, the linked demo card or wallet is charged automatically."))
    if intent=="empty":
        names=", ".join(name(s) for s in available if not available[s])
        return Answer(tr("Қоры таусылған бокстар","Пустые станции","Stations out of umbrellas")+" · "+names if names else tr("Барлық бокста қолшатыр бар.","Зонты есть на всех станциях.","All stations have umbrellas available."))
    if intent=="forecast":
        s=max(available,key=lambda s:demand[s]-available[s])
        return Answer(tr("Келесі сағатқа сұраныс","Прогноз спроса на следующий час","Estimated demand for the next hour")+f" · {sum(demand.values())}.\n{name(s)} · "+tr("болжам","прогноз","forecast")+f" {demand[s]}, "+tr("қор","в наличии","in stock")+f" {available[s]}.",s)
    if intent in ("hello","unknown"):
        return Answer(tr("Мен ZIA көмекшісімін. Жаңбыр, бос қолшатыр, тариф немесе жақын бокс туралы сұраңыз.","Я ZIA. Спросите меня о дожде, свободных зонтах, тарифе или ближайшей станции.","I'm ZIA. Ask me about rain, umbrella availability, pricing or the nearest station."))
    if intent=="stock" and any(v in t for v in ("nearest","nearby","рядом","ближайш","жақын")):intent="near"
    returning=intent=="return" or (intent in ("best","near") and (has_rental or any(v in t for v in ("қайтар","верну","сдать","return"))))
    supply=docks if returning else available
    unit=tr("бос ұяшық","свободных ячеек","free return slots") if returning else tr("бос қолшатыр","зонтов в наличии","available umbrellas")
    if intent=="stock":return Answer("\n".join(f"{name(s)} — {unit}: {supply[s]}" for s in supply))
    valid=[s for s in supply if supply[s]>0]
    if not valid:return Answer(tr("Барлық бокста","На всех станциях","Across all stations")+f" · {unit}: 0.")
    dist=gps if gps is not None else distances(origin) if origin else None
    if dist is None:
        lead=("\n".join(f"{name(s)} — {unit}: {supply[s]}" for s in valid)+"\n\n") if returning else ""
        return Answer(lead+tr("Қай жерде тұрсыз? GPS батырмасын басыңыз немесе тұрған орныңызды таңдаңыз.","Включите GPS или выберите своё местоположение в списке.","Use GPS or select your current location from the list."),needs_origin=True)
    valid.sort(key=lambda s:(dist[s],-supply[s],s))
    sid=valid[0]
    if intent=="best" and not returning:
        nearby=[s for s in valid if dist[s]<=dist[sid]+225]
        alt=max(nearby,key=lambda s:(available[s]-demand[s],-dist[s]))
        if available[sid]<demand[sid] and available[alt]>demand[alt]:sid=alt
    route=tr("түзу сызықпен","по прямой","straight-line") if gps is not None else tr("жаяу","пешком","walking")
    def line(s):return f"{name(s)} — {dist[s]} m ({route}) · {unit}: {supply[s]}"
    if intent=="best":
        return Answer(line(sid)+"\n"+(tr("Жақын боксқа қайтарсаңыз, минуттық төлем ертерек тоқтайды.","Возврат на ближайшей станции раньше останавливает поминутную оплату.","Returning to the closest station stops the per-minute charge sooner.") if returning else tr("Болжанған сұраныс","Прогноз спроса","Forecast demand")+f": {demand[sid]}. "+tr("Барлық бокста тариф бірдей.","Тариф одинаков на всех станциях.","The rate is the same at every station.")),sid)
    return Answer("\n".join(line(s) for s in valid[:3]),sid)

