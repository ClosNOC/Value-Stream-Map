"""The carriers of one company and what they charge per route (X).

Belongs to a company, not to a map. A rate is the whole price of one load on one
route, in the currency of the route.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from vsm.domain.quantities import Strict

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Id = Annotated[str, StringConstraints(min_length=1, max_length=64)]


class Carrier(Strict):
    id: Id
    name: Name
    approved: bool = False  # a person says so; never assumed
    note: str = ""
    example: bool = False  # made up, to show how the page works


class Route(Strict):
    id: Id
    name: Name
    currency: Literal["CAD", "USD"] = "CAD"
    example: bool = False


class Rate(Strict):
    carrier_id: Id
    route_id: Id
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    valid_until: date | None = None  # the last day it holds; empty: nobody recorded one


class CarrierBook(Strict):
    organization: str = ""
    carriers: list[Carrier] = Field(default=[], max_length=1000)
    routes: list[Route] = Field(default=[], max_length=1000)
    rates: list[Rate] = Field(default=[], max_length=20000)

    @model_validator(mode="after")
    def _consistent(self) -> CarrierBook:
        for what, items in (("carrier", self.carriers), ("route", self.routes)):
            if len({i.id for i in items}) != len(items):
                raise ValueError(f"two {what}s have the same id")
            names: set[str] = set()
            for i in items:
                key = " ".join(i.name.casefold().split())
                if key in names:
                    raise ValueError(f"there are two {what}s named {i.name}")
                names.add(key)
        carriers, routes = {c.id for c in self.carriers}, {r.id for r in self.routes}
        seen: set[tuple[str, str]] = set()
        for r in self.rates:
            if r.carrier_id not in carriers or r.route_id not in routes:
                raise ValueError("a rate belongs to a carrier or a route that is not in the list")
            if (r.carrier_id, r.route_id) in seen:
                raise ValueError("a carrier has two rates for the same route")
            seen.add((r.carrier_id, r.route_id))
        return self

    def is_empty(self) -> bool:
        return not (self.carriers or self.routes)


def example_book(organization: str, today: date) -> CarrierBook:
    """Made-up carriers, routes and prices that show each case. No real figures."""
    from datetime import timedelta
    later, past = today + timedelta(days=20), today - timedelta(days=5)
    letters = "ABCDE"
    carriers = [Carrier(id=f"ex-{x}", name=f"Example carrier {x}", approved=x != "E", example=True)
                for x in letters]
    routes = [Route(id="ex-r1", name="Example route 1", currency="USD", example=True),
              Route(id="ex-r2", name="Example route 2", currency="CAD", example=True)]
    first = {"A": ("1180", later), "B": ("1150", later), "C": ("1225.50", None),
             "D": ("1100", past), "E": ("990", later)}
    second = {"A": ("640", later), "C": ("640", later), "D": ("715", later)}
    rates = [Rate(carrier_id=f"ex-{x}", route_id=r, amount=Decimal(a), valid_until=until)
             for r, prices in (("ex-r1", first), ("ex-r2", second))
             for x, (a, until) in prices.items()]
    return CarrierBook(organization=organization, carriers=carriers, routes=routes, rates=rates)
