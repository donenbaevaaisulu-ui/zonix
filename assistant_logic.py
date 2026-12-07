"""Offline bilingual intent retrieval and recommendations from current SQLite stock."""
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from forecast import SITES, STATIONS
from almaty import map_data,point,resolve_code


ALIASES = (("бас корпус","главный корпус"),("кітапхана","библиотек"),("зертхана","лаборатор"),
           ("жатақхана","общежити","студенттер үйі"),("сауда орталы","тц","трц","торговый центр","atakent mall"),
           ("аялдама","остановк"),("көрме","выставк","атакент-экспо"),("емхана","поликлиник"))
EXAMPLES = {
    "near": ["Ең жақын бокс қайда","Жақын жердегі бокстарды тап","Қасыма жақын станция","Жақын маңда қай жерден аламын",
             "Ближайший бокс","Какой пункт рядом со мной","Где поблизости есть станция","жакын бокс","қай станция жақын"],
    "stock": ["Бос қолшатырлар","Бос станциялар","Бос қолшатыр қайда бар","Қолшатыр қоры қанша","Қай бокста қолшатыр бар",
              "Свободные зонты","Где есть зонтики","Наличие зонтов на станциях","бос бокстар","бос бокс бар ма"],
    "return": ["Қайтаруға бос орын","Қолшатырды қайда қайтарамын","Қайтаруға бос ұяшықтар","Бокста бос ұяшық бар ма",
               "Где вернуть зонт","Свободные ячейки для возврата","Куда сдать зонтик","қайтару","вернуть"],
    "empty": ["Қай бокста қолшатыр қалмады","Қоры таусылған бокстар","Босап қалған станциялар","Қай станцияда қолшатыр жоқ",
              "Пустые станции","Где закончились зонты","Где нет зонтов"],
    "best": ["Қайсысы тиімді","Тиімді нұсқа ұсын","Қай жерден алған дұрыс","Маған қандай бокс ұсынасың",
             "Қайтаруға қай жер тиімді","Что выгоднее","Какой бокс лучше выбрать","Посоветуй удобную станцию","не тиімді"],
    "price": ["Бағасы қанша","Қанша теңге төлеймін","Тариф қандай","Төлемді қалай төлеймін","Төлем қайда","Сколько стоит аренда","Как оплатить","Стоимость минуты"],
    "forecast": ["ЖИ сұраныс болжамы","Қай жерде тапшылық күтіледі","Бір сағатта қанша керек","Какой прогноз спроса","Где ожидается нехватка"],
    "location": ["Бокс қай жерде орналасқан","ТЦ ішіндегі бокс қай жерде тұр","Аялдамадағы бокс нақты қай жерде",
                 "Где расположен бокс в здании","Где именно находится бокс"],
    "hello": ["Сәлем","Сәлеметсіз бе","Не істей аласың","Привет","Здравствуй","Помоги","Көмек"],
}


def features(text):
    words=re.findall(r"[\w]+",text.casefold())
    grams=Counter()
    for w in words:
        if w in {"ма","ме","ба","бе","па","пе","бар","ли","и","а"}:continue
        grams[w]+=2
        padded="^"+w+"$"
        for n in (2,3,4):
            grams.update("~"+padded[i:i+n] for i in range(len(padded)-n+1))
    return grams


class IntentModel:
    def __init__(self):
        samples=[(intent,features(line)) for intent,lines in EXAMPLES.items() for line in lines]
        counts=Counter(k for _,words in samples for k in words)
        self.idf={k:1+math.log((len(samples)+1)/(v+1)) for k,v in counts.items()}
        self.unseen_idf=max(self.idf.values())
        self.examples=[(intent,self.vector(words)) for intent,words in samples]

    def vector(self, words):
        v={k:(1+math.log(count))*self.idf.get(k,self.unseen_idf) for k,count in words.items()}
        norm=math.sqrt(sum(x*x for x in v.values())) or 1
        return {k:x/norm for k,x in v.items()}

    def classify(self, text):
        q=self.vector(features(text))
        score,intent=max((sum(q.get(k,0)*v for k,v in ex.items()),intent) for intent,ex in self.examples)
        return intent if score>=0.25 else "unknown"


