from locale_ui import tr
"""Offline Almaty pilot district, rendered from an OpenStreetMap vector extract."""
import math
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QFont,QPixmap,QRadialGradient
from PySide6.QtWidgets import QPushButton,QWidget
from almaty import map_data
from locale_ui import localized_point as point

PAINTS={
    "green":("#DEEADB","#CDDCC8",0.8),"water":("#C5DFEC","#A8CBDD",1),
    "building":("#DFE3E5","#C1C9CD",0.9),"river":(None,"#A2CDDE",3.0),
    "path":(None,"#DFD4B9",1.0),"street":(None,"#FFFFFF",3.3),"artery":(None,"#F9DB99",6.0)
}

@lru_cache(maxsize=1)
def geometry():
    groups={k:[] for k in PAINTS}
    for layer,name,coords in map_data()["features"]:
        path=QPainterPath(QPointF(*coords[0]))
        for x,y in coords[1:]:path.lineTo(x,y)
        if PAINTS[layer][0]:path.closeSubpath()
        groups[layer].append((path.boundingRect().adjusted(-2,-2,2,2),path))
    return groups

class StationPin(QPushButton):
    def __init__(self,sid,count,art,parent):
        super().__init__(parent)
        self.sid,self.count,self.art=sid,count,art
        self.setFixedSize(48,49)
        self.setCheckable(True)
        self.setText(f"{sid:02} · {count}")

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        outline=QPainterPath(QPointF(22,47))
        outline.cubicTo(18,42,3,33,3,22);outline.cubicTo(3,-2,41,-2,41,22)
        outline.cubicTo(41,33,27,42,22,47);outline.closeSubpath()
        p.setClipPath(outline);p.drawPixmap(QRectF(3,3,38,44),self.art,QRectF(self.art.rect()))
        p.setPen(Qt.NoPen);p.setBrush(QColor("#338CB9"));p.drawRoundedRect(QRectF(11,21,22,16),4,4)
        font=QFont("Segoe UI");font.setPixelSize(14);font.setBold(True);p.setFont(font)
        p.setPen(Qt.white);p.drawText(QRectF(3,19,38,19),Qt.AlignCenter,str(self.count))
        p.setClipping(False);p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#E7AD41" if self.isChecked() or self.hasFocus() else "#12456A"),2.6 if self.isChecked() else 1.4))
        p.drawPath(outline)
        p.setPen(Qt.NoPen);p.setBrush(QColor("#0D3354"));p.drawRoundedRect(QRectF(28,0,20,15),7,7)
        font.setPixelSize(9);p.setFont(font);p.setPen(Qt.white);p.drawText(QRectF(28,0,20,15),Qt.AlignCenter,f"{self.sid:02}")
        p.end()

