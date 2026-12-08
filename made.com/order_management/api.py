"""Order Management REST API (FastAPI) = composition root.

Run from the made.com folder:  python -m uvicorn order_management.api:app --reload --port 8001
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from order_management.application import UnitOfWork, get_order_details, place_and_pay_order
from order_management.domain import DomainError, EntityNotFoundError, Order
from order_management.infrastructure import SqlAlchemyUnitOfWork, create_tables, engine


# --- DTOs (HTTP only; never passed into domain or application) ---------------


class OrderLineRequest(BaseModel):
    sku: str
    quantity: int  # no constraint here: the domain rejects 0 with InvalidQuantity → 400
    unit_price: Decimal


class CreateOrderRequest(BaseModel):
    customer_id: str
    items: list[OrderLineRequest]


class CreateOrderResponse(BaseModel):
    order_id: str


class OrderLineResponse(BaseModel):
    id: str
    sku: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal


class OrderResponse(BaseModel):
    order_id: str
    customer_id: str
    status: str
    lines: list[OrderLineResponse]
    total_amount: Decimal

    @staticmethod
    def from_domain(order: Order) -> "OrderResponse":
        return OrderResponse(
            order_id=order.id,
            customer_id=order.customer_id,
            status=order.status.value,
            lines=[
                OrderLineResponse(
                    id=line.id,
                    sku=line.sku,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    subtotal=line.subtotal,
                )
                for line in order.lines
            ],
            total_amount=order.total_amount,
        )


# --- Composition root ---------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    create_tables()
    yield
    engine.dispose()


app = FastAPI(title="MADE.com Order Management", lifespan=lifespan)


def get_uow() -> UnitOfWork:
    return SqlAlchemyUnitOfWork()


# --- Exception translation ----------------------------------------------------


@app.exception_handler(EntityNotFoundError)
async def not_found(request: Request, error: EntityNotFoundError) -> JSONResponse:
    return _error_response(status.HTTP_404_NOT_FOUND, error)


@app.exception_handler(DomainError)
async def domain_error(request: Request, error: DomainError) -> JSONResponse:
    return _error_response(status.HTTP_400_BAD_REQUEST, error)


def _error_response(status_code: int, error: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": str(error), "error": type(error).__name__},
    )


# --- Endpoints ----------------------------------------------------------------


@app.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    body: CreateOrderRequest, uow: UnitOfWork = Depends(get_uow)
) -> CreateOrderResponse:
    order_id = place_and_pay_order(
        customer_id=body.customer_id,
        items=[item.model_dump() for item in body.items],
        uow=uow,
    )
    return CreateOrderResponse(order_id=order_id)


@app.get("/orders/{order_id}")
def read_order(order_id: str, uow: UnitOfWork = Depends(get_uow)) -> OrderResponse:
    return OrderResponse.from_domain(get_order_details(order_id=order_id, uow=uow))
