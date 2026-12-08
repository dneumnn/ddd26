"""Order Management domain model: pure Python, standard library only."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import uuid4


# --- Domain exceptions -------------------------------------------------------


class DomainError(Exception):
    """Base class for all Order Management domain errors."""


class DomainValidationError(DomainError):
    """Input violates a validation rule (e.g. a non-positive quantity)."""


class EntityNotFoundError(DomainError):
    """A referenced entity does not exist."""


class UnknownOrderLine(EntityNotFoundError):
    pass


class OrderNotFound(EntityNotFoundError):
    pass


class BusinessRuleViolation(DomainError):
    """An operation would break a business rule of the aggregate."""


class InvalidQuantity(DomainValidationError):
    pass


class EmptyCart(DomainValidationError):
    pass


class DuplicateSku(BusinessRuleViolation):
    pass


class OrderNotModifiable(BusinessRuleViolation):
    pass


class EmptyOrder(BusinessRuleViolation):
    pass


class OrderAlreadyPaid(BusinessRuleViolation):
    pass


# --- Value objects -----------------------------------------------------------


class OrderStatus(Enum):
    """Lifecycle state of an order: Placed → Paid → Allocated → Shipped → Delivered."""

    PLACED = "Placed"
    PAID = "Paid"
    ALLOCATED = "Allocated"
    SHIPPED = "Shipped"
    DELIVERED = "Delivered"


# --- Entities ----------------------------------------------------------------


@dataclass(eq=False)
class OrderLine:
    """One SKU with a quantity and a unit price on an order. Equal by id only."""

    id: str
    sku: str
    quantity: int
    unit_price: Decimal

    def __post_init__(self) -> None:
        _ensure_positive(self.quantity)

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity

    def _change_quantity(self, quantity: int) -> None:
        """Only the Order aggregate root may call this."""
        _ensure_positive(quantity)
        self.quantity = quantity

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OrderLine):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


def _ensure_positive(quantity: int) -> None:
    if quantity <= 0:
        raise InvalidQuantity(f"Quantity must be positive, got {quantity}")


# --- Aggregate root ----------------------------------------------------------


@dataclass(eq=False)
class Order:
    """A customer's purchase. Aggregate root: all changes to lines go through it."""

    id: str
    customer_id: str
    _lines: list[OrderLine] = field(default_factory=list, init=False)
    _status: OrderStatus = field(default=OrderStatus.PLACED, init=False)

    @property
    def lines(self) -> tuple[OrderLine, ...]:
        return tuple(self._lines)

    @property
    def status(self) -> OrderStatus:
        return self._status

    @property
    def total_amount(self) -> Decimal:
        return sum((line.subtotal for line in self._lines), Decimal("0"))

    def add_line(self, sku: str, quantity: int, unit_price: Decimal) -> OrderLine:
        self._ensure_modifiable()
        if any(line.sku == sku for line in self._lines):
            raise DuplicateSku(f"SKU {sku} is already on order {self.id}")
        line = OrderLine(id=str(uuid4()), sku=sku, quantity=quantity, unit_price=unit_price)
        self._lines.append(line)
        return line

    def change_line_quantity(self, line_id: str, quantity: int) -> None:
        self._ensure_modifiable()
        line = self._find_line(line_id)
        line._change_quantity(quantity)

    def pay(self) -> None:
        if self._status is not OrderStatus.PLACED:
            raise OrderAlreadyPaid(f"Order {self.id} has already been paid")
        if not self._lines:
            raise EmptyOrder(f"Order {self.id} has no order lines and cannot be paid")
        self._status = OrderStatus.PAID

    def _find_line(self, line_id: str) -> OrderLine:
        for line in self._lines:
            if line.id == line_id:
                return line
        raise UnknownOrderLine(f"Order {self.id} has no order line {line_id}")

    def _ensure_modifiable(self) -> None:
        if self._status is not OrderStatus.PLACED:
            raise OrderNotModifiable(
                f"Order {self.id} is {self._status.value} and can no longer be changed"
            )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Order):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


# --- Factory -----------------------------------------------------------------


class OrderFactory:
    """Creates a valid, Placed Order from a cart."""

    @staticmethod
    def create_from_cart(customer_id: str, items: list[dict[str, Any]]) -> Order:
        if not items:
            raise EmptyCart("An order cannot be created from an empty cart")
        order = Order(id=str(uuid4()), customer_id=customer_id)
        for item in items:
            order.add_line(
                sku=item["sku"],
                quantity=item["quantity"],
                unit_price=Decimal(str(item["unit_price"])),
            )
        return order


# --- Repository (interface) --------------------------------------------------


class OrderRepository(ABC):
    """Collection-like access to Order aggregates. Never commits."""

    @abstractmethod
    def add(self, order: Order) -> None: ...

    @abstractmethod
    def get(self, order_id: str) -> Order | None: ...
