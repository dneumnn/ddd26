from decimal import Decimal

import pytest

from order_management.application import UnitOfWork, place_and_pay_order
from order_management.domain import (
    DuplicateSku,
    EmptyCart,
    EmptyOrder,
    InvalidQuantity,
    Order,
    OrderAlreadyPaid,
    OrderFactory,
    OrderLine,
    OrderNotModifiable,
    OrderRepository,
    OrderStatus,
    UnknownOrderLine,
)


# F1 — Order status (value object)


def test_order_status_is_a_value_object() -> None:
    assert OrderStatus("Placed") is OrderStatus.PLACED
    assert OrderStatus.PAID == OrderStatus("Paid")
    assert [status.value for status in OrderStatus] == [
        "Placed",
        "Paid",
        "Allocated",
        "Shipped",
        "Delivered",
    ]
    with pytest.raises(AttributeError):
        OrderStatus.PLACED.value = "Paid"  # type: ignore[misc]


# F2 — Order line (entity)


def test_order_lines_are_equal_by_identity_not_by_attributes() -> None:
    line = OrderLine(id="line-1", sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))
    same_id_other_attributes = OrderLine(
        id="line-1", sku="BLUE-SOFA", quantity=5, unit_price=Decimal("99.00")
    )
    other_id_same_attributes = OrderLine(
        id="line-2", sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00")
    )

    assert line == same_id_other_attributes
    assert line != other_id_same_attributes
    assert hash(line) == hash(same_id_other_attributes)


@pytest.mark.parametrize("quantity", [0, -1])
def test_quantity_must_be_positive(quantity: int) -> None:
    with pytest.raises(InvalidQuantity):
        OrderLine(id="line-1", sku="RED-CHAIR", quantity=quantity, unit_price=Decimal("10.00"))


def test_subtotal_is_unit_price_times_quantity() -> None:
    line = OrderLine(id="line-1", sku="RED-CHAIR", quantity=3, unit_price=Decimal("10.50"))

    assert line.subtotal == Decimal("31.50")


# F3 — Order aggregate: add lines


def make_order() -> Order:
    return Order(id="order-1", customer_id="customer-1")


def test_a_new_order_is_placed_and_empty() -> None:
    order = make_order()

    assert order.status is OrderStatus.PLACED
    assert order.lines == ()
    assert order.total_amount == Decimal("0")


def test_a_sku_appears_at_most_once_per_order() -> None:
    order = make_order()
    order.add_line(sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))

    with pytest.raises(DuplicateSku):
        order.add_line(sku="RED-CHAIR", quantity=2, unit_price=Decimal("10.00"))

    assert len(order.lines) == 1


def test_total_amount_is_the_sum_of_subtotals() -> None:
    order = make_order()
    order.add_line(sku="RED-CHAIR", quantity=2, unit_price=Decimal("10.00"))
    order.add_line(sku="BLUE-SOFA", quantity=1, unit_price=Decimal("299.99"))

    assert order.total_amount == Decimal("319.99")


def test_lines_cannot_be_modified_from_outside() -> None:
    order = make_order()
    order.add_line(sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))

    with pytest.raises(AttributeError):
        order.lines.append(  # type: ignore[attr-defined]
            OrderLine(id="x", sku="BLUE-SOFA", quantity=1, unit_price=Decimal("1"))
        )
    with pytest.raises(AttributeError):
        order.status = OrderStatus.PAID  # type: ignore[misc]


# F4 — Change line quantity


def test_changing_the_quantity_keeps_the_same_line() -> None:
    order = make_order()
    line = order.add_line(sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))

    order.change_line_quantity(line_id=line.id, quantity=4)

    assert order.lines == (line,)
    assert order.lines[0] is line
    assert line.quantity == 4
    assert order.total_amount == Decimal("40.00")


def test_changing_an_unknown_line_is_rejected() -> None:
    order = make_order()

    with pytest.raises(UnknownOrderLine):
        order.change_line_quantity(line_id="does-not-exist", quantity=2)


