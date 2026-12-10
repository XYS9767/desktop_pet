"""Salary clock and its local settings for the Bailong status bubble."""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QTime, QTimer, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTabWidget, QTimeEdit, QVBoxLayout, QWidget)

from salary_clock import SalarySettings, load_settings, payroll, read_clock, save_settings
from theme_runtime import set_theme_style

class SalaryDialog(QDialog):
    def __init__(self,cfg,parent=None):
        super().__init__(parent)
        self.setWindowTitle("工资与作息 · 深圳")
        self.setMinimumWidth(390)
        main=QVBoxLayout(self)
        tabs=QTabWidget();main.addWidget(tabs)
        self.amounts={};self.times={}
        def page(title):
            widget=QWidget();form=QFormLayout(widget)
            form.setContentsMargins(14,14,14,14);form.setVerticalSpacing(8)
            tabs.addTab(widget,title);return form
        def amount(form,key,title,maximum=99999999,suffix=" 元"):
            box=QDoubleSpinBox();box.setObjectName("salary_"+key);box.setRange(0,maximum)
            box.setDecimals(2);box.setGroupSeparatorShown(True);box.setSuffix(suffix)
            if key=="gross":box.setSpecialValueText("请填写税前月薪")
            box.setValue(float(getattr(cfg,key)));form.addRow(title,box);self.amounts[key]=box
        def clock(form,key,title):
            box=QTimeEdit(QTime.fromString(getattr(cfg,key),"HH:mm"))
            box.setDisplayFormat("HH:mm");box.setObjectName("salary_"+key)
            self.times[key]=box;form.addRow(title,box)
        work=page("工资与作息")
        amount(work,"gross","税前月薪")
        clock(work,"start","上班");clock(work,"end","下班")
        self.lunch=QCheckBox("扣除休息时间");self.lunch.setChecked(cfg.lunch);work.addRow(self.lunch)
        clock(work,"lunch_start","休息开始");clock(work,"lunch_end","休息结束")
        for k in ("lunch_start","lunch_end"):
            self.times[k].setEnabled(cfg.lunch)
            self.lunch.toggled.connect(self.times[k].setEnabled)
        self.visible_box=QCheckBox("在桌宠上显示收入");self.visible_box.setChecked(cfg.visible)
        work.addRow(self.visible_box)
        details=page("缴纳与个税")
        amount(details,"pension_base","养老基数 · 个人 8%")
        amount(details,"medical_base","一档医保基数 · 个人 2%")
        amount(details,"unemployment_base","失业基数 · 个人 0.2%")
        amount(details,"housing_base","公积金基数（请核对）")
        amount(details,"housing_percent","个人公积金比例",100," %")
        amount(details,"employer_housing_percent","单位公积金比例",100," %")
        amount(details,"extra_deduction","每月专项附加扣除")
        note=QLabel("社保按深圳 2026 年 11 月个人缴费记录预填。个税按年初起固定月薪和相同扣除累计预扣，专项附加扣除默认 0。")
        note.setWordWrap(True);details.addRow(note)
        self.summary=QLabel();self.summary.setWordWrap(True);self.summary.setMinimumHeight(42)
        main.addWidget(self.summary)
        calendar_note=QLabel("月到手工资按当月工作日分摊。2026、2027 年含国家法定放假和调休，其他年份按周一至周五估算。")
        calendar_note.setWordWrap(True);main.addWidget(calendar_note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.validate_input);buttons.rejected.connect(self.reject);main.addWidget(buttons)
        for box in self.amounts.values():box.valueChanged.connect(self.preview)
        self.preview()

    def config(self):
        data={k:format(box.value(),".2f") for k,box in self.amounts.items()}
        data.update({k:box.time().toString("HH:mm") for k,box in self.times.items()})
        return SalarySettings(**data,lunch=self.lunch.isChecked(),visible=self.visible_box.isChecked())

    def preview(self,*_):
        now=datetime.now();cfg=self.config();p=payroll(cfg,now.month)
        social=p.pension+p.medical+p.unemployment
        text = (f"公积金每月到账合计 ¥{p.housing_credit:,.2f}\n"
                f"个人工资扣款 ¥{p.housing:,.2f}　单位缴存 ¥{p.employer_housing:,.2f}\n"
                f"个人社保 ¥{social:,.2f}")
        if Decimal(cfg.gross)>0:
            text+=f"\n本月预计个税 ¥{p.tax:,.2f}　到手 ¥{p.net:,.2f}"
        self.summary.setText(text)

    def validate_input(self):
        try:
            cfg=self.config().validate()
            if Decimal(cfg.gross)<=0:raise ValueError("请填写大于零的税前月薪。")
        except (ValueError,InvalidOperation) as error:
            QMessageBox.information(self,"检查设置",str(error));return
        self.accept()

