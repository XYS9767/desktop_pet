"""Standalone local tool dialogs, with explicit confirmation for external sharing."""
from datetime import datetime
import io,time
from PySide6.QtCore import Qt,QDateTime,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QListWidget,QLineEdit,
    QLabel,QDateTimeEdit,QCheckBox,QPushButton,QPlainTextEdit,QListWidgetItem,QMessageBox,QInputDialog)
from pet_local_core import matches,masked
from reminder_style import shell,section,text as styled_text
def button(layout,text,fn):
    b=QPushButton(text);layout.addWidget(b);b.clicked.connect(fn);return b
def alarm_dialog(tool):
    d=QDialog();d.setWindowTitle('定时提醒 · 桌宠运行时响铃');v=shell(d,'我的闹钟','按本地时间响铃，可设置为每日重复。',460,425);top=section(v,'已设闹钟');lst=QListWidget();v.addWidget(lst,1)
    def refresh():
        lst.clear()
        for a in tool.data.get('alarms',[]):lst.addItem(('每日 ' if a['daily'] else '一次 ')+a['when'].replace('T',' ')+'　'+a['text'])
    refresh();section(v,'新闹钟');text=QLineEdit();text.setPlaceholderText('提醒内容');v.addWidget(text)
    when=QDateTimeEdit(QDateTime.currentDateTime().addSecs(60));when.setDisplayFormat('yyyy-MM-dd HH:mm');when.setCalendarPopup(True);v.addWidget(when)
    daily=QCheckBox('每日重复');v.addWidget(daily)
    def add():
        value=text.text().strip();dt=when.dateTime().toPython().replace(second=0,microsecond=0,tzinfo=None)
        if not value or dt<=datetime.now():QMessageBox.information(d,'定时提醒','请填写内容并选择未来时间。');return
        tool.data.setdefault('alarms',[]).append(dict(text=value,when=dt.isoformat(timespec='minutes'),daily=daily.isChecked()));tool.save();refresh();text.clear()
    def remove():
        if 0<=lst.currentRow()<len(tool.data.get('alarms',[])):tool.data['alarms'].pop(lst.currentRow());tool.save();refresh()
    button(top,'删除所选',remove);footer=QHBoxLayout();footer.addStretch();button(footer,'关闭',d.reject);button(footer,'添加提醒',add).setObjectName('primary');v.addLayout(footer);d.exec()
def review():
    d=QDialog();d.setWindowTitle('发之前检查 · 仅在本机处理');v=QVBoxLayout(d);src=QPlainTextEdit();src.setPlaceholderText('在这里粘贴要检查的文字');v.addWidget(src)
    v.removeWidget(src);pair=QHBoxLayout();v.addLayout(pair);pair.addWidget(src)
    out=QPlainTextEdit();out.setReadOnly(True);pair.addWidget(out);lst=QListWidget();v.addWidget(lst);status=QLabel();v.addWidget(status)
    def preview():
        selected=[lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState()==Qt.Checked]
        out.setPlainText(masked(src.toPlainText(),selected))
    def scan():
        text=src.toPlainText();lst.blockSignals(True);lst.clear()
        from PySide6.QtWidgets import QTextEdit
        from PySide6.QtGui import QTextCursor,QColor
        marks=[]
        for a,b,kind in matches(text):
            mark=QTextEdit.ExtraSelection();mark.cursor=src.textCursor()
            pos=lambda n:len(text[:n].encode('utf-16le'))//2
            mark.cursor.setPosition(pos(a));mark.cursor.setPosition(pos(b),QTextCursor.KeepAnchor);mark.format.setBackground(QColor('#fbd9ad'));marks.append(mark)
            it=QListWidgetItem(f'{kind} · 第 {a+1} 个字符');it.setData(Qt.UserRole,(a,b,kind));it.setFlags(it.flags()|Qt.ItemIsUserCheckable);it.setCheckState(Qt.Checked);lst.addItem(it)
        src.setExtraSelections(marks);lst.blockSignals(False);status.setText(f'{lst.count()} 处待确认；未匹配不代表没有敏感信息。');preview()
    lst.itemChanged.connect(preview);src.textChanged.connect(scan);scan()
    button(v,'复制处理后的文本',lambda:(QApplication.clipboard().setText(out.toPlainText()),d.accept()));button(v,'取消',d.reject);d.resize(580,540);d.exec()