def test_changing_to_a_non_positive_quantity_is_rejected() -> None:
    order = make_order()
    line = order.add_line(sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))

    with pytest.raises(InvalidQuantity):
        order.change_line_quantity(line_id=line.id, quantity=0)

    assert line.quantity == 1


# F5 — Pay order


def make_paid_order() -> tuple[Order, OrderLine]:
    order = make_order()
    line = order.add_line(sku="RED-CHAIR", quantity=1, unit_price=Decimal("10.00"))
    order.pay()
    return order, line


def test_paying_moves_a_placed_order_to_paid() -> None:
    order, _ = make_paid_order()

    assert order.status is OrderStatus.PAID


def test_an_empty_order_cannot_be_paid() -> None:
    order = make_order()

    with pytest.raises(EmptyOrder):
        order.pay()

    assert order.status is OrderStatus.PLACED


def test_an_order_cannot_be_paid_twice() -> None:
    order, _ = make_paid_order()

    with pytest.raises(OrderAlreadyPaid):
        order.pay()


def test_a_paid_order_cannot_be_changed() -> None:
    order, line = make_paid_order()

    with pytest.raises(OrderNotModifiable):
        order.add_line(sku="BLUE-SOFA", quantity=1, unit_price=Decimal("299.99"))
    with pytest.raises(OrderNotModifiable):
        order.change_line_quantity(line_id=line.id, quantity=3)

    assert order.lines == (line,)
    assert line.quantity == 1


# F6 — Create order from cart (factory)


def make_cart() -> list[dict[str, object]]:
    return [
        {"sku": "RED-CHAIR", "quantity": 2, "unit_price": Decimal("10.00")},
        {"sku": "BLUE-SOFA", "quantity": 1, "unit_price": "299.99"},
    ]


def test_create_from_cart() -> None:
    order = OrderFactory.create_from_cart(customer_id="customer-1", items=make_cart())

    assert isinstance(order.id, str) and order.id
    assert order.customer_id == "customer-1"
    assert order.status is OrderStatus.PLACED
    assert [(line.sku, line.quantity, line.unit_price) for line in order.lines] == [
        ("RED-CHAIR", 2, Decimal("10.00")),
        ("BLUE-SOFA", 1, Decimal("299.99")),
    ]
    assert order.total_amount == Decimal("319.99")


def test_an_empty_cart_is_rejected() -> None:
    with pytest.raises(EmptyCart):
        OrderFactory.create_from_cart(customer_id="customer-1", items=[])


def test_each_order_gets_its_own_id() -> None:
    first = OrderFactory.create_from_cart(customer_id="customer-1", items=make_cart())
    second = OrderFactory.create_from_cart(customer_id="customer-1", items=make_cart())

    assert first.id != second.id


def test_a_cart_with_a_duplicate_sku_is_rejected() -> None:
    cart = make_cart() + [{"sku": "RED-CHAIR", "quantity": 1, "unit_price": "10.00"}]

    with pytest.raises(DuplicateSku):
        OrderFactory.create_from_cart(customer_id="customer-1", items=cart)


# F7 — In-memory fakes for the repository and unit of work


class InMemoryOrderRepository(OrderRepository):
    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def add(self, order: Order) -> None:
        self._orders[order.id] = order

    def get(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    def __len__(self) -> int:
        return len(self._orders)


class FakeUnitOfWork(UnitOfWork):
    def __init__(self) -> None:
        self.orders = InMemoryOrderRepository()
        self.committed = False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        pass


# F8 — Use case: place and pay order


def test_place_and_pay_order_succeeds() -> None:
    uow = FakeUnitOfWork()

    order_id = place_and_pay_order(customer_id="customer-1", items=make_cart(), uow=uow)

    assert uow.committed
    order = uow.orders.get(order_id)
    assert order is not None
    assert order.customer_id == "customer-1"
    assert order.status is OrderStatus.PAID
    assert order.total_amount == Decimal("319.99")


def test_empty_cart_is_rejected_and_nothing_is_committed() -> None:
    uow = FakeUnitOfWork()

    with pytest.raises(EmptyCart):
        place_and_pay_order(customer_id="customer-1", items=[], uow=uow)

    assert not uow.committed
    assert len(uow.orders) == 0
