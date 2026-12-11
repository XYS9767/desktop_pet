"""Explicit, locally stored single-display video capture for Windows."""
import ctypes
import os
import shutil
import sys
from ctypes import wintypes
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, QProcess, QTimer, Signal


def monitor_rect(screen):
    """Return physical virtual-desktop coordinates for the selected display."""
    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                    ('work', wintypes.RECT), ('flags', wintypes.DWORD),
                    ('device', wintypes.WCHAR * 32)]

    found = []
    user = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    get_info = user.GetMonitorInfoW
    get_info.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
    get_info.restype = wintypes.BOOL

    @callback_type
    def visit(handle, _dc, _rect, _data):
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        if get_info(handle, ctypes.byref(info)):
            r = info.monitor
            rect = (r.left, r.top, r.right-r.left, r.bottom-r.top)
            if rect == expected or (rect[:2] == expected[:2] and
                                    all(abs(a-b) <= tolerance for a,b in zip(rect[2:],expected[2:]))):
                found.append(rect)
        return True

    geometry = screen.geometry()
    scale = screen.devicePixelRatio()
    expected = (geometry.x(), geometry.y(), round(geometry.width()*scale),
                round(geometry.height()*scale))
    tolerance = max(1, round(scale))
    enumerate_monitors = user.EnumDisplayMonitors
    enumerate_monitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                  callback_type, wintypes.LPARAM]
    enumerate_monitors.restype = wintypes.BOOL
    enumerate_monitors(None, None, visit, 0)
    if len(found) != 1:
        raise ValueError('无法定位所选显示器。')
    return found[0]


def capture_arguments(rect, output):
    x, y, width, height = rect
    return ['-hide_banner', '-loglevel', 'error', '-n', '-f', 'gdigrab',
            '-framerate', '30', '-offset_x', str(x), '-offset_y', str(y),
            '-video_size', f'{width}x{height}', '-i', 'desktop', '-an',
            '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2',
            '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
            '-movflags', '+faststart', str(output)]


def capture_executable():
    bundled = Path(sys.executable).parent / '_internal' / 'recording'
    return next((str(p) for p in bundled.glob('ffmpeg*.exe')), None) or __import__('optional_tools').find_ffmpeg()


