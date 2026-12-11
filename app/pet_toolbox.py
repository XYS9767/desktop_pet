"""User-initiated desktop tools; state and notifications stay on this computer."""
import ctypes,json,os,sys,time
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QObject,QTimer,QPoint,QRect,Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication,QInputDialog,QMessageBox,QPushButton,QFileDialog
from desktop_core import atomic_json
from pet_local_core import advance,agenda_events
from pet_tool_dialogs import alarm_dialog,review,share_dialog,agenda_dialog
class Toolbox(QObject):
    def __init__(self,pet,state,monitor):
        super().__init__(pet);self.pet=pet;self.state=Path(state);self.file=self.state/'toolbox.json'
        try:self.data=json.loads(self.file.read_text('utf8'))
        except (ValueError,OSError):self.data={}
        self.hidden=False;self.awake=0;self.away=0;self.active_task='';self.last_ime=None
        self.action_timer=QTimer(self,singleShot=True);self.action_timer.timeout.connect(self.step)
        self.badges={};self.popup=None;self.turn=0;self.layout_key=None;self.last_layout=None
        self.timer=QTimer(self,interval=500);self.timer.timeout.connect(self.tick)
        from reminder_voice import Announcer
        self.announcer=Announcer(self)
        self.announcer.unavailable.connect(lambda msg:self.pet.say(msg,6000))
        self.alarm_timer=QTimer(self,interval=1000);self.alarm_timer.timeout.connect(self.check_alarms)
        if monitor:self.alarm_timer.start()
        pet.setAcceptDrops(True)
        if monitor:self.timer.start();QTimer.singleShot(400,self,self.layout)
    def save(self):atomic_json(self.file,self.data)
    def menu(self,root):
        schedule=root.addMenu('定时提醒')
        schedule.addAction('任务清单 · 按时段提醒…',lambda:QTimer.singleShot(0,self,lambda:agenda_dialog(self)))
        schedule.addAction('一次性 / 每日闹钟…',lambda:QTimer.singleShot(0,self,lambda:alarm_dialog(self)))
        schedule.addSeparator()
        voice=schedule.addAction('朗读提醒内容');voice.setCheckable(True);voice.setChecked(self.data.get('voice',True))
        voice.toggled.connect(self.set_voice)
        schedule.addAction('试听语音',lambda:self.announcer.submit(['开始｜写周报（至 10:00）'],[],True,True))
        tools=root.addMenu('桌宠工具');tools.setObjectName('pet_tools')
        def action(label,fn):tools.addAction(label,lambda:QTimer.singleShot(0,self,fn))

        screens=tools.addMenu('区域截图与标注')
        for sc in QApplication.screens():screens.addAction(sc.name(),lambda checked=False,s=sc:QTimer.singleShot(0,self,lambda:self.screenshot(s)))
        action('工作断点…',self.note)
        action('立即返回' if self.away else '让开 30 秒',self.restore if self.away else self.yield_space)
        action('设置招牌动作…',self.signature)
        if self.data.get('signature'):
            root.addAction(self.data['signature']['name'],lambda:self.play(self.data['signature']))
        action('发之前检查…',review)
        action('发文件到手机…',self.pick_file)
        action('PowerShell 命令提醒…',self.shell_help)
        ime=tools.addAction('提示当前窗口中英文模式');ime.setCheckable(True);ime.setChecked(bool(self.data.get('ime')))
        ime.toggled.connect(self.set_ime)
        wake=tools.addMenu('临时保持唤醒')
        for n in (15,30,60):wake.addAction(f'{n} 分钟',lambda checked=False,n=n:self.wake(n))
        if self.awake:wake.addAction('提前结束',lambda:self.wake(0))
    def set_voice(self,v):
        self.data['voice']=bool(v);self.save()
        if not v:self.announcer.silence()
    def set_ime(self,v):self.data['ime']=v;self.last_ime=None;self.save()
    def note(self):
        old=self.data.get('note',{})
        if old:
            m=QMessageBox();m.setWindowTitle('工作断点');m.setTextFormat(Qt.PlainText);m.setText(old['text']+'\n'+old['time'])
            edit=m.addButton('编辑',QMessageBox.ActionRole);clear=m.addButton('已接上',QMessageBox.AcceptRole);m.addButton('关闭',QMessageBox.RejectRole);m.exec()
            if m.clickedButton()==clear:self.data.pop('note',None);self.save();self.badge('note',None);return
            if m.clickedButton()!=edit:return
        value,ok=QInputDialog.getMultiLineText(None,'工作断点','回来先做什么？',old.get('text',''))
        if ok and value.strip():self.data['note']={'text':value.strip(),'time':datetime.now().strftime('%m-%d %H:%M')};self.save()
    def badge(self,key,text,fn=None,point=None):
        b=self.badges.get(key)
        if not text:
            if b:b.hide()
            return
        if not b:
            b=QPushButton(None);b.setWindowFlags(Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
            b.setAttribute(Qt.WA_ShowWithoutActivating);b.setStyleSheet('QPushButton{background:#f5effa;color:#594969;border:1px solid #cabdd7;border-radius:8px;padding:4px 9px}')
            if fn:b.clicked.connect(fn)
            self.badges[key]=b
        b.setText(text);b.adjustSize()
        if point is None:point=self.pet.pos()+QPoint(5,{'note':0,'wake':28,'task':56,'ime':84}.get(key,0))
        sc=QApplication.screenAt(point) or self.pet.screen() or QApplication.primaryScreen();g=sc.availableGeometry()
        b.move(max(g.left(),min(point.x(),g.right()-b.width()+1)),max(g.top(),min(point.y(),g.bottom()-b.height()+1)));b.show()
    def yield_space(self):
        if self.pet.recording.active:return
        self.pet.cancel_pointer();self.pet.stop_walk();self.pet.throwing=False
        self.original_pos=self.pet.pos();self.original=self.pet.geometry();self.card=self.pet.bubble.geometry() if self.pet.bubble.isVisible() else QRect()
        g=self.pet.screen().availableGeometry();p=self.original.center()
        self.paw=min((QPoint(g.left(),p.y()),QPoint(g.right(),p.y()),QPoint(p.x(),g.top()),QPoint(p.x(),g.bottom())),key=lambda q:(q-p).manhattanLength())
        self.away=time.monotonic()+30;self.hidden=True;self.pet.apply_surface_visibility();self.badge('paw','🐾 返回',self.restore,self.paw)
    def restore(self):
        self.away=0;self.hidden=False;self.badge('paw',None);self.pet.move(self.original_pos);self.pet.apply_surface_visibility()
    def wake(self,n):
        ok=ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if n else 0x80000000)
        if not ok:self.pet.say('无法修改临时唤醒状态',3000);return
        self.awake=time.monotonic()+60*n if n else 0
        if not n:self.badge('wake',None)
    def signature(self):
        options={}
        for group,items in self.pet.action_groups().items():
            for item in items:options[f"{group} / {item.get('name',item['id'])}"]=(group,item['id'])
        if not options:return
        name,ok=QInputDialog.getText(None,'招牌动作','名称',text=self.data.get('signature',{}).get('name','收工啦'))
        if not ok or not name.strip():return
        seq=[]
        for i in range(3):
            values=(['完成选择'] if i else [])+list(options)
            value,ok=QInputDialog.getItem(None,'招牌动作',f'第 {i+1} 个动作',values,0,False)
            if not ok:return
            if value=='完成选择':break
            seq.append(options[value])
        text,ok=QInputDialog.getText(None,'招牌动作','最后的台词（可空）')
        if not ok:return
        sig=dict(name=name.strip(),seq=seq,text=text);self.play(sig)
        if QMessageBox.question(None,'预演招牌动作','保存这组动作？')==QMessageBox.Yes:self.data['signature']=sig;self.save()
    def play(self,sig):
        self.queue=[]
        groups=self.pet.action_groups()
        for group,id_ in sig['seq']:self.queue.extend(it for it in groups.get(group,[]) if it['id']==id_)
        self.line=sig['text'];self.action_timer.stop();self.step()
    def step(self):
        if self.queue:
            item=self.queue.pop(0);self.pet.choose(item,interactive=True,manual=True);self.action_timer.start(max(150,int(item.get('durationMs',1800))))
        elif self.line:self.pet.say(self.line,4000)
    def screenshot(self,screen):
        if self.pet.recording.active or self.hidden:return
        from record_region import RegionPicker
        from pet_annotation import Editor
        self.hidden=True;self.pet.apply_surface_visibility()
        for b in self.badges.values():b.hide()
        def pick():
            try:
                pix=screen.grabWindow(0);pix.setDevicePixelRatio(1)
                if pix.isNull():raise ValueError('无法截取此屏幕')
                self.picker=RegionPicker(screen);self.picker.go.setText('预览标注')
                def selected(value):
                    _,(x,y,w,h)=value;self.preview=Editor(pix.copy(x,y,w,h));self.preview.show()
                self.picker.selected.connect(selected);self.picker.destroyed.connect(self.end_pick);self.picker.show();self.picker.activateWindow()
            except (ValueError,RuntimeError) as e:self.end_pick();self.pet.say(str(e),4000)
        QTimer.singleShot(200,self,pick)
    def end_pick(self):self.hidden=False;self.pet.apply_surface_visibility()
    def pick_file(self):
        f,_=QFileDialog.getOpenFileName(None,'选择发送到手机的文件')
        if f:self.transfer(Path(f))
    def transfer(self,path):
        try:share_dialog(path)
        except (ValueError,OSError) as e:QMessageBox.warning(None,'无法分享',str(e))
    def shell_help(self):
        import shutil
        path=self.state/'petwait.ps1'
        src=(Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).parent)/'petwait.ps1'
        shutil.copyfile(src,path)
        cmd=". '"+str(path).replace("'","''")+"'"
        m=QMessageBox();m.setWindowTitle('PowerShell 命令提醒');m.setText('在需要的终端运行下面的加载命令，然后执行 petwait { npm run build }。不会修改终端配置。\n'+cmd)
        copy=m.addButton('复制加载命令',QMessageBox.AcceptRole);m.addButton('关闭',QMessageBox.RejectRole);m.exec()
        if m.clickedButton()==copy:QApplication.clipboard().setText(cmd)
    def tasks(self):
        self.active_task=''
        for f in (self.state/'task-events').glob('*.json'):
            try:
                v=json.loads(f.read_text('utf8'))
                if v['state']=='running':
                    import psutil
                    if psutil.pid_exists(int(v['pid'])):self.active_task=f"{str(v['name'])[:20]} · {max(0,int(time.time()-v['start']))} 秒";continue
                    v['state']='cancelled';v['code']=130
                label={'failed':'失败','cancelled':'已取消','success':'成功'}.get(v['state'],'已结束')
                self.pet.say(f"{v['name']} {label} · 退出码 {v['code']}",7000);f.unlink()
            except (KeyError,ValueError,OSError,TypeError):continue
    def layout(self):
        screens=QApplication.screens()
        if not screens:return
        def ident(s):return (s.name()+' '+s.serialNumber()).strip()
        key='|'.join(sorted(ident(s)+':'+str(s.geometry().getRect()) for s in screens))
        layouts=self.data.setdefault('layouts',{})
        if key!=self.layout_key:
            self.layout_key=key;entry=layouts.get(key)
            if entry:
                for widget,label in [(self.pet,'pet'),(self.pet.bubble,'card')]:
                    if label=='card' and not self.pet.settings.get('panel_detached'):continue
                    name,rx,ry=entry[label];sc=next((s for s in screens if ident(s)==name),screens[0]);g=sc.availableGeometry()
                    widget.move(g.x()+round(rx*max(0,g.width()-widget.width())),g.y()+round(ry*max(0,g.height()-widget.height())))
                    if label=='card':self.pet.remember_card_anchor(widget.geometry())
                self.pet.position_bubble()
            else:self.pet.ensure_on_screen()
            self.last_layout=None;return
        if self.hidden or self.pet.recording.active or not self.pet.isVisible():return
        entry={}
        for widget,label in [(self.pet,'pet'),(self.pet.bubble,'card')]:
            sc=QApplication.screenAt(widget.geometry().center()) or screens[0];g=sc.availableGeometry()
            entry[label]=[ident(sc),max(0,min(1,(widget.x()-g.left())/max(1,g.width()-widget.width()))),max(0,min(1,(widget.y()-g.top())/max(1,g.height()-widget.height())))]
        if entry==self.last_layout and layouts.get(key)!=entry:layouts[key]=entry;self.save()
        self.last_layout=entry
    def tick(self):
        self.turn+=1;now=time.monotonic()
        if self.awake and now>=self.awake:self.wake(0)
        if self.away and now>=self.away and not any(r.contains(QCursor.pos()) for r in (self.original,self.card)):self.restore()
        visible=self.pet.isVisible() and not self.hidden and not self.pet.recording.active
        self.badge('note','🔖 断点' if visible and self.data.get('note') else None,self.note)
        self.badge('wake',f'☕ {max(1,int((self.awake-now+59)//60))} 分钟 · 结束' if visible and self.awake else None,lambda:self.wake(0))
        if self.turn%2==0:
            self.layout();self.tasks()
        self.badge('task',self.active_task if visible else None)
        if self.data.get('ime') and visible and sys.platform=='win32':
            from pet_ime import ime_status
            current=ime_status()
            if current and current!=self.last_ime:self.badge('ime',current[1]);self.ime_until=now+1
            self.last_ime=current
            if not current or now>=getattr(self,'ime_until',0):self.badge('ime',None)
        else:self.badge('ime',None)
    def check_alarms(self):
        now=datetime.now()
        due,left=advance(self.data.get('alarms',[]),now)
        tasks,agenda=agenda_events(self.data.get('agenda',[]),now)
        alarms=list(due)
        due.extend(tasks)
        if tasks:self.data['agenda']=agenda
        if due:
            self.data['alarms']=left;self.save()
            from reminder_style import reminder_popup
            self.announcer.submit(tasks,alarms,self.data.get('voice',True))
            reminder_popup(self.pet,due)
    def close(self):
        self.announcer.close();self.alarm_timer.stop();self.timer.stop();self.action_timer.stop()
        if self.awake:self.wake(0)
        for b in self.badges.values():b.close()
