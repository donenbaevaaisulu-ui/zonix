"""Almaty weather and opt-in device location for the Windows application."""
import base64
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from almaty import map_data

FORECAST_URL = (
    "https://api.open-meteo.com/v1/forecast?latitude=43.23&longitude=76.92"
    "&current=temperature_2m,relative_humidity_2m,rain,showers&minutely_15=rain,showers"
    "&hourly=precipitation_probability,temperature_2m,relative_humidity_2m&forecast_days=2&timeformat=unixtime&timezone=UTC"
)
ALMATY = timezone(timedelta(hours=5))


def forecast_snapshot(data, now):
    current = data["current"]
    age = now - current["time"]
    if not -900 <= age <= 5400:
        raise ValueError("outdated forecast")
    temperature = float(current["temperature_2m"])
    raining = current["rain"] + current["showers"] >= 0.1
    hourly = dict(zip(data["hourly"]["time"], data["hourly"]["precipitation_probability"], strict=True))
    slots = data["minutely_15"]
    amounts = list(zip(slots["time"], slots["rain"], slots["showers"], strict=True))
    if not any(now < end <= now + 3600 for end, _, _ in amounts):
        raise ValueError("missing forecast horizon")
    onset = None
    for end, rain, showers in amounts:
        # Rain totals refer to the preceding 15-minute interval.
        start = end - 900
        probability = hourly.get(end - end % 3600)
        if now < start <= now + 3600 and rain is not None and showers is not None:
            if rain + showers >= 0.1 and probability is not None and probability >= 50:
                onset = start
                break
    hourly_data=data["hourly"]
    trend=[(when,float(temp),int(humidity)) for when,temp,humidity in zip(hourly_data["time"],hourly_data.get("temperature_2m",[]),hourly_data.get("relative_humidity_2m",[]))
           if now <= when <= now+6*3600 and temp is not None and humidity is not None]
    return {"temperature":temperature,"humidity":current.get("relative_humidity_2m"),"trend":trend, "raining":raining, "onset":None if raining else onset,
            "time":current["time"], "received":now}


def weather_text(snapshot, lang="kk", now=None):
    now = time.time() if now is None else now
    index = {"kk":0,"ru":1,"en":2}[lang]
    if not snapshot or now - snapshot["received"] > 1800 or now - snapshot["time"] > 5400:
        return ("Алматының жаңа болжамы әзірге қолжетімсіз.", "Свежий прогноз для Алматы пока недоступен.",
                "A fresh Almaty forecast is currently unavailable.")[index]
    temp = f'{snapshot["temperature"]:.0f} °C'
    if snapshot["raining"]:
        condition = ("Қазір жаңбыр жауып тұр.", "Сейчас идёт дождь.", "It is raining now.")
    elif snapshot["onset"] and snapshot["onset"] > now:
        t = datetime.fromtimestamp(snapshot["onset"], ALMATY).strftime("%H:%M")
        condition = (f"Жаңбыр шамамен {t}-де басталуы мүмкін.", f"Дождь ожидается около {t}.",
                     f"Rain is expected around {t}.")
    else:
        condition = ("Алдағы сағатқа жаңбыр ескертуі жоқ.", "На ближайший час предупреждения о дожде нет.",
                     "There is no rain alert for the next hour.")
    return f'{("Алматы","Алматы","Almaty")[index]} · {temp}. {condition[index]}'


class Weather(QObject):
    updated = Signal()
    def __init__(self, parent):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.timer = QTimer(self)
        self.timer.setInterval(10 * 60 * 1000)
        self.timer.timeout.connect(self.refresh)
        self.snapshot = None
        self.busy = False
        self.error = False

    def start(self):
        self.timer.start()
        if not self.snapshot or time.time() - self.snapshot["received"] > 600:
            self.refresh()

    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.error = False
        self.updated.emit()
        request = QNetworkRequest(QUrl(FORECAST_URL))
        request.setTransferTimeout(12000)
        result = self.network.get(request)
        def finished():
            try:
                if result.error() != result.NetworkError.NoError:
                    raise ValueError("network")
                self.snapshot = forecast_snapshot(json.loads(bytes(result.readAll())), time.time())
            except (TypeError, KeyError, ValueError, OverflowError):
                self.error = True
            finally:
                result.deleteLater()
                self.busy = False
                self.updated.emit()
        result.finished.connect(finished)


LOCATION_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Device
$watch = New-Object System.Device.Location.GeoCoordinateWatcher ([System.Device.Location.GeoPositionAccuracy]::High)
try {
    $watch.Start($false)
    $deadline = [DateTimeOffset]::UtcNow.AddSeconds(24)
    do {
        if ($watch.Permission -eq 'Denied') { throw 'denied' }
        $reading = $watch.Position
        if (-not $reading.Location.IsUnknown -and $reading.Timestamp -gt [DateTimeOffset]::UtcNow.AddMinutes(-5)) {
            [PSCustomObject]@{lat=$reading.Location.Latitude;lon=$reading.Location.Longitude;accuracy=$reading.Location.HorizontalAccuracy} | ConvertTo-Json -Compress
            exit 0
        }
        Start-Sleep -Milliseconds 250
    } while ([DateTimeOffset]::UtcNow -lt $deadline)
    throw 'unavailable'
} finally { $watch.Dispose() }
"""


class Location(QObject):
    result = Signal(object, str)
    def __init__(self, parent):
        super().__init__(parent)
        self.process = None

    def cancel(self):
        process, self.process = self.process, None
        if process:
            process.kill()

    def request(self):
        if self.process:
            return
        if os.name != "nt":
            self.result.emit(None, "unavailable")
            return
        process = self.process = QProcess(self)
        def finish(*args):
            if self.process is not process:
                process.deleteLater()
                return
            self.process = None
            coords = None
            status = "unavailable"
            if b"denied" in bytes(process.readAllStandardError()).lower():
                status = "denied"
            try:
                data = json.loads(bytes(process.readAllStandardOutput()))
                lat, lon = float(data["lat"]), float(data["lon"])
                if -90 <= lat <= 90 and -180 <= lon <= 180:
                    coords = (lat, lon)
                    status = "ok"
            except (ValueError, TypeError, KeyError):
                pass
            self.result.emit(coords, status)
            process.deleteLater()
        process.finished.connect(finish)
        process.errorOccurred.connect(lambda err: finish() if err == QProcess.FailedToStart else None)
        timeout = QTimer(process)
        timeout.setSingleShot(True)
        timeout.timeout.connect(process.kill)
        timeout.start(32000)
        encoded = base64.b64encode(LOCATION_SCRIPT.encode("utf-16-le")).decode("ascii")
        system = os.environ.get("SystemRoot", r"C:\Windows")
        process.start(os.path.join(system, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
                      ["-NoProfile", "-NonInteractive", "-EncodedCommand", encoded])


def gps_distances(coords):
    lat, lon = map(math.radians, coords)
    result = {}
    for sid, station in enumerate(map_data()["pois"], 1):
        other, lng = map(math.radians, (station["lat"], station["lon"]))
        h = math.sin((other-lat)/2)**2 + math.cos(lat)*math.cos(other)*math.sin((lng-lon)/2)**2
        result[sid] = round(12742000 * math.asin(math.sqrt(min(1.0,h))))
    return result

