"""Photographic ZIA with a face animated on its glass display."""
import math
from pathlib import Path
from PySide6.QtCore import QElapsedTimer,QPointF,QRectF,Qt,QTimer
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QPixmap
from PySide6.QtWidgets import QWidget

class UmbrellaFace(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(196,150)
        self.setAccessibleName("ZIA · ZONIX Intelligent Assistant")
        self.photo=QPixmap(str(Path(__file__).with_name("zia-studio.png"))).scaledToHeight(380,Qt.SmoothTransformation)
        self.clock=QElapsedTimer();self.clock.start()
        self.talk_until=0
        self.timer=QTimer(self);self.timer.setInterval(40);self.timer.timeout.connect(self.update)

    def showEvent(self,event):
        super().showEvent(event);self.timer.start()

    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def speak(self):
        self.talk_until=self.clock.elapsed()+1700;self.update()

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        ms=self.clock.elapsed();t=ms/1000;talk=ms<self.talk_until
        side=min(self.width()-12,self.height()-8)
        p.translate((self.width()-side)/2,3+math.sin(t*2)*1.6)
        p.scale(side/1280,side/1280)
        p.drawPixmap(QRectF(0,0,1280,1280),self.photo,QRectF(self.photo.rect()))
        # Coordinates refer to the front glass panel in the 1280-square product portrait.
        blink=min(1,abs(ms%3650-95)/78)
        gaze=4*math.sin(t*.7)
        for x in (548+gaze,710+gaze):
            for pad,opacity in ((9,35),(4,70),(0,245)):
                p.setPen(Qt.NoPen);p.setBrush(QColor(111,226,254,opacity))
                h=7+41*blink
                p.drawRoundedRect(QRectF(x-11-pad,543-h/2-pad,22+2*pad,h+2*pad),10+pad,10+pad)
        p.setPen(QPen(QColor("#9DE9FC"),8,Qt.SolidLine,Qt.RoundCap))
        if talk:
            p.setBrush(QColor("#38788D"));height=10+19*abs(math.sin(t*14))
            p.drawEllipse(QRectF(603,592-height/2,52,height))
        else:
            p.setBrush(Qt.NoBrush);mouth=QPainterPath(QPointF(596,583));mouth.quadTo(630,617,664,583);p.drawPath(mouth)
        p.end()

