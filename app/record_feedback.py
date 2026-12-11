"""Recording location and non-activating Windows recording feedback."""
import ctypes,json,math
from theme_registry import palette
from ctypes import wintypes
from pathlib import Path
from PySide6.QtCore import Qt,QRect,QUrl,QStandardPaths
from PySide6.QtGui import QColor,QDesktopServices,QPainter,QRegion
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QVBoxLayout,QHBoxLayout

def folder_for(state):
    try:
        value=json.loads((state/'recording-folder.json').read_text('utf8'))['folder']
        if value and Path(value).is_absolute():return Path(value)
    except (OSError,ValueError,KeyError,TypeError):pass
    return Path(QStandardPaths.writableLocation(QStandardPaths.MoviesLocation) or Path.home()/'Videos')/'白龙录屏'

def save_folder(state,path):
    from desktop_core import atomic_json
    if not Path(path).is_absolute() or not Path(path).is_dir():raise ValueError('请选择已有文件夹。')
    atomic_json(state/'recording-folder.json',{'folder':str(path)})

flags=Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus
class RegionOutline(QWidget):
    def __init__(self,screen,region):
        super().__init__(None,flags|Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating);self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setScreen(screen)
        base,(x,y,w,h)=region
        sg=screen.geometry();sx=sg.width()/base[2];sy=sg.height()/base[3]
        x0=math.floor(x*sx);y0=math.floor(y*sy)
        outer=QRect(sg.x()+x0-3,sg.y()+y0-3,math.ceil((x+w)*sx)-x0+6,math.ceil((y+h)*sy)-y0+6)
        self.setGeometry(outer.intersected(sg))
        r=self.rect();length=min(20,r.width()//2,r.height()//2)
        corners=QRegion()
        for x in (0,r.width()-length):
            for y in (0,r.height()-length):corners=corners.united(QRegion(QRect(x,y,length,length)))
        self.setMask(corners.intersected(QRegion(r).subtracted(QRegion(r.adjusted(2,2,-2,-2)))))
        self.show()
        ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(int(self.winId())),0x11)
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor(palette()['accent']))

class SavedNotice(QWidget):
    def __init__(self,path,screen):
        super().__init__(None,flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating);self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAccessibleName('录像已保存');self.path=Path(path)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(('SavedNotice{{background:{surface};border:1px solid {border}}} QLabel{{color:{ink}}} '
                           'QPushButton{{color:{accentText};background:{selected};border:1px solid {border};border-radius:6px;padding:5px 10px}} '
                           'QPushButton:hover{{background:{panel}}}').format(**palette()))
        layout=QVBoxLayout(self);layout.addWidget(QLabel('录像已保存'));layout.addWidget(QLabel(self.path.name))
        row=QHBoxLayout();layout.addLayout(row)
        self.open_button=QPushButton('打开所在文件夹');row.addWidget(self.open_button);self.open_button.clicked.connect(self.open_folder)
        close=QPushButton('关闭');row.addWidget(close);close.clicked.connect(self.close)
        self.adjustSize();screen=screen if screen in QApplication.screens() else QApplication.primaryScreen()
        a=screen.availableGeometry();self.move(a.right()-self.width()-13,a.bottom()-self.height()-14);self.show()
    def open_folder(self):
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))):self.close()
