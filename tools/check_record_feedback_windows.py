import sys,subprocess,tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QApplication,QLabel
import desktop
from record_feedback import folder_for
from desktop_recording import DesktopRecording,monitor_rect,capture_executable
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory() as tmp,patch.object(desktop,'STATE_DIR',Path(tmp)):
    folder=Path(tmp)/'我的录像';folder.mkdir()
    with patch.object(desktop.QFileDialog,'getExistingDirectory',return_value=str(folder)):
        desktop.DesktopPet._choose_record_folder(None)
    assert folder_for(Path(tmp))==folder
    for i,scr in enumerate(app.screens()):
        box=QLabel('',None,Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint);box.setStyleSheet('background:#00cc00');box.setScreen(scr);box.setGeometry(scr.geometry());box.showFullScreen();app.processEvents()
        rec=DesktopRecording(None);d=NS(recording=rec,_recording_exit_pending=False,cancel_pointer=lambda:None,stop_walk=lambda:None,apply_surface_visibility=lambda:None,bubble=NS(report=None),tray=NS(setToolTip=lambda x:None))
        base=monitor_rect(scr);region=(base,(0 if i else 380,0 if i else 300,520,240))
        passed=[]
        def changed():
            desktop.DesktopPet._recording_changed(d)
            if rec.state=='recording':
                assert d._record_outline.isVisible() and d._record_outline.windowFlags() & Qt.WindowTransparentForInput
                assert scr.geometry().contains(d._record_outline.geometry()) and not d._record_outline.mask().contains(d._record_outline.rect().center())
                QTimer.singleShot(1500,d._stop_control.click)
        def finish(path,error):
            desktop.DesktopPet._recording_completed(d,path,error)
            assert d._record_outline is None and not error
            n=d._saved_notice;assert Path(path).parent==folder and n.isVisible()
            assert abs(n.geometry().bottom()-scr.availableGeometry().bottom())<25 and abs(n.geometry().right()-scr.availableGeometry().right())<25
            with patch.object(QDesktopServices,'openUrl',return_value=True) as op:
                n.open_button.click();assert Path(op.call_args.args[0].toLocalFile())==folder
            assert not n.isVisible()
            pix=subprocess.check_output([capture_executable(),'-v','error','-i',path,'-vf','scale=20:12','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'])
            assert sum(g>150 and r<80 for r,g in zip(pix[0::3],pix[1::3]))>220 and not any(r>180 and g<120 for r,g in zip(pix[0::3],pix[1::3])),(max(pix[0::3]),min(pix[1::3]))
            passed.append(True);app.quit()
        rec.changed.connect(changed);rec.completed.connect(finish)
        desktop.DesktopPet._start_recording(d,scr,region);timeout=QTimer(singleShot=True,interval=15000);timeout.timeout.connect(app.quit);timeout.start();app.exec();timeout.stop()
        assert passed;box.close();app.processEvents()
        print('PASS',scr.name(),'outline, decoded pixels, saved folder, toast location and open action',flush=True)
