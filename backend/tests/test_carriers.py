"""Carriers and who to call first."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from vsm.analytics.waterfall import waterfall
from vsm.domain.carriers import Carrier, CarrierBook, Rate, Route, example_book

TODAY = date(2026, 12, 27)


def book(*rows, approved=()):
    """rows: (carrier, amount, valid until)"""
    return CarrierBook(
        carriers=[Carrier(id=n, name=n, approved=n not in approved) for n, _, _ in rows],
        routes=[Route(id="r", name="Buffalo", currency="USD")],
        rates=[Rate(carrier_id=n, route_id="r", amount=Decimal(a), valid_until=u)
               for n, a, u in rows if a])


LATER = TODAY + timedelta(days=9)


def names(result):
    return [(o["name"], o["state"], o["extra"]) for o in result["order"]]


def test_AC_R1_approved_carriers_lowest_rate_first():
    b = book(("Ann", "1200", LATER), ("Bob", "1150.01", LATER), ("Cy", "900", LATER),
             ("Di", None, None), approved=("Cy",))
    r = waterfall(b, "r", TODAY)
    assert names(r) == [("Bob", "first", None), ("Ann", "next", "$49.99")]
    assert r["says"] == "Call Bob first: $1,150.01 USD"
    assert {a["name"]: a["reason"] for a in r["aside"]} == {
        "Cy": "not approved", "Di": "no rate for this route"}


def test_AC_R1_a_tie_is_left_to_a_person():
    r = waterfall(book(("Bob", "100", LATER), ("Ann", "100", LATER)), "r", TODAY)
    assert r["says"] == "Call Ann or Bob first: $100.00 USD"
    assert "You choose" in r["cautions"][0]


def test_AC_R2_an_unavailable_carrier_passes_the_load_on_and_shows_the_extra_cost():
    b = book(("Ann", "1200", LATER), ("Bob", "1150", LATER))
    r = waterfall(b, "r", TODAY, {"Bob"})
    assert names(r) == [("Bob", "unavailable", None), ("Ann", "first", "$50.00")]
    assert r["extra"] == "$50.00"
    nobody = waterfall(b, "r", TODAY, {"Ann", "Bob"})
    assert nobody["says"] == "No approved carrier with a current rate is available"
    assert nobody["extra"] is None


def test_AC_R3_out_of_date_rates_are_never_the_pick_but_are_pointed_out():
    yesterday = TODAY - timedelta(days=1)
    r = waterfall(book(("Old", "900", yesterday), ("Last day", "1000", TODAY)), "r", TODAY)
    assert names(r) == [("Last day", "first", None)]
    assert r["aside"][0]["reason"] == "rate ran out on 2026-12-26" and r["aside"][0]["ask"]
    assert "Old was cheaper at $900.00" in r["cautions"][0]
    # A dearer old rate changes nothing, so it is not raised.
    assert waterfall(book(("Old", "1900", yesterday), ("New", "1000", TODAY)), "r", TODAY)["cautions"] == []
    # No end date: used, and said.
    assert "Nobody recorded" in waterfall(book(("Ann", "900", None)), "r", TODAY)["cautions"][0]
    only_old = waterfall(book(("Old", "900", yesterday)), "r", TODAY)
    assert only_old["says"] == "No approved carrier has a current rate for this route"


def test_AC_R4_the_list_refuses_what_would_make_the_order_wrong():
    a, r = Carrier(id="a", name="Ann"), Route(id="r", name="Buffalo")
    rate = Rate(carrier_id="a", route_id="r", amount=Decimal(1))
    for bad in (dict(carriers=[a, Carrier(id="b", name=" ANN ")]),
                dict(carriers=[a], routes=[r], rates=[rate, rate]),
                dict(carriers=[a], rates=[rate])):
        with pytest.raises(ValidationError):
            CarrierBook(**bad)
    for amount in ("0", "-5", "1.005", "NaN"):
        with pytest.raises(ValidationError):
            Rate(carrier_id="a", route_id="r", amount=amount)
    assert Carrier(id="x", name="New").approved is False


def test_AC_R4_saving_is_per_company_and_never_overwrites_another_window(client):
    org = f"Acme {uuid.uuid4().hex}"
    at = {"organization": org}
    empty = client.get("/api/carriers", params=at).json()
    assert empty["revision"] == 0 and empty["book"]["carriers"] == []
    b = book(("Ann", "1200", LATER)).model_dump(mode="json")
    saved = client.put("/api/carriers", params=at, json={"revision": 0, "book": b})
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    assert client.put("/api/carriers", params=at, json={"revision": 0, "book": b}).status_code == 409
    # The same company written another way; another company sees nothing.
    assert client.get("/api/carriers", params={"organization": f" {org.upper()} "}).json()["revision"] == 1
    assert client.get("/api/carriers", params={"organization": org + "x"}).json()["revision"] == 0


def test_AC_R5_examples_are_marked_and_never_added_to_real_carriers(client):
    b = example_book("X", TODAY)
    assert all(c.example and c.name.startswith("Example") for c in b.carriers)
    r = waterfall(b, "ex-r1", TODAY)
    assert r["says"].startswith("Call Example carrier B first")
    assert r["cautions"][-1] == "This includes made-up examples. Do not book from it."
    at = {"organization": f"Acme {uuid.uuid4().hex}"}
    assert client.post("/api/carriers/example", params=at).status_code == 201
    assert client.post("/api/carriers/example", params=at).status_code == 422
    pick = client.get("/api/carriers/pick", params={**at, "route": "ex-r1", "unavailable": ["ex-B"]})
    assert pick.json()["says"].startswith("Call Example carrier A first")
    assert client.get("/api/carriers/pick", params={**at, "route": "none"}).status_code == 404


def test_AC_R6_carriers_are_in_the_backup_and_a_restore_keeps_what_is_there(client):
    org = f"Acme {uuid.uuid4().hex}"
    at = {"organization": org}
    client.post("/api/carriers/example", params=at)
    doc = client.get("/api/company/export", params=at).json()
    assert len(doc["carriers"]) == 1
    kept = client.post("/api/company/import", json=doc)
    assert kept.status_code == 201 and "already had carriers" in kept.json()["notes"][0]
    doc["carriers"][0]["organization"] = org + " 2"
    assert client.post("/api/company/import", json=doc).json()["notes"] == []
    there = client.get("/api/carriers", params={"organization": org + " 2"}).json()["book"]
    assert there["rates"] == doc["carriers"][0]["rates"]
