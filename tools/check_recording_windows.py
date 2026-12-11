import sys,tempfile,subprocess,re,wave,math,array,winsound
from pathlib import Path
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QLabel
from record_region import RegionPicker
from desktop_recording import DesktopRecording,capture_executable,monitor_rect
from record_window import identity
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
ff=capture_executable()
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 wavefile=root/'tone.wav'
 with wave.open(str(wavefile),'wb') as w:
    w.setparams((1,2,8000,0,'NONE',''));w.writeframes(array.array('h',(round(4200*math.sin(2*math.pi*650*n/8000)) for n in range(8000))).tobytes())
 for mode in ('region','window','full'):
  for i in range(4):
    scr=app.screens()[i%len(app.screens())];rec=DesktopRecording(None)
    assert not rec.system_audio and not rec.microphone
    rec.system_audio=bool(i&1);rec.microphone=bool(i&2)
    cover=QLabel('录制范围和音源验收');cover.setStyleSheet('background:#16704a');cover.setScreen(scr)
    cover.setGeometry(scr.geometry());cover.showFullScreen();app.processEvents()
    out=root/f'{mode}{i}.mp4';done=[];sources=[]
    def changed():
        if rec.state=='recording':
            sources.extend(t['path'].suffixes[-2] for t in rec.audio.tracks) if rec.audio else None
            QTimer.singleShot(400,lambda:winsound.PlaySound(str(wavefile),winsound.SND_ASYNC|winsound.SND_FILENAME))
            QTimer.singleShot(1900,rec.stop)
    rec.changed.connect(changed);rec.completed.connect(lambda *r:(done.append(r),app.quit()))
    if mode=='region':
        picker=RegionPicker(scr);picker.show();app.processEvents()
        def drag(a,b):
            QTest.mousePress(picker,Qt.LeftButton,pos=a);QTest.mouseMove(picker,b);QTest.mouseRelease(picker,Qt.LeftButton,pos=b)
        c=picker.rect().center();before=picker.area.getRect();drag(c,c+QPoint(40,25));assert picker.area.getRect()[:2]!=before[:2] and picker.area.getRect()[2:]==before[2:]
        edge=QPoint(round(picker.area.right()*picker.width()/picker.pw),round(picker.area.center().y()*picker.height()/picker.ph))
        drag(edge,edge+QPoint(30,0));assert picker.area.width()>before[2]
        size=[(321,241),(640,360),(503,250),(416,313)][i]
        for f,n in zip(picker.fields,size):f.setValue(n)
        picker.selected.connect(lambda r:rec.start(scr,out,region=r));assert not rec.active
        picker.go.click()
    elif mode=='full':
        size=monitor_rect(scr)[2:];rec.start(scr,out)
    else:
        hwnd=int(cover.winId());info=identity(hwnd);size=tuple(n+n%2 for n in info[1:]);rec.start(scr,out,window=(hwnd,info))
    timeout=QTimer(singleShot=True,interval=25000);timeout.timeout.connect(app.quit);timeout.start();app.exec();timeout.stop()
    assert done and done[0][0]==str(out),done
    assert set(sources)==({'.system'} if i&1 else set())|({'.mic'} if i&2 else set()),sources
    meta=subprocess.run([ff,'-hide_banner','-i',str(out)],capture_output=True).stderr.decode('utf8','replace')
    assert f'{size[0]}x{size[1]}' in meta and ('Audio: aac' in meta)==bool(i),meta
    subprocess.run([ff,'-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
    if i&1:
        pcm=array.array('h');pcm.frombytes(subprocess.check_output([ff,'-v','error','-i',str(out),'-map','0:a','-ac','1','-ar','8000','-f','s16le','-']))
        def amp(seg,f):return abs(sum(x*complex(math.cos(j*f),math.sin(j*f)) for j,x in enumerate(seg)))/400
        assert any(amp(pcm[j:j+800],650*math.tau/8000)>max(20,6*amp(pcm[j:j+800],730*math.tau/8000)) for j in range(0,len(pcm)-800,800))
    print('PASS',mode,size,sources,flush=True);cover.close();app.processEvents()
