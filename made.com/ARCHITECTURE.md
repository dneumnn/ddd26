# Architecture — MADE.com Order Management (L5 live coding)

This document defines the architecture, DDD rules and technologies for the L5 live-coding project.
Read it completely before writing code. If something is not covered here, ask instead of guessing.

## 1. Context

### Business: 
- MADE, an online-only furniture retailer

### Subdomains: 
- Order Management (supporting). A customer turns a shopping cart into an order and pays for it.
- Product Catalog (supporting). Tailored to MADE's designer furniture business, so it needs some customization, but displaying photos and fabrics is not their unique market differentiator. 
- Payments & Refunds (generic). Online payments work identically across all e-commerce companies and should be bought (e.g., Stripe/Adyen).
- Manufacturing & Sourcing (supporting). Specific to how MADE collaborates with designers and schedules factory runs, but doesn't require complex custom software differentiation.
- Global Freight & Last-Mile Delivery (supporting). Executed largely by external partners; MADE needs integration and tracking, not its own shipping fleet software.
- Stock Allocation & Fulfillment Planning (core). Explicitly called MADE's "secret weapon" and tied directly to their competitive advantage (keeping costs low without idle inventory).
- Customer Support & Notifications (generic). Standard helpdesk and email/SMS notification workflows solved by off-the-shelf tools.

## 2. Technologies

| Purpose | Technology |
|---|---|
| Language | Python ≥ 3.12, full type hints |
| Web API | FastAPI, served with uvicorn |
| API schemas (DTOs) | Pydantic v2 |
| Persistence | SQLAlchemy 2.0 (typed `Mapped[...]` / `mapped_column`), SQLite file `shop.db` |
| Tests | pytest |

Do not add other libraries without asking.

## 3. Module structure and dependency rule

Every subdomain within sits in its own folder, e.g. order management:

```
folder order_management with:
domain.py   # Order, OrderLine, OrderStatus, domain exceptions, OrderFactory, OrderRepository (interface)
application.py  # UnitOfWork (interface) + order management use cases
infrastructure.py    # SQLAlchemy engine, ORM models, SqlAlchemyOrderRepository, SqlAlchemyUnitOfWork
api.py               # FastAPI app, DTOs, endpoints = composition root
test_use_cases.py    # in-memory fakes + domain and use-case tests
```

## 4. Non-Negotiable Architectural Rules
1. **Dependency rule: all dependencies point inward.**

| Module | May import |
|---|---|
| `domain.py` | Python standard library only |
| `application.py` | `domain` |
| `infrastructure.py` | `domain`, `application`, SQLAlchemy |
| `api.py` | `domain`, `application`, `infrastructure`, FastAPI, Pydantic |
| `test_use_cases.py` | `domain`, `application`, pytest (never `infrastructure` or `api`) |

- `domain.py` contains **no** SQLAlchemy, FastAPI or Pydantic imports.
- the domain layer MUST NEVER import `sqlalchemy`, `fastapi`, `pydantic`, or any infrastructure library. It must only use Python's standard library (`dataclasses`, `typing`, `abc`, `uuid`, `datetime`, `decimal`).
- Domain and application define abstract interfaces (ABC); infrastructure implements them (Dependency Inversion).
- Only the composition root (`api.get_uow()` or a test) decides which implementation is plugged in.

## 5. Ubiquitous language

Use exactly these terms in code, tests and messages. No synonyms (no `Item`, `Manager`, `Data`, `Info`, `product_name`).

UPDATE always the ubiquitous language inUBIQUITOUS_LANGUAGE.md

## 6. Tactical DDD rules

### C. Aggregates & Aggregate Roots (`domain/model.py`)
- Encapsulate internal collections using private attributes (e.g., `_lines: list[OrderLine] = field(default_factory=list)`).
- Expose read-only properties or controlled mutation methods (e.g., `add_line()`, `cancel()`) on the Aggregate Root to enforce invariants across the entire boundary.
- External objects may ONLY hold references to the Aggregate Root.

### D. Factories (`domain/factories.py`)
- Use dedicated Factory classes or static factory methods when creating an Aggregate involves complex initialization, multi-step validation, or coordinating multiple Value Objects/Entities.
- Ensure every object produced by a Factory is in a 100% valid state.

### E. Domain Services (`domain/services.py`)
- Implement stateless classes or functions for domain logic that naturally spans multiple Aggregates or does not belong to a single Entity (e.g., currency conversion, cross-aggregate pricing rules, inventory allocation).
- Domain Services operate exclusively on Domain Models and Domain Exceptions.

### F. Repositories (`domain/repositories.py` & `adapters/repository.py`)
- Define abstract interfaces (`ABC`) in `domain/repositories.py` and concrete SQLAlchemy implementations in `adapters/repository.py`.
- Create Repositories **ONLY for Aggregate Roots**—never for child entities.
- Methods must mimic an in-memory collection (`add(entity)`, `get(id)`). Do NOT call `session.commit()` inside a Repository.

---

## 7. Persistence: ORM models + explicit mapping (`infrastructure.py`)
The domain classes are **not** mapped by SQLAlchemy. Persistence uses separate ORM models and translates explicitly between the two worlds. Follow these rules:

1. **Engine and session:** Define `DATABASE_URL = "sqlite:///shop.db"`, a module-level `engine = create_engine(DATABASE_URL)` and `SessionFactory = sessionmaker(bind=engine)`. `create_tables()` calls `Base.metadata.create_all(engine)` once, from the composition root.
2. **ORM models:** Declare one model per table with `class Base(DeclarativeBase)`, typed `Mapped[...]` and `mapped_column(...)`, e.g. `OrderModel` (`orders`) and `OrderLineModel` (`order_lines`). ORM models live only in `infrastructure.py` and never leave it.
3. **Explicit mapping:** Translate with two private functions in `infrastructure.py`:
   - `_to_orm(order: Order) -> OrderModel`: copies the aggregate, including its lines, into ORM models.
   - `_to_domain(model: OrderModel) -> Order`: rebuilds the aggregate from the stored state. Create the root with its constructor, then restore its private state (`_lines`, `_status`) directly. Don't replay domain methods such as `add_line()` or `pay()`, because they would fail for orders that are no longer Placed.
