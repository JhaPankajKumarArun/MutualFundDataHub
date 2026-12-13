import unittest
from datetime import date
from factsheet_feeds import sundaram_records

class FeedTests(unittest.TestCase):
    def test_dated_assets_and_invalid_values(self):
        row = dict(GROUP_NAME='Sundaram Value Fund', AUMASONDATE='31-Oct-2026',
                   MONTHENDAUM='1,195', AUM='1,204')
        rows = list(sundaram_records([row], date(2026,12,13)))
        self.assertEqual(rows[0][2], {'aum': {'value':1195.0,'unit':'Cr'},
                                    'averageAum': {'value':1204.0,'unit':'Cr'}})
        for change in [dict(AUMASONDATE='30-Oct-2026'), dict(AUMASONDATE='31-Dec-2026'),
                       dict(GROUP_NAME='Another Fund'), dict(AUM='nan',MONTHENDAUM='1,19')]:
            self.assertEqual(list(sundaram_records([{**row,**change}],date(2026,12,13))), [])