class DesktopRecording(QObject):
    changed = Signal()
    completed = Signal(str, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.state = 'idle'
        self.process = QProcess(self)
        self.process.started.connect(self._started)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._process_error)
        self.process.readyReadStandardError.connect(self._read_error)
        self.system_audio = False
        self.microphone = False
        self.audio = None
        self.mux = QProcess(self)
        self.mux.finished.connect(self._muxed)
        self.mux.errorOccurred.connect(lambda e:self._finish('','无法启动音视频合并。') if e==QProcess.ProcessError.FailedToStart else None)
        self.verifier = QProcess(self)
        self.verifier.finished.connect(self._verified)
        self.verifier.errorOccurred.connect(self._verify_error)
        self.verify_deadline = QTimer(self,singleShot=True,interval=12000)
        self.verify_deadline.timeout.connect(self.verifier.kill)
        self.delay = QTimer(self, singleShot=True, interval=350)
        self.delay.timeout.connect(self._launch)
        self.stop_deadline = QTimer(self, singleShot=True, interval=15000)
        self.stop_deadline.timeout.connect(self.process.kill)
        self.guard = QTimer(self,interval=200)
        self.guard.timeout.connect(self._check_target)
        self.error = ''

    def _check_target(self):
        if self.watch and self.state in ('starting','recording'):
            try: valid = self.watch()
            except (RuntimeError,ValueError,OSError): valid = False
            if not valid:
                self.end_reason = '录制目标已关闭、最小化或显示尺寸发生变化。'
                self.stop()
                return False
        return True

    @property
    def active(self):
        return self.state != 'idle'

    def start(self, screen, output, region=None, window=None):
        if self.active:
            raise ValueError('已有录屏任务。')
        executable = capture_executable()
        if not executable:
            raise ValueError('未找到 FFmpeg 录屏工具。')
        target = Path(output)
        if target.suffix.casefold() != '.mp4' or target.exists():
            raise ValueError('请选择新的 MP4 文件名。')
        if shutil.disk_usage(target.parent).free < 100 * 1024**2:
            raise ValueError('录屏目录剩余空间不足 100 MB。')
        self.watch = None
        if window is None:
            base = monitor_rect(screen)
            rect = base
            if region is not None:
                from record_region import physical_region
                from PySide6.QtGui import QGuiApplication
                if isinstance(region,tuple):
                    chosen,(x,y,w,h)=region
                    if chosen!=base or min(x,y)<0 or min(w,h)<4 or x+w>base[2] or y+h>base[3]:raise ValueError('选区已失效，请重新选择。')
                    rect=(base[0]+x,base[1]+y,w,h)
                else:rect = physical_region(region,screen.geometry(),base)
                signature = (base,screen.devicePixelRatio(),screen.geometry())
                self.watch = lambda: screen in QGuiApplication.screens() and (monitor_rect(screen),screen.devicePixelRatio(),screen.geometry()) == signature
        else:
            from record_window import identity
            handle, expected = window
            self.watch = lambda: identity(handle) == expected
            if not expected or not self.watch(): raise ValueError('目标窗口已关闭、最小化或大小已变。')
            rect = (0,0,*expected[1:])
        self.target = target
        self.partial = target.with_name(f'.{target.stem}-{uuid4().hex[:8]}.partial.mp4')
        self.executable, self.arguments = executable, capture_arguments(rect, self.partial)
        if region is not None and (rect[2]%2 or rect[3]%2):
            self.arguments[self.arguments.index('-vf')+1]='null'
            self.arguments[self.arguments.index('yuv420p')]='yuv444p'
        if window is not None:
            first = self.arguments.index('-offset_x')
            end = self.arguments.index('-an')
            self.arguments[first:end] = ['-draw_mouse','0','-i',f'hwnd={handle}']
        self.end_reason = ''
        self.error = ''
        self.state = 'starting'
        self.changed.emit()
        self.delay.start()

    def _launch(self):
        if self.watch and not self.watch_safe():
            self._finish('', '录制目标已变化。')
            return
        try:
            from record_audio import AudioCapture
            self.audio=AudioCapture(self.partial,self.microphone,self.system_audio) if self.microphone or self.system_audio else None
        except Exception as exc:
            self._finish('','无法打开录音设备：'+str(exc));return
        self.guard.start()
        self.process.start(self.executable, self.arguments)

    def watch_safe(self):
        try:return self.watch()
        except (ValueError,RuntimeError,OSError):return False

    def _started(self):
        try:
            if self.audio:self.audio.start()
        except Exception as exc:
            self.audio.error='无法启动音频采集：'+str(exc)
            self.stop();return
        if self.state == 'stopping':
            self.process.write(b'q\n')
        else:
            self.state = 'recording'
            self.changed.emit()

    def stop(self):
        if self.state in ('idle', 'stopping', 'verifying'):
            return
        if self.delay.isActive():
            self.delay.stop()
            self._finish('', '录屏已取消。')
            return
        self.state = 'stopping'
        self.changed.emit()
        self.process.write(b'q\n')
        self.stop_deadline.start()

    def _read_error(self):
        message = bytes(self.process.readAllStandardError()).decode('utf-8', errors='replace')
        self.error = (self.error + message)[-900:]

    def _process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart and self.active:
            self._finish('', self.process.errorString())

    def _finished(self, code, exit_status):
        self._read_error()
        if self.audio:
            self.audio.close()
            if self.audio.error:
                self._finish('',self.audio.error);return
        if code == 0 and exit_status == QProcess.ExitStatus.NormalExit:
            self.stop_deadline.stop()
            self.state = 'verifying'
            self.changed.emit()
            if not self.audio:
                self.mixed=self.partial
                self._muxed(0,QProcess.ExitStatus.NormalExit);return
            self.mixed=self.partial.with_suffix('.mixed.mp4')
            self.mux.start(self.executable,self.audio.mux_args(self.partial,self.mixed))
        else:self._finish('',self.error.strip() or '录屏异常结束。')

    def _muxed(self,code,status):
        if code==0 and status==QProcess.ExitStatus.NormalExit:
            self.verify_deadline.start()
            self.verifier.start(self.executable,['-v','error','-xerror','-i',str(self.mixed),
                '-map','0:v:0',*(['-map','0:a:0'] if self.audio else []),'-t','0.2','-f','framemd5','pipe:1'])
        else:
            self._finish('',bytes(self.mux.readAllStandardError()).decode('utf8','replace')[-500:] or '音视频合并失败。')

    def _verify_error(self,error):
        if error==QProcess.ProcessError.FailedToStart and self.state=='verifying':
            self._finish('','无法校验录像：'+self.verifier.errorString())

    def _verified(self,code,status):
        frames=bytes(self.verifier.readAllStandardOutput()).splitlines()
        if code or status!=QProcess.ExitStatus.NormalExit or not all(any(line.startswith(prefix) for line in frames) for prefix in ((b'0,',b'1,') if self.audio else (b'0,',))):
            self._finish('','未能解码录像的视频或音频。');return
        try:os.rename(self.mixed,self.target)
        except OSError as error:self._finish('',str(error))
        else:self._finish(str(self.target),'')

    def _finish(self, result, error):
        if self.audio:
            self.audio.close()
            if result or not self.partial.exists():self.audio.cleanup()
            else:error+='\n音频临时文件：'+'、'.join(str(t['path']) for t in self.audio.tracks)
            self.audio=None
        if result:self.partial.unlink(missing_ok=True)
        self.verify_deadline.stop()
        self.guard.stop()
        self.stop_deadline.stop()
        if error and self.partial.is_file():
            error += f'\n临时文件：{self.partial}'
        self.state = 'idle'
        self.changed.emit()
        self.completed.emit(result, error or self.end_reason)
