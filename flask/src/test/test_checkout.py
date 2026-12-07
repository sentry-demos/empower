"""/checkout tests."""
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


def test_checkout_with_inventory_validation_succeeds_and_decrements_stock(client, inventory):
    # Regression: `quantities` was read before it was assigned, so every validated
    # checkout raised UnboundLocalError and returned 500.
    inventory.stock.update({3: 10})

    response = post_checkout(client, make_order({3: 2}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "success"}
    assert inventory.decrements == [(3, 2)]


def test_checkout_with_insufficient_stock_reports_out_of_stock(client, inventory):
    inventory.stock.update({3: 1})

    response = post_checkout(client, make_order({3: 2}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "failed"}
    assert inventory.decrements == []


def test_checkout_with_empty_cart_is_rejected(client, inventory):
    with pytest.raises(Exception, match="Error validating enough inventory"):
        post_checkout(client, make_order({}))

    assert inventory.decrements == []
