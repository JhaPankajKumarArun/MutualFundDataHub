"""Public structured factsheet data used by AMC digital factsheets."""
import calendar
import datetime as dt
import math
import re

SUNDARAM_FEED = 'https://www.sundarammutual.com/Upload/JSON/Fund_Card_data.json'


def sundaram_records(rows, today):
    """Read dated assets in crore, rejecting ambiguous or invalid rows."""
    if not isinstance(rows, list):
        raise ValueError('Expected fund card list')
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get('GROUP_NAME', '')
        if not isinstance(name, str) or not name.startswith('Sundaram '):
            continue
        try:
            day = dt.datetime.strptime(row['AUMASONDATE'], '%d-%b-%Y').date()
        except (KeyError, TypeError, ValueError):
            continue
        if day > today or day.day != calendar.monthrange(day.year, day.month)[1]:
            continue
        fields = {}
        for source, key in [('MONTHENDAUM', 'aum'), ('AUM', 'averageAum')]:
            value = row.get(source)
            if not isinstance(value, str) or not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?', value):
                continue
            amount = float(value.replace(',', ''))
            if math.isfinite(amount) and amount > 0:
                fields[key] = {'value': amount, 'unit': 'Cr'}
        if fields:
            yield name, day.isoformat(), fields
