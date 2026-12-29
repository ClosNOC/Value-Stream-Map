"""Which carrier to call first for a load (X, MetricDictionary section 8.16).

The company's own rule: approved carriers only, the lowest rate first, and the next
one when a carrier cannot take the load. This orders the calls. A person books.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from vsm.domain.carriers import CarrierBook, Rate


def money(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def waterfall(book: CarrierBook, route_id: str, today: date,
              unavailable: set[str] | None = None) -> dict[str, Any]:
    unavailable = unavailable or set()
    route = next(r for r in book.routes if r.id == route_id)
    rates: dict[str, Rate] = {r.carrier_id: r for r in book.rates if r.route_id == route_id}

    usable, aside = [], []
    for c in book.carriers:
        rate = rates.get(c.id)
        expired = bool(rate and rate.valid_until and rate.valid_until < today)
        if rate and c.approved and not expired:
            usable.append((rate.amount, c.name.casefold(), c, rate))
            continue
        reasons = [] if c.approved else ["not approved"]
        if rate is None:
            reasons.append("no rate for this route")
        elif expired:
            reasons.append(f"rate ran out on {rate.valid_until}")
        aside.append({"carrier_id": c.id, "name": c.name, "reason": ", ".join(reasons),
                      "rate": money(rate.amount) if rate else None,
                      "ask": bool(expired and c.approved)})
    usable.sort(key=lambda u: u[:2])

    lowest = usable[0][0] if usable else None
    free = [u for u in usable if u[2].id not in unavailable]
    best = free[0][0] if free else None
    order = []
    for amount, _, c, rate in usable:
        extra = amount - lowest
        state = ("unavailable" if c.id in unavailable else
                 "first" if amount == best else "next")
        order.append({"carrier_id": c.id, "name": c.name, "rate": money(amount), "state": state,
                      "extra": money(extra) if extra else None,
                      "valid_until": rate.valid_until.isoformat() if rate.valid_until else None})

    first = [o for o in order if o["state"] == "first"]
    if first:
        names = " or ".join(o["name"] for o in first)
        says = f"Call {names} first: {first[0]['rate']} {route.currency}"
    elif usable:
        says = "No approved carrier with a current rate is available"
    else:
        says = "No approved carrier has a current rate for this route"

    cautions = []
    if len(first) > 1:
        cautions.append("They charge the same, so the rate does not decide. You choose.")
    for o in first:
        if o["valid_until"] is None:
            cautions.append(f"Nobody recorded how long the rate of {o['name']} holds. "
                            "Check it before you bid.")
    for c in book.carriers:
        rate = rates.get(c.id)
        if (rate and c.approved and c.id not in unavailable and rate.valid_until
                and rate.valid_until < today and (best is None or rate.amount < best)):
            cautions.append(f"{c.name} was cheaper at {money(rate.amount)}, but that rate ran out "
                            f"on {rate.valid_until}. Ask for a new one.")
    if route.example or any(c.example for c in book.carriers if c.id in rates):
        cautions.append("This includes made-up examples. Do not book from it.")
    return {"route_id": route.id, "route": route.name, "currency": route.currency,
            "says": says, "extra": first[0]["extra"] if first else None,
            "order": order, "aside": aside, "cautions": cautions,
            "rule": "Approved carriers only, lowest rate first. This orders the calls; "
                    "a person books."}
