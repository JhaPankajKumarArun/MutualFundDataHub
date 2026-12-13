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


class SharedMetricTests(unittest.TestCase):
    def test_explicit_labels_units_and_conflicting_rate(self):
        from factsheet_metrics import shared_metrics
        page = ("#Risk-free rate assumed to be 5.74% (TREPS as on\n"
                "Sortino Ratio    -0.42\nTotal Portfolio Turnover Ratio   122%\n")
        fields = shared_metrics(page)
        self.assertEqual(fields["riskFreeRate"]["value"], 5.74)
        self.assertEqual(fields["sortino"]["value"], -0.42)
        self.assertEqual(fields["totalTurnover"]["value"], 122)
        self.assertNotIn("riskFreeRate", shared_metrics(page + "Risk free rate: 5.90%"))
        self.assertNotIn("totalTurnover", shared_metrics("Total Turnover 1.22x"))
