"""Station overview and city weather alongside the interactive Almaty map."""
from datetime import datetime
import time
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QFont,QLinearGradient,QPainter,QPainterPath,QPen
from PySide6.QtWidgets import QBoxLayout,QFrame,QGridLayout,QHBoxLayout,QLabel,QVBoxLayout,QWidget
from locale_ui import tr
from zia_services import ALMATY

def line(text,size=13,color="#D4E7F5",bold=False):
    lab=QLabel(text);lab.setWordWrap(True)
    lab.setStyleSheet(f"background:transparent;color:{color};font-size:{size}px;font-weight:{700 if bold else 400};")
    return lab

def panel():
    frame=QFrame();frame.setObjectName("networkCard")
    frame.setStyleSheet("QFrame#networkCard{background:#123752;border:1px solid #254B68;border-radius:14px;}")
    lay=QVBoxLayout(frame);lay.setContentsMargins(15,14,15,14);lay.setSpacing(8)
    return frame,lay

class WeatherPlot(QWidget):
    def __init__(self):
        super().__init__();self.values=[];self.setFixedHeight(92)

    def paintEvent(self,event):
        if len(self.values)<2:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        font=QFont("Segoe UI");font.setPixelSize(10);p.setFont(font)
        w=self.width();times=[s[0] for s in self.values]
        for column,color,unit,y in ((1,"#F6BB81","°",2),(2,"#71D5FA","%",38)):
            values=[s[column] for s in self.values];lo=min(values);hi=max(values)
            xmin,xmax=4,w-54
            coords=[QPointF(xmin+(xmax-xmin)*(t-times[0])/(times[-1]-times[0]),y+26-(v-lo)/(hi-lo or 1)*20 if hi!=lo else y+15) for t,v in zip(times,values)]
            path=QPainterPath(coords[0])
            for left,right in zip(coords,coords[1:]):
                mid=(left.x()+right.x())/2;path.cubicTo(QPointF(mid,left.y()),QPointF(mid,right.y()),right)
            fill=QPainterPath(path);fill.lineTo(xmax,y+30);fill.lineTo(xmin,y+30);fill.closeSubpath()
            wash=QLinearGradient(0,y,0,y+30);peak=QColor(color);peak.setAlpha(80);wash.setColorAt(0,peak);wash.setColorAt(1,QColor(16,59,82,0))
            p.fillPath(fill,wash);p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor(color),1.8));p.drawPath(path)
            p.drawText(QRectF(xmax+3,y,w-xmax-3,30),Qt.AlignCenter,f"{lo:g}–{hi:g}{unit}" if hi!=lo else f"{lo:g}{unit}")
        p.setPen(QColor("#BBD2E2"))
        for idx,align in ((0,Qt.AlignLeft),(-1,Qt.AlignRight)):
            p.drawText(QRectF(4,72,w-56,18),align|Qt.AlignVCenter,datetime.fromtimestamp(times[idx],ALMATY).strftime("%H:%M"))
        p.end()

class NetworkPanel(QWidget):
    def __init__(self,stocks,inventory,weather):
        super().__init__()
        v=QVBoxLayout(self);v.setContentsMargins(0,0,0,0);v.setSpacing(10)
        status,section=panel();v.addWidget(status)
        section.addWidget(line(tr("Желі күйі"),17,"white",True))
        grid=QGridLayout();grid.setSpacing(6);section.addLayout(grid)
        self.numbers=[]
        counts=[(tr("Барлық қолшатыр"),len(inventory)),(tr("Жалға берілді"),sum(r["station"] is None for r in inventory)),
                (tr("Бос қолшатырлар"),sum(r["available"] for r in stocks.values())),(tr("Қызмет көрсетуде"),sum(bool(r["maintenance"]) for r in inventory))]
        for i,(caption,number) in enumerate(counts):
            cell=QFrame();cell.setObjectName("stockCell");cell.setStyleSheet("QFrame#stockCell{background:#0B2B46;border-radius:8px;}")
            col=QVBoxLayout(cell);col.setContentsMargins(9,7,9,6);col.setSpacing(0)
            col.addWidget(line(caption,12));value=line(str(number),23,"#84DAFF",True);col.addWidget(value);self.numbers.append(value);grid.addWidget(cell,i//2,i%2)
        weather_card,layout=panel();v.addWidget(weather_card,1)
        layout.addWidget(line(tr("Алматыдағы ауа райы"),16,"white",True))
        numbers=QHBoxLayout();layout.addLayout(numbers)
        self.temp=line("—",24,"#FFD2A3",True);self.humidity=line("—",24,"#78D9FF",True)
        for value,key in ((self.temp,"Температура"),(self.humidity,"Ылғалдылық")):
            group=QVBoxLayout();group.addWidget(value);group.addWidget(line(tr(key),11));numbers.addLayout(group)
        self.plot=WeatherPlot();layout.addWidget(self.plot)
        self.note=line("",11,"#BFD4E4");layout.addWidget(self.note)
        self.weather=weather
        weather.updated.connect(self.refresh)
        self.refresh()

    def refresh(self):
        s=self.weather.snapshot
        fresh=bool(s and time.time()-s["received"]<=1800 and time.time()-s["time"]<=5400)
        self.temp.setText(f"{s['temperature']:.0f} °C" if fresh else "—")
        self.humidity.setText(f"{s['humidity']} %" if fresh and s.get("humidity") is not None else "—")
        self.plot.values=s.get("trend",[]) if fresh else []
        self.plot.setVisible(len(self.plot.values)>1);self.plot.update()
        if fresh:
            note="Open-Meteo · "+datetime.fromtimestamp(s["time"],ALMATY).strftime("%H:%M")
            if self.plot.values:note+=" · "+tr("6 сағаттық болжам")
        else:note=tr("Алматының ауа райы жүктелуде…") if self.weather.busy else tr("Жаңа болжам қолжетімсіз")
        self.note.setText(note)

    def update_stock(self,stocks,inventory):
        for label,value in zip(self.numbers,(len(inventory),sum(r["station"] is None for r in inventory),sum(r["available"] for r in stocks.values()),sum(bool(r["maintenance"]) for r in inventory))):
            label.setText(str(value))

class DashboardSplit(QWidget):
    def __init__(self,map_card,network):
        super().__init__()
        self.box=QBoxLayout(QBoxLayout.LeftToRight,self)
        self.box.setContentsMargins(0,0,0,0);self.box.setSpacing(11)
        self.box.addWidget(map_card,7);self.box.addWidget(network,3)
        self.network=network

    def resizeEvent(self,event):
        super().resizeEvent(event)
        wide=self.width()>=740
        self.box.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)
        self.network.setMinimumWidth(228 if wide else 0)

