"""/checkout tests. These pass on selfheal/base, where the validate_inventory path is
intentionally broken; a fix for that path should add its own regression test here.
"""
import json

import pytest

from .conftest import make_order


def post_checkout(client, order):
    return client.post("/checkout", data=json.dumps(order), content_type="application/json")


def test_checkout_without_inventory_validation_succeeds(client, inventory):
    inventory.stock.update({3: 10})

    response = post_checkout(client, make_order({3: 1}, validate_inventory="false"))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "success"}
    assert inventory.decrements == []


def test_checkout_with_inventory_validation_succeeds(client, inventory):
    inventory.stock.update({4: 5})

    response = post_checkout(client, make_order({4: 1}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "success"}
    assert inventory.decrements == [(4, 1)]


def test_checkout_with_inventory_validation_reports_out_of_stock(client, inventory):
    inventory.stock.update({3: 1})

    response = post_checkout(client, make_order({3: 2}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "failed"}
    assert inventory.decrements == []


def test_checkout_with_empty_cart_is_rejected(client, inventory):
    with pytest.raises(Exception) as excinfo:
        post_checkout(client, make_order({}))

    # The guard itself must run: not an UnboundLocalError from reading `quantities` early
    assert "cart is empty" in str(excinfo.value.__cause__)
    assert inventory.decrements == []
