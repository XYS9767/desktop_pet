"""Local schedule and reviewable matches; no clipboard monitoring."""
import re
from datetime import datetime,timedelta
def advance(alarms,now):
    due=[];remaining=[]
    for a in alarms:
        when=datetime.fromisoformat(a['when'])
        if when>now:remaining.append(a);continue
        due.append(a['text'])
        if a['daily']:
            next_time=datetime.combine(now.date(),when.time())
            if next_time<=now:next_time+=timedelta(days=1)
            remaining.append(dict(a,when=next_time.isoformat(timespec='minutes')))
    return due,remaining
PATTERNS=[
 ('令牌',r'(?i)(?:authorization\s*[:=]\s*(?:bearer|basic)\s+|(?:access[_-]?token|api[_-]?key|secret[_-]?key)\s*[:=]\s*["\x27]?)([^\s,"\x27;}]+)'),
 ('令牌',r'\b((?:gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{12,})'),
 ('邮箱',r'(?i)\b([\w.%+-]+@[a-z0-9.-]+\.[a-z]{2,})\b'),
 ('手机号',r'(?<!\d)((?:\+86[ -]?)?1[3-9]\d{9})(?!\d)')]
def matches(text):
    found=[]
    for kind,pattern in PATTERNS:
        for m in re.finditer(pattern,text):
            a,b=m.span(1)
            if not any(a<y and b>x for x,y,_ in found):found.append((a,b,kind))
    return sorted(found)
def masked(text,selected):
    for a,b,_ in sorted(selected,reverse=True):text=text[:a]+'[已隐藏]'+text[b:]
    return text
from datetime import date,time as clocktime
import uuid
def parse_agenda(text,default_date):
    """One local calendar date + clock range per row; do not change any state on parse errors."""
    items=[];errors=[]
    for n,line in enumerate(text.splitlines(),1):
        if not line.strip():continue
        s=line.strip().replace('：',':').replace('－','-').replace('～','~')
        # Chinese 24-hour spellings: 9点, 9点半, 9点15分.
        s=re.sub(r'(\d{1,2})点(?:(半)|(\d{1,2})分?)?',lambda m:f"{m[1]}:{'30' if m[2] else (m[3] or '0').zfill(2)}",s)
        m=re.fullmatch(r'(?:(\d{4}-\d{1,2}-\d{1,2})\s+)?(\d{1,2}):(\d{2})\s*(?:-|–|—|~|至|到)\s*(\d{1,2}):(\d{2})\s+(.+)',s)
        if not m:errors.append(f'第 {n} 行：格式应为 09:00-10:00 写周报');continue
        ds,sh,sm,eh,em,title=m.groups()
        try:
            day=date(*map(int,ds.split('-'))) if ds else default_date
            beg=datetime.combine(day,clocktime(int(sh),int(sm)))
            end=datetime.combine(day,clocktime(int(eh),int(em)))
            if beg==end:raise ValueError('起止时间相同')
            if end<beg:end+=timedelta(days=1)
        except ValueError:errors.append(f'第 {n} 行：日期或时间无效，起止时间不能相同');continue
        items.append(dict(id=uuid.uuid4().hex,text=title.strip(),start=beg.isoformat(timespec='minutes'),end=end.isoformat(timespec='minutes'),started=False,ended=False))
    if errors or not items:raise ValueError('\n'.join(errors) or '请填写至少一行任务。')
    return items
def agenda_events(items,now):
    events=[];updated=[]
    for item in items:
        a=item.copy();start=datetime.fromisoformat(a['start']);end=datetime.fromisoformat(a['end'])
        if not a['ended'] and now>=end:
            events.append(('结束' if a['started'] else '已过时段')+'｜'+a['text']);a.update(started=True,ended=True)
        elif not a['started'] and start<=now<end:
            events.append('开始｜'+a['text']+'（至 '+end.strftime('%H:%M')+'）');a['started']=True
        updated.append(a)
    return events,updated
