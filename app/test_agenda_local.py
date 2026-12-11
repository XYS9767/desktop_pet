import tempfile,unittest
from datetime import datetime,date,timedelta
from pet_local_core import parse_agenda,agenda_events
class AgendaTests(unittest.TestCase):
    def test_batch_local_date_and_overnight(self):
        items=parse_agenda('09：00-10:00 写周报\n2031-04-05 23:30 至 00:15 夜间检查',date(2031,4,4))
        self.assertEqual(items[0]['start'],'2031-04-04T09:00')
        self.assertEqual(items[1]['end'],'2031-04-06T00:15')
        with self.assertRaisesRegex(ValueError,'第 2 行'):parse_agenda('09:00-10:00 正常\n24:61-25:00 错误',date.today())
    def test_adjacent_boundaries_and_restart(self):
        items=parse_agenda('09:00-10:00 甲\n10:00-11:00 乙',date(2031,4,4))
        events,items=agenda_events(items,datetime(2031,4,4,9));self.assertEqual(events,['开始｜甲（至 10:00）'])
        events,items=agenda_events(items,datetime(2031,4,4,10));self.assertEqual(events,['结束｜甲','开始｜乙（至 11:00）'])
        import json
        restored=json.loads(json.dumps(items));self.assertFalse(agenda_events(restored,datetime(2031,4,4,10))[0])
        events,items=agenda_events(restored,datetime(2031,4,4,11));self.assertEqual(events,['结束｜乙'])
    def test_sleep_and_clock_change(self):
        items=parse_agenda('09:00-10:00 会议',date(2031,4,4))
        events,items=agenda_events(items,datetime(2031,4,5));self.assertEqual(events,['已过时段｜会议'])
        self.assertFalse(agenda_events(items,datetime(2031,4,4,9))[0])
