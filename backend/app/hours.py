"""Horário de funcionamento semanal."""

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

DAY = 24 * 60
WEEK = 7 * DAY


class Period(Protocol):
    weekday: int
    opens: int
    closes: int


def _span(period: Period) -> tuple[int, int]:
    """Início e fim em minutos da semana; o fim pode passar do domingo."""
    start = period.weekday * DAY + period.opens
    closes = period.closes if period.closes > period.opens else period.closes + DAY
    return start, period.weekday * DAY + closes


def is_open(periods: Iterable[Period], local_now: datetime) -> bool:
    minute = local_now.weekday() * DAY + local_now.hour * 60 + local_now.minute
    return any(
        start <= moment < end
        for start, end in map(_span, periods)
        for moment in (minute, minute + WEEK)
    )


def next_opening(periods: Iterable[Period], local_now: datetime) -> tuple[int, int] | None:
    """Dia da semana e minuto da próxima abertura."""
    minute = local_now.weekday() * DAY + local_now.hour * 60 + local_now.minute
    waits = [(_span(period)[0] - minute) % WEEK or WEEK for period in periods]
    if not waits:
        return None
    weekday, opens = divmod((minute + min(waits)) % WEEK, DAY)
    return weekday, opens


def has_overlap(periods: Iterable[Period]) -> bool:
    spans = sorted(map(_span, periods))
    if not spans:
        return False
    # O primeiro período da semana seguinte fecha o ciclo.
    following = spans[1:] + [(spans[0][0] + WEEK, spans[0][1] + WEEK)]
    return any(end > next_start for (_, end), (next_start, _) in zip(spans, following))
