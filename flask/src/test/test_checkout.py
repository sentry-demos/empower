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


def test_checkout_with_inventory_validation_decrements_stock(client, inventory):
    inventory.stock.update({3: 10, 4: 2})

    response = post_checkout(client, make_order({3: 1, 4: 2}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "success"}
    assert sorted(inventory.decrements) == [(3, 1), (4, 2)]


def test_checkout_with_inventory_validation_reports_out_of_stock(client, inventory):
    inventory.stock.update({3: 10, 4: 1})

    response = post_checkout(client, make_order({3: 1, 4: 5}))

    assert response.status_code == 200
    assert json.loads(response.data) == {"status": "partial", "out_of_stock": ["Plant 4"]}
    assert inventory.decrements == [(3, 1)]


def test_checkout_with_empty_cart_is_rejected(client, inventory):
    with pytest.raises(Exception, match="Error validating enough inventory") as exc_info:
        post_checkout(client, make_order({}))

    # the real reason is the chained exception, not an UnboundLocalError
    assert str(exc_info.value.__cause__) == "Invalid checkout request: cart is empty"
    assert inventory.decrements == []
