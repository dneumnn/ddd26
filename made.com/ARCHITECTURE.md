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

## 7. Persistence: SQLAlchemy Imperative Mapping (`adapters/orm.py`)
Follow these exact rules when mapping the domain model to relational tables:

1. **Table Definitions:** Define all tables explicitly using `sqlalchemy.Table` and a shared `registry()`.
2. **Imperative Mapping:** Bind domain dataclasses to tables inside a `start_mappers()` function using `mapper_registry.map_imperatively(...)`.
3. **Value Objects Mapping:** Use `sqlalchemy.orm.composite(ValueObjectClass, col1, col2)` to flatten Value Objects into columns on the parent table.
4. **Aggregate Relationships:** Always configure `cascade="all, delete-orphan"` on Aggregate child relationships so removed child entities are deleted from the DB rather than orphaned.
5. **Lifecycle Safety:**
   - Ensure `start_mappers()` is idempotent or called strictly once at application startup (e.g., via FastAPI `lifespan`).
   - Remember that SQLAlchemy bypasses `__init__` and `__post_init__` when loading rows from the DB. If post-load setup is required, use `@event.listens_for(Model, "load")` in `orm.py`.

```python
# Reference pattern for adapters/orm.py
mapper_registry = registry()

def start_mappers() -> None:
    mapper_registry.map_imperatively(
        OrderLine,
        order_lines_table,
        properties={
            "unit_price": composite(
                Money,
                order_lines_table.c.unit_price_amount,
                order_lines_table.c.unit_price_currency,
            )
        },
    )
    mapper_registry.map_imperatively(
        Order,
        orders_table,
        properties={
            "_lines": relationship(
                OrderLine,
                collection_class=list,
                cascade="all, delete-orphan",
            )
        },
    )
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

## 9. API Layer: FastAPI Microservice (`entrypoints/fastapi_app.py`)
1. **Startup Lifespan:** Initialize the database engine, call `start_mappers()`, and create tables (or verify migrations) inside FastAPI's `@asynccontextmanager async def lifespan(app: FastAPI):`.
2. **Pydantic Schemas:** Keep Pydantic `BaseModel` classes strictly in `entrypoints/` for HTTP request/response serialization. Never pass Pydantic models into the domain or service layers.
3. **Dependency Injection:** Provide `SqlAlchemyUnitOfWork` via FastAPI's `Depends(get_uow)`.
4. **Exception Translation:** Register global `@app.exception_handler` hooks to translate `domain/exceptions.py` into clean HTTP status codes (e.g., `DomainValidationError` -> `400 Bad Request`, `EntityNotFoundError` -> `404 Not Found`, `BusinessRuleViolation` -> `409 Conflict`).

---

## 10. Testing Strategy Requirements
Whenever generating tests, follow this pyramid:
1. **Unit Tests (`tests/unit/`):** Test Entities, Value Objects, Factories, Domain Services, and Application Services using a `FakeUnitOfWork` and `FakeRepository` (backed by Python `set`/`dict`). Zero database I/O.
2. **Integration Tests (`tests/integration/`):** Test `adapters/orm.py` and `SqlAlchemyUnitOfWork` against an in-memory SQLite database to verify imperative mappings, `composite` value objects, and `delete-orphan` cascades.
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
