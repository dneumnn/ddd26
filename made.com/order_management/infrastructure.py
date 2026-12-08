"""Order Management infrastructure: SQLite persistence with SQLAlchemy 2.0.

ORM models are separate from the domain classes; _to_orm() and _to_domain()
translate explicitly between the two worlds.
"""

from decimal import Decimal
from types import TracebackType

from sqlalchemy import ForeignKey, create_engine
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from order_management.application import UnitOfWork
from order_management.domain import Order, OrderLine, OrderRepository, OrderStatus

# --- Engine and session ------------------------------------------------------

DATABASE_URL = "sqlite:///shop.db"
engine = create_engine(DATABASE_URL)
SessionFactory = sessionmaker(bind=engine)


# --- ORM models --------------------------------------------------------------


class Base(DeclarativeBase):
    pass


class OrderModel(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(primary_key=True)
    customer_id: Mapped[str]
    status: Mapped[str]
    lines: Mapped[list["OrderLineModel"]] = relationship(
        cascade="all, delete-orphan",
        order_by="OrderLineModel.position",
    )


class OrderLineModel(Base):
    __tablename__ = "order_lines"

    id: Mapped[str] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    position: Mapped[int]
    sku: Mapped[str]
    quantity: Mapped[int]
    unit_price: Mapped[str]  # exact decimal as text; SQLite has no decimal type


def create_tables() -> None:
    Base.metadata.create_all(engine)


# --- Explicit mapping --------------------------------------------------------


def _to_orm(order: Order) -> OrderModel:
    return OrderModel(
        id=order.id,
        customer_id=order.customer_id,
        status=order.status.value,
        lines=[
            OrderLineModel(
                id=line.id,
                position=position,
                sku=line.sku,
                quantity=line.quantity,
                unit_price=str(line.unit_price),
            )
            for position, line in enumerate(order.lines)
        ],
    )


def _to_domain(model: OrderModel) -> Order:
    # Reconstitute the stored state as-is; replaying add_line()/pay() would
    # fail for orders that are no longer Placed.
    order = Order(id=model.id, customer_id=model.customer_id)
    order._lines = [
        OrderLine(
            id=line.id,
            sku=line.sku,
            quantity=line.quantity,
            unit_price=Decimal(line.unit_price),
        )
        for line in model.lines
    ]
    order._status = OrderStatus(model.status)
    return order


# --- Repository and unit of work ---------------------------------------------


class SqlAlchemyOrderRepository(OrderRepository):
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, order: Order) -> None:
        self.session.add(_to_orm(order))

    def get(self, order_id: str) -> Order | None:
        model = self.session.get(OrderModel, order_id)
        return None if model is None else _to_domain(model)


class SqlAlchemyUnitOfWork(UnitOfWork):
    def __init__(self, session_factory: sessionmaker[Session] = SessionFactory) -> None:
        self.session_factory = session_factory

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        self.session = self.session_factory()
        self.orders = SqlAlchemyOrderRepository(self.session)
        return super().__enter__()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        super().__exit__(exc_type, exc, traceback)
        self.session.close()

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
