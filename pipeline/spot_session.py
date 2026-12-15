"""Fail-closed binding of live spot captures to a completed exchange session."""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
AFTER_CLOSE = time(15, 30)
BEFORE_RESET = time(8, 0)
ADAPTERS = {"stock_zh_a_spot": "sina_public", "stock_zh_a_spot_em": "eastmoney_public"}


class SpotSessionError(RuntimeError):
    pass


def _local(value: datetime | str) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as e:
            raise SpotSessionError("SPOT_INVALID_TIMESTAMP") from e
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise SpotSessionError("SPOT_TIMEZONE_REQUIRED")
    return value.astimezone(TZ)


def trade_sessions(calendar) -> set[date]:
    col = next((c for c in ("trade_date", "交易日", "date") if c in calendar.columns), None)
    if col is None:
        raise SpotSessionError("SPOT_TRADING_CALENDAR_MISSING")
    try:
        dates = {date.fromisoformat(str(v)[:10]) for v in calendar[col] if str(v) not in {"NaT", "None"}}
    except ValueError as e:
        raise SpotSessionError("SPOT_TRADING_CALENDAR_MALFORMED") from e
    if not dates:
        raise SpotSessionError("SPOT_TRADING_CALENDAR_EMPTY")
    return dates


def infer(function: str, start: datetime | str, finish: datetime | str, dates: set[date],
          expected: date | None = None) -> date:
    if function not in ADAPTERS:
        raise SpotSessionError("SPOT_UNREGISTERED_PROVIDER")
    if not dates or any(type(d) is not date or d.weekday() > 4 for d in dates):
        raise SpotSessionError("SPOT_INVALID_TRADING_CALENDAR")
    a, b = _local(start), _local(finish)
    if not a <= b:
        raise SpotSessionError("SPOT_REVERSED_CAPTURE_WINDOW")

    def session(t: datetime) -> date:
        day = t.date()
        if day not in dates:
            raise SpotSessionError("SPOT_CAPTURE_NON_TRADING_DATE")
        if t.time() >= AFTER_CLOSE:
            return day
        if t.time() < BEFORE_RESET:
            prior = [d for d in dates if d < day]
            if prior:
                return max(prior)
            raise SpotSessionError("SPOT_PREVIOUS_SESSION_MISSING")
        raise SpotSessionError("SPOT_CAPTURE_WINDOW_UNSAFE")

    sa, sb = session(a), session(b)
    if sa != sb or (b-a).total_seconds() > 900:
        raise SpotSessionError("SPOT_CAPTURE_SPANS_SESSION_OR_TOO_LONG")
    if expected is not None and sa != expected:
        raise SpotSessionError("SPOT_CAPTURE_ASOF_MISMATCH")
    return sa
