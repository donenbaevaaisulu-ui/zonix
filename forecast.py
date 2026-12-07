from locale_ui import tr
"""Campus umbrella demand forecasting, with time-ordered evaluation."""
import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from heapq import nsmallest
from pathlib import Path
from statistics import mean, pstdev


STATIONS = ("Бас корпус", "Кітапхана", "Зертхана корпусы", "Жатақхана", "Сауда орталығы", "Аялдама", "Көрме павильоны", "Қалалық емхана")
CAPACITY = (24, 18, 16, 20, 20, 16, 18, 16)
INITIAL_STOCK = (5, 14, 7, 15, 12, 6, 9, 6)
SITES = (
    ("Университет", "Бас кіреберістегі вестибюльде, сыртқы есіктің ішкі жағында."),
    ("Университет", "Кітапхананың фойесінде, гардеробтың жанында."),
    ("Университет", "Зертхана корпусының ішкі холында, шығаберіс жанында."),
    ("Университет", "Жатақхананың бірінші қабатындағы холда, кезекші орнының жанында."),
    ("Сауда орталығы", "Сауда орталығының ішінде, негізгі шығаберістің ішкі жағында."),
    ("Аялдама", "Кампус аялдамасының жабық павильонында, шатыр астында."),
    ("Көрме орталығы", "Ұсынылатын орын — 11-павильонның ішкі кіреберісі."),
    ("Емхана", "Ұсынылатын орын — емхана фойесінде, шығаберістің ішкі жағында."),
)
HOURS = (9, 12, 15, 18)
DATA_FILE = Path(__file__).with_name("campus_demo.csv")


@dataclass(frozen=True)
class Observation:
    day: date
    station: int
    hour: int
    rain: float
    footfall: int
    demand: int

    @property
    def features(self):
        return self.hour, self.rain, self.footfall


def load_history(path=DATA_FILE):
    fields = {"date", "station", "hour", "rain_mm", "footfall", "demand"}
    result = []
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        if not fields.issubset(rows.fieldnames or []):
            raise ValueError(tr('CSV бағандары: date, station, hour, rain_mm, footfall, demand.'))
        for line, row in enumerate(rows, 2):
            try:
                obs = Observation(date.fromisoformat(row["date"]), int(row["station"]),
                                  int(row["hour"]), float(row["rain_mm"]),
                                  int(row["footfall"]), int(row["demand"]))
                key = obs.day, obs.station, obs.hour
                if not (1 <= obs.station <= len(STATIONS) and obs.hour in HOURS and
                        0 <= obs.rain <= 20 and 0 <= obs.footfall <= 500 and
                        0 <= obs.demand <= 500 and key not in seen):
                    raise ValueError
            except (TypeError, ValueError) as error:
                raise ValueError(tr('CSV файлының {0}-жолындағы деректерді тексеріңіз.').format(line)) from error
            seen.add(key)
            result.append(obs)
    return sorted(result, key=lambda r: r.day)


class Neighbors:
    """Fit standardization on training rows and retain examples per station."""
    def __init__(self, rows, k=7):
        self.k = k
        self.examples = defaultdict(list)
        if not rows:
            raise ValueError(tr('Оқыту деректері бос.'))
        self.scales = [pstdev(values) or 1 for values in zip(*(r.features for r in rows))]
        for r in rows:
            self.examples[r.station].append((r.features, r.demand))
        if any(len(self.examples[i]) < k for i in range(1, len(STATIONS)+1)):
            raise ValueError(tr('Әр станцияға оқу бөлігінде кемінде 7 бақылау қажет.'))

    def predict(self, station, hour, rain, footfall):
        query = hour, rain, footfall
        distances = ((math.sqrt(sum(((a-b)/scale)**2 for a,b,scale in
                                     zip(features, query, self.scales))), demand)
                     for features, demand in self.examples[station])
        nearby = nsmallest(self.k, distances, key=lambda pair: pair[0])
        exact = [target for distance, target in nearby if distance == 0]
        if exact:
            return mean(exact)
        weights = [1 / distance for distance, _ in nearby]
        return sum(w * pair[1] for w, pair in zip(weights, nearby)) / sum(weights)


class Forecast:
    def __init__(self, path=DATA_FILE):
        rows = load_history(path)
        days = sorted({r.day for r in rows})
        if len(days) < 14:
            raise ValueError(tr('Бағалау үшін кемінде 14 күннің тарихы қажет.'))
        self.test_days = max(3, len(days)//6)
        split = days[-self.test_days]
        training = [r for r in rows if r.day < split]
        test = [r for r in rows if r.day >= split]
        validation = Neighbors(training)
        historic = defaultdict(list)
        for r in training:
            historic[r.station, r.hour].append(r.demand)
        avg = {s: mean(y for _, y in pairs) for s, pairs in validation.examples.items()}
        self.mae = mean(abs(validation.predict(r.station, *r.features)-r.demand) for r in test)
        self.baseline = mean(abs((mean(historic[r.station,r.hour]) if historic[r.station,r.hour]
                                  else avg[r.station])-r.demand) for r in test)
        self.train_count, self.test_count, self.days = len(training), len(test), len(days)
        self.model = Neighbors(rows)

    def demands(self, hour, rain, footfall):
        return {i: int(self.model.predict(i, hour, rain, footfall)+0.5) for i in range(1,len(STATIONS)+1)}


def plan_moves(stock, demand, room):
    """Allocate surplus umbrellas to the greatest unmet demand, respecting docks."""
    remaining = stock.copy()
    moves = []
    for dst in sorted(demand, key=lambda s: demand[s]-stock[s], reverse=True):
        for src in sorted(stock, key=lambda s: remaining[s]-demand[s], reverse=True):
            qty = min(demand[dst]-remaining[dst], remaining[src]-demand[src],
                      room[dst]-(remaining[dst]-stock[dst]))
            if src != dst and qty > 0:
                moves.append((src, dst, qty))
                remaining[src] -= qty
                remaining[dst] += qty
    shortage = lambda counts: sum(max(0, demand[s]-counts[s]) for s in demand)
    return moves, shortage(stock), shortage(remaining)
