"""Screenshot annotations operate on a frozen physical-pixel pixmap."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QWidget,QFileDialog,QApplication
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtCore import Qt,QRect,QPoint,QSize
import math
class Canvas(QWidget):
    def __init__(self,pix):
        super().__init__();self.pix=pix;self.pix.setDevicePixelRatio(1);self.items=[];self.start=None;self.tip=None;self.mode='箭头'
    def target(self):
        size=self.pix.size().scaled(self.size(),Qt.KeepAspectRatio)
        r=QRect(QPoint(0,0),size);r.moveCenter(self.rect().center());return r
    def point(self,e):
        r=self.target();q=e.position()
        return QPoint(max(0,min(self.pix.width()-1,round((q.x()-r.x())*self.pix.width()/max(1,r.width())))),max(0,min(self.pix.height()-1,round((q.y()-r.y())*self.pix.height()/max(1,r.height())))))
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton and self.target().contains(e.position().toPoint()):self.start=self.tip=self.point(e)
    def mouseMoveEvent(self,e):
        if self.start is not None:self.tip=self.point(e);self.update()
    def mouseReleaseEvent(self,e):
        if self.start is not None:self.items.append((self.mode,self.start,self.point(e)));self.start=None;self.update()
    def image(self):
        img=self.pix.copy();p=QPainter(img);p.setRenderHint(QPainter.Antialiasing)
        width=max(2,round(self.pix.width()/500));p.setPen(QPen(QColor('#df324d'),width))
        for mode,a,b in self.items+([(self.mode,self.start,self.tip)] if self.start is not None else []):
            if mode=='方框':p.drawRect(QRect(a,b).normalized())
            else:
                p.drawLine(a,b);angle=math.atan2(b.y()-a.y(),b.x()-a.x())
                for diff in (-0.5,0.5):p.drawLine(b,b-QPoint(round(5*width*math.cos(angle+diff)),round(5*width*math.sin(angle+diff))))
        p.end();return img
    def paintEvent(self,e):
        p=QPainter(self);p.drawPixmap(self.target(),self.image())
class Editor(QDialog):
    def __init__(self,pix):
        super().__init__();self.setWindowTitle('截图标注 · Enter 复制 / Esc 取消');v=QVBoxLayout(self);self.canvas=Canvas(pix);v.addWidget(self.canvas)
        bar=QHBoxLayout();v.addLayout(bar)
        for label,cb in [('箭头',lambda:setattr(self.canvas,'mode','箭头')),('方框',lambda:setattr(self.canvas,'mode','方框')),('撤销',self.undo),('另存 PNG',self.save),('复制',self.copy)]:
            b=QPushButton(label);b.setAutoDefault(False);b.clicked.connect(cb);bar.addWidget(b)
        self.resize(760,500)
    def undo(self):
        if self.canvas.items:self.canvas.items.pop();self.canvas.update()
    def save(self):
        p,_=QFileDialog.getSaveFileName(self,'保存截图','','PNG (*.png)')
        if p:
            if self.canvas.image().save(p,'PNG'):self.accept()
            else:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self,'保存失败','无法写入所选文件。')
    def copy(self):QApplication.clipboard().setPixmap(self.canvas.image());self.accept()
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Return,Qt.Key_Enter):self.copy()
        else:super().keyPressEvent(e)
