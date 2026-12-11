"""Display-local selection in logical coordinates; capture in physical pixels."""
from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

def physical_region(selection, geometry, physical):
    x,y,w,h=physical
    area=selection.normalized().intersected(QRect(0,0,geometry.width(),geometry.height()))
    if area.width()<4 or area.height()<4: raise ValueError('选区太小，请重新拖选。')
    # Map both edges, including the exclusive end, to avoid rounding past a monitor.
    left,right=[round(n*w/geometry.width()) for n in (area.x(),area.x()+area.width())]
    top,bottom=[round(n*h/geometry.height()) for n in (area.y(),area.y()+area.height())]
    return x+left,y+top,right-left,bottom-top


class RegionPicker(QWidget):
    selected=Signal(object)
    def __init__(self,screen):
        from desktop_recording import monitor_rect
        from PySide6.QtWidgets import QFrame,QHBoxLayout,QLabel,QSpinBox,QPushButton
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground);self.setAttribute(Qt.WA_DeleteOnClose)
        self.setScreen(screen);self.setGeometry(screen.geometry())
        self.base=monitor_rect(screen);_,_,self.pw,self.ph=self.base
        self.area=QRect();self.anchor=None;self.bar=QFrame(self)
        self.bar.setStyleSheet('QFrame{background:#263347;color:white} QSpinBox,QPushButton{background:white;color:black}')
        row=QHBoxLayout(self.bar);self.fields=[]
        for label,n in [('宽',self.pw),('高',self.ph)]:
            row.addWidget(QLabel(label));f=QSpinBox();f.setRange(4,n);f.setSuffix(' px');f.setKeyboardTracking(False)
            row.addWidget(f);self.fields.append(f);f.valueChanged.connect(self.typed)
        self.go=QPushButton('开始录制');row.addWidget(self.go);self.go.clicked.connect(self.confirm)
        cancel=QPushButton('取消');row.addWidget(cancel);cancel.clicked.connect(self.close)
        self.bar.adjustSize();self.bar.move(12,12)
        self.set_area(QRect(self.pw//4,self.ph//4,self.pw//2,self.ph//2))
    def set_area(self,r):
        w=max(4,min(self.pw,r.width()));h=max(4,min(self.ph,r.height()))
        self.area=QRect(max(0,min(r.x(),self.pw-w)),max(0,min(r.y(),self.ph-h)),w,h)
        for f,n in zip(self.fields,(w,h)):
            f.blockSignals(True);f.setValue(n);f.blockSignals(False)
        self.update()
    def typed(self,*_):
        self.set_area(QRect(self.area.x(),self.area.y(),*(f.value() for f in self.fields)))
    def confirm(self):
        self.hide();self.selected.emit((self.base,self.area.getRect()));self.close()
    def paintEvent(self,e):
        p=QPainter(self);p.fillRect(self.rect(),QColor(0,0,0,78));p.setPen(Qt.white)
        p.drawText(16,self.bar.geometry().bottom()+24,'框内移动 · 拖边或角调整 · 框外重画 · Esc 取消')
        p.scale(self.width()/self.pw,self.height()/self.ph);p.drawRect(self.area)
    def point(self,e):
        from PySide6.QtCore import QPoint
        q=e.position()
        return QPoint(max(0,min(self.pw-1,round(q.x()*self.pw/self.width()))),max(0,min(self.ph-1,round(q.y()*self.ph/self.height()))))
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        p=self.anchor=self.point(e);r=self.orig=QRect(self.area);d=round(6*self.pw/self.width())
        self.drag=('l' if abs(p.x()-r.left())<=d else 'r' if abs(p.x()-r.right())<=d else '')+('t' if abs(p.y()-r.top())<=d else 'b' if abs(p.y()-r.bottom())<=d else '')
        if not r.adjusted(-d,-d,d,d).contains(p):self.drag='new'
        elif not self.drag:self.drag='move'
    def mouseMoveEvent(self,e):
        if self.anchor is None:return
        p=self.point(e);r=QRect(self.orig)
        if self.drag=='new':r=QRect(self.anchor,p).normalized()
        elif self.drag=='move':r.translate(p-self.anchor)
        else:
            if 'l' in self.drag:r.setLeft(min(r.right()-3,p.x()))
            if 'r' in self.drag:r.setRight(max(r.left()+3,p.x()))
            if 't' in self.drag:r.setTop(min(r.bottom()-3,p.y()))
            if 'b' in self.drag:r.setBottom(max(r.top()+3,p.y()))
        self.set_area(r)
    def mouseReleaseEvent(self,e):
        if self.anchor is not None:self.mouseMoveEvent(e);self.anchor=None
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:self.close()
        else:super().keyPressEvent(e)
