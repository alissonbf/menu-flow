"""Resumo de um teste: responde se o envio se manteve e onde falhou.

Horários em milissegundos, já corrigidos para o relógio do servidor.
"""

from statistics import median

# A página registra a posição a cada 5 s; acima disto houve interrupção.
GAP_MS = 15_000


def summarize(events: list[dict]) -> dict:
    gaps: list[dict] = []
    active_ms = 0
    active_since = None
    last_tick = None
    hidden = False
    hidden_in_gap = False
    hidden_count = 0
    wake_lock_losses = 0
    reloads = 0
    geo_errors = 0
    ended = False
    positions = []
    batteries = []

    def close_gap(at: int) -> None:
        if last_tick is not None and at - last_tick > GAP_MS:
            gaps.append(
                {
                    "started_at": last_tick,
                    "seconds": round((at - last_tick) / 1000),
                    "page_hidden": hidden_in_gap,
                }
            )

    for event in events:
        kind, at = event["type"], event["at"]
        if kind in ("start", "resume"):
            ended = False
            if kind == "resume":
                reloads += 1
            hidden = False
            if active_since is None:
                active_since = last_tick = at
        elif kind == "stop":
            ended = True
            close_gap(at)
            if active_since is not None:
                active_ms += at - active_since
            active_since = last_tick = None
            hidden_in_gap = False
        elif kind == "hidden":
            hidden = hidden_in_gap = True
            hidden_count += 1
        elif kind == "visible":
            hidden = False
        elif kind == "wake_lock_off":
            wake_lock_losses += 1
        elif kind == "geo_error":
            geo_errors += 1
        elif kind == "battery":
            batteries.append(event["value"])
        elif kind == "position":
            positions.append(event)
            close_gap(at)
            last_tick = at
            hidden_in_gap = hidden

    if active_since is not None and events:
        active_ms += events[-1]["at"] - active_since

    return {
        "ended": ended,
        "active_seconds": round(active_ms / 1000),
        "positions": len(positions),
        "median_accuracy_m": round(median(p["accuracy"] for p in positions)) if positions else None,
        "max_fix_age_seconds": (
            round(max(p["at"] - p["fix_at"] for p in positions) / 1000) if positions else None
        ),
        "max_delivery_delay_seconds": (
            round(max(p["received_at"] - p["at"] for p in positions) / 1000) if positions else None
        ),
        "gaps": gaps,
        "gap_seconds_total": sum(gap["seconds"] for gap in gaps),
        "hidden_count": hidden_count,
        "wake_lock_losses": wake_lock_losses,
        "page_reloads": reloads,
        "geo_errors": geo_errors,
        "battery_start": batteries[0] if batteries else None,
        "battery_end": batteries[-1] if batteries else None,
    }
