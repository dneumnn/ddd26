"""Order Management application layer: unit of work interface and use cases."""

from abc import ABC, abstractmethod
from types import TracebackType
from typing import Any, Self

from order_management.domain import Order, OrderFactory, OrderNotFound, OrderRepository


# --- Unit of work (interface) ------------------------------------------------


class UnitOfWork(ABC):
    """Atomic transaction boundary. Always rolls back on exit; only commit() persists."""

    orders: OrderRepository

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.rollback()

    @abstractmethod
    def commit(self) -> None: ...

    @abstractmethod
    def rollback(self) -> None: ...


# --- Use cases ---------------------------------------------------------------


def place_and_pay_order(customer_id: str, items: list[dict[str, Any]], uow: UnitOfWork) -> str:
    with uow:
        order = OrderFactory.create_from_cart(customer_id=customer_id, items=items)
        order.pay()
        uow.orders.add(order)
        uow.commit()
        return order.id


def get_order_details(order_id: str, uow: UnitOfWork) -> Order:
    with uow:
        order = uow.orders.get(order_id)
        if order is None:
            raise OrderNotFound(f"Order {order_id} does not exist")
        return order