def share_dialog(path):
    import qrcode
    from pet_transfer import Transfer,lan_addresses
    from PySide6.QtGui import QImage
    if not path.is_file():return
    if QMessageBox.question(None,'发到手机？',f'允许同一局域网通过二维码下载此文件一次？\n{path.name}')!=QMessageBox.Yes:return
    ips=lan_addresses()
    if not ips:QMessageBox.information(None,'局域网不可用','没有可用的局域网地址；请连接同一 Wi-Fi。');return
    ip=ips[0]
    if len(ips)>1:
        ip,ok=QInputDialog.getItem(None,'选择网络','手机所在局域网的电脑地址',ips,0,False)
        if not ok:return
    session=Transfer(path,ip)
    try:
        img=qrcode.make(session.url);buf=io.BytesIO();img.save(buf,format='PNG')
        d=QDialog();d.setWindowTitle('手机扫码下载');v=QVBoxLayout(d);pic=QLabel();pic.setPixmap(QPixmap.fromImage(QImage.fromData(buf.getvalue())));v.addWidget(pic)
        status=QLabel();v.addWidget(status);v.addWidget(QLabel('手机须连接同一局域网；访客网络隔离或防火墙可能阻止连接。'))
        button(v,'取消分享',d.reject)
        timer=QTimer(d,interval=250)
        def tick():
            left=max(0,int(session.deadline-time.monotonic()))
            status.setText(f'{path.name} · 剩余 {left} 秒')
            if session.done or (left==0 and not session.busy):d.accept()
        timer.timeout.connect(tick);timer.start();tick();d.exec()
    finally:session.close()
def agenda_dialog(tool):
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QDateEdit
    from pet_local_core import parse_agenda
    d=QDialog();d.setWindowTitle('任务清单 · 按电脑本地时间提醒');v=shell(d,'任务清单','每项任务会在开始和结束时各提醒一次。',550,520)
    top=section(v,'已安排');now=styled_text('','subtitle');top.addWidget(now)
    def clock():now.setText(datetime.now().strftime('%m月%d日 %H:%M')+' · 本地时间')
    clock();ticker=QTimer(d,interval=1000);ticker.timeout.connect(clock);ticker.start()
    saved=QListWidget();v.addWidget(saved,3);empty=styled_text('还没有任务，可在下方导入清单。','subtitle');v.addWidget(empty)
    def refresh():
        current=saved.currentRow();saved.clear()
        for a in tool.data.get('agenda',[]):
            status='已结束' if a['ended'] else '进行中' if a['started'] else '待开始'
            start,end=a['start'],a['end'];end_label=end[11:] if start[:10]==end[:10] else end[5:].replace('T',' ')
            saved.addItem(f"{a['text']}\n{start[5:].replace('T',' ')} – {end_label}　·　{status}")
        empty.setVisible(saved.count()==0);saved.setVisible(saved.count()>0)
        if current>=0:saved.setCurrentRow(current)
    refresh();last=[repr(tool.data.get('agenda',[]))]
    def sync_list():
        latest=repr(tool.data.get('agenda',[]))
        if latest!=last[0]:last[0]=latest;refresh()
    ticker.timeout.connect(sync_list)
    def delete():
        i=saved.currentRow()
        if i>=0:tool.data['agenda'].pop(i);tool.save();refresh()
    button(top,'删除所选任务',delete)
    dates=section(v,'导入清单')
    day=QDateEdit(QDate.currentDate());day.setCalendarPopup(True);day.setDisplayFormat('yyyy-MM-dd');dates.addWidget(day)
    src=QPlainTextEdit();src.setPlaceholderText('09:00-10:00 写周报\n10:15 到 11:30 评审上线方案\n23:30-00:15 夜间检查');v.addWidget(src,2);v.addWidget(styled_text('每行一项；结束早于开始时，按次日结束。','subtitle'))
    def add():
        try:items=parse_agenda(src.toPlainText(),day.date().toPython())
        except ValueError as e:QMessageBox.warning(d,'清单未导入',str(e));return
        existing={(a['start'],a['end'],a['text']) for a in tool.data.get('agenda',[])}
        fresh=[]
        for a in items:
            k=(a['start'],a['end'],a['text'])
            if k not in existing:fresh.append(a);existing.add(k)
        if not fresh:QMessageBox.information(d,'清单','这些任务已经在清单中。');return
        lines=['电脑本地时间 · 每项开始和结束均提醒\n']
        current=datetime.now()
        for a in fresh:
            mark='（已过，将补报结束）' if datetime.fromisoformat(a['end'])<=current else '（进行中，将立即提醒）' if datetime.fromisoformat(a['start'])<=current else ''
            lines.append(f"{a['start'].replace('T',' ')} ～ {a['end'].replace('T',' ')}　{a['text']}{mark}")
        confirm=QDialog(d);confirm.setWindowTitle(f'确认导入 {len(fresh)} 项任务');view=shell(confirm,'核对任务时段',f'{len(fresh)} 项新任务 · 确认后开始提醒',530,330);preview=QPlainTextEdit();preview.setReadOnly(True);preview.setPlainText('\n'.join(lines));view.addWidget(preview)
        actions=QHBoxLayout();actions.addStretch();button(actions,'返回修改',confirm.reject);button(actions,'确认导入',confirm.accept).setObjectName('primary');view.addLayout(actions)
        if confirm.exec()==QDialog.Accepted:
            tool.data.setdefault('agenda',[]).extend(fresh);tool.save();src.clear();refresh()
    actions=QHBoxLayout();actions.addStretch();button(actions,'关闭',d.accept);button(actions,'预览并导入…',add).setObjectName('primary');v.addLayout(actions);d.exec()
