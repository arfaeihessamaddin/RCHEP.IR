"""Date conversion for seminar archives and notice dates."""

from datetime import date, timedelta

PERSIAN_MONTHS = {
    'مهر': (9, 23, 2026),
    'آبان': (10, 23, 2026),
    'آذر': (11, 22, 2026),
    'دی': (12, 22, 2026),
    'بهمن': (1, 21, 2027),
    'اسفند': (2, 20, 2027)
}

def to_gregorian(day_int, month_name):
    for m, (start_m, start_d, y) in PERSIAN_MONTHS.items():
        if m in month_name:
            base = date(y, start_m, start_d)
            return base + timedelta(days=day_int - 1)
    return None
