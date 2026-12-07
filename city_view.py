from locale_ui import tr
"""Almaty city overview. Only visible OSM raster tiles are requested on demand."""
import math
from pathlib import Path
from PySide6.QtCore import QPointF,QRectF,Qt,QTimer,QUrl,Signal
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen,QPixmap
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkDiskCache,QNetworkRequest
from PySide6.QtWidgets import QWidget
from almaty import map_data


def world(lat,lon,z):
    n=256*2**z
    return QPointF((lon+180)/360*n,(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)


class CityView(QWidget):
    picked=Signal(int)
    def __init__(self,cache_dir):
        super().__init__()
        self.setMinimumSize(550,320)
        self.zoom=11
        self.center=world(43.245,76.939,self.zoom)
        self.net=QNetworkAccessManager(self)
        cache=QNetworkDiskCache(self.net)
        cache.setCacheDirectory(str(Path(cache_dir)/"osm-tile-cache"))
        cache.setMaximumCacheSize(40*1024**2)
        self.net.setCache(cache)
        self.images={};self.pending=set();self.failed=set()
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.fetch_visible)
        self.anchor=None;self.pressed=None;self.markers=[]

    def screen(self,pos):
        return pos-self.center+QPointF(self.width()/2,self.height()/2)

    def tiles(self):
        lt=self.center-QPointF(self.width()/2,self.height()/2)
        for y in range(int(lt.y()//256),int((lt.y()+self.height())//256)+1):
            for x in range(int(lt.x()//256),int((lt.x()+self.width())//256)+1):
                yield (self.zoom,x,y),QRectF(x*256-lt.x(),y*256-lt.y(),256,256)

    def changed(self):
        self.update();self.timer.start(200)

    def showEvent(self,e):super().showEvent(e);self.changed()
    def resizeEvent(self,e):super().resizeEvent(e);self.changed()

    def fetch_visible(self):
        if not self.isVisible():return
        for key,_ in self.tiles():
            if key in self.images or key in self.pending or key in self.failed:continue
            z,x,y=key
            req=QNetworkRequest(QUrl(f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"))
            req.setRawHeader(b"User-Agent",b"ZONIX-Campus/2.0 (Almaty pilot desktop map)")
            req.setTransferTimeout(8500)
            self.pending.add(key)
            response=self.net.get(req)
            def done(k=key,r=response):
                self.pending.discard(k)
                pix=QPixmap()
                if r.error()==r.NetworkError.NoError and pix.loadFromData(r.readAll(),"PNG"):
                    if len(self.images)>=128:self.images.pop(next(iter(self.images)))
                    self.images[k]=pix
                else:self.failed.add(k)
                r.deleteLater();self.update()
            response.finished.connect(done)

    def zoom_by(self,step):
        target=max(10,min(18,self.zoom+step))
        self.center*=2**(target-self.zoom);self.zoom=target;self.changed()

    def wheelEvent(self,e):self.zoom_by(1 if e.angleDelta().y()>0 else -1)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.anchor=e.position();self.pressed=e.position()
    def mouseMoveEvent(self,e):
        if self.anchor is not None:
            self.center-=e.position()-self.anchor;self.anchor=e.position()
            a=world(43.41,76.73,self.zoom);b=world(43.02,77.18,self.zoom)
            self.center=QPointF(min(b.x(),max(a.x(),self.center.x())),min(b.y(),max(a.y(),self.center.y())))
            self.changed()
    def mouseReleaseEvent(self,e):
        if self.pressed is not None and (e.position()-self.pressed).manhattanLength()<7:
            for box,ids in self.markers:
                if box.contains(e.position()):
                    if len(ids)==1:self.picked.emit(ids[0])
                    else:
                        coords=[map_data()["pois"][i-1] for i in ids]
                        self.zoom=min(18,self.zoom+2)
                        self.center=world(sum(p["lat"] for p in coords)/len(coords),sum(p["lon"] for p in coords)/len(coords),self.zoom)
                        self.changed()
                    break
        self.anchor=self.pressed=None

    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);p.fillRect(self.rect(),QColor("#E5EAEB"))
        missing=False
        for key,rect in self.tiles():
            if key in self.images:p.drawPixmap(rect,self.images[key],QRectF(0,0,256,256))
            else:missing=True
        p.setPen(QPen(QColor("#5792AB"),1.5,Qt.DashLine));p.setBrush(Qt.NoBrush)
        border=map_data()["boundary"]
        polys=border["coordinates"] if border["type"]=="MultiPolygon" else [border["coordinates"]]
        for rings in polys:
            outline=QPainterPath()
            for i,(lon,lat) in enumerate(rings[0]):
                location=self.screen(world(lat,lon,self.zoom))
                if i==0:outline.moveTo(location)
                else:outline.lineTo(location)
            outline.closeSubpath();p.drawPath(outline)
        clusters=[]
        for sid,point in enumerate(map_data()["pois"],1):
            at=self.screen(world(point["lat"],point["lon"],self.zoom))
            near=next((cluster for cluster in clusters if (at-cluster[0]).manhattanLength()<40),None)
            if near:near[1].append(sid)
            else:clusters.append((at,[sid]))
        self.markers=[]
        for at,ids in clusters:
            word=tr('{0} бокс').format(len(ids)) if len(ids)>1 else f"BX-{ids[0]:02}"
            area=QRectF(at.x()-27,at.y()-12,54,25)
            p.setPen(QPen(Qt.white,1.5));p.setBrush(QColor("#184E70"));p.drawRoundedRect(area,10,10)
            p.setPen(Qt.white);p.drawText(area,Qt.AlignCenter,word);self.markers.append((area,ids))
        if missing:
            msg=tr('Карта жүктелуде…') if self.pending or not self.failed else tr('Желі қолжетімсіз · қала шекарасы мен пилот нүктелері көрсетілді')
            p.setPen(QColor("#193D52"));p.fillRect(QRectF(0,0,self.width(),24),QColor("#F0F6F8"));p.drawText(9,17,msg)
        p.end()
