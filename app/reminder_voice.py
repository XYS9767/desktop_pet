"""Serialize chimes and offline SAPI speech without blocking the desktop UI."""
import re,sys,threading
from collections import deque
from PySide6.QtCore import QObject,Signal,Qt,QLocale,QTimer

def spoken_text(alarms,tasks):
    parts=['提醒你，'+a+'。' for a in alarms]
    for item in tasks:
        kind,_,name=item.partition('｜')
        if kind=='开始':
            m=re.fullmatch(r'(.*)（至 (\d{2}):(\d{2})）',name,re.S)
            if m:
                title,h,minute=m.groups()
                name=f'该{title}了，预计{int(h)}点'+(f'{int(minute)}分' if int(minute) else '整')+'结束'
            else:name='该'+name+'了'
        elif kind=='结束':name+='的时间到了'
        else:name+='的计划时段已过'
        parts.append(name+'。')
    return ' '.join(parts)

class Announcer(QObject):
    chime_done=Signal();unavailable=Signal(str)
    def __init__(self,parent):
        super().__init__(parent);self.queue=deque();self.current=None;self.phase='idle';self.engine=None;self.closed=False
        self.chime_done.connect(self.after_chime,Qt.QueuedConnection)
    def submit(self,tasks,alarms,read=True,preview=False):
        if self.closed or preview and (self.current or self.queue):return
        self.queue.append([list(tasks),list(alarms),read]);self.next()
    def next(self):
        if self.closed or self.current is not None or not self.queue:return
        self.current=self.queue.popleft();self.phase='chime'
        tasks,alarms,_=self.current
        def run():
            from reminder_style import play_chime
            try:play_chime(tasks,bool(alarms),sync=True)
            finally:
                try:self.chime_done.emit()
                except RuntimeError:pass
        threading.Thread(target=run,daemon=True).start()
    def after_chime(self):
        if self.closed or self.current is None:return
        tasks,alarms,read=self.current
        if not read:self.finish();return
        from PySide6.QtTextToSpeech import QTextToSpeech
        if self.engine is None:
            self.engine=QTextToSpeech('sapi',self)
            self.engine.setLocale(QLocale('zh_CN'))
            self.engine.stateChanged.connect(self.state_changed)
        if self.engine.state()==QTextToSpeech.State.Error or self.engine.voice().locale().language()!=QLocale.Language.Chinese:
            self.unavailable.emit('未找到可用的 Windows 本地中文语音，已保留提示音。');self.finish();return
        self.phase='speech';self.engine.say(spoken_text(alarms,tasks))
    def state_changed(self,state):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if self.phase=='speech' and state in (QTextToSpeech.State.Ready,QTextToSpeech.State.Error):
            if state==QTextToSpeech.State.Error:self.unavailable.emit('中文朗读不可用，文字提醒仍然保留。')
            self.finish()
    def finish(self):
        self.phase='idle';self.current=None
        QTimer.singleShot(0,self,self.next)
    def silence(self):
        for entry in self.queue:entry[2]=False
        if self.current:self.current[2]=False
        if self.phase=='speech' and self.engine:self.engine.stop()
    def close(self):
        self.closed=True;self.queue.clear();self.silence()
