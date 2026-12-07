from locale_ui import tr
import io
import segno
import zxingcpp
from PySide6.QtCore import QSize,Qt
from PySide6.QtGui import QImage,QImageReader
from almaty import osm_link,resolve_code
from phone_link import sticker_url


def qr_png(sid,scale=6):
    output=io.BytesIO()
    segno.make_qr(sticker_url(sid),error="M").save(output,kind="png",scale=scale,border=4)
    return output.getvalue()


def read_box_image(filename):
    reader=QImageReader(filename);reader.setAutoTransform(True)
    size=reader.size()
    if not size.isValid() or size.width()*size.height()>45_000_000:
        raise ValueError(tr('PNG немесе JPG форматындағы QR суретін таңдаңыз.'))
    if max(size.width(),size.height())>2200:
        reader.setScaledSize(size.scaled(QSize(2200,2200),Qt.KeepAspectRatio))
    image=reader.read()
    if image.isNull():raise ValueError(tr('Сурет ашылмады.'))
    gray=image.convertToFormat(QImage.Format_Grayscale8)
    buf=memoryview(gray.constBits()).cast("B",shape=(gray.height(),gray.bytesPerLine()))
    hits=zxingcpp.read_barcodes(buf,formats=zxingcpp.BarcodeFormat.QRCode)
    found={sid for hit in hits if (sid:=resolve_code(hit.text)) is not None}
    if len(found)!=1:
        raise ValueError(tr('Бір ZONIX боксының QR-коды анық көрінетін суретті таңдаңыз.'))
    return found.pop()
