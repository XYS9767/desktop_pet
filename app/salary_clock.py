"""Shenzhen payroll estimate and working-time clock. Amounts are CNY."""
from calendar import monthrange
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import json
import os
from pathlib import Path
import tempfile

CENT = Decimal("0.01")
ZERO = Decimal("0")
BRACKETS = (
    (36000, 3, 0), (144000, 10, 2520), (300000, 20, 16920),
    (420000, 25, 31920), (660000, 30, 52920), (960000, 35, 85920),
    (Decimal("Infinity"), 45, 181920),
)
# State Council schedules, 国办发明电〔2025〕7号 and 〔2026〕10号.
HOLIDAYS = {
    2026: ((1,1,3),(2,15,23),(4,4,6),(5,1,5),(6,19,21),(9,25,27),(10,1,7)),
    2027: ((1,1,3),(2,5,13),(4,3,5),(5,1,5),(6,9,9),(9,15,15),(10,1,7)),
}
MAKEUP = {2026: {(1,4),(2,14),(2,28),(5,9),(9,20),(10,10)},
          2027: {(1,31),(2,14),(5,8),(9,26),(10,9)}}

def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)

@dataclass(frozen=True)
class SalarySettings:
    gross: str = "0"
    pension_base: str = "5521"
    medical_base: str = "6727"
    unemployment_base: str = "2700"
    housing_base: str = "2700"
    housing_percent: str = "5"
    extra_deduction: str = "0"
    start: str = "09:00"
    end: str = "18:00"
    lunch_start: str = "12:00"
    lunch_end: str = "13:00"
    lunch: bool = True
    visible: bool = True
    employer_housing_percent: str = "5"

    def validate(self):
        rates = ("housing_percent", "employer_housing_percent")
        for key in ("gross","pension_base","medical_base","unemployment_base","housing_base",*rates,"extra_deduction"):
            value = Decimal(str(getattr(self,key)))
            if not value.is_finite() or not 0 <= value <= (100 if key in rates else 99999999):
                raise ValueError("金额或比例超出范围")
        if not isinstance(self.lunch,bool) or not isinstance(self.visible,bool):
            raise ValueError("配置格式不正确")
        shift(self,date(2026,11,2))
        return self

def load_settings(path):
    try:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return SalarySettings()
    return SalarySettings(**data).validate()

def save_settings(path, cfg):
    cfg.validate()
    path=Path(path); path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile("w",dir=path.parent,encoding="utf-8",delete=False) as f:
        tmp=f.name
        try:
            json.dump(asdict(cfg),f,ensure_ascii=False,indent=2)
            f.flush(); os.fsync(f.fileno())
        except Exception:
            f.close(); os.unlink(tmp); raise
    try:
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def workday(day):
    if (day.month,day.day) in MAKEUP.get(day.year,()): return True
    if any(day.month==m and first<=day.day<=last for m,first,last in HOLIDAYS.get(day.year,())): return False
    return day.weekday()<5

@lru_cache(maxsize=36)
def month_days(year,month):
    return sum(workday(date(year,month,d)) for d in range(1,monthrange(year,month)[1]+1))

def accrued_tax(base):
    base=max(ZERO,base)
    for upper,percent,offset in BRACKETS:
        if base<=upper: return money(base*percent/100-offset)

@dataclass(frozen=True)
class Payroll:
    pension: Decimal
    medical: Decimal
    unemployment: Decimal
    housing: Decimal
    tax: Decimal
    net: Decimal
    employer_housing: Decimal

    @property
    def housing_credit(self):
        return self.housing + self.employer_housing

@lru_cache(maxsize=32)
def payroll(cfg,month):
    gross=Decimal(cfg.gross)
    pension=money(Decimal(cfg.pension_base)*Decimal("0.08"))
    medical=money(Decimal(cfg.medical_base)*Decimal("0.02"))
    unemployment=money(Decimal(cfg.unemployment_base)*Decimal("0.002"))
    housing_base = Decimal(cfg.housing_base)
    housing = money(housing_base * Decimal(cfg.housing_percent) / 100)
    employer_housing = money(housing_base * Decimal(cfg.employer_housing_percent) / 100)
    available=gross-pension-medical-unemployment-housing
    taxable=available-5000-Decimal(cfg.extra_deduction)
    tax=accrued_tax(taxable*month)-accrued_tax(taxable*(month-1))
    return Payroll(pension,medical,unemployment,housing,tax,max(ZERO,available-tax),employer_housing)

@lru_cache(maxsize=32)
def shift(cfg,day):
    def stamp(clock):
        t=time.fromisoformat(clock)
        if t.tzinfo is not None or t.second or t.microsecond: raise ValueError("时间请使用小时和分钟")
        return datetime.combine(day,t)
    start,end=stamp(cfg.start),stamp(cfg.end)
    if start==end: raise ValueError("上下班时间不能相同")
    if end<start: end+=timedelta(days=1)
    spans=[(start,end)]
    if cfg.lunch:
        a,b=stamp(cfg.lunch_start),stamp(cfg.lunch_end)
        if a<start:a+=timedelta(days=1)
        if b<=a:b+=timedelta(days=1)
        if not start<=a<b<=end or b-a==end-start:
            raise ValueError("休息时段须在班次内，并留出工作时间")
        spans=[(start,a),(b,end)]
    return start,end,spans

@dataclass(frozen=True)
class Reading:
    day: date
    earned: Decimal
    remaining: int
    phase: str

def read_clock(cfg,now):
    now=now.replace(microsecond=0)
    day=now.date()
    if cfg.end<cfg.start and now.time()<=time.fromisoformat(cfg.end):
        day-=timedelta(days=1)
    start,end,spans=shift(cfg,day)
    if not workday(day):return Reading(day,ZERO,0,"休息日")
    remaining=max(0,int((end-now).total_seconds()))
    duration=sum(int((b-a).total_seconds()) for a,b in spans)
    elapsed=sum(max(0,int((min(now,b)-a).total_seconds())) for a,b in spans)
    net=payroll(cfg,day.month).net
    earned=money(net*elapsed/(duration*month_days(day.year,day.month)))
    if now<start: phase="上班前"
    elif now>=end: phase="已下班"
    elif any(a<=now<b for a,b in spans): phase="工作中"
    else: phase="休息中"
    return Reading(day,earned,remaining,phase)
