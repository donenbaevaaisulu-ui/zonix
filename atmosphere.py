"""Lightweight native rain, an animated emblem opener and sidebar icons."""
import math
import random
from pathlib import Path
from PySide6.QtCore import QPointF,QRectF,QSize,Qt,QTimer,QElapsedTimer,Signal
from PySide6.QtGui import QColor,QFont,QIcon,QLinearGradient,QPainter,QPen,QPixmap,QRadialGradient
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame,QWidget

class RainPanel(QFrame):
    def __init__(self,parent=None,light=False):
        super().__init__(parent)
        self.light=light
        rng=random.Random(39)
        self.drops=[(rng.random(),rng.random(),rng.uniform(0.035,0.12),rng.uniform(6,17)) for _ in range(58)]
        self.time=QElapsedTimer();self.time.start()
        self.animation=QTimer(self)
        self.animation.setInterval(42)
        self.animation.timeout.connect(self.update)
        self.rain_enabled=True

    def showEvent(self,event):
        super().showEvent(event)
        if self.rain_enabled:self.animation.start()

    def hideEvent(self,event):
        self.animation.stop()
        super().hideEvent(event)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        rect=QRectF(0,0,w,h)
        g=QLinearGradient(0,0,w*.85,h)
        colors=("#F6FAFD","#EEF5FA","#E1EFF7") if self.light else ("#102740","#173F61","#325774")
        for offset,color in zip((0,.51,1),colors):g.setColorAt(offset,QColor(color))
        p.setPen(Qt.NoPen);p.setBrush(g);p.drawRoundedRect(rect,16,16)
        if self.rain_enabled:
            t=self.time.elapsed()/1000
            for u,v,speed,length in self.drops:
                phase=(v+t*speed)%1
                y=phase*(h+36)-18
                x=(u*w-phase*h*.13)%(w+12)-6
                ink=QColor(69,130,171,18) if self.light else QColor(165,212,240,23+int(length*1.4))
                p.setPen(QPen(ink,.9))
                p.drawLine(QPointF(x,y),QPointF(x-length*.15,y+length))
            for j,u in enumerate((.15,.52,.85)):
                f=(t*.42+j*.31)%1
                p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor(158,214,240,int(48*(1-f))),1))
                p.drawEllipse(QPointF(u*w,h-14-j*8),3+f*23,1+f*4)
        p.end()


class EmblemIntro(RainPanel):
    finished=Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.emblem=QPixmap(str(Path(__file__).with_name("emblem.png")))
        self.end_timer=QTimer(self);self.end_timer.setSingleShot(True)
        self.end_timer.timeout.connect(self.finished)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("ZONIX — Take. Use. Return.")

    def showEvent(self,event):
        super().showEvent(event)
        self.time.restart();self.end_timer.start(1650);self.setFocus()

    def mousePressEvent(self,event):self.end_timer.stop();self.finished.emit()
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Space,Qt.Key_Return,Qt.Key_Escape):self.end_timer.stop();self.finished.emit()

    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self);p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        x,y=self.width()/2,self.height()/2-37
        f=min(1,self.time.elapsed()/800)
        a=1-(1-f)**3
        halo=QRadialGradient(x,y,205)
        halo.setColorAt(0,QColor(96,181,237,120));halo.setColorAt(1,QColor(96,181,237,0))
        p.setPen(Qt.NoPen);p.setBrush(halo);p.drawEllipse(QPointF(x,y),205,205)
        p.setBrush(Qt.NoBrush)
        for radius,alpha in ((114+24*a,47),(104+50*a,24)):
            p.setPen(QPen(QColor(173,219,249,alpha),1.2));p.drawEllipse(QPointF(x,y),radius,radius)
        size=144+36*a
        p.setOpacity(.35+.65*a);p.drawPixmap(QRectF(x-size/2,y-size/2,size,size),self.emblem,QRectF(self.emblem.rect()))
        font=QFont("Segoe UI");font.setPixelSize(26);font.setWeight(QFont.DemiBold);p.setFont(font);p.setPen(Qt.white)
        p.drawText(QRectF(0,y+165,self.width(),44),Qt.AlignCenter,"ZONIX — Take. Use. Return.")
        p.end()


ICONS={
    "member":"M3 10l9-7 9 7v10H3z M9 20v-7h6v7",
    "chat":"M4 4h16v12H9l-5 4z M8 9h8 M8 12h4",
    "map":"M3 5l6-2 6 2 6-2v15l-6 3-6-3-6 3z M9 3v15 M15 5v16",
    "stations":"M3 20V7l9-4 9 4v13z M7 10h3v3H7z M14 10h3v3h-3z M10 20v-4h4v4",
    "rentals":"M3 11a9 9 0 1 1 2 7 M3 5v6h6 M12 7v6l4 2",
    "payments":"M3 6h18v13H3z M3 10h18 M7 15h3",
    "ai":"M3 3v17h18 M7 15l4-5 4 2 5-7",
    "inventory":"M2 12a10 10 0 0 1 20 0q-3-3-5 0-3-3-5 0-3-3-5 0-2-3-5 0z M12 12v6q0 5-4 2"
    ,"profile":"M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4 21a8 8 0 0 1 16 0"
}
def nav_icon(key,selected):
    color="#103850" if selected else "#C4E4F5"
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[key]}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix=QPixmap(40,40);pix.fill(Qt.transparent)
    p=QPainter(pix);QSvgRenderer(svg.encode()).render(p);p.end()
    return QIcon(pix)

