"""Shared presentation for the four reminder surfaces, in device-independent pixels."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication,QDialog,QLabel,QVBoxLayout,QHBoxLayout,QPushButton,QScrollArea,QWidget
from theme_registry import palette

def text(value,role=''):
    label=QLabel(value);label.setTextFormat(Qt.PlainText);label.setObjectName(role);label.setWordWrap(True);return label

def section(v,title):
    row=QHBoxLayout();row.setSpacing(10);row.addWidget(text(title,'section'));row.addStretch();v.addLayout(row);return row

def shell(d,title,caption,width,height):
    p=palette()
    d.setStyleSheet(('QDialog,QScrollArea,QWidget#entries{{background:{surface};color:{ink};}} '
        'QLabel,QCheckBox{{color:{ink};font-size:14px;}} QLabel#hero{{font-size:22px;font-weight:600;}} '
        'QLabel#section{{font-size:15px;font-weight:600;}} QLabel#subtitle{{color:{muted};font-size:13px;}} '
        'QLabel#mark{{background:{selected};color:{accentText};border-radius:8px;padding:3px 10px;font-weight:600;}} '
        'QListWidget,QPlainTextEdit,QLineEdit,QDateEdit,QDateTimeEdit{{color:{ink};background:{panel};'
        'border:1px solid {border};border-radius:8px;padding:5px;font-size:14px;selection-background-color:{selected};selection-color:{ink};}} '
        'QPlainTextEdit:focus,QLineEdit:focus,QDateEdit:focus,QDateTimeEdit:focus,QListWidget:focus{{border-color:{accent};}} '
        'QListWidget::item{{padding:5px 8px;border-radius:4px;}} QListWidget::item:selected{{background:{selected};color:{ink};}} '
        'QPushButton{{background:{panel};color:{ink};border:1px solid {border};border-radius:7px;padding:5px 12px;font-size:13px;}} '
        'QPushButton:hover{{background:{selected};}} QPushButton#primary{{background:{accentText};color:{accentOn};border:1px solid {accentText};font-weight:600;}} '
        'QPushButton:disabled{{color:{muted};}} QScrollArea{{border:0;}}').format(**p))
    v=QVBoxLayout(d);v.setContentsMargins(20,15,20,15);v.setSpacing(8)
    v.addWidget(text(title,'hero'));v.addWidget(text(caption,'subtitle'))
    sc=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen();area=sc.availableGeometry()
    d.resize(min(width,area.width()-32),min(height,area.height()-50));return v

def reminder_popup(parent,entries):
    d=QDialog(parent,Qt.Tool|Qt.WindowStaysOnTopHint);d.setWindowTitle('定时提醒');d.setAttribute(Qt.WA_DeleteOnClose);d.setAttribute(Qt.WA_ShowWithoutActivating)
    from datetime import datetime
    v=shell(d,'定时提醒',datetime.now().strftime('%m月%d日  %H:%M')+' · 本地时间',380,230 if len(entries)==1 else 345)
    scroll=QScrollArea();scroll.setWidgetResizable(True);body=QWidget();body.setObjectName('entries');cards=QVBoxLayout(body);cards.setContentsMargins(0,2,4,2)
    for entry in entries:
        head,sep,content=entry.partition('｜')
        if not sep or head not in ('开始','结束','已过时段'):head='闹钟';content=entry
        row=QHBoxLayout();row.addWidget(text(head,'mark'));row.addStretch();cards.addLayout(row);cards.addWidget(text(content,'section'))
    cards.addStretch();scroll.setWidget(body);v.addWidget(scroll,1)
    row=QHBoxLayout();row.addStretch();b=QPushButton('知道了');b.setObjectName('primary');b.clicked.connect(d.accept);row.addWidget(b);v.addLayout(row)
    d.show();return d


def play_chime(tasks,has_alarm,sync=False):
    from pathlib import Path
    import sys
    kinds={s.partition('｜')[0] for s in tasks}
    start='开始' in kinds
    end=bool({'结束','已过时段'} & kinds)
    name='change' if start and end else 'start' if start else 'end' if end else 'alarm'
    if sys.platform=='win32':
        import winsound
        try:
            winsound.PlaySound(str(Path(__file__).resolve().parent/'reminder_chimes'/(name+'.wav')),
                               winsound.SND_FILENAME|(0 if sync else winsound.SND_ASYNC)|winsound.SND_NODEFAULT)
            return
        except (RuntimeError,OSError):pass
    QApplication.beep()
