"""A4 cut-out station labels. Each printed QR points to this demo computer."""
from pathlib import Path
from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QColor,QFont,QImage,QPageSize,QPainter,QPdfWriter,QPen
from almaty import point
from box_qr import qr_png

def print_stickers(filename):
    pdf=QPdfWriter(str(filename))
    pdf.setTitle("ZONIX · Алматы · Бокс жапсырмалары")
    pdf.setPageSize(QPageSize(QPageSize.A4))
    pdf.setResolution(144)
    painter=QPainter(pdf)
    if not painter.isActive():raise OSError("PDF файлын ашу мүмкін болмады.")
    width,height=pdf.width(),pdf.height()
    navy=QColor("#102A43")
    accent=QColor("#2D739E")
    emblem=QImage(str(Path(__file__).with_name("emblem.png")))
    def write(x,y,w,h,value,size,color=navy,bold=False,center=False):
        font=QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(color)
        align=Qt.AlignHCenter if center else Qt.AlignLeft
        painter.drawText(QRectF(x,y,w,h),int(Qt.AlignVCenter|align|Qt.TextWordWrap),value)
    for sid in range(1,9):
        if sid==5:pdf.newPage()
        tilew,tileh=(width-20)/2,(height-24)/2
        x=((sid-1)%2)*(tilew+20)
        y=(((sid-1)%4)//2)*(tileh+24)
        painter.setBrush(Qt.white)
        painter.setPen(QPen(QColor("#A5BBCB"),2))
        painter.drawRoundedRect(QRectF(x+2,y+2,tilew-4,tileh-4),20,20)
        painter.drawImage(QRectF(x+24,y+25,78,78),emblem)
        write(x+116,y+22,tilew-145,43,"ZONIX",36,navy,True)
        write(x+116,y+62,tilew-145,34,"Take. Use. Return.",19,accent)
        write(x+26,y+123,tilew-52,43,f"BX-{sid:02}   /   Алматы",26,accent,True)
        write(x+26,y+175,tilew-52,72,point(sid)["name"],30,navy,True)
        img=QImage.fromData(qr_png(sid,9))
        side=min(tilew-88,tileh-410)
        painter.drawImage(QRectF(x+(tilew-side)/2,y+250,side,side),img)
        write(x+18,y+tileh-142,tilew-36,60,"Камерамен сканерлеңіз",24,navy,True,True)
        write(x+20,y+tileh-87,tilew-40,55,"Осы боксты ZONIX қолданбасында ашу",18,accent,False,True)
    painter.end()

