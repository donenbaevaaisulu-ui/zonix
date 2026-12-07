"""Reproduce the disclosed simulated dataset. No personal or real weather data."""
import csv
import random
from datetime import date, timedelta
from forecast import DATA_FILE, HOURS


def generate():
    rng = random.Random(4217)
    transit_rng = random.Random(9731)
    flows = [(0.11,0.19,0.24,0.28), (0.03,0.06,0.09,0.11),
             (0.06,0.10,0.15,0.17), (0.21,0.06,0.04,0.03),
             (0.03,0.07,0.10,0.16), (0.14,0.10,0.16,0.21),
             (0.03,0.08,0.12,0.09), (0.13,0.12,0.07,0.03)]
    with DATA_FILE.open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("date","station","hour","rain_mm","footfall","demand"))
        for i in range(84):
            day = date(2026,8,17)+timedelta(days=i)
            for part,hour in enumerate(HOURS):
                footfall = rng.choice(range(20,201,10)) if day.weekday()<5 else rng.choice(range(30,181,10))
                rain = rng.choice([0,0,0,0.5,1,2,3,4,5,6,8,10])
                for s,flow in enumerate(flows):
                    expected = 0.6 + (0.12+0.78*rain/(rain+2.0))*footfall*flow[part]
                    noise_rng = rng if s < 4 else transit_rng
                    demand = max(0,round(expected+noise_rng.gauss(0,0.65+0.13*expected**0.5)))
                    writer.writerow((day.isoformat(),s+1,hour,rain,footfall,demand))


if __name__ == "__main__":
    generate()
