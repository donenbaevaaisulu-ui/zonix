from locale_ui import LANGUAGES, localized_point as point, set_language, tr
from atmosphere import EmblemIntro, RainPanel, nav_icon
"""ZONIX Campus — native Qt Widgets application. Run with Python 3.12."""
import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QUrl, QTimer, QProcess, QSize, QTranslator, QLocale
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListView,
    QMainWindow, QMenu, QSystemTrayIcon, QMessageBox, QPushButton, QScrollArea, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView, QStyledItemDelegate,
)
from assistant_logic import Answer, stated_origin, distances
from zia_chat import reply, specific_station, choose_language
from zia_openai import OpenAIChat, KeyVault, KEY_RE, request_body
from zia_services import Weather, Location, gps_distances, weather_text
from phone_link import lan_ip, make_pair, PORT
from campus_map import CampusMap
from almaty import osm_link,resolve_code
from box_qr import qr_png,read_box_image
from city_view import CityView
from umbrella_face import UmbrellaFace
from forecast import DATA_FILE, Forecast, HOURS, SITES as SITE_DATA, STATIONS as STATION_DATA, plan_moves
from storage import DEMO_METHODS as PAYMENT_NAMES, Store, stamp
from email_service import send_report, validate_email

NAV, BLUE, GREEN, MUTED = "#102A43", "#48A9E6", "#176C50", "#455E73"
STYLE = """
QWidget {color:#102A43;font-family:'Segoe UI';font-size:14px}
QMainWindow, QWidget#root,QScrollArea, QWidget#surface {background:#F4F7FA}
QScrollArea {border:none} QFrame#card {background:white;border:1px solid #D9E4EE;border-radius:14px}
QFrame#sidebar {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #102A43,stop:1 #1C4561);border-radius:18px} QLabel{background:transparent}
QPushButton {background:white;border:1px solid #CEDCE8;border-radius:7px;padding:8px 14px;font-weight:600}
QPushButton:hover {background:#EAF4FA;border-color:#48A9E6} QPushButton:disabled{color:#8D9CA9;background:#EFF3F6}
QPushButton#primary {background:#48A9E6;color:#102A43;border:1px solid #48A9E6}
QPushButton#primary:hover{background:#69BAEC} QPushButton#primary:disabled{background:#DFE8EE;color:#7F93A2;border-color:#D9E4EE}
QPushButton#menu {text-align:left;background:transparent;color:white;border:0;padding:11px 12px}
QPushButton#menu:hover{background:#24445D} QPushButton#selected{text-align:left;background:#48A9E6;color:#102A43;border:0;padding:11px 12px}
QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox{background:#F8FAFC;border:1px solid #CFDCE7;border-radius:6px;padding:6px;min-height:24px}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus{border:2px solid #48A9E6}
QComboBox {combobox-popup:0;color:#102A43;background-color:#F8FAFC}
QComboBox QAbstractItemView {color:#102A43;background-color:#FFFFFF;alternate-background-color:#FFFFFF;
   border:1px solid #7893A8;selection-background-color:#17476A;selection-color:white;outline:0}
QComboBox QAbstractItemView::item {color:#102A43;background-color:white;min-height:30px;padding:3px 10px}
QComboBox QAbstractItemView::item:hover {color:#102A43;background-color:#DDECF6}
QComboBox QAbstractItemView::item:selected {color:white;background-color:#17476A}
QPushButton#mapPin {background:white;color:#153A52;border:1px solid #718D9F;border-radius:7px;padding:2px 8px;font-size:13px}
QPushButton#mapPin:checked {background:#163F60;color:white;border:1px solid #163F60}
QPushButton#mapPin:focus {border:2px solid #2D84B5}
QTableWidget {background:white;alternate-background-color:#F4F7FA;border:1px solid #D9E4EE;border-radius:8px;gridline-color:#E8EEF3;selection-background-color:#D6ECFB;selection-color:#102A43}
QHeaderView::section{background:#EAF1F6;color:#466077;border:none;padding:7px;font-size:12px;font-weight:600}
QToolTip{background:#102A43;color:white;padding:5px}
QPushButton#lang{border:1px solid #68879F;background:#19374E;color:#D4E9F7;padding:4px 8px;border-radius:6px;font-size:11px;}
QPushButton#lang:checked{background:#B9DFF5;color:#14324B;border:1px solid #C9EAF8;}
QPushButton#lang:hover{border:1px solid #B9DFF5;}
"""
def station_names():
    return tuple(tr(name) for name in STATION_DATA)

def station_sites():
    return tuple((tr(venue),tr(position)) for venue,position in SITE_DATA)

def payment_names():
    return {key:tr(name) for key,name in PAYMENT_NAMES.items()}

class DialogTranslator(QTranslator):
    def isEmpty(self):return False
    def translate(self,context,source,disambiguation=None,n=-1):
        key={"Yes":"Иә","No":"Жоқ","Cancel":"Болдырмау","Close":"Жабу","OK":"Дайын","Save":"Сақтау"}.get(source.replace("&",""))
        return tr(key) if key else None

def logo(size):
    return QPixmap(str(Path(__file__).with_name("emblem.png"))).scaled(size,size,Qt.KeepAspectRatio,Qt.SmoothTransformation)


def label(value, size=14, color=NAV, bold=False, wrap=False):
    result=QLabel(value)
    result.setTextFormat(Qt.PlainText)
    result.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{700 if bold else 400};")
    result.setWordWrap(wrap)
    return result


def button(title, callback, style=""):
    b=QPushButton(title)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False:callback())
    return b


def card(margin=17):
    w=QFrame()
    w.setObjectName("card")
    layout=QVBoxLayout(w)
    layout.setContentsMargins(margin,margin,margin,margin)
    layout.setSpacing(8)
    return w,layout


def row(layout):
    line=QHBoxLayout()
    line.setSpacing(10)
    layout.addLayout(line)
    return line


