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


DSP_DIRECTORY = 'https://www.dspim.com/fc-api?type=landing-page'


def dsp_links(directory):
    for group in directory.values():
        if not isinstance(group, dict):
            continue
        category = group.get('fund_type_name', '').lower()
        if not re.fullmatch(r'[a-z ]+', category):
            continue
        if not category.endswith('funds'):
            category += 's' if 'fund' in category else ' funds'
        for scheme in group.values():
            if not isinstance(scheme, dict):
                continue
            code = scheme.get('subfudcode', '').lower()
            name = scheme.get('scheme_name')
            if re.fullmatch(r'[a-z0-9-]+', code) and isinstance(name, str):
                yield f"https://www.dspim.com/factsheets/{category.replace(' ', '-')}/{code}", name


def dsp_record(html, expected_name, today):
    from bs4 import BeautifulSoup, SoupStrainer

    soup = BeautifulSoup(html, 'html.parser', parse_only=SoupStrainer('div', class_='fs-product-left-card'))
    title = soup.select_one('h1.fs-product-fund-title')
    date_label = soup.select_one('.data-date')
    if not title or not date_label or title.get_text(' ', strip=True).casefold() != expected_name.casefold():
        return None
    try:
        day = dt.datetime.strptime(date_label.get_text(' ', strip=True), 'Data as of %B %d, %Y').date()
    except ValueError:
        return None
    if day > today or day.day != calendar.monthrange(day.year, day.month)[1]:
        return None
    amounts = set()
    for item in soup.select('.fs-fund-item-details'):
        if any(label.get_text(' ', strip=True) == 'Total AUM' for label in item.select('p')):
            value = item.select_one('.fs-fund-repee')
            if value:
                match = re.fullmatch(r'([\d,]+(?:\.\d+)?) Cr', value.get_text(' ', strip=True))
                if match:
                    amounts.add(float(match[1].replace(',', '')))
    if len(amounts) == 1 and 0 < (amount := amounts.pop()) < math.inf:
        return expected_name, day.isoformat(), {'aum': {'value': amount, 'unit': 'Cr'}}
    return None
