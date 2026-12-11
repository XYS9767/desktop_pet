"""Visible stop control, independent of the pet's hide/show lifecycle."""
from theme_registry import palette
import ctypes
from ctypes import wintypes
from PySide6.QtCore import Qt,QElapsedTimer,QTimer
from PySide6.QtWidgets import QPushButton,QApplication

class StopControl(QPushButton):
    def __init__(self,recorder):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                            Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAccessibleName('停止并保存录像')
        self.clock=QElapsedTimer()
        self.timer=QTimer(self,interval=500);self.timer.timeout.connect(self.tick)
        self.recorder=recorder
        self.pause_button=QPushButton('暂停',self)
        self.pause_button.clicked.connect(lambda:recorder.pause())
        self.pause_button.hide()
        self.clicked.connect(recorder.stop)
    def tick(self):
        secs=int(self.recorder.elapsed()) if hasattr(self.recorder,"elapsed") else self.clock.elapsed()//1000
        self.setText(f'■ 停止录制  {secs//60:02d}:{secs%60:02d}')
    def update_state(self,state,screen):
        if state=='idle':
            self.timer.stop();self.hide();return
        if not self.isVisible():
            self.setStyleSheet(('QPushButton{{background:{surface};color:{accentText};border:1px solid {border};'
                               'border-radius:15px;padding:4px 12px;font-weight:600}} QPushButton:hover{{background:{selected}}} '
                               'QPushButton:pressed{{background:{panel};border-color:{accent}}}').format(**palette()))
            area=(screen if screen in QApplication.screens() else QApplication.primaryScreen()).availableGeometry()
            self.setFixedSize(236 if hasattr(self.recorder,'pause') else 158,34);self.move(area.right()-self.width()-16,area.top()+16)
            self.show()
            ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(int(self.winId())),0x11)
        can_pause=hasattr(self.recorder,'pause')
        self.setEnabled(state in ('recording','paused'))
        if can_pause:
            self.setStyleSheet(self.styleSheet().split('/*alignment*/')[0]+'/*alignment*/ StopControl{text-align:left;padding-left:12px}')
            self.pause_button.setGeometry(163,2,70,30);self.pause_button.setVisible(state in ('recording','paused'))
            self.pause_button.setText('继续' if state=='paused' else '暂停')
        if state=='paused':self.timer.stop();self.tick();return
        if state=='recording':
            self.clock.start();self.tick();self.timer.start()
        else:
            self.timer.stop();self.setText('正在准备录屏…' if state=='starting' else '正在保存录像…')