@lru_cache(maxsize=1)
def intent_model():
    return IntentModel()


def distances(origin):
    return dict(enumerate(map_data()["walk_m"][origin-1],1))


def stated_origin(message):
    # A station mentioned as a destination must not replace the user's location.
    text=message.casefold()
    for sid,aliases in enumerate(ALIASES,1):
        for alias in aliases:
            if re.search(r"\b(?:я\s+(?:в|на|у)|от)\s+"+alias+r"\w*",text) or re.search(
                r"\b"+alias+r"[-\w]*(?:дамын|демін|тамын|темін|нан|нен|дан|ден|тан|тен)\b",text):
                return sid
    return None


def named_station(message):
    for sid,aliases in enumerate(ALIASES,1):
        if any(re.search(r"\b"+a,message.casefold()) for a in aliases):
            return sid
    return None


@dataclass(frozen=True)
class Answer:
    text: str
    station: int | None = None
    needs_origin: bool = False


def kazakh_reply(message, origin, stocks, demand, scenario, has_rental):
    intent=intent_model().classify(message)
    wording=message.casefold()
    if intent=="stock" and any(w in wording for w in ("жақын","жакын","ближайш","рядом")):
        intent="near"
    free={r["id"]:r["available"] for r in stocks}
    docks={r["id"]:r["capacity"]-r["used"] for r in stocks}
    names=lambda sid:f"BX-{sid:02} · {STATIONS[sid-1]}"
    qr_sid=resolve_code(message)
    if qr_sid:
        p=point(qr_sid)
        return Answer(f"BX-{qr_sid:02} · {p['name']}. Алматы, {p['address']}. Қазір {free[qr_sid]} бос қолшатыр және {docks[qr_sid]} қайтару ұяшығы бар.",qr_sid)
    specific=named_station(message)
    if intent=="location":
        sid=specific or origin
        if sid is None:return Answer("Қай боксты іздеп тұрсыз? Мысалы, «ТЦ ішіндегі бокс қай жерде?» деп жазыңыз.")
        p=point(sid)
        return Answer(f"{names(sid)}. Алматы, {p['name']}, {p['address']}. {SITES[sid-1][1]} Қазір {free[sid]} бос қолшатыр және {docks[sid]} бос ұяшық бар.",sid)
    if intent=="price":
        return Answer("Барлық бокста басталған әр минутқа 30 ₸. Мысалы, 5 минутқа 150 ₸. Байланыстырылған демо картадан немесе әмияннан сома қолшатыр қайтарылғанда автоматты түрде есептеледі.")
    if intent=="empty":
        empty=[names(s) for s in free if free[s]==0]
        return Answer("Қолшатыр қалмаған бокстар: "+", ".join(empty)+"." if empty else "Қазір барлық бокста жалға алуға қолшатыр бар.")
    if intent=="forecast":
        hour,rain,footfall=scenario
        sid=max(free,key=lambda s:demand[s]-free[s])
        gap=max(0,demand[sid]-free[sid])
        return Answer(f"Сценарий: {hour:02}:00, жауын {rain:g} мм/сағ, адам ағыны {footfall} адам/сағ. "
                      f"kNN келесі сағатта барлығы {sum(demand.values())} қолшатыр сұралады деп болжайды. "
                      +(f"Ең үлкен болжамды тапшылық {STATIONS[sid-1]} боксында: қор {free[sid]}, сұраныс {demand[sid]}, жетіспеуі мүмкін {gap} дана." if gap else "Болжам бойынша барлық бокста қор жеткілікті."),sid)
    if intent in ("hello","unknown"):
        intro="Сәлем! Мен ZIA көмекшісімін." if intent=="hello" else "Сұрағыңызды нақтылай аласыз ба?"
        return Answer(intro+" Бос қолшатырды, қайтаруға ұяшықты немесе сізге жақын боксты тауып беремін.")
    if intent=="stock":
        if specific:
            return Answer(f"{names(specific)}: жалға алуға {free[specific]} қолшатыр, қайтаруға {docks[specific]} бос ұяшық бар. {SITES[specific-1][1]}",specific)
        return Answer("Қазір жалға алуға бос қолшатырлар:\n"+"\n".join(f"{names(s)} — {free[s]} дана" for s in free))
    want_return=intent=="return" or ((intent in ("near","best")) and has_rental)
    if intent in ("best","near") and any(v in wording for v in ("қайтар","верну","сдать")):want_return=True
    supply=docks if want_return else free
    valid=[s for s in supply if supply[s]>0]
    if not valid:
        return Answer("Барлық бокстың қайтару ұяшықтары толы." if want_return else "Қазір бокстарда бос қолшатыр жоқ.")
    unit="бос ұяшық" if want_return else "бос қолшатыр"
    if origin is None:
        if intent=="return":
            return Answer("Қайтаруға бос ұяшықтар:\n"+"\n".join(f"{names(s)} — {docks[s]}" for s in valid)+
                          "\n\nЕң жақынын анықтау үшін тұрған орныңызды таңдаңыз.",needs_origin=True)
        return Answer("Қай жерде тұрсыз? Жоғарыдағы «Тұрған жеріңіз» тізімінен нүктені таңдаңыз. Сол жерден жаяу баратын ыңғайлы боксты есептеймін.",needs_origin=True)
    walk=distances(origin)
    valid.sort(key=lambda s:(walk[s],-supply[s],s))
    sid=valid[0]
    def distance_text(s):
        if walk[s]==0:return "сіз тұрған нүктеде"
        return f"шамамен {walk[s]} м, жаяу {math.ceil(walk[s]/75)} мин"
    if intent=="best":
        nearest=sid
        nearby=[s for s in valid if walk[s]<=walk[sid]+225]
        ranking=lambda s: (demand[s]-free[s] if want_return else free[s]-demand[s],-walk[s])
        alternative=max(nearby,key=ranking)
        if want_return:
            text=(f"Уақыт пен төлемді үнемдеу үшін {names(nearest)} ыңғайлы: {distance_text(nearest)}, "
                  f"{docks[nearest]} бос ұяшық бар. Тариф қайтарғанға дейін 30 ₸/мин.")
            if alternative!=nearest and demand[alternative]>free[alternative]:
                text+=f" Қорды толықтырғыңыз келсе, {STATIONS[alternative-1]} боксында болжам {demand[alternative]}, қор {free[alternative]} дана. Ол {walk[alternative]-walk[nearest]} м алысырақ."
            return Answer(text,nearest)
        sid=alternative if free[nearest]<demand[nearest] and free[alternative]>demand[alternative] else nearest
        text=(f"Жалға алуға {names(sid)} ұсынамын: {distance_text(sid)}, {free[sid]} қолшатыр бар. "
              f"Келесі сағатқа болжам {demand[sid]} дана. ")
        text+=(f"Бұл ең жақын бокстан {walk[sid]-walk[nearest]} м алысырақ, бірақ қоры болжанған сұраныстан артық."
               if sid!=nearest else "Бұл — бос қолшатыры бар ең жақын бокс.")
        return Answer(text+" Барлық бокста тариф бірдей.",sid)
    options=[f"{names(s)} — {distance_text(s)}, {supply[s]} {unit}." for s in valid[:3]]
    return Answer(("Қайтаруға ыңғайлы бокстар:" if want_return else "Қолшатыр алуға жақын бокстар:")+"\n"+"\n".join(options),sid)


def reply(*args,**kwargs):
    from zia_chat import reply as multilingual_reply
    return multilingual_reply(*args,**kwargs)
