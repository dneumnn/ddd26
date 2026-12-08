"""Demo of F10: place and pay an order into shop.db and load it back.

Run from the made.com folder:  python -m order_management.demo
"""

from decimal import Decimal

from order_management.application import get_order_details, place_and_pay_order
from order_management.domain import EmptyCart
from order_management.infrastructure import SqlAlchemyUnitOfWork, create_tables, engine


def main() -> None:
    create_tables()

    # test with proper cart
    cart = [
        {"sku": "RED-CHAIR", "quantity": 2, "unit_price": Decimal("10.00")},
        {"sku": "BLUE-SOFA", "quantity": 1, "unit_price": Decimal("299.99")},
    ]
    order_id = place_and_pay_order(customer_id="customer-1", items=cart, uow=SqlAlchemyUnitOfWork())
    print(f"Placed and paid order {order_id}")

    order = get_order_details(order_id=order_id, uow=SqlAlchemyUnitOfWork())
    print(f"Loaded from shop.db: status={order.status.value}, customer_id={order.customer_id}")
    for line in order.lines:
        print(f"  {line.sku}: {line.quantity} x {line.unit_price} = {line.subtotal}")
    print(f"  total_amount = {order.total_amount}")

    # test empty cart
    try:
        place_and_pay_order(customer_id="customer-1", items=[], uow=SqlAlchemyUnitOfWork())
    except EmptyCart as error:
        print(f"Empty cart rejected, nothing committed: {error}")

    engine.dispose()  # close pooled SQLite connections before the interpreter exits


if __name__ == "__main__":
    main()