class CampusMap(QWidget):
    selected=Signal(int)
    def __init__(self,stock,initial=1):
        super().__init__()
        self.setMinimumHeight(320)
        self.setAccessibleName(tr('Алматы қаласы, ҚазҰУ және Atakent Mall пилот картасы'))
        self.current=initial
        self.zoom=1.0
        self.anchor=None
        self.points=[QPointF(*poi["xy"]) for poi in map_data()["pois"]]
        self.bounds=QRectF(self.points[0],self.points[0])
        xs=[p.x() for p in self.points];ys=[p.y() for p in self.points]
        self.bounds=QRectF(min(xs)-150,min(ys)-120,max(xs)-min(xs)+300,max(ys)-min(ys)+240)
        self.center=self.bounds.center()
        self.pins={}
        self.stock=stock
        self.heat=True
        art=QPixmap(str(Path(__file__).with_name("station-pin.png")))
        for sid in range(1,len(self.points)+1):
            name=point(sid)["name"]
            pin=StationPin(sid,stock[sid],art,self);pin.setObjectName("mapPin")
            pin.setChecked(sid==initial)
            pin.setAccessibleName(f"BX-{sid:02} · {name}")
            pin.setToolTip(tr('{0} · {1} бос қолшатыр').format(name, stock[sid]))
            pin.setCursor(Qt.PointingHandCursor)
            pin.clicked.connect(lambda checked=False,i=sid:self.select(i))
            self.pins[sid]=pin
        self.setCursor(Qt.OpenHandCursor)

    def scale_factor(self):
        return self.zoom*min(self.width()/self.bounds.width(),self.height()/self.bounds.height())

    def screen(self,p):
        scale=self.scale_factor()
        return QPointF((p.x()-self.center.x())*scale+self.width()/2,
                       (p.y()-self.center.y())*scale+self.height()/2)

    def place_pins(self):
        occupied=[]
        for sid,pin in self.pins.items():
            pos=self.screen(self.points[sid-1])
            x,y=round(pos.x()-22),round(pos.y()-47)
            offsets=((0,0),(-31,-12),(31,-12),(0,-42),(-47,0),(47,0),(0,44))
            choices=[QRectF(x+dx,y+dy,pin.width(),pin.height()) for dx,dy in offsets]
            if QRectF(self.rect()).contains(pos):
                for box in choices:
                    box.moveLeft(max(2,min(self.width()-pin.width()-2,box.left())))
                    box.moveTop(max(2,min(self.height()-pin.height()-2,box.top())))
            rect=min(choices,key=lambda rc:sum(rc.intersected(old).width()*rc.intersected(old).height() for old in occupied if rc.intersects(old)))
            occupied.append(rect)
            pin.move(round(rect.x()),round(rect.y()))
        self.update()

    def zoom_by(self,mult):
        self.zoom=max(0.7,min(8,self.zoom*mult));self.place_pins()

    def fit_all(self):
        self.zoom=1;self.center=self.bounds.center();self.place_pins()

    def select(self,sid):
        self.current=sid
        for i,pin in self.pins.items():pin.setChecked(i==sid)
        self.pins[sid].raise_()
        self.update();self.selected.emit(sid)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.place_pins()

    def wheelEvent(self,event):
        self.zoom_by(1.26 if event.angleDelta().y()>0 else 1/1.26);event.accept()

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:self.anchor=event.position();self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self,event):
        if self.anchor is None:return
        delta=event.position()-self.anchor
        self.center-=delta/self.scale_factor();self.anchor=event.position()
        self.center.setX(max(-1450,min(1200,self.center.x())))
        self.center.setY(max(-1000,min(950,self.center.y())))
        self.place_pins()

    def mouseReleaseEvent(self,event):
        self.anchor=None;self.setCursor(Qt.OpenHandCursor)

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#F2F1EA"))
        scale=self.scale_factor()
        p.translate(self.width()/2,self.height()/2);p.scale(scale,scale);p.translate(-self.center)
        screen=p.transform().inverted()[0].mapRect(QRectF(self.rect()))
        for layer,(fill,edge,base) in PAINTS.items():
            pen=QPen(QColor(edge));pen.setWidthF(base*min(1.75,max(.7,math.sqrt(self.zoom)))/scale)
            pen.setCapStyle(Qt.RoundCap);pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen);p.setBrush(QColor(fill) if fill else Qt.NoBrush)
            for bounds,path in geometry()[layer]:
                if screen.intersects(bounds):p.drawPath(path)
        p.resetTransform()
        if self.heat:
            for sid,xy in enumerate(self.points,1):
                pos=self.screen(xy)
                count=self.stock[sid]
                if count<=0:continue
                radius=(27+math.sqrt(count)*9)*min(1.5,math.sqrt(self.zoom))
                glow=QRadialGradient(pos,radius)
                glow.setColorAt(0,QColor(36,177,129,105));glow.setColorAt(.5,QColor(62,166,199,77));glow.setColorAt(1,QColor(73,153,216,0))
                p.setPen(Qt.NoPen);p.setBrush(glow);p.drawEllipse(pos,radius,radius)
        p.setFont(QFont("Segoe UI",9))
        street=QPointF(*self.to_xy(43.2263,76.9142));loc=self.screen(street)
        p.setPen(QColor("#495D64"));p.drawText(loc,tr('Тимирязев көшесі'))
        for i,s in enumerate(self.points,1):
            at=self.screen(s);p.setPen(QPen(Qt.white,1.5));p.setBrush(QColor("#17476A" if i==self.current else "#3D88B5"))
            tip=QPointF(self.pins[i].x()+22,self.pins[i].y()+47)
            if (tip-at).manhattanLength()>4:
                p.setPen(QPen(QColor("#48738B"),1.3));p.drawLine(at,tip)
            p.drawEllipse(at,3.7,3.7)
        if getattr(self,"device_coords",None):
            here=self.screen(QPointF(*self.to_xy(*self.device_coords)))
            p.setPen(QPen(Qt.white,2));p.setBrush(QColor("#1457B3"))
            p.drawEllipse(here,7,7)
        bar=100 if scale>0.35 else 250
        if scale*bar>140:bar=25
        p.fillRect(QRectF(5,self.height()-26,scale*bar+23,23),QColor("#FDFDF9"))
        p.setPen(QPen(QColor("#27455A"),2));p.drawLine(QPointF(13,self.height()-7),QPointF(13+bar*scale,self.height()-7))
        p.drawText(QPointF(13,self.height()-11),tr('{0} м').format(bar))
        p.end()

    @staticmethod
    def to_xy(lat,lon):
        d=map_data()
        return (lon-d["origin"][1])*d["mx"],(d["origin"][0]-lat)*d["my"]
