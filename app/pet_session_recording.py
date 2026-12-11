"""Finalize each capture before pausing; concatenate only active segments."""
from pathlib import Path
import tempfile,os,time
from PySide6.QtCore import QObject,QProcess,Signal
from desktop_recording import DesktopRecording,capture_executable
class SessionRecording(QObject):
    completed=Signal(str,str);changed=Signal()
    def __init__(self,parent):
        super().__init__(parent);self.state='idle';self.microphone=self.system_audio=False
        self.worker=DesktopRecording(self);self.worker.changed.connect(self.sync);self.worker.completed.connect(self.segment_done)
        self.joiner=QProcess(self);self.joiner.finished.connect(self.joined)
        self.joiner.errorOccurred.connect(lambda e:self.fail(self.joiner.errorString()) if e==QProcess.FailedToStart else None)
        self.folder=None;self.accum=0;self.since=None
    @property
    def active(self):return self.state!='idle'
    def elapsed(self):return self.accum+(time.monotonic()-self.since if self.since is not None else 0)
    def setstate(self,s):
        if self.state!=s:self.state=s;self.changed.emit()
    def start(self,screen,output,region=None,window=None):
        if self.active:raise ValueError('已有录屏任务。')
        self.target=Path(output)
        if self.target.exists():raise ValueError('文件已存在。')
        self.folder=Path(tempfile.mkdtemp(prefix='.白龙录像-',dir=self.target.parent))
        self.source=screen,region,window;self.parts=[];self.intent='stop';self.reason='';self.accum=0;self.since=None
        try:self.next_segment()
        except Exception:
            self.folder.rmdir();self.folder=None;raise
    def next_segment(self):
        screen,region,window=self.source
        self.worker.microphone=self.microphone;self.worker.system_audio=self.system_audio
        self.worker.start(screen,self.folder/f'{len(self.parts):05d}.mp4',region,window)
    def sync(self):
        s=self.worker.state
        if s=='idle':return
        if s=='recording' and self.since is None:self.since=time.monotonic()
        if s not in ('recording','starting') and self.since is not None:self.accum=self.elapsed();self.since=None
        self.setstate('pausing' if self.intent=='pause' and s in ('stopping','verifying') else s)
    def pause(self):
        if self.state=='recording':self.intent='pause';self.worker.stop()
        elif self.state=='paused':
            self.intent='stop'
            try:self.next_segment()
            except (OSError,ValueError) as e:self.reason=str(e);self.merge()
    def stop(self):
        self.intent='stop'
        if self.state=='paused':self.merge()
        elif self.worker.active:self.worker.stop()
    def segment_done(self,path,error):
        if path:self.parts.append(Path(path))
        if error:self.reason=error
        if not self.parts:self.fail(error or '没有可保存的录制片段。');return
        if self.intent=='pause' and path and not error:self.setstate('paused')
        else:self.merge()
    def merge(self):
        self.setstate('verifying')
        if len(self.parts)==1:self.publish(self.parts[0]);return
        (self.folder/'list.txt').write_text(''.join("file '"+p.name+"'\n" for p in self.parts),'ascii')
        self.joiner.setWorkingDirectory(str(self.folder));self.joiner.start(capture_executable(),['-v','error','-n','-f','concat','-safe','1','-i','list.txt','-c','copy','-movflags','+faststart','joined.mp4'])
    def joined(self,code,status):
        if code==0 and status==QProcess.NormalExit:self.publish(self.folder/'joined.mp4')
        else:self.fail('无法合并片段。')
    def publish(self,p):
        try:os.rename(p,self.target)
        except OSError as exc:self.fail(str(exc));return
        # Only remove known session files after successful publication.
        for f in [*self.parts,self.folder/'list.txt']:f.unlink(missing_ok=True)
        try:self.folder.rmdir()
        except OSError:pass
        self.setstate('idle');self.completed.emit(str(self.target),self.reason)
    def fail(self,reason):
        try:self.folder.rmdir()
        except OSError:reason+=f'\n可恢复文件：{self.folder}'
        self.setstate('idle');self.completed.emit('',reason)