def table(headers, rows):
    t=QTableWidget(len(rows),len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(34)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setShowGrid(False)
    for i,r in enumerate(rows):
        for j,val in enumerate(r):
            t.setItem(i,j,QTableWidgetItem(str(val)))
    t.setMinimumHeight(110)
    return t


def readable_combo():
    c=QComboBox()
    view=QListView(c)
    c.setView(view)
    view.setItemDelegate(QStyledItemDelegate(view))
    return c


def station_combo():
    c=readable_combo()
    for i,name in enumerate(station_names(),1):
        c.addItem(name,i)
    return c


class DemandChart(QWidget):
    def __init__(self, stock, demand):
        super().__init__()
        self.stock,self.demand=stock,demand
        self.setMinimumSize(330,29*len(station_names())+5)
        self.setAccessibleName(tr('Кампус бойынша қолдағы қор және келесі сағаттағы болжам'))
        self.setAccessibleDescription("; ".join(tr('{0}: қор {1}, сұраныс {2}').format(station_names()[s - 1], stock[s], demand[s]) for s in demand))

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(QFont("Segoe UI",9))
        start=116
        width=self.width()-start-28
        scale=width/max(1,*self.stock.values(),*self.demand.values())
        for i in range(len(station_names())):
            y=i*29+5
            painter.setPen(QColor(NAV))
            painter.drawText(0,y+15,station_names()[i])
            for offset,num,color in ((0,self.stock[i+1],GREEN),(13,self.demand[i+1],BLUE)):
                length=int(num*scale)
                painter.fillRect(start,y+offset,length,8,QColor(color))
                painter.setPen(QColor(NAV))
                painter.drawText(start+length+4,y+offset+9,str(num))
        painter.end()


class Window(QMainWindow):
    def __init__(self, folder, intro=False):
        super().__init__()
        self.store=Store(folder)
        self.ai_vault=KeyVault(self.store.db)
        self.ai_cloud=OpenAIChat(self)
        self.ai_cloud.finished.connect(self.cloud_finished)
        self.ai_owner=None;self.ai_key="";self.ai_turn=None;self.ai_history=[]
        self.store.db.execute("CREATE TABLE IF NOT EXISTS ui_preferences(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        saved=self.store.db.execute("SELECT value FROM ui_preferences WHERE key='language'").fetchone()
        self.ui_lang=saved[0] if saved and saved[0] in LANGUAGES else "kk"
        self.language=self.ui_lang if saved else "auto"
        set_language(self.ui_lang)
        self.setLocale(QLocale(self.ui_lang))
        self.history_file=Path(folder)/"training.csv"
        self.source_label='Синтетикалық оқу деректері'
        self.forecast=Forecast(DATA_FILE)
        if self.history_file.exists():
            try:
                self.forecast=Forecast(self.history_file)
                self.source_label='Импортталған CSV'
            except (ValueError,OSError):
                self.source_label='Демо деректер · бұрынғы CSV-ді 8 бокс пен footfall бағанына жаңартыңыз'
        self.user=None
        self.scenario=(15,6.0,120)
        self.setWindowTitle(tr('ZONIX Campus | Алматы'))
        self.setWindowIcon(QIcon(logo(48)))
        self.resize(1220,790)
        self.setMinimumSize(910,610)
        self.weather=Weather(self)
        self.location=Location(self)
        self.weather.updated.connect(self.weather_update)
        self.location.result.connect(self.located)
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        self.tray.setToolTip("ZONIX · ZIA")
        self.tray.activated.connect(lambda reason:self.showNormal() if reason==QSystemTrayIcon.Trigger else None)
        self.phone_thread=None
        self.phone_server=None
        self.phone_error=""
        if intro:
            opener=EmblemIntro()
            self.setCentralWidget(opener)
            opener.finished.connect(lambda:self.auth("entry") if self.centralWidget() is opener else None)
        else:self.auth("entry")

    def language_picker(self,layout):
        bar=row(layout)
        bar.setSpacing(4)
        for code,short in (("kk","KZ"),("ru","RU"),("en","EN")):
            b=button(short,lambda value=code:self.change_language(value),"lang")
            b.setCheckable(True);b.setChecked(code==self.ui_lang)
            b.setAccessibleName(LANGUAGES[code])
            b.setToolTip(LANGUAGES[code])
            bar.addWidget(b)
        bar.addStretch()

    def change_language(self,code):
        if code not in LANGUAGES:return
        page=self.page if self.user else None
        current=self.centralWidget()
        return_box=current.findChild(QComboBox,"returnStation")
        return_id=return_box.currentData() if return_box else None
        selected_table=current.findChild(QTableWidget)
        selected_row=selected_table.currentRow() if selected_table else -1
        edits=[(e.text(),e.echoMode()) for e in current.findChildren(QLineEdit) if not isinstance(e.parentWidget(),(QSpinBox,QDoubleSpinBox))]
        station_filter=getattr(self,"station_filter",None)
        filter_index=station_filter.currentIndex() if page=="stations" else None
        sliders=(self.time_in.currentIndex(),self.rain_in.value(),self.footfall_in.value()) if page=="ai" else None
        check=current.findChild(QCheckBox) if not self.user else None
        reveal=check.isChecked() if check else False
        self.store.db.execute("INSERT INTO ui_preferences VALUES('language',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(code,))
        self.ui_lang=self.language=code
        set_language(code)
        self.setLocale(QLocale(code))
        self.setWindowTitle(tr("ZONIX Campus | Алматы"))
        self.statusBar().clearMessage()
        if page:self.show_page(page)
        else:self.auth(self.auth_mode)
        new=self.centralWidget()
        if not page and reveal:new.findChild(QCheckBox).setChecked(True)
        new_edits=[e for e in new.findChildren(QLineEdit) if not isinstance(e.parentWidget(),(QSpinBox,QDoubleSpinBox))]
        for field,(value,_) in zip(new_edits,edits):field.setText(value)
        if filter_index is not None:self.station_filter.setCurrentIndex(filter_index)
        if return_id is not None:
            box=new.findChild(QComboBox,"returnStation")
            if box:box.setCurrentIndex(box.findData(return_id))
        if selected_row>=0:
            table=new.findChild(QTableWidget)
            if table and selected_row<table.rowCount():table.selectRow(selected_row)
        if sliders:
            self.time_in.setCurrentIndex(sliders[0]);self.rain_in.setValue(sliders[1]);self.footfall_in.setValue(sliders[2])

    def root(self):
        w=QWidget()
        w.setObjectName("root")
        self.setCentralWidget(w)
        line=QHBoxLayout(w)
        line.setContentsMargins(24,22,24,22)
        line.setSpacing(20)
        return line

    def side(self,wide=False):
        w=RainPanel()
        w.setObjectName("sidebar")
        if wide:
            w.setMinimumWidth(310)
            w.setMaximumWidth(430)
        else:
            w.setFixedWidth(222)
        v=QVBoxLayout(w)
        v.setContentsMargins(24,29,24,24)
        top=row(v)
        pic=QLabel()
        pic.setPixmap(logo(56 if wide else 40))
        top.addWidget(pic)
        top.addWidget(label("ZONIX",26,"white",True))
        top.addStretch()
        v.addSpacing(7)
        self.language_picker(v)
        return w,v

    def auth(self,mode):
        self.ai_cloud.cancel()
        self.ai_owner=None;self.ai_key="";self.ai_turn=None;self.ai_history=[]
        self.auth_mode=mode
        self.user=None
        self.chat_messages=[]
        self.location.cancel()
        self.weather.timer.stop()
        self.tray.hide()
        self.gps=None
        self.gps_status=""
        self.chat_origin=None
        self.weather_label=None
        self.chat_pending=None
        self.map_station=1
        self.receipt_focus=None
        grid=self.root()
        side,v=self.side(True)
        grid.addWidget(side,4)
        v.addStretch()
        v.addWidget(label(tr('Алматы'),16,"#B4D4E9",True))
        v.addWidget(label("ZONIX — Take. Use. Return.",31,"white",True,wrap=True))
        photo=QLabel()
        photo.setAlignment(Qt.AlignCenter)
        photo.setPixmap(QPixmap(str(Path(__file__).with_name("station.jpg"))).scaled(308,210,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        v.addSpacing(8)
        v.addWidget(photo)
        v.addWidget(label(tr('Жақын бокстан қолшатыр алып, жолыңыздағы кез келген боксқа қайтарыңыз.'),16,"#DBEAF4",wrap=True))
        v.addStretch()
        v.addWidget(label(tr('АЛМАТЫ  /  8 БОКС'),12,"#B4D4E9",True))
        v.addWidget(label(tr('30 ₸ / мин'),24,"white",True))
        panel,p=card(34)
        grid.addWidget(panel,6)
        p.addStretch()
        heads={"entry":tr('ZONIX жүйесіне кіру'),"login":tr('Пайдаланушы ретінде кіру'),"register":tr('Жаңа аккаунт тіркеу'),"admin":tr('Әкімші ретінде кіру')}
        p.addWidget(label(heads[mode],30,NAV,True))
        if mode=="entry":
            p.addWidget(label(tr('Ғимарат ішіндегі немесе аялдамадағы жабық бокстан қолшатыр алып, басқа боксқа қайтара аласыз.'),15,MUTED,wrap=True))
            p.addSpacing(18)
            for key,txt in (("login",tr('Пайдаланушы ретінде кіру')),("register",tr('Жаңа аккаунт тіркеу')),("admin",tr('Әкімші ретінде кіру'))):
                p.addWidget(button(txt,lambda k=key:self.auth(k),"primary" if key=="login" else ""))
        else:
            admin=mode=="admin"
            if mode=="register":
                p.addWidget(label(tr('Өзіңізге логин таңдаңыз. Құпиясөз кемінде 8 таңбадан тұрсын.'),14,MUTED,wrap=True))
            fields=[]
            titles=([] if admin else ([tr('Логин'),tr('Құпиясөз'),tr('Аты-жөні'),tr('Электрондық пошта'),tr('Құпиясөзді қайталау')] if mode=="register" else [tr('Логин')]))+([] if mode=="register" else [tr('Құпиясөз')])
            for title in titles:
                p.addWidget(label(title,13,NAV,True))
                e=QLineEdit()
                e.setMaxLength(32 if title==tr('Логин') else 254 if title==tr('Электрондық пошта') else 128)
                e.setAccessibleName(title)
                e.setPlaceholderText(tr('Мысалы, aisulu') if title==tr('Логин') and mode=="register" else title)
                if title in (tr('Құпиясөз'),tr('Құпиясөзді қайталау')):e.setEchoMode(QLineEdit.Password)
                p.addWidget(e)
                fields.append(e)
            visible=QCheckBox(tr('Құпиясөзді көрсету'))
            secrets=fields if admin else fields[1:]
            visible.toggled.connect(lambda checked:[e.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password) for e in secrets])
            p.addWidget(visible)
            error=label("",13,"#AA3B42",wrap=True)
            p.addWidget(error)
            def submit():
                values=[e.text() for e in fields]
                try:
                    if mode=="register":
                        # Keep compatibility with the original three-field demo flow:
                        # when the new profile fields are empty/non-email, those first
                        # three values are still interpreted as login/password/repeat.
                        legacy=not values[3].strip()
                        profile=self.store.register(values[0],values[1],values[4] if legacy else values[4],"" if legacy else values[2],"" if legacy else values[3])
                    elif admin: profile=self.store.login("admin",values[0],"admin")
                    else: profile=self.store.login(*values,"member")
                except (ValueError,sqlite3.Error) as ex:
                    error.setText(str(ex))
                    return
                self.user=profile
                self.weather.start()
                self.show_page("ai" if profile["role"]=="admin" else "member")
                if mode=="register":self.choose_method()
            fields[-1].returnPressed.connect(submit)
            p.addWidget(button(tr('Тіркелу') if mode=="register" else tr('Кіру'),submit,"primary"))
            if mode=="login":
                p.addWidget(button(tr('Құпиясөзді ұмыттыңыз ба?'),self.forgot_password_dialog))
            p.addWidget(button(tr('Артқа'),lambda:self.auth("entry")))
            fields[0].setFocus()
        p.addStretch()
        p.addWidget(label(tr('Демо деректер осы компьютерде сақталады.'),12,MUTED))

    def show_page(self,key):
        if not self.user:
            self.auth("entry")
            return
        admin=self.user["role"]=="admin"
        nav=([("ai",tr('Сұраныс болжамы')),("chat",tr('ZIA · ЖИ чат')),("inventory",tr('Қолшатырлар')),("map",tr('Карта')),("stations",tr('Станциялар')),("rentals",tr('Жалға беру')),("payments",tr('Төлемдер')),("profile",tr('Профиль'))]
             if admin else [("member",tr('Жеке кабинет')),("chat",tr('ZIA · ЖИ чат')),("map",tr('Карта')),("stations",tr('Станциялар')),("rentals",tr('Менің тарихым')),("payments",tr('Төлемдер')),("profile",tr('Профиль'))])
        if key not in dict(nav):
            raise ValueError(tr('Бөлімге қолжетімділік жоқ.'))
        self.page=key
        self.weather_label=None
        h=self.root()
        side,v=self.side()
        h.addWidget(side)
        v.addSpacing(15)
        v.addWidget(label(tr('ӘКІМШІ') if admin else tr('ПАЙДАЛАНУШЫ'),11,BLUE,True))
        v.addSpacing(14)
        for k,t in nav:
            item=button(t,lambda dest=k:self.show_page(dest),"selected" if k==key else "menu")
            item.setIcon(nav_icon(k,k==key));item.setIconSize(QSize(18,18))
            v.addWidget(item)
        v.addStretch()
        v.addWidget(label(tr('Желі әкімшісі') if admin else tr('Аккаунт {0}').format(self.user['login']),13,"white",True))
        v.addWidget(button(tr('Шығу'),lambda:self.auth("entry"),"menu"))
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        h.addWidget(scroll,1)
        canvas=QWidget()
        canvas.setObjectName("surface")
        scroll.setWidget(canvas)
        self.content=QVBoxLayout(canvas)
        self.content.setContentsMargins(0,1,9,4)
        self.content.setSpacing(12)
        titles={"ai":tr('Қолшатыр сұранысын болжау'),"member":"ZONIX — Take. Use. Return.","inventory":tr('Қолшатырлар тізімі'),"stations":tr('Қолшатыр бокстары'),"map":tr('Бокстар картасы'),"chat":tr('ZIA · Чат'),"payments":tr('Төлемдер'),"rentals":tr('Жалға беру тарихы'),"profile":tr('Жеке профиль')}
        self.content.addWidget(label(titles[key],26,NAV,True))
        {"ai":self.ai_page,"member":self.member_page,"stations":self.stations_page,"inventory":self.inventory_page,
         "map":self.map_page,"chat":self.chat_page,"rentals":self.history_page,"payments":self.payments_page,"profile":self.profile_page}[key]()

    def act(self,callback,page=None):
        try:
            message=callback()
        except (ValueError,OSError,sqlite3.Error) as error:
            QMessageBox.warning(self,"ZONIX",str(error))
            return
        self.show_page(page or self.page)
        if message: self.statusBar().showMessage(str(message),8500)

    def profile_page(self):
        profile=self.store.profile(self.user["id"])
        self.user=profile
        pane,layout=card(18)
        self.content.addWidget(pane)
        layout.addWidget(label(tr('Жеке мәліметтер'),19,NAV,True))
        fullname=profile["full_name"] or tr('Көрсетілмеген')
        email=profile["email"] or tr('Көрсетілмеген')
        layout.addWidget(label(tr('Логин: ') + profile["login"],15,NAV))
        layout.addWidget(label(tr('Аты-жөні: ') + fullname,15,NAV))
        layout.addWidget(label(tr('Электрондық пошта: ') + email,15,NAV))
        actions=row(layout)
        actions.addWidget(button(tr('Профильді өзгерту'),self.edit_profile_dialog,"primary"))
        actions.addWidget(button(tr('Құпиясөзді өзгерту'),self.change_password_dialog))
        layout.addStretch()

    def edit_profile_dialog(self):
        profile=self.store.profile(self.user["id"])
        d=QDialog(self);d.setWindowTitle(tr('Профильді өзгерту'));d.setMinimumWidth(430)
        v=QVBoxLayout(d);form=QFormLayout();v.addLayout(form)
        fullname=QLineEdit(profile["full_name"] or "")
        email=QLineEdit(profile["email"] or "")
        form.addRow(tr('Аты-жөні'),fullname);form.addRow(tr('Электрондық пошта'),email)
        error=label("",13,"#AA3B42",wrap=True);v.addWidget(error)
        def save():
            try:self.user=self.store.update_profile(self.user["id"],fullname.text(),email.text())
            except (ValueError,sqlite3.Error) as ex:error.setText(str(ex));return
            d.accept()
        actions=row(v);actions.addWidget(button(tr('Болдырмау'),d.reject));actions.addWidget(button(tr('Сақтау'),save,"primary"))
        if d.exec()==QDialog.Accepted:self.show_page("profile")

    def change_password_dialog(self):
        d=QDialog(self);d.setWindowTitle(tr('Құпиясөзді өзгерту'));d.setMinimumWidth(430)
        v=QVBoxLayout(d);form=QFormLayout();v.addLayout(form)
        old_pin=QLineEdit();new_pin=QLineEdit();repeat=QLineEdit()
        for field in (old_pin,new_pin,repeat):field.setEchoMode(QLineEdit.Password);field.setMaxLength(128)
        form.addRow(tr('Ескі құпиясөз'),old_pin);form.addRow(tr('Жаңа құпиясөз'),new_pin);form.addRow(tr('Қайталап енгізу'),repeat)
        error=label("",13,"#AA3B42",wrap=True);v.addWidget(error)
        def save():
            try:self.store.change_password(self.user["id"],old_pin.text(),new_pin.text(),repeat.text())
            except (ValueError,sqlite3.Error) as ex:error.setText(str(ex));return
            d.accept()
        actions=row(v);actions.addWidget(button(tr('Болдырмау'),d.reject));actions.addWidget(button(tr('Сақтау'),save,"primary"))
        if d.exec()==QDialog.Accepted:
            QMessageBox.information(self,tr('Құпиясөз'),tr('Құпиясөз сәтті өзгертілді.'))

    def forgot_password_dialog(self):
        d=QDialog(self);d.setWindowTitle(tr('Құпиясөзді қалпына келтіру'));d.setMinimumWidth(460)
        v=QVBoxLayout(d);v.addWidget(label(tr('Поштаға алты таңбалы растау коды жіберіледі.'),14,MUTED,wrap=True))
        form=QFormLayout();v.addLayout(form)
        email=QLineEdit();code=QLineEdit();new_pin=QLineEdit();repeat=QLineEdit()
        code.setPlaceholderText("123456")
        for field in (new_pin,repeat):field.setEchoMode(QLineEdit.Password);field.setMaxLength(128)
        form.addRow(tr('Электрондық пошта'),email);form.addRow(tr('Растау коды'),code);form.addRow(tr('Жаңа құпиясөз'),new_pin);form.addRow(tr('Қайталап енгізу'),repeat)
        error=label("",13,"#AA3B42",wrap=True);v.addWidget(error)
        note=label("",13,GREEN,wrap=True);v.addWidget(note)
        def request_code():
            try:
                reset_code=self.store.create_reset_code(email.text())
                # Offline demo mode displays the code so the workflow can be tested without SMTP.
                note.setText(tr('Демо растау коды: ') + reset_code)
            except (ValueError,sqlite3.Error) as ex:error.setText(str(ex))
        def reset():
            try:self.user=self.store.reset_password(email.text(),code.text(),new_pin.text(),repeat.text())
            except (ValueError,sqlite3.Error) as ex:error.setText(str(ex));return
            d.accept()
        actions=row(v);actions.addWidget(button(tr('Код сұрау'),request_code));actions.addStretch();actions.addWidget(button(tr('Қалпына келтіру'),reset,"primary"))
        actions.addWidget(button(tr('Жабу'),d.reject));d.exec()

    def ai_page(self):
        hour,rain,footfall=self.scenario
        self.content.addWidget(label(tr('Келесі 60 минутта қай станцияға қосымша қолшатыр қажет?'),15,MUTED))
        panel,p=card(14)
        self.content.addWidget(panel)
        controls=row(p)
        self.time_in=readable_combo()
        for t in HOURS: self.time_in.addItem(f"{t:02d}:00",t)
        self.time_in.setCurrentIndex(HOURS.index(hour))
        self.rain_in=QDoubleSpinBox()
        self.rain_in.setRange(0,20)
        self.rain_in.setDecimals(1)
        self.rain_in.setValue(rain)
        self.footfall_in=QSpinBox()
        self.footfall_in.setRange(0,500)
        self.footfall_in.setValue(footfall)
        for title,widget in [(tr('Сағат'),self.time_in),(tr('Жауын, мм/сағ'),self.rain_in),(tr('Адам ағыны, адам/сағ'),self.footfall_in)]:
            col=QVBoxLayout()
            col.addWidget(label(title,12,MUTED,True))
            widget.setAccessibleName(title)
            col.addWidget(widget)
            controls.addLayout(col,1)
        def calc():
            self.scenario=(self.time_in.currentData(),self.rain_in.value(),self.footfall_in.value())
            self.show_page("ai")
        controls.addWidget(button(tr('Болжамды есептеу'),calc,"primary"),0,Qt.AlignBottom)
        stations=self.store.stocks()
        stock={r["id"]:r["available"] for r in stations}
        room={r["id"]:r["capacity"]-r["used"] for r in stations}
        demand=self.forecast.demands(hour,rain,footfall)
        moves,before,after=plan_moves(stock,demand,room)
        cards=row(self.content)
        for caption,value,accent in [(tr('Қолдағы қор'),sum(stock.values()),GREEN),(tr('Болжанған сұраныс'),sum(demand.values()),"#277BAE"),(tr('Қазіргі тапшылық'),before,"#A36717")]:
            w,g=card(13)
            g.addWidget(label(caption,13,MUTED,True))
            g.addWidget(label(tr('{0} дана').format(value),23,accent,True))
            cards.addWidget(w,1)
        w,g=card()
        self.content.addWidget(w)
        g.addWidget(label(tr('Станциялар бойынша'),17,NAV,True))
        g.addWidget(label(tr('Жасыл — қолдағы қор    Көк — модель болжаған сұраныс'),12,MUTED))
        g.addWidget(DemandChart(stock,demand))
        w,g=card(14)
        self.content.addWidget(w)
        line=row(g)
        line.addWidget(label(tr('Қорды қайта бөлу'),17,NAV,True))
        line.addStretch()
        line.addWidget(label(tr('Болжамды тапшылық   {0} → {1} дана').format(before, after),14,GREEN,True))
        g.addWidget(label("   •   ".join(f"{station_names()[a-1]} → {station_names()[b-1]}: {n}" for a,b,n in moves) if moves else
                          (tr('Қосымша қор жеткізу керек.') if before else tr('Станциялардағы қор жеткілікті.')),14,TEXT_COLOR,wrap=True))
        snapshot=[(r["available"],r["used"]) for r in stations]
        def apply():
            if QMessageBox.question(self,tr('Тасымалды растау'),tr('Көрсетілген қолшатырлар тасымалданды ма? Станциялардағы қор жаңартылады.'))==QMessageBox.Yes:
                self.act(lambda:(self.store.apply_moves(self.user["id"],moves,snapshot) or tr('Тасымал тіркелді.')),"ai")
        line=row(g)
        apply_btn=button(tr('Тасымалды растау'),apply,"primary")
        apply_btn.setEnabled(bool(moves))
        line.addWidget(apply_btn)
        line.addStretch()
        for signal in (self.time_in.currentIndexChanged,self.rain_in.valueChanged,self.footfall_in.valueChanged):
            signal.connect(lambda *_:apply_btn.setEnabled(False))
        metric=self.forecast
        desc=tr(self.source_label)
        line=row(self.content)
        line.addWidget(label(tr('{0} · kNN, k=7 · сынақ MAE {1:.2f} дана\nСалыстыру: станция мен сағаттың орташа мәні · MAE {2:.2f} дана').format(desc, metric.mae, metric.baseline),12,MUTED,wrap=True),1)
        line.addWidget(button(tr('Модель туралы'),self.model_info))
        self.content.addStretch()

    def model_info(self):
        d=QDialog(self)
        d.setWindowTitle(tr('Сұраныс моделі'))
        v=QVBoxLayout(d)
        v.addWidget(label(tr('Сұраныс қалай болжанады?'),20,NAV,True))
        m=self.forecast
        msg=(tr('Модель станцияны, уақытты, жаңбыр мөлшерін және пилот аумағындағы сағаттық адам ағынын пайдаланады. Масштабталған белгілер бойынша сол станцияның ең ұқсас 7 бақылауын тауып, олардың сұранысын қашықтыққа кері салмақпен орташалайды.\n\nТексеру: {0} оқу жазбасы. Соңғы {1} күндегі {2} жазба тек сынаққа бөлінді. Орташа абсолют қате {3:.2f} дана, базалық әдіс {4:.2f} дана. Бағалаудан соң жұмыс моделі барлық жазбамен оқытылады.\n\nСценарийдегі ауа райы мен сағаттық адам ағынын әкімші енгізеді. Қорды ауыстыру жоспары модельдің болжамы мен нақты бос ұяшықтардан есептеледі.').format(m.train_count, m.test_days, m.test_count, m.mae, m.baseline))
        v.addWidget(label(msg,14,wrap=True))
        b=row(v)
        def change_data():
            path,_=QFileDialog.getOpenFileName(d,tr('Бақылаулар тарихы'),"","CSV (*.csv)")
            if not path:return
            try:
                if Path(path).stat().st_size>2_000_000: raise ValueError(tr('Демо үшін 2 МБ-қа дейінгі CSV таңдаңыз.'))
                model=Forecast(path)
                tmp=self.history_file.with_suffix(".new")
                shutil.copyfile(path,tmp)
                os.replace(tmp,self.history_file)
                self.forecast=model
                self.source_label='Импортталған CSV'
            except (ValueError,OSError) as ex:
                QMessageBox.warning(d,"CSV",str(ex));return
            d.accept();self.show_page("ai")
        b.addWidget(button(tr('CSV арқылы оқыту'),change_data))
        b.addWidget(button(tr('Жабу'),d.accept,"primary"))
        d.resize(560,355)
        d.exec()

    def member_page(self):
        uid=self.user["id"]
        active=self.store.active(uid)
        summary,inside=card(16)
        summary.setStyleSheet("QFrame#card{background:#DCEEF9;border:1px solid #BDD8EA;border-radius:16px;}")
        strip=row(inside)
        badge=QLabel();badge.setPixmap(logo(58));strip.addWidget(badge)
        available=sum(r["available"] for r in self.store.stocks())
        stats=QVBoxLayout()
        stats.addWidget(label(tr('Алматыдағы қолшатырлар'),19,NAV,True))
        stats.addWidget(label(tr('{0} бокс   ·   {1} бос қолшатыр').format(len(station_names()), available),15,MUTED))
        strip.addLayout(stats,1)
        strip.addWidget(button(tr('ZIA көмекшісі'),lambda:self.show_page("chat")))
        self.content.addWidget(summary)
        w,g=card(22)
        self.content.addWidget(w)
        g.addWidget(label(tr('Менің қолшатырым'),19,NAV,True))
        if active:
            g.addWidget(label(active["code"],29,GREEN,True))
            g.addWidget(label(tr('{0} · {1} · 30 ₸/мин').format(station_names()[active['origin'] - 1], stamp(active['started'])),14,MUTED))
            g.addWidget(label(tr('Қайтару станциясын таңдаңыз'),13,MUTED))
            c=station_combo()
            c.setObjectName("returnStation")
            g.addWidget(c)
            location=label(station_sites()[c.currentData()-1][1],14,MUTED,wrap=True)
            g.addWidget(location)
            c.currentIndexChanged.connect(lambda *_:location.setText(station_sites()[c.currentData()-1][1]))
            g.addWidget(button(tr('Қолшатырды қайтару'),lambda:self.confirm_return(c.currentData(),active["id"]),"primary"))
            g.addWidget(button(tr('Қайтару орнын картадан таңдау'),lambda:self.show_page("map")))
        else:
            g.addWidget(label(tr('Белсенді жалға алу жоқ'),22,NAV,True))
            g.addWidget(label(tr('Станцияны таңдаңыз. Тариф 30 ₸/мин, басталған минут толық есептеледі.'),14,MUTED,wrap=True))
            g.addWidget(button(tr('Картадан бокс таңдау'),lambda:self.show_page("map"),"primary"))
            g.addWidget(button(tr('Станцияны таңдау'),lambda:self.show_page("stations")))
        due=sum(r["amount"] for r in self.store.invoices(uid) if r["paid_at"] is None)
        if due:
            g.addWidget(button(tr('Төлеуге {0} ₸ · Төлемдерге өту').format(due),lambda:self.show_page("payments")))
        self.weather_card()
        self.wallet_card()
        self.content.addWidget(button(tr('Телефонды қосу'),self.pair_phone))
        self.content.addStretch()

    def start_phone(self):
        if self.phone_thread and self.phone_thread.is_alive():return
        self.phone_error=""
        folder=self.store.folder
        def run():
            try:
                from phone_app import server_for
                self.phone_server=server_for(folder,lan_ip())
                self.phone_server.run()
            except (Exception,SystemExit):
                self.phone_error='Телефон байланысы ашылмады. Wi-Fi желісін тексеріңіз және басқа ZONIX терезесін жабыңыз.'
        self.phone_thread=threading.Thread(target=run,daemon=True)
        self.phone_thread.start()

    def stop_phone(self):
        if self.phone_server:self.phone_server.should_exit=True

    def pair_phone(self):
        if self.phone_error:
            QMessageBox.warning(self,tr('Телефонды қосу'),tr(self.phone_error))
        self.start_phone()
        code=make_pair(self.store,self.user["id"])
        QMessageBox.information(self,tr('Телефонды қосу'),tr('{0}\n\nБокстың сыртындағы QR-кодты сканерлеп, телефондағы ZONIX терезесіне осы кодты енгізіңіз. Код 5 минут жарамды. Компьютер мен телефон бір Wi-Fi желісінде болуы керек.').format(code))

    def export_stickers(self):
        from stickers import print_stickers
        dest,_=QFileDialog.getSaveFileName(self,tr('Сыртқы жапсырмаларды басып шығару'),"ZONIX-boxes.pdf","PDF (*.pdf)")
        if dest:
            try:print_stickers(dest)
            except OSError as e:QMessageBox.warning(self,"PDF",str(e))

    def map_origin(self,sid):
        self.location.cancel()
        self.chat_origin=sid
        self.gps=None
        self.gps_status=""
        self.show_page("map")

    def request_gps(self):
        if self.location.process:return
        self.gps_status='Windows орналасқан жеріңізді анықтап жатыр…'
        self.gps_note.setText(tr(self.gps_status))
        self.location.request()

    def located(self,coords,status):
        if not self.user:return
        self.gps=coords
        self.gps_status=('GPS · Қашықтық құрылғының орнынан түзу сызықпен есептеледі.' if coords else
                         'Windows геолокацияға рұқсат бермеді. Орныңызды тізімнен таңдаңыз.' if status=="denied" else
                         'Құрылғының орны анықталмады. Windows геолокациясын тексеріңіз немесе орныңызды тізімнен таңдаңыз.')
        if coords:
            self.chat_origin=None
            dist=gps_distances(coords)
            returning=self.user["role"]=="member" and self.store.active(self.user["id"])
            valid=[r["id"] for r in self.store.stocks() if (r["capacity"]-r["used"] if returning else r["available"])>0]
            if valid:self.map_station=min(valid,key=dist.get)
        if self.page in ("map","chat"):
            pending=self.chat_pending
            self.show_page(self.page)
            if coords and self.page=="chat" and pending:self.chat_respond(pending)

    def weather_card(self):
        pane,layout=card(16)
        self.content.addWidget(pane)
        top=row(layout)
        top.addWidget(label(tr('Алматыдағы ауа райы'),18,NAV,True))
        top.addStretch()
        top.addWidget(button(tr('Жаңарту'),self.weather.refresh))
        self.weather_label=label("",15,MUTED,wrap=True)
        layout.addWidget(self.weather_label)
        uid=self.user["id"]
        pref=self.store.db.execute("SELECT enabled FROM rain_alerts WHERE user=?",(uid,)).fetchone()
        check=QCheckBox(tr('Жаңбыр күтілсе, алдын ала хабарлау'))
        check.setChecked(bool(pref and pref[0]))
        def toggle(on):
            self.store.db.execute("INSERT INTO rain_alerts(user,enabled) VALUES(?,?) ON CONFLICT(user) DO UPDATE SET enabled=excluded.enabled",(uid,int(on)))
            self.weather_update()
        check.toggled.connect(toggle)
        layout.addWidget(check)
        layout.addWidget(label(tr('Open-Meteo · 10 минут сайын жаңарады. Хабарлама алу үшін ZONIX ашық тұрсын.'),12,MUTED,wrap=True))
        self.weather_update()

    def weather_update(self):
        if not self.user:return
        snapshot=self.weather.snapshot
        if self.weather_label is not None:
            wording=weather_text(snapshot,self.ui_lang)
            if self.weather.busy and not snapshot:wording=tr('Алматының ауа райы жүктелуде…')
            if self.weather.error:wording+=tr(' Интернет байланысын тексеріңіз.')
            self.weather_label.setText(wording)
        if not snapshot or not snapshot["onset"] or self.weather.error or self.weather.busy:return
        when=snapshot["onset"]
        if not 0<when-time.time()<=3600 or time.time()-snapshot["received"]>1800:return
        uid=self.user["id"]
        changed=self.store.db.execute("UPDATE rain_alerts SET last_event=? WHERE user=? AND enabled=1 AND abs(last_event-?)>3600",(when,uid,when))
        if changed.rowcount:
            msg=weather_text(snapshot,self.ui_lang)
            self.statusBar().showMessage(msg,90000)
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray.show()
                self.tray.showMessage(tr('ZIA · Жаңбыр ескертуі'),msg,QSystemTrayIcon.Information,12000)

    def wallet_card(self):
        method=self.store.method(self.user["id"])
        w,g=card(14);self.content.addWidget(w)
        g.addWidget(label(tr('Төлем тәсілі'),16,NAV,True))
        g.addWidget(label(payment_names()[method] if method else tr('Жалға алмас бұрын демо карта немесе әмиян байланыстырыңыз.'),14,MUTED,wrap=True))
        actions=row(g)
        actions.addWidget(button(tr('Тәсілді өзгерту') if method else tr('Төлем тәсілін байланыстыру'),self.choose_method))
        if method:
            def remove():
                if QMessageBox.question(self,tr('Тәсілді ажырату'),tr('Автотөлемді тоқтатып, осы демо тәсілді ажыратасыз ба?'))==QMessageBox.Yes:
                    self.act(lambda:self.store.unlink_method(self.user["id"]) or tr('Төлем тәсілі ажыратылды.'))
            actions.addWidget(button(tr('Ажырату'),remove))
        actions.addStretch()

    def choose_method(self,refresh=True):
        uid=self.user["id"]
        dlg=QDialog(self);dlg.setWindowTitle(tr('Демо төлем тәсілі'));dlg.setMinimumWidth(430)
        v=QVBoxLayout(dlg)
        v.addWidget(label(tr('Карта немесе әмиян байланыстыру'),19,NAV,True))
        v.addWidget(label(tr('Байқаудың демо режимі. Банктік деректер енгізілмейді және нақты ақша алынбайды.'),14,MUTED,wrap=True))
        picker=readable_combo()
        for key,name in payment_names().items():picker.addItem(name,key)
        picker.setCurrentIndex(max(0,picker.findData(self.store.method(uid))))
        v.addWidget(picker)
        agree=QCheckBox(tr('Қайтарғанда 30 ₸/мин тарифімен автоматты демо төлемге келісемін.'))
        v.addWidget(agree)
        actions=row(v)
        actions.addWidget(button(tr('Кейін'),dlg.reject))
        def save():
            try:self.store.link_method(uid,picker.currentData(),agree.isChecked())
            except (ValueError,sqlite3.Error) as e:
                QMessageBox.warning(dlg,tr('Төлем тәсілі'),str(e));return
            dlg.accept()
        save_btn=button(tr('Байланыстыру'),save,"primary");save_btn.setEnabled(False);agree.toggled.connect(save_btn.setEnabled)
        actions.addWidget(save_btn)
        if dlg.exec()!=QDialog.Accepted:return False
        if refresh:self.show_page(self.page)
        return True

    def confirm_rent(self,sid):
        if not self.store.method(self.user["id"]) and not self.choose_method(refresh=False):return
        name=point(sid)["name"];method=payment_names()[self.store.method(self.user["id"])]
        if QMessageBox.question(self,tr('Жалға алу'),tr('{0} боксынан қолшатыр аласыз ба?\nТариф 30 ₸/мин. Қайтарғанда {1} арқылы демо төлем орындалады.').format(name, method))==QMessageBox.Yes:
            self.act(lambda:tr('{0} жалға берілді.').format(self.store.borrow(self.user['id'], sid)),"member")

    def confirm_return(self,sid,rental_id):
        if QMessageBox.question(self,tr('Қайтаруды растау'),tr('{0} боксына қайтаруды растайсыз ба?').format(station_names()[sid - 1]))==QMessageBox.Yes:
            def save():
                minutes,amount=self.store.finish(self.user["id"],sid,rental_id)
                bill=next(b for b in self.store.invoices(self.user["id"]) if b["id"]==rental_id)
                self.receipt_focus=rental_id
                return tr('Қайтарылды. {0} мин · {1} ₸ · ').format(minutes, amount)+(tr('Автотөлем орындалды.') if bill["paid_at"] else tr('Төлем күтуде.'))
            self.act(save,"payments")

    def open_map_at(self,sid):
        self.map_station=sid
        self.show_page("map")

    def cloud_settings(self):
        uid=self.user["id"]
        d=QDialog(self);d.setWindowTitle(tr("OpenAI қосу"));d.setMinimumWidth(430)
        v=QVBoxLayout(d);v.setContentsMargins(22,20,22,20);v.setSpacing(10)
        v.addWidget(label("ZIA · OpenAI",22,NAV,True))
        v.addWidget(label(tr("Сұрақтарыңыз, осы чаттағы соңғы жауаптар, станция қоры, ауа райы және жақын бокс нөмірі OpenAI-ға жіберіледі. API сұраулары ақылы болуы мүмкін."),14,MUTED,wrap=True))
        edit=QLineEdit();edit.setEchoMode(QLineEdit.Password);edit.setMaxLength(1024)
        edit.setAccessibleName("OpenAI API key");edit.setPlaceholderText("sk-…")
        v.addWidget(label(tr("Жеке API кілті"),13,NAV,True));v.addWidget(edit)
        remember=QCheckBox(tr("Осы Windows компьютерінде кілтті шифрлап сақтау"));v.addWidget(remember)
        v.addWidget(label(tr("Белгі қойылмаса, кілт аккаунттан шыққанға дейін ғана қолданылады."),12,MUTED,wrap=True))
        err=label("",13,"#9E3546",wrap=True);v.addWidget(err)
        controls=row(v)
        def update(key,save):
            try:self.ai_vault.set(uid,key,save)
            except (OSError,sqlite3.Error):
                err.setText(tr("Кілт сақталмады. Сақтау белгісін алып, қайта қосыңыз."));return
            self.ai_cloud.cancel();self.ai_turn=None;self.ai_history=[]
            self.ai_owner=uid;self.ai_key=key;edit.clear();d.accept()
        def connect():
            key=edit.text().strip()
            if not KEY_RE.fullmatch(key):err.setText(tr("OpenAI берген sk- кілтін толық енгізіңіз."));return
            update(key,remember.isChecked())
        if self.ai_key:controls.addWidget(button(tr("OpenAI ажырату"),lambda:update("",False)))
        controls.addStretch();controls.addWidget(button(tr("Бас тарту"),d.reject))
        controls.addWidget(button(tr("Қосу"),connect,"primary"));edit.returnPressed.connect(connect)
        accepted=d.exec()==QDialog.Accepted
        edit.clear();d.deleteLater()
        if accepted and self.user and self.page=="chat":
            self.chat_status_refresh()

    def cloud_finished(self,answer,error):
        pending,self.ai_turn=self.ai_turn,None
        if not pending or not self.user or self.user["id"]!=pending[0]:return
        _,question,local=pending
        if error:
            message={"key":"OpenAI кілтті қабылдамады. Кілт параметрін тексеріңіз.",
                     "access":"Бұл кілтке модель қолжетімсіз. OpenAI жобасының рұқсаттарын тексеріңіз.",
                     "limit":"OpenAI лимитіне жетті. API балансын тексеріңіз немесе кейінірек көріңіз.",
                     "network":"OpenAI-мен байланыс орнамады.","request":"OpenAI сұрауды қабылдамады.",
                     "reply":"OpenAI толық жауап бермеді."}[error]
            answer=Answer(tr(message)+"\n\n"+tr("Офлайн ZIA: ")+local.text,local.station,local.needs_origin)
        else:
            self.ai_history=(self.ai_history+[("user",question),("assistant",answer.text)])[-6:]
        self.chat_pending=question if answer.needs_origin else None
        if self.page=="chat":
            self.chat_deliver(answer);self.chat_status_refresh()
        else:self.chat_messages=(self.chat_messages+[(False,answer)])[-50:]

    def chat_page(self):
        uid=self.user["id"]
        if self.ai_owner!=uid:
            self.ai_cloud.cancel();self.ai_turn=None;self.ai_history=[]
            self.ai_key=self.ai_vault.get(uid);self.ai_owner=uid
        hero,h=card(12)
        hero.setStyleSheet("QFrame#card{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #D9EDF7,stop:1 #F7FAFC);border:1px solid #BFD6E6;border-radius:18px;}")
        self.content.addWidget(hero)
        top=row(h)
        face=UmbrellaFace()
        top.addWidget(face)
        intro=QVBoxLayout()
        intro.addWidget(label("ZIA",27,NAV,True))
        intro.addWidget(label("ZONIX Intelligent Assistant",17,NAV,True))
        intro.addWidget(label(tr('Алматыдағы жаңбыр, бос қолшатыр және жақын бокс туралы сұраңыз.'),12,MUTED,wrap=True))
        top.addLayout(intro,1)
        ai_bar=row(h)
        mode=label("",13,MUTED,True,wrap=True);ai_bar.addWidget(mode,1)
        settings=button("",self.cloud_settings);ai_bar.addWidget(settings)
        position=row(self.content)
        position.addWidget(label(tr('Тұрған жеріңіз'),14,NAV,True))
        origin=readable_combo()
        origin.setAccessibleName(tr('Тұрған жеріңіз'))
        origin.addItem(tr('Орныңызды таңдаңыз'),None)
        for sid,name in enumerate(station_names(),1):origin.addItem(point(sid)["name"],sid)
        origin.setCurrentIndex(self.chat_origin or 0)
        position.addWidget(origin,1)
        position.addWidget(button("GPS",self.request_gps))
        self.gps_note=label(tr(self.gps_status),13,MUTED,wrap=True)
        self.content.addWidget(self.gps_note)
        log=QScrollArea()
        log.setWidgetResizable(True)
        log.setMinimumHeight(157)
        log.setAccessibleName(tr('Чат хабарламалары'))
        body=RainPanel(light=True)
        lines=QVBoxLayout(body)
        lines.setContentsMargins(0,2,4,2)
        lines.setSpacing(8)
        lines.setAlignment(Qt.AlignTop)
        log.setWidget(body)
        self.content.addWidget(log,1)
        def bubble(mine,answer):
            outer=QWidget()
            strip=QHBoxLayout(outer)
            strip.setContentsMargins(0,0,0,0)
            if mine:strip.addStretch(1)
            panel,inner=card(11)
            if mine:panel.setStyleSheet("QFrame#card{background:#DDF0FA;border:1px solid #BFDCE9;border-radius:12px;}")
            inner.setSpacing(4)
            inner.addWidget(label(tr('Сіз') if mine else "ZIA",12,MUTED,True))
            wording=label(answer.text,14,NAV,wrap=True)
            wording.setTextInteractionFlags(Qt.TextSelectableByMouse)
            inner.addWidget(wording)
            if answer.station:
                inner.addWidget(button(tr('BX-{0:02} · Картадан көру').format(answer.station),lambda:self.open_map_at(answer.station)))
            strip.addWidget(panel,5)
            if not mine:strip.addStretch(1)
            lines.addWidget(outer)
        def append(mine,answer):
            self.chat_messages.append((mine,answer))
            if len(self.chat_messages)>50:
                self.chat_messages.pop(0)
                lines.takeAt(1).widget().deleteLater()
            bubble(mine,answer)
        greeting=tr("Сәлем! Мен ZIA көмекшісімін. Сұрағыңызды қазақша, орысша немесе ағылшынша жазыңыз.")
        bubble(False,Answer(greeting))
        for mine,answer in self.chat_messages:bubble(mine,answer)
        scrollbar=log.verticalScrollBar()
        scrollbar.rangeChanged.connect(lambda low,high:scrollbar.setValue(high))
        field=QLineEdit()
        field.setMaxLength(500)
        field.setAccessibleName(tr('ZIA көмекшісіне сұрақ'))
        field.setPlaceholderText(tr('Мысалы, қай боксқа қайтарған тиімді?'))

        def respond(message):
            if self.ai_turn:return
            stocks=self.store.stocks()
            prediction=self.forecast.demands(*self.scenario)
            active=self.user["role"]=="member" and self.store.active(uid) is not None
            geo=gps_distances(self.gps) if self.gps else None
            ans=reply(message,self.chat_origin,stocks,prediction,self.scenario,
                      active,language=self.language,gps=geo,weather=self.weather.snapshot)
            if self.ai_key:
                lang=choose_language(message) if self.language=="auto" else self.language
                dist=geo if geo is not None else distances(self.chat_origin) if self.chat_origin else None
                def closest(eligible):
                    ids=[r["id"] for r in stocks if eligible(r)]
                    return min(ids,key=dist.get) if dist and ids else None
                facts={"city":"Almaty","demo_fee_KZT_per_started_minute":30,"demo_payment_on_return":True,
                       "weather":weather_text(self.weather.snapshot,lang),
                       "nearest_pickup":closest(lambda r:r["available"]>0),
                       "nearest_return":closest(lambda r:r["capacity"]>r["used"]),
                       "has_active_rental":active,"stations":[{"id":r["id"],"name":point(r["id"],lang)["name"],
                       "address":point(r["id"],lang)["address"],"umbrellas":r["available"],"free_docks":r["capacity"]-r["used"],
                       "scenario_demand_next_hour":prediction[r["id"]]} for r in stocks]}
                self.ai_turn=(uid,message,ans);self.chat_pending=None
                self.chat_status_refresh()
                self.ai_cloud.send(self.ai_key,request_body(message,facts,lang,self.ai_history))
                return
            self.chat_pending=message if ans.needs_origin else None
            append(False,ans)
            face.speak()
        def send(message):
            message=message.strip()
            if not message or self.ai_turn:return
            if KEY_RE.search(message):
                field.clear();self.statusBar().showMessage(tr("Кілтті чатқа емес, OpenAI параметріне енгізіңіз."),7000);return
            append(True,Answer(message))
            mentioned=stated_origin(message)
            if not mentioned and any(x in message.casefold() for x in ("i am at","i'm at","from the","at the")):mentioned=specific_station(message)
            if mentioned:
                origin.blockSignals(True)
                origin.setCurrentIndex(mentioned)
                origin.blockSignals(False)
                self.chat_origin=mentioned
                self.gps=None
                self.gps_status=""
                self.gps_note.clear()
            field.clear()
            follow_up=self.chat_pending if mentioned and len(message.split())<=3 else None
            respond(follow_up or message)
        def set_origin():
            self.chat_origin=origin.currentData()
            self.gps=None
            self.gps_status=""
            self.gps_note.clear()
            if self.chat_origin and self.chat_pending:
                append(True,Answer(tr('Тұрған жерім: ')+station_names()[self.chat_origin-1]))
                respond(self.chat_pending)
        self.chat_respond=respond
        origin.currentIndexChanged.connect(set_origin)
        shortcuts=row(self.content)
        prompts=[]
        for title in (tr('Бос қолшатырлар'),tr('Ең жақын бокс'),tr('Қайтаруға бос орын'),tr('Қайсысы тиімді?'),tr('Ауа райы')):
            pick=button(title,lambda text=title:send(text));shortcuts.addWidget(pick);prompts.append(pick)
        compose=row(self.content)
        compose.addWidget(field,1)
        submit=button(tr('Жіберу'),lambda:send(field.text()),"primary");compose.addWidget(submit)
        field.returnPressed.connect(lambda:send(field.text()))
        def refresh():
            busy=self.ai_turn is not None
            mode.setText(tr("OpenAI жауап дайындап жатыр…") if busy else ("OpenAI · GPT-5 mini" if self.ai_key else tr("Офлайн ZIA")))
            settings.setText(tr("OpenAI параметрлері") if self.ai_key else tr("OpenAI қосу"))
            for b in [submit,*prompts]:b.setEnabled(not busy)
        def deliver(ans):
            append(False,ans);face.speak()
        self.chat_deliver=deliver;self.chat_status_refresh=refresh;refresh()

    def map_page(self):
        from map_dashboard import DashboardSplit,NetworkPanel
        stocks={r["id"]:r for r in self.store.stocks()}
        uid=self.user["id"]
        member=self.user["role"]=="member"
        controls=row(self.content)
        search=QLineEdit()
        search.setClearButtonEnabled(True)
        search.setPlaceholderText(tr("Боксты атауы, мекенжайы немесе BX нөмірі бойынша іздеу"))
        controls.addWidget(search,3)
        controls.addWidget(button(tr("Іздеу"),lambda:find_station()))
        controls.addWidget(button(tr("Бүкіл Алматы"),self.city_overview))
        w,g=card(10)
        w.setStyleSheet("QFrame#card{background:#123752;border:1px solid #254B68;border-radius:14px;}")
        heading=row(g)
        heading.addWidget(label(tr("Алматы · станциялар"),16,"white",True))
        heading.addStretch()
        heading.addWidget(button("−",lambda:drawing.zoom_by(1/1.4)))
        heading.addWidget(button("+",lambda:drawing.zoom_by(1.4)))
        drawing=CampusMap({i:r["available"] for i,r in stocks.items()},self.map_station)
        drawing.device_coords=self.gps
        drawing.heat=getattr(self,"map_heat",True)
        g.addWidget(drawing,1)
        footer=row(g)
        heat=QCheckBox(tr("Қор тығыздығы"))
        heat.setStyleSheet("QCheckBox{color:#ECF7FF;background:transparent;}")
        heat.setChecked(drawing.heat)
        heat.setToolTip(tr("Түс бос қолшатыры көп станцияларда қоюланады."))
        def change_heat(value):
            self.map_heat=drawing.heat=value
            drawing.update()
        heat.toggled.connect(change_heat)
        footer.addWidget(heat)
        footer.addStretch()
        footer.addWidget(button(tr("Барлық бокс"),drawing.fit_all))
        credit=self.map_credit();credit.setText(credit.text().replace("#31576D","#B9DEF4"))
        g.addWidget(credit)
        network=NetworkPanel(stocks,self.store.inventory(),self.weather)
        self.content.addWidget(DashboardSplit(w,network))
        origin=readable_combo()
        origin.addItem(tr("Тұрған жеріңіз"),None)
        for sid in stocks:origin.addItem(point(sid)["name"],sid)
        origin.setCurrentIndex(self.chat_origin or 0)
        origin.currentIndexChanged.connect(lambda *_:self.map_origin(origin.currentData()))
        locrow=row(self.content)
        locrow.addWidget(origin,1)
        locrow.addWidget(button(tr("GPS · жақын бокс"),self.request_gps))
        self.gps_note=label(tr(self.gps_status) or tr("GPS қосыңыз немесе жаяу қашықтықты есептеу үшін тұрған орныңызды таңдаңыз."),13,MUTED,wrap=True)
        self.content.addWidget(self.gps_note)
        info,details=card(16)
        self.content.addWidget(info)
        ident=label("",13,GREEN,True)
        title=label("",21,NAV,True)
        location=label("",14,NAV,wrap=True)
        capacity=label("",14,MUTED,wrap=True)
        for item in (ident,title,location,capacity):details.addWidget(item)
        def rental_action():
            active=self.store.active(uid)
            if active:self.confirm_return(drawing.current,active["id"])
            else:self.confirm_rent(drawing.current)
        action=button("",rental_action,"primary") if member else None
        if action:details.addWidget(action)
        dist=gps_distances(self.gps) if self.gps else distances(self.chat_origin) if self.chat_origin else {}
        unit=tr("түзу сызықпен") if self.gps else tr("жаяу")
        def select(sid):
            self.map_station=sid
            station=stocks[sid];p=point(sid)
            ident.setText(f"BX-{sid:02}   ·   {station_sites()[sid-1][0]}")
            title.setText(p["name"])
            location.setText(f"{p['address']} · {p['lat']:.5f}, {p['lon']:.5f}\n{station_sites()[sid-1][1]}")
            room=station["capacity"]-station["used"]
            capacity.setText(tr("Бос қолшатыр: {0}     Қайтаруға бос ұяшық: {1}").format(station["available"],room))
            if sid in dist:capacity.setText(capacity.text()+tr("     ·     {0} м {1}").format(dist[sid],unit))
            if action:
                active=self.store.active(uid)
                action.setText(tr("Осы боксқа қайтару") if active else tr("Осы бокстан жалға алу"))
                action.setEnabled(room>0 if active else station["available"]>0)
        drawing.selected.connect(select)
        select(drawing.current)
        rows=sorted(stocks,key=lambda i:dist.get(i,i))
        listing=table([tr("Бокс"),tr("Станция"),tr("Қолшатыр"),tr("Бос ұяшық"),tr("Қашықтық")],
                      [(f"BX-{i:02}",point(i)["name"],stocks[i]["available"],stocks[i]["capacity"]-stocks[i]["used"],tr("{0} м · {1}").format(dist[i],unit) if i in dist else tr("Орныңызды таңдаңыз")) for i in rows])
        listing.cellClicked.connect(lambda r,c:drawing.select(rows[r]))
        self.content.addWidget(listing)
        def find_station():
            query=search.text().strip().casefold()
            if not query:drawing.fit_all();return
            matches=[sid for sid in rows if query in f"BX-{sid:02} {point(sid)['name']} {point(sid)['address']} {station_names()[sid-1]}".casefold()]
            if not matches:
                self.gps_note.setText(tr("Мұндай бокс табылмады. Атауын немесе нөмірін тексеріңіз."))
                return
            sid=matches[0];drawing.center=drawing.points[sid-1];drawing.zoom=1.6
            drawing.place_pins();drawing.select(sid);listing.selectRow(rows.index(sid))
            self.gps_note.setText(f"BX-{sid:02} · {point(sid)['name']}")
        search.returnPressed.connect(find_station)
        screen=self.centralWidget()
        def refresh_stock():
            if screen is not self.centralWidget():return
            stocks.update({r["id"]:r for r in self.store.stocks()})
            network.update_stock(stocks,self.store.inventory())
            for r,sid in enumerate(rows):
                rowdata=stocks[sid];val=rowdata["available"];pin=drawing.pins[sid]
                pin.count=drawing.stock[sid]=val
                pin.setToolTip(tr("{0} · {1} бос қолшатыр").format(point(sid)["name"],val))
                pin.setText(f"{sid:02} · {val}");pin.update()
                listing.item(r,2).setText(str(val));listing.item(r,3).setText(str(rowdata["capacity"]-rowdata["used"]))
            drawing.update();select(drawing.current)
        timer=QTimer(w);timer.setInterval(8000);timer.timeout.connect(refresh_stock);timer.start()
        if self.user["role"]=="admin":self.content.addWidget(button(tr("Бокс жапсырмаларын PDF-ке сақтау"),self.export_stickers))
        self.content.addWidget(button(tr("ZIA көмекшісінен сұрау"),lambda:self.show_page("chat")))
        self.content.addStretch()


    @staticmethod
    def map_credit():
        credit=QLabel('<a style="color:#31576D" href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>')
        credit.setOpenExternalLinks(True)
        return credit

    def city_overview(self):
        d=QDialog(self);d.setWindowTitle(tr('Алматы қаласының картасы'));d.resize(930,610)
        v=QVBoxLayout(d);v.addWidget(label(tr('Алматы · пилот нүктелері'),20,NAV,True))
        view=CityView(self.store.folder)
        v.addWidget(view,1)
        v.addWidget(label(tr('Қала картасының көшелері интернеттен жүктеледі. Топталған белгіні бассаңыз, карта жақындайды.'),12,MUTED,wrap=True))
        actions=row(v);actions.addWidget(self.map_credit());actions.addStretch()
        actions.addWidget(button("−",lambda:view.zoom_by(-1)));actions.addWidget(button("+",lambda:view.zoom_by(1)))
        actions.addWidget(button(tr('Жабу'),d.reject))
        picked=[]
        def choose(sid):
            picked.append(sid);d.accept()
        view.picked.connect(choose);d.exec();d.deleteLater()
        if picked:self.open_map_at(picked[0])

    def stations_page(self):
        self.content.addWidget(label(tr('Қолшатырды жаңбырға шықпай тұрып алыңыз. Бокстар ғимарат ішінде немесе аялдама шатырының астында орналасқан.'),15,MUTED,wrap=True))
        chooser=readable_combo()
        self.station_filter=chooser
        chooser.setAccessibleName(tr('Бокс орналасқан орын'))
        chooser.addItems([tr('Барлық орын'),*dict.fromkeys(venue for venue,_ in station_sites())])
        filters=row(self.content)
        filters.addWidget(chooser,1)
        filters.addWidget(button(tr('Картаны ашу'),lambda:self.show_page("map")))
        tiles=[]
        for r in self.store.stocks():
            w,g=card(15)
            self.content.addWidget(w)
            venue,placement=station_sites()[r["id"]-1]
            tiles.append((venue,w))
            h=row(g)
            col=QVBoxLayout()
            cover=tr('Шатыр астында') if venue==tr('Аялдама') else tr('Ғимарат ішінде')
            col.addWidget(label(f"BX-{r['id']:02d}   ·   {cover}",12,GREEN,True))
            col.addWidget(label(point(r["id"])["name"],18,NAV,True))
            col.addWidget(label(point(r["id"])["address"],13,MUTED))
            col.addWidget(label(placement,14,NAV,wrap=True))
            col.addWidget(label(tr('Бос қолшатыр: {0}    Қайтаруға бос ұяшық: {1}    Сыйымдылық: {2}').format(r['available'], r['capacity'] - r['used'], r['capacity']),13,MUTED,wrap=True))
            h.addLayout(col,1)
            if self.user["role"]=="member":
                b=button(tr('Жалға алу'),lambda sid=r["id"]:self.confirm_rent(sid),"primary")
                b.setEnabled(r["available"]>0 and not self.store.active(self.user["id"]))
                h.addWidget(b)
        def filter_tiles(value):
            for venue,tile in tiles:
                tile.setVisible(value==tr('Барлық орын') or value==venue)
        chooser.currentTextChanged.connect(filter_tiles)
        self.content.addStretch()

    def inventory_page(self):
        items=self.store.inventory()
        h=row(self.content)
        search=QLineEdit()
        search.setPlaceholderText(tr('ID, станция немесе күй бойынша іздеу'))
        h.addWidget(search,1)
        h.addWidget(button(tr('+ Қолшатыр қосу'),lambda:self.asset_form(None),"primary"))
        rows=[(r["code"],station_names()[r["station"]-1] if r["station"] else "—",
              (tr('Жалға берілді') if r["station"] is None else tr('Қызмет көрсетуде') if r["maintenance"] else tr('Бос'))) for r in items]
        t=table(["ID",tr('Станция'),tr('Күйі')],rows)
        self.content.addWidget(t,1)
        search.textChanged.connect(lambda q:[t.setRowHidden(i,q.casefold() not in " ".join(r).casefold()) for i,r in enumerate(rows)])
        h=row(self.content)
        def selected():
            i=t.currentRow()
            return items[i] if i>=0 and not t.isRowHidden(i) else None
        def edit():
            r=selected()
            if r is not None:self.asset_form(r)
        def remove():
            r=selected()
            if r is not None and QMessageBox.question(self,tr('Жою'),r["code"]+tr(' жазбасын жоясыз ба?'))==QMessageBox.Yes:
                self.act(lambda:self.store.remove_asset(self.user["id"],r["code"]))
        ed=button(tr('Өңдеу'),edit)
        rm=button(tr('Жою'),remove)
        def update(*_):
            item=selected()
            ed.setEnabled(item is not None and item["station"] is not None)
            rm.setEnabled(item is not None and item["station"] is not None)
        t.itemSelectionChanged.connect(update);search.textChanged.connect(update);update()
        t.doubleClicked.connect(lambda *_:edit() if ed.isEnabled() else None)
        h.addWidget(ed);h.addWidget(rm);h.addStretch()

    def asset_form(self,r):
        d=QDialog(self)
        d.setWindowTitle(tr('Қолшатырды өңдеу') if r else tr('Қолшатыр қосу'))
        v=QVBoxLayout(d)
        form=QFormLayout()
        v.addLayout(form)
        code=QLineEdit(r["code"] if r else "")
        code.setPlaceholderText("ZN-2000")
        code.setReadOnly(r is not None)
        c=station_combo()
        repair=QCheckBox(tr('Қызмет көрсетуде'))
        if r:
            c.setCurrentIndex(r["station"]-1);repair.setChecked(bool(r["maintenance"]))
        form.addRow(tr('Қолшатыр ID'),code);form.addRow(tr('Станция'),c);form.addRow("",repair)
        err=label("",13,"#AA3B42",wrap=True);v.addWidget(err)
        def save():
            try:self.store.asset_edit(self.user["id"],code.text().strip().upper(),c.currentData(),repair.isChecked(),r is None)
            except (ValueError,sqlite3.Error) as ex:err.setText(str(ex));return
            d.accept()
        b=row(v);b.addWidget(button(tr('Болдырмау'),d.reject));b.addWidget(button(tr('Сақтау'),save,"primary"))
        if d.exec()==QDialog.Accepted:self.show_page("inventory")

    def payments_page(self):
        admin=self.user["role"]=="admin"
        uid=self.user["id"]
        invoices=self.store.invoices(uid)
        pending=sum(r["amount"] for r in invoices if r["paid_at"] is None)
        paid=sum(r["amount"] for r in invoices if r["paid_at"] is not None)
        metrics=row(self.content)
        for name,value,ink in ((tr('Төлеуге'),pending,NAV),(tr('Төленген сома'),paid,GREEN)):
            w,g=card(15)
            g.addWidget(label(name,13,MUTED,True))
            g.addWidget(label(f"{value:,} ₸".replace(","," "),24,ink,True))
            metrics.addWidget(w,1)
        self.content.addWidget(label(tr('Демо төлем. Ақша алынбайды.'),14,MUTED))
        if not admin:self.wallet_card()
        if admin:
            def export():
                path,_=QFileDialog.getSaveFileName(self,tr('Төлемдерді сақтау'),"ZONIX-payments.csv","CSV (*.csv);;JSON (*.json)")
                if path:
                    def save():
                        if path.lower().endswith(".json"):
                            self.store.export_payments_json(self.user["id"],path);return tr('JSON сақталды.')
                        self.store.export_payments(self.user["id"],path);return tr('CSV сақталды.')
                    self.act(save)
            actions=row(self.content)
            actions.addWidget(button(tr('CSV экспорттау'),export))
            def export_json():
                path,_=QFileDialog.getSaveFileName(self,tr('JSON есепті сақтау'),"ZONIX-payments.json","JSON (*.json)")
                if path:self.act(lambda:self.store.export_payments_json(self.user["id"],path) or tr('JSON сақталды.'))
            actions.addWidget(button(tr('JSON экспорттау'),export_json))
            actions.addWidget(button(tr('Есепті email-ге жіберу'),self.email_report_dialog))
            actions.addWidget(button(tr('Пилот айналымын есептеу'),self.pilot_turnover))
        if not invoices:
            w,g=card();self.content.addWidget(w)
            g.addWidget(label(tr('Қолшатыр қайтарылғанда төлем шоты осында шығады.'),16,NAV,wrap=True))
            if not admin:g.addWidget(button(tr('Картаны ашу'),lambda:self.show_page("map")))
            self.content.addStretch()

            return
        data=[(f"№ {r['id']}",r["code"],r["login"],f"{r['amount']} ₸",
               tr('Төлем күтуде') if r["paid_at"] is None else tr('Төленді')) for r in invoices]
        t=table([tr('Шот'),tr('Қолшатыр'),tr('Логин'),tr('Сома'),tr('Күйі')],data)
        self.content.addWidget(t,1)
        pane,g=card(17)
        self.content.addWidget(pane)
        heading=label("",18,NAV,True);g.addWidget(heading)
        trip=label("",14,MUTED,wrap=True);g.addWidget(trip)
        timing=label("",14,NAV,wrap=True);g.addWidget(timing)
        def pay():
            index=t.currentRow()
            if index<0:return
            bill=invoices[index]
            question=tr('№ {0} шоты бойынша {1} ₸ демо төлемді растайсыз ба?').format(bill['id'], bill['amount'])
            if QMessageBox.question(self,tr('Төлемді растау'),question)==QMessageBox.Yes:
                def record_payment():
                    amount=self.store.pay(uid,bill["id"])
                    self.receipt_focus=bill["id"]
                    return tr('Төлем қабылданды · {0} ₸ · Түбіртек № {1}').format(amount, bill['id'])
                self.act(record_payment,"payments")
        pay_button=button(tr('Төлеу'),pay,"primary")
        g.addWidget(pay_button)
        def select():
            index=t.currentRow()
            pane.setVisible(index>=0)
            if index<0:return
            bill=invoices[index]
            settled=bill["paid_at"] is not None
            heading.setText(f"{tr('Түбіртек') if settled else tr('Төлем шоты')} № {bill['id']}   ·   {bill['amount']} ₸")
            trip.setText(f"{station_names()[bill['origin']-1]} → {station_names()[bill['destination']-1]}   ·   {bill['code']}")
            minutes=max(1,(bill["ended"]-bill["started"]+59)//60)
            breakdown=tr('{0} мин × {1} ₸/мин   ·   Қайтарылды {2}').format(minutes, bill['rate'], stamp(bill['ended']))
            method=payment_names().get(bill["method"],tr('Қолмен расталған демо төлем'))
            timing.setText(breakdown + (tr('\nТөленді {0} · {1}').format(stamp(bill['paid_at']), method) if settled else ""))
            pay_button.setText(tr('Төлеу · {0} ₸').format(bill['amount']))
            pay_button.setVisible(not admin and not settled)
        t.itemSelectionChanged.connect(select)
        focus=next((i for i,bill in enumerate(invoices) if bill["id"]==self.receipt_focus),0)
        self.receipt_focus=None
        t.selectRow(focus)
        select()

    def email_report_dialog(self):
        """Send the current payment report through a user-configured SMTP server."""
        d=QDialog(self);d.setWindowTitle(tr('Есепті электрондық поштаға жіберу'));d.setMinimumWidth(500)
        v=QVBoxLayout(d);form=QFormLayout();v.addLayout(form)
        recipient=QLineEdit();sender=QLineEdit();host=QLineEdit();port=QLineEdit("587");password=QLineEdit();password.setEchoMode(QLineEdit.Password)
        recipient.setPlaceholderText("алушы@example.com");sender.setPlaceholderText("жіберуші@example.com");host.setPlaceholderText("smtp.gmail.com")
        form.addRow(tr('Алушының поштасы'),recipient);form.addRow(tr('Жіберуші поштасы'),sender);form.addRow(tr('SMTP сервері'),host);form.addRow(tr('SMTP порт'),port);form.addRow(tr('Пошта құпиясөзі'),password)
        tls=QCheckBox(tr('TLS шифрлау'));tls.setChecked(True);v.addWidget(tls)
        error=label("",13,"#AA3B42",wrap=True);v.addWidget(error)
        def send():
            temporary=None
            try:
                validate_email(recipient.text());validate_email(sender.text())
                temporary=Path(tempfile.mkstemp(prefix="zonix-report-",suffix=".csv")[1])
                self.store.export_payments(self.user["id"],temporary)
                result=send_report(recipient.text(),tr('ZONIX төлем есебі'),tr('ZONIX жүйесінің төлемдер есебі тіркелді.'),temporary,host.text(),port.text(),sender.text(),password.text(),tls.isChecked())
            except (ValueError,OSError,sqlite3.Error,RuntimeError) as ex:
                error.setText(str(ex));return
            finally:
                if temporary:
                    try:temporary.unlink()
                    except OSError:pass
            d.accept();QMessageBox.information(self,tr('Email'),result)
        actions=row(v);actions.addWidget(button(tr('Болдырмау'),d.reject));actions.addWidget(button(tr('Есепті жіберу'),send,"primary"));d.exec()

    def pilot_turnover(self):
        d=QDialog(self);d.setWindowTitle(tr('Алматы пилотының айналымы'));d.setMinimumWidth(445)
        v=QVBoxLayout(d);v.addWidget(label(tr('Жалпы түсім сценарийі'),19,NAV,True))
        v.addWidget(label(tr('Алматыдағы 8 ұсынылған бокс · 30 ₸/мин. Параметрлерді өзгертіп, айлық жалпы түсімді салыстырыңыз.'),14,MUTED,wrap=True))
        form=QFormLayout();v.addLayout(form)
        inputs=[]
        for title,value,maximum in [(tr('Бір бокста күніне жалға алу'),8,200),(tr('Орташа ұзақтық, мин'),12,360),(tr('Айдағы жұмыс күні'),20,31)]:
            box=QSpinBox();box.setRange(0,maximum);box.setValue(value);inputs.append(box);form.addRow(title,box)
        total=label("",24,GREEN,True);v.addWidget(total)
        def update():
            rents,minutes,days=(w.value() for w in inputs)
            total.setText(tr('{0:,} ₸ / ай').format(len(station_names()) * rents * minutes * days * 30).replace(","," "))
        for widget in inputs:widget.valueChanged.connect(update)
        update()
        v.addWidget(label(tr('Бұл жоспарлық сценарий. Бокстарды орнату, қызмет көрсету, тасымал және комиссия шығындары жеке есептеледі.'),13,MUTED,wrap=True))
        v.addWidget(button(tr('Жабу'),d.accept));d.exec()

    def history_page(self):
        admin=self.user["role"]=="admin"
        rows=self.store.history(None if admin else self.user["id"])
        if rows:
            controls=row(self.content)
            controls.addWidget(label(tr('Сұрыптау:'),13,MUTED,True))
            sort_by=readable_combo();sort_by.addItem(tr('Жаңа жазбалар'),"id");sort_by.addItem(tr('Сома бойынша'),"amount");sort_by.addItem(tr('Уақыты бойынша'),"started")
            direction=button(tr('Кему реті'),lambda:toggle_sort())
            controls.addWidget(sort_by);controls.addWidget(direction);controls.addStretch()
            table_box=[None];descending=[True]
            headers=["№",tr('Қолшатыр'),tr('Логин'),tr('Алу уақыты'),tr('Қайтару'),tr('Төлем')]
            def rebuild():
                key=sort_by.currentData()
                ordered=sorted(rows,key=lambda r:(r[key] is None,r[key] or 0),reverse=descending[0])
                vals=[(r["id"],r["code"],r["login"],stamp(r["started"]),stamp(r["ended"]) if r["ended"] is not None else tr('Белсенді'),
                       f"{r['amount']} ₸" if r["amount"] is not None else "—") for r in ordered]
                if table_box[0] is not None:table_box[0].deleteLater()
                table_box[0]=table(headers,vals);self.content.insertWidget(self.content.count()-1,table_box[0],1)
            def toggle_sort():
                descending[0]=not descending[0];direction.setText(tr('Кему реті') if descending[0] else tr('Өсу реті'));rebuild()
            sort_by.currentIndexChanged.connect(rebuild);rebuild()
        else:
            w,g=card();self.content.addWidget(w)
            g.addWidget(label(tr('Жалға алу тіркелгенде операция осы жерде көрсетіледі.'),15,MUTED,wrap=True))
            self.content.addStretch()


TEXT_COLOR="#243B53"


def configure_app(app):
    app.zonix_translator=DialogTranslator(app)
    app.installTranslator(app.zonix_translator)
    if "Segoe UI" not in QFontDatabase.families():
        fonts=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
        for filename in ("segoeui.ttf","segoeuib.ttf","arial.ttf"):
            QFontDatabase.addApplicationFont(str(fonts/filename))
    app.setFont(QFont("Segoe UI",10))
    app.setStyle("Fusion")
    palette=QPalette()
    for role,shade in ((QPalette.Window,"#F4F7FA"),(QPalette.WindowText,NAV),
                       (QPalette.Base,"#FFFFFF"),(QPalette.AlternateBase,"#F4F7FA"),
                       (QPalette.Text,NAV),(QPalette.Button,"#F8FAFC"),(QPalette.ButtonText,NAV),
                       (QPalette.Highlight,"#17476A"),(QPalette.HighlightedText,"#FFFFFF"),
                       (QPalette.PlaceholderText,"#516B80"),(QPalette.ToolTipBase,NAV),
                       (QPalette.ToolTipText,"#FFFFFF")):
        palette.setColor(role,QColor(shade))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--data-dir",type=Path)
    parser.add_argument("--phone-service",action="store_true")
    parser.add_argument("--phone-host")
    parser.add_argument("--self-check",action="store_true",help="Verify the packaged Qt UI and data in a temporary folder.")
    options=parser.parse_args()
    if options.phone_service:
        from phone_app import serve
        serve(options.data_dir,options.phone_host)
        return 0
    if options.self_check:
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
    app=QApplication(sys.argv[:1])
    app.setApplicationName("ZONIX Campus")
    app.setOrganizationName("ZONIX")
    configure_app(app)
    if options.self_check:
        with tempfile.TemporaryDirectory() as sandbox:
            win=Window(sandbox)
            win.user=win.store.login("admin","742619","admin")
            win.show_page("ai")
            win.show()
            app.processEvents()
            if win.grab().isNull() or win.forecast.test_count==0:
                return 2
            win.user=win.store.register("zia-demo","Zia-demo-0812","Zia-demo-0812")
            uid=win.user["id"]
            win.store.link_method(uid,"wallet",True)
            win.store.borrow(uid,5)
            win.store.finish(uid,6)
            if win.store.invoices(uid)[0]["method"]!="wallet":
                return 3
            qr=Path(sandbox)/"box.png"
            for sid in range(1,len(station_names())+1):
                qr.write_bytes(qr_png(sid))
                if read_box_image(str(qr))!=sid:return 4
            win.open_map_at(5)
            app.processEvents()
            if win.grab().isNull():return 5
            win.close()
            win.store.db.close()
        return 0
    folder=options.data_dir or Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    try:win=Window(folder,intro=True)
    except (ValueError,OSError,sqlite3.Error) as error:
        QMessageBox.critical(None,"ZONIX Campus",str(error));return 1
    win.show()
    QTimer.singleShot(550,win.start_phone)
    app.aboutToQuit.connect(win.stop_phone)
    return app.exec()


if __name__=="__main__":
    sys.exit(main())
