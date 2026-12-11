import unittest,tempfile,os,sys,time,json,http.client,ctypes
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
from types import SimpleNamespace
from PySide6.QtCore import Qt,QTimer,QPoint,QRect
from PySide6.QtGui import QColor,QPixmap
from PySide6.QtWidgets import QApplication,QWidget,QMenu,QMessageBox,QInputDialog
from PySide6.QtTest import QTest
from pet_toolbox import Toolbox
from pet_local_core import advance,matches,masked
from pet_transfer import Transfer,lan_addresses
from pet_annotation import Editor
app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
class Fixture(QWidget):
    def __init__(self):
        super().__init__();self.bubble=QWidget();self.settings={'panel_detached':True};self.recording=SimpleNamespace(active=False)
        self.logs=[];self.move(150,170);self.resize(120,120);self.bubble.setGeometry(300,300,130,90)
    def ensure_on_screen(self):pass
    def remember_card_anchor(self,r):self.anchor=QRect(r)
    def apply_surface_visibility(self):
        if self.toolbox.hidden:self.hide();self.bubble.hide()
        else:self.show();self.bubble.show()
    def position_bubble(self):pass
    def cancel_pointer(self):pass
    def stop_walk(self):pass
    def choose(self,item,**k):self.logs.append(item['id'])
    def action_groups(self):return {'行为':[dict(id='wave',durationMs=150),dict(id='jump',durationMs=150)]}
    def say(self,text,*args):self.logs.append(text)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.dir=Path(self.tmp.name);self.pet=Fixture();self.tool=Toolbox(self.pet,self.dir,False);self.pet.toolbox=self.tool
    def tearDown(self):
        self.tool.close();self.pet.bubble.close();self.pet.close();self.tmp.cleanup()
    def test_alarm_no_recording_even_exists(self):
        del self.pet.recording
        m=QMenu();self.tool.menu(m);self.assertIn('定时提醒',[a.text() for a in m.actions()])
        now=datetime.now();past=now-timedelta(days=2)
        self.tool.data['alarms']=[dict(text='一次',when=past.isoformat(),daily=False),dict(text='每日',when=past.isoformat(),daily=True)]
        self.tool.save()
        with patch('reminder_style.play_chime') as beep:
            self.tool.alarm_timer.start(50);QTest.qWait(230);self.tool.alarm_timer.stop();beep.assert_called_once()
        from PySide6.QtWidgets import QLabel
        self.assertTrue(any(w.windowTitle()=='定时提醒' and {'一次','每日'} <= {label.text() for label in w.findChildren(QLabel)} for w in app.topLevelWidgets()))
        left=json.loads(self.tool.file.read_text('utf8'))['alarms'];self.assertEqual(len(left),1);self.assertGreater(datetime.fromisoformat(left[0]['when']),now)
    def test_redaction(self):
        t='Authorization: Bearer AAbbCC0011 request-id=abc9; a@example.com 13812345678'
        f=matches(t);self.assertEqual(len(f),3)
        self.assertEqual(masked(t,[f[0],f[2]]),'Authorization: Bearer [已隐藏] request-id=abc9; a@example.com [已隐藏]')
    def test_wake_released(self):
        self.tool.wake(15);self.assertGreater(self.tool.awake,time.monotonic()+890);self.tool.wake(0);self.assertFalse(self.tool.awake)
    def test_board_and_return(self):
        with patch.object(QInputDialog,'getMultiLineText',return_value=('验证配置',True)):self.tool.note()
        self.assertEqual(json.loads(self.tool.file.read_text('utf8'))['note']['text'],'验证配置')
        self.pet.show();self.pet.bubble.show();before=self.pet.pos()
        self.tool.yield_space();self.assertFalse(self.pet.isVisible());self.assertTrue(self.tool.badges['paw'].isVisible())
        self.tool.badges['paw'].click();self.assertEqual(self.pet.pos(),before);self.assertTrue(self.pet.isVisible())
    def test_signature_play_and_cancel(self):
        sig=dict(name='收工',seq=[['行为','wave'],['行为','jump']],text='结束');self.tool.play(sig);QTest.qWait(400)
        self.assertEqual(self.pet.logs,['wave','jump','结束']);self.pet.logs.clear();self.tool.play(sig);self.tool.action_timer.stop();QTest.qWait(200);self.assertEqual(self.pet.logs,['wave'])
    def test_png_and_undo(self):
        pix=QPixmap(321,199);pix.fill(QColor('white'));d=Editor(pix);d.show();app.processEvents()
        before=d.canvas.image().toImage();p=d.canvas.target().center()
        QTest.mousePress(d.canvas,Qt.LeftButton,pos=p);QTest.mouseRelease(d.canvas,Qt.LeftButton,pos=p+QPoint(45,20));self.assertNotEqual(before,d.canvas.image().toImage())
        d.undo();self.assertEqual(before,d.canvas.image().toImage());d.copy();self.assertEqual(app.clipboard().pixmap().size(),pix.size());d.close()
    def test_layout_restore(self):
        self.pet.show();self.tool.layout();self.tool.layout();self.tool.layout()
        saved=self.tool.data['layouts'][self.tool.layout_key];before=self.pet.pos();self.pet.move(500,450);self.tool.layout_key=None;self.tool.layout()
        self.assertEqual(before,self.pet.pos());self.assertIn('card',saved)
    def test_lan_real_download(self):
        host=lan_addresses()[0];p=self.dir/'示例.bin';p.write_bytes(os.urandom(150000));s=Transfer(p,host)
        try:
            from urllib.parse import urlsplit
            u=urlsplit(s.url)
            def fetch(path):
                c=http.client.HTTPConnection(host,u.port,timeout=5);c.request('GET',path);r=c.getresponse();v=(r.status,r.read());c.close();return v
            self.assertEqual(fetch('/')[0],404);self.assertEqual(fetch(u.path),(200,p.read_bytes()));self.assertEqual(fetch(u.path)[0],404)
        finally:s.close()
if __name__=='__main__':unittest.main(verbosity=2)