class SalaryCard(QFrame):
    changed=Signal()
    def __init__(self,path,parent=None):
        super().__init__(parent)
        self.path=path;self.error=False;self.dialog=None
        try:self.cfg=load_settings(path)
        except (ValueError,OSError,TypeError,InvalidOperation):
            self.cfg=SalarySettings();self.error=True
        self.setObjectName("salaryClockCard")
        self.setFixedHeight(54)
        set_theme_style(self,"QFrame#salaryClockCard{background:#f5f2f7;border:1px solid #e7dff0;border-radius:9px;} QLabel{color:#393343;background:transparent;font-size:12px;} QLabel#salaryEarned{font-size:14px;font-weight:600;} QPushButton{background:transparent;border:0;color:#65517f;font-size:12px;padding:2px;} QPushButton:hover{background:#eae3f1;}")
        layout=QHBoxLayout(self);layout.setContentsMargins(8,3,6,3);layout.setSpacing(2)
        labels=QVBoxLayout();labels.setSpacing(0)
        self.earned=QLabel();self.earned.setObjectName("salaryEarned")
        self.countdown=QLabel();self.countdown.setObjectName("salaryCountdown")
        for label in (self.earned,self.countdown):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        labels.addWidget(self.earned);labels.addWidget(self.countdown);layout.addLayout(labels,1)
        self.edit_button=QPushButton("设置");self.edit_button.setAccessibleName("工资与作息设置")
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor);self.edit_button.clicked.connect(self.edit)
        layout.addWidget(self.edit_button)
        self.timer=QTimer(self);self.timer.setInterval(1000);self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.refresh);self.refresh()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            event.accept();self.edit();return
        super().mouseReleaseEvent(event)

    def edit(self):
        if self.dialog is not None:
            self.dialog.raise_();self.dialog.activateWindow();return
        dialog=SalaryDialog(self.cfg)
        self.dialog=dialog
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            cfg=dialog.config()
            try:save_settings(self.path,cfg)
            except OSError as error:
                QMessageBox.warning(dialog,"保存失败",str(error));return
            self.cfg=cfg;self.error=False;self.refresh();self.changed.emit()
        finally:
            self.dialog=None;dialog.deleteLater()

    def refresh(self):
        now=datetime.now()
        configured=Decimal(self.cfg.gross)>0
        if configured:
            r=read_clock(self.cfg,now)
            hours,rem=divmod(r.remaining,3600);minutes,seconds=divmod(rem,60)
            a=f"今日预计税后　¥{r.earned:,.2f}"
            if r.phase=="休息日":b="今日休息"
            elif r.phase=="已下班":b="已下班　00时00分00秒"
            else:
                suffix={"休息中":" · 休息中","上班前":" · 班前"}.get(r.phase,"")
                b=f"距下班 {hours:02}时{minutes:02}分{seconds:02}秒{suffix}"
        else:
            a="今日预计税后　—"
            b="请重新设置工资与作息" if self.error else "填写税前月薪和作息后开始"
        if a!=self.earned.text():self.earned.setText(a)
        if b!=self.countdown.text():self.countdown.setText(b)
        if self.isVisible() and configured:
            if not self.timer.isActive():self.timer.start()
        else:self.timer.stop()

    def showEvent(self,event):
        super().showEvent(event);self.refresh()

    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)