4. **Aggregate relationships:** Configure `cascade="all, delete-orphan"` on the aggregate's child relationship, so the child rows belong to the root row. Keep the order of the children with a `position` column and `order_by`.
5. **Money:** SQLite has no exact decimal type, so store `Decimal` values as text (e.g. `"10.00"`) and convert them back with `Decimal(...)` in `_to_domain()`. Never use `float`.
6. **Repository:** `SqlAlchemyOrderRepository` takes a `Session`.
   - `add()` calls `session.add(_to_orm(order))`.
   - `get()` returns `None` or `_to_domain(session.get(OrderModel, id))`.
   - It never commits.
   - Changes to a loaded aggregate are not tracked automatically, so an update needs an explicit save path (e.g. `session.merge(_to_orm(order))`).

```python
# Reference pattern for infrastructure.py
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
    unit_price: Mapped[str]  # exact decimal as text


def _to_domain(model: OrderModel) -> Order:
    order = Order(id=model.id, customer_id=model.customer_id)
    order._lines = [
        OrderLine(id=l.id, sku=l.sku, quantity=l.quantity, unit_price=Decimal(l.unit_price))
        for l in model.lines
    ]
    order._status = OrderStatus(model.status)
    return order
```

---

## 8. Transaction Management: Unit of Work (`service_layer/unit_of_work.py`)
Coordinate atomic transactions and repository access using the **Unit of Work (UoW)** context manager pattern.

1. Define `AbstractUnitOfWork(ABC)` exposing repository attributes (e.g., `orders: AbstractOrderRepository`), `__enter__`, `__exit__`, `commit()`, and `rollback()`.
2. Implement `SqlAlchemyUnitOfWork(AbstractUnitOfWork)` managing a SQLAlchemy `Session`:
   - `__enter__`: Instantiates a fresh `session` and attaches concrete repositories to `self`.
   - `__exit__`: Automatically calls `self.rollback()` if an unhandled exception occurs or if `commit()` was not explicitly called, then closes the session.
3. **Application Services (`service_layer/services.py`):**
   - Orchestrate use cases by accepting primitive inputs + `uow: AbstractUnitOfWork`.
   - Execute operations inside `with uow:` and explicitly call `uow.commit()`.

```python
# Reference pattern for service_layer/services.py
def place_order(customer_id: str, items: list[dict], uow: AbstractUnitOfWork) -> str:
    with uow:
        order = OrderFactory.create_order(customer_id=customer_id, items=items)
        uow.orders.add(order)
        uow.commit()
        return order.id
```

---

## 9. API Layer: FastAPI Microservice (`api.py`)
1. **Startup Lifespan:** Call `create_tables()` (or verify migrations) inside FastAPI's `@asynccontextmanager async def lifespan(app: FastAPI):`.
2. **Pydantic Schemas:** Keep Pydantic `BaseModel` classes strictly in `api.py` for HTTP request/response serialization. Map the aggregate to a response DTO with a static `from_domain()` method. Pass request data to use cases as primitives or plain dicts (`model_dump()`). Never pass Pydantic models into the domain or service layers.
3. **Dependency Injection:** Provide `SqlAlchemyUnitOfWork` via FastAPI's `Depends(get_uow)`.
4. **Exception Translation:** Register global `@app.exception_handler` hooks that translate domain exceptions into HTTP status codes: `EntityNotFoundError` -> `404 Not Found`, every other `DomainError` (validation errors and business rule violations) -> `400 Bad Request`. The body is `{"detail": str(error), "error": type(error).__name__}`. Don't constrain fields in the DTOs that the domain already validates (e.g. `quantity`); otherwise Pydantic answers with 422 before the domain rule is reached.

---

## 10. Testing Strategy Requirements
Whenever generating tests, follow this pyramid:
1. **Unit Tests (`tests/unit/`):** Test Entities, Value Objects, Factories, Domain Services, and Application Services using a `FakeUnitOfWork` and `FakeRepository` (backed by Python `set`/`dict`). Zero database I/O.
2. **Integration Tests (`tests/integration/`):** Test `SqlAlchemyOrderRepository` and `SqlAlchemyUnitOfWork` against an in-memory SQLite database. Check that `_to_orm()`/`_to_domain()` round-trip the whole aggregate (lines, status, exact `Decimal` prices) and that the `delete-orphan` cascade removes child rows. These tests live in their own module, because `test_use_cases.py` must not import `infrastructure`.
3. **E2E Tests (`tests/e2e/`):** Test FastAPI endpoints using `TestClient`.

## 11. Code style
- PEP 8 names (`sku`, not `SKU`), type hints everywhere, `Decimal` for money, never `float`.
- Small, readable code for teaching: no extra abstractions, no logging frameworks, no configuration files.

## 12. Workflow
- Implement **one feature at a time**, in the order given by the lecturer.
- **Tests first:** write the tests for a feature, run them (red), then implement (green).
- Test names describe the rule, e.g. `test_a_sku_appears_at_most_once_per_order`.
- Tests use the in-memory fakes (`InMemoryOrderRepository`, `FakeUnitOfWork`), never the database.
- Never change an existing test to make it pass; ask instead.
- Run `pytest` after every change. A feature is done when all tests pass.
