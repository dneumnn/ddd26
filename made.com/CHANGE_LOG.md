# Change log

## 2026-12-08: End-to-end API test

### Instruction

> Write a test that starts the order management service with uvicorn, then creates some orders in the database with an HTTP client, then reads the orders with their order lines and checks that the created fields are returned. After the test is finished, stop the server.

### What changed

| File | Change |
|---|---|
| `order_management/test_api.py` | New file with the test `test_created_orders_are_returned_with_their_order_lines` |
| `../README.md` | Added the command that runs `test_api.py` |

The new test starts the service and then:
1. creates 2 orders with 2 and 3 order lines through `POST /orders`
2. reads each one back through `GET /orders/{order_id}`
3. checks the order id, `customer_id`, status Paid, the sku, quantity and unit price of every line in order, each line's id and subtotal, and `total_amount`

The whole suite passes in the `made.com` env (23 tests, about 0.7 s). In an environment without FastAPI the test is skipped.

### Design decisions

1. **A real server.** A pytest fixture starts `python -m uvicorn order_management.api:app` as a subprocess, using the interpreter that runs pytest. It waits until `/openapi.json` answers, which takes at most 15 s, and yields the base URL. In `finally` it stops the server with `terminate()`, falling back to `kill()` after 10 s.
2. **Isolation.** The server picks a free port at random, so it never collides with oMLX on 8000 or a dev server on 8001. It runs with `cwd=tmp_path`, so it creates its own throwaway `shop.db` and never touches the developer's database.
3. **No new dependency.** The HTTP client is `urllib.request` from the standard library, because `httpx` isn't listed in ARCHITECTURE.md §2.
4. **A separate test module.** `test_use_cases.py` must not import `infrastructure` or `api`, so this test lives in its own file. It doesn't import any project module; it talks to the server only over HTTP.
5. **A clear failure if startup goes wrong.** If uvicorn exits during startup, the test fails and shows the server output. If FastAPI or uvicorn isn't installed, `importorskip` skips the test.

### Design choices to check

- **The test departs from ARCHITECTURE.md §10.** That section suggests end-to-end tests with `TestClient` under `tests/e2e/`. This test starts a real uvicorn process instead, as you asked, and lives next to the other tests in `order_management/`.
- **Silent skip without FastAPI.** Running `pytest` with the base Anaconda Python (no FastAPI) skips the test. It doesn't fail. Use the `made.com` env to run it.
- **Run time.** Starting the server takes about 0.5 s per test run.

## 2026-12-08: REST API (F11–F12)

### Instruction

> Implement the FastAPI order management service.

| # | Feature | Contents | Done when (tests) |
|---|---|---|---|
| F11 | REST API: create order | `POST /orders` → 201 with order_id; domain error → 400 | demo: duplicate SKU or quantity 0 returns 400 |
| F12 | REST API: read order | `GET /orders/{order_id}` → `OrderResponse` with computed total_amount; unknown order → 404 | demo: POST, then GET |

### What changed

| File | Change |
|---|---|
| `order_management/api.py` | New file, the composition root. It contains: <ul><li>the Pydantic DTOs</li><li>a `lifespan` that calls `create_tables()` on startup and `engine.dispose()` on shutdown</li><li>`get_uow()`</li><li>the exception handlers</li><li>`POST /orders` and `GET /orders/{order_id}`</li></ul> |
| `ARCHITECTURE.md` §9 | <ul><li>Paths now point at `api.py`.</li><li>New rule: the aggregate is mapped to a DTO with `from_domain()`.</li><li>New error mapping: `EntityNotFoundError` → 404, any other `DomainError` → 400.</li><li>New rule: don't constrain DTO fields that the domain already validates.</li></ul> |
| `../README.md` | Install line is now `pip install pytest "sqlalchemy>=2.0" fastapi uvicorn`, and the `uvicorn` command was added |

FastAPI 0.165 and uvicorn 0.56 are installed in the `made.com` conda env. The 22 existing tests still pass. F11 and F12 have no automated tests, as specified ("demo").

### Demo

Start the server from the `made.com` folder:

```bash
python -m uvicorn order_management.api:app --reload --port 8001   # Swagger UI: http://127.0.0.1:8001/docs
```

Then, in a second terminal:

```bash
# F11: create an order (201)
curl -s -X POST localhost:8001/orders -H 'content-type: application/json' \
  -d '{"customer_id":"customer-1","items":[{"sku":"RED-CHAIR","quantity":2,"unit_price":"10.00"},{"sku":"BLUE-SOFA","quantity":1,"unit_price":"299.99"}]}'

# F12: read it back (200, status "Paid", total_amount "319.99")
curl -s localhost:8001/orders/<order_id>

# F11: duplicate SKU (400 DuplicateSku)
curl -s -X POST localhost:8001/orders -H 'content-type: application/json' \
  -d '{"customer_id":"c","items":[{"sku":"RED-CHAIR","quantity":1,"unit_price":"10"},{"sku":"RED-CHAIR","quantity":2,"unit_price":"10"}]}'

# F11: quantity 0 (400 InvalidQuantity)
curl -s -X POST localhost:8001/orders -H 'content-type: application/json' \
  -d '{"customer_id":"c","items":[{"sku":"RED-CHAIR","quantity":0,"unit_price":"10"}]}'

# F12: unknown order (404 OrderNotFound)
curl -s localhost:8001/orders/does-not-exist
```

Every case above was checked against a running uvicorn server and returned the expected status. An empty cart returns 400 `EmptyCart`.

### Design decisions

1. **`api.py` is the composition root.** It is the only module that picks `SqlAlchemyUnitOfWork`, through `get_uow()` and `Depends`. The tables are created in the FastAPI `lifespan`.
2. **The DTOs stay in `api.py`.**
   - The requests are `OrderLineRequest` and `CreateOrderRequest`.
   - The responses are `CreateOrderResponse`, `OrderLineResponse` and `OrderResponse`.
   - Request items reach the use case as plain dicts (`model_dump()`), matching the cart format in the ubiquitous language. No Pydantic object enters the application or domain layer.
3. **`OrderResponse.from_domain()`** maps the aggregate to the response. `subtotal` and `total_amount` come from the domain's computed properties and are never stored. Money is a `Decimal` and is serialized as a JSON string, for example `"319.99"`.
4. **`quantity` has no Pydantic constraint.** So a quantity of 0 reaches the domain, which raises `InvalidQuantity`, and the API returns 400, as F11 requires. With a constraint, Pydantic would answer 422 first.
5. **Exceptions are translated by two global handlers.**
   - `EntityNotFoundError` → 404.
   - Any other `DomainError` → 400.
   - Starlette picks the most specific handler by class hierarchy.
   - The body is `{"detail": ..., "error": "<ExceptionName>"}`.
6. **The dependency rule holds.** FastAPI and Pydantic are imported only in `api.py`.

### Design choices to check

- **400 instead of 409 for business rule violations.** The F11 row says "domain error → 400", so `DuplicateSku` and the other rule violations return 400. ARCHITECTURE.md §9 previously said 409 and was updated to match.
- **`POST /orders` returns an order that is already Paid.** That's because it calls `place_and_pay_order()`, the only create use case. A separate "place only" use case would be needed for an order that starts as Placed.
- **Invalid JSON or wrong types still get FastAPI's default 422.** For example, `"quantity": "abc"` is rejected by Pydantic and never reaches the domain.
- **There are no automated end-to-end tests**, following the table ("demo"). `TestClient` tests would need `httpx`, which ARCHITECTURE.md §2 doesn't list.
- **The `customer_id` isn't validated.** The Customer is another aggregate, and orders refer to it only by id.

## 2026-12-08: SQLite persistence (F10)

### Instruction

> Implement the SQLAlchemyOrderRepository. Also update the pip install line in README.md.

| # | Feature | Contents | Done when (tests) | Script step |
|---|---|---|---|---|
| F10 | SQLite persistence | ORM models, explicit `_to_orm()`/`_to_domain()` mapping, `SqlAlchemyOrderRepository`, `SqlAlchemyUnitOfWork` | demo only | 6 |

### What changed

| File | Change |
|---|---|
| `order_management/infrastructure.py` | New file containing: <ul><li>the engine (`sqlite:///shop.db`) and `SessionFactory`</li><li>the declarative ORM models `OrderModel` and `OrderLineModel`, and `create_tables()`</li><li>the mapping functions `_to_orm()` and `_to_domain()`</li><li>`SqlAlchemyOrderRepository` and `SqlAlchemyUnitOfWork`</li></ul> |
| `order_management/demo.py` | New demo script, run with `python -m order_management.demo`. It places and pays an order, loads it back in a new unit of work, and shows that an empty cart is rejected without committing anything. |
| `.gitignore` | New; ignores `shop.db` |
| `../README.md` | `pip install pytest "sqlalchemy>=2.0"`, plus the demo command |

The 22 existing tests still pass. F10 has no tests, as specified ("demo only").

### Design decisions

1. **Separate ORM models with explicit mapping.**
   - `OrderModel` and `OrderLineModel` use `DeclarativeBase`, `Mapped` and `mapped_column`, as in ARCHITECTURE.md §2. `_to_orm()` and `_to_domain()` translate between them and the domain classes.
   - The domain classes are not mapped, so `domain.py` is unchanged.
   - The imperative mapping (`map_imperatively`) described in ARCHITECTURE.md §7 and CLAUDE.md is **not** used. This was confirmed for F10 because the lecturer's table asks for explicit mapping.
2. **`cascade="all, delete-orphan"` on `OrderModel.lines`**, so the order lines belong to the order row.
3. **Lines keep their order.** A `position` column and `order_by` on the relationship make lines load back in the order they were added.
4. **`unit_price` is stored as text**, for example `"10.00"`. SQLite has no exact decimal type, and SQLAlchemy's `Numeric` on SQLite warns about this and can round. `_to_domain()` converts the text back with `Decimal(...)`, so money stays exact.
5. **Loading an order restores the stored state as it is.**
   - `_to_domain()` builds `Order(id, customer_id)` and then sets `_lines` and `_status` directly.
   - Replaying `add_line()` and `pay()` would fail for orders that are no longer Placed.
   - `OrderLine.__post_init__` still validates the quantity of each loaded line.
6. **The repository never commits.** `add()` calls `session.add(_to_orm(order))`. `get()` uses `session.get()` and returns `None` or a domain `Order`.
7. **`SqlAlchemyUnitOfWork` reuses the base class's always-rollback `__exit__`.** On `__enter__` it opens a new session and attaches the repository. On exit it rolls back and then closes the session.
8. **`demo.py` is a small composition root.** It is the only place that picks `SqlAlchemyUnitOfWork`. It disposes of the engine at the end so that Python 3.14 doesn't warn about an unclosed SQLite connection.
9. **The dependency rule holds.** `domain.py`, `application.py` and `test_use_cases.py` don't import SQLAlchemy.

### Design choices to check

- **Infrastructure writes the private fields of `Order`** (`_lines` and `_status`) when it loads an order. The alternative is a reconstitution factory method in the domain, for example `Order.reconstitute(...)`.
- **Prices are stored as text** rather than with `Numeric`. This keeps money exact, but arithmetic on prices in SQL isn't possible.
- **`add()` only inserts.** With explicit mapping, changes to a loaded `Order` are not tracked. A future use case that changes a stored order, such as paying an existing order, will need a way to save it, for example `session.merge(_to_orm(order))` or a `save()` method.
- **There are no integration tests**, following the table ("demo only"). ARCHITECTURE.md §10 suggests in-memory SQLite integration tests. They would need their own test module, because `test_use_cases.py` must not import `infrastructure`.
- **`engine` and `SessionFactory` are created at import time** with the fixed URL `sqlite:///shop.db`. `shop.db` ends up in whatever directory you run from.
- **`demo.py` is not in the module list of ARCHITECTURE.md §3.** It was added on request.

## 2026-12-08: Repository, unit of work and two use cases (F7–F9)

### Instruction

> Implement the Repository and 2 use cases. Out of scope for now: FastAPI and SQLite.

| # | Feature | Contents | Done when (tests) |
|---|---|---|---|
| F7 | Repository and unit of work interfaces + fakes | `OrderRepository` (abstract base class), `UnitOfWork` context manager that always rolls back on exit; `InMemoryOrderRepository`, `FakeUnitOfWork` | used by F8 tests |
| F8 | Use case: place and pay order | `place_and_pay_order()`: factory → pay → add → commit | `test_place_and_pay_order_succeeds`, `test_empty_cart_is_rejected_and_nothing_is_committed` |
| F9 | Use case: get order details | `get_order_details()` loads the whole aggregate | none yet (shown via the API) |

### What changed

| File | Change |
|---|---|
| `order_management/domain.py` | New exception `OrderNotFound` and new interface `OrderRepository(ABC)` with `add()` and `get()` |
| `order_management/application.py` | New file: the `UnitOfWork(ABC)` interface and the use cases `place_and_pay_order()` and `get_order_details()` |
| `order_management/test_use_cases.py` | The fakes `InMemoryOrderRepository` and `FakeUnitOfWork`, plus 2 F8 tests (22 tests in total) |
| `UBIQUITOUS_LANGUAGE.md` | Added the terms order repository, unit of work, place and pay order, get order details, and the exception "Order not found" |

The F8 tests were written first and failed, then the code was written and all 22 tests passed.

### Design decisions

1. **Dependency inversion.**
   - The domain defines `OrderRepository` and the application layer defines `UnitOfWork`, both as abstract base classes.
   - For now, the only implementations are the fakes in the test module. The SQLAlchemy versions come later in `infrastructure.py`.
   - `application.py` imports only the standard library and `domain`.
2. **The repository behaves like a collection.** It has `add(order)` and `get(order_id) -> Order | None`. It never commits.
3. **`UnitOfWork.__exit__` always calls `rollback()`**, as F7 requires. After `commit()` this does nothing; otherwise it throws away work that was never committed. `__enter__` returns `self`, typed as `Self`.
4. **`place_and_pay_order()` follows the order F8 gives:** factory → `pay()` → `uow.orders.add()` → `uow.commit()`, and it returns the order id. Any domain error is raised before `add`, so nothing is stored or committed.
5. **`get_order_details()` returns the whole `Order` aggregate.** It raises `OrderNotFound` (an `EntityNotFoundError`, so a later 404) if there is no such order. It doesn't commit, because it only reads.
6. **The fakes live in `test_use_cases.py`**, as ARCHITECTURE.md §3 specifies. `InMemoryOrderRepository` stores orders in a `dict`. `FakeUnitOfWork` records whether `commit()` was called in a `committed` flag.

### Design choices to check

- **`get()` returns `Order | None`, and the use case raises `OrderNotFound`.** The alternative is for the repository itself to raise. That would mean every implementation repeats the check.
- **`get_order_details()` returns the domain object.** The future API layer then maps it to a Pydantic DTO. The alternative is a separate read model or DTO in the application layer.
- **There are no tests for F9 yet**, following the lecturer's table ("none yet, shown via the API"). ARCHITECTURE.md §12 says to write tests first, so tests could be added now with `FakeUnitOfWork`: one for the found case and one for `OrderNotFound`.
- **`InMemoryOrderRepository.__len__`** exists only so that a test can check "nothing was stored". It is not part of the `OrderRepository` interface.
- **`OrderNotFound`** is a new domain exception that the lecturer's table doesn't list.

## 2026-12-08: Create order from cart (F6)

### Instruction

> Implement the Order factory and follow:

| # | Feature | Contents | Done when (tests) |
|---|---|---|---|
| F6 | Create order from cart (factory) | `OrderFactory.create_from_cart()`: rejects an empty cart, generates the ID, builds lines via `add_line()` | `test_create_from_cart` |

### What changed

| File | Change |
|---|---|
| `order_management/domain.py` | New exception `EmptyCart` and new class `OrderFactory` with `create_from_cart()` |
| `order_management/test_use_cases.py` | 4 new tests: `test_create_from_cart` and 3 extra rule tests (20 tests in total) |
| `UBIQUITOUS_LANGUAGE.md` | Added the term "Create order from cart" and the exception "Empty cart" |

The tests were written first and failed, then the code was written and all 20 tests passed.

### Design decisions

1. **`OrderFactory` lives in `domain.py`**, as ARCHITECTURE.md §3 specifies. It is a class with one static method, `create_from_cart(customer_id, items) -> Order`.
2. **No line rules are repeated in the factory.** Every cart item goes through `Order.add_line()`, so `InvalidQuantity` and `DuplicateSku` still apply. The resulting order is always valid and Placed.
3. **The factory generates the order id** as `str(uuid4())`.
4. **`EmptyCart(DomainValidationError)`** is a new exception, separate from `EmptyOrder`. An empty cart is bad input to creation (a candidate for 400), whereas `EmptyOrder` is a rule about paying (409).
5. **Unit prices are converted with `Decimal(str(...))`.** This accepts a str, int or Decimal from the cart, and a float passes through `str` first so no binary rounding artifacts get in. Money in the domain stays `Decimal`.

### Design choices to check

- **The cart is a `list[dict[str, Any]]`.** This follows the ubiquitous language. A cart item missing a key raises a plain `KeyError`, not a domain exception. Should malformed carts be rejected in the API layer (Pydantic) instead?
- **The category of `EmptyCart`.** It is a `DomainValidationError` (400) rather than a `BusinessRuleViolation` (409). Confirm this is the mapping you want.
- **Float unit prices are accepted.** They are converted through `str`. The alternative is to accept only `Decimal` or `str` and reject floats outright.
- **Extra tests beyond the required one:**
  - `test_an_empty_cart_is_rejected`
  - `test_each_order_gets_its_own_id`
  - `test_a_cart_with_a_duplicate_sku_is_rejected`

## 2026-12-08: Order domain model (F1–F5)

### Instruction

> Implement Order, OrderLine, OrderStatus as plain dataclasses. Follow:

| # | Feature | Contents | Done when (tests) |
|---|---|---|---|
| F1 | Order status (value object) | `OrderStatus` Enum: Placed, Paid, Allocated, Shipped, Delivered | `test_order_status_is_a_value_object` |
| F2 | Order line (entity) | `OrderLine` with id, sku, quantity, unit_price; quantity must be positive (`InvalidQuantity`); subtotal; equal by id only; `_change_quantity()` | `test_order_lines_are_equal_by_identity_not_by_attributes` |
| F3 | Order aggregate: add lines | `Order` with private state, read-only lines and status, customer_id, total_amount; `add_line()` with `DuplicateSku` | `test_a_sku_appears_at_most_once_per_order` |
| F4 | Change line quantity | `change_line_quantity()` through the root; `UnknownOrderLine`; only while Placed (`OrderNotModifiable`) | `test_changing_the_quantity_keeps_the_same_line` |
| F5 | Pay order | `pay()`: `EmptyOrder`, `OrderAlreadyPaid`, Placed → Paid; a paid order can't be changed | `test_an_empty_order_cannot_be_paid`, `test_an_order_cannot_be_paid_twice`, `test_a_paid_order_cannot_be_changed` |

### What changed

| File | Change |
|---|---|
| `order_management/__init__.py` | New package |
| `order_management/domain.py` | `OrderStatus`, `OrderLine`, `Order` and the domain exceptions; standard library only |
| `order_management/test_use_cases.py` | 16 domain tests: every required test plus a few extra rule tests |
| `UBIQUITOUS_LANGUAGE.md` | Added the order line id, the operations (add line, change line quantity, pay) and a table of the domain exceptions |

The features were built in order. For each one, the tests were written first and failed, then the code was written and all tests passed (16 at the end).

### Design decisions

1. **Folder layout follows ARCHITECTURE.md §3.** The code lives in `order_management/domain.py` and `order_management/test_use_cases.py`, not in the generic `domain/model.py` paths that §6–§10 mention.
2. **`OrderStatus` is an `Enum`** whose values are the names in the ubiquitous language (`"Placed"` and so on). Enum members are immutable and compare by value, so the enum behaves as a value object.
3. **Entities use `@dataclass(eq=False)` with `__eq__` and `__hash__` written by hand on `id`.** This applies to both `OrderLine` and `Order`. Two lines with the same id are equal even if their attributes differ.
4. **Private state in `Order`.** `_lines` and `_status` are declared with `field(..., init=False)`, so they can't be passed in when an order is created. A new order is always Placed and has no lines.
5. **Read-only views.** `lines` returns a `tuple`, so callers can't append to it. `status` is a property without a setter.
6. **`total_amount` is computed, not stored.** It is the sum of the subtotals and is `Decimal("0")` for an empty order. All money uses `Decimal`.
7. **Every change goes through the root.** `OrderLine._change_quantity()` is private and is called only from `Order.change_line_quantity()`.
8. **One guard for modifiability.** `Order._ensure_modifiable()` raises `OrderNotModifiable` unless the order is Placed. Both `add_line()` and `change_line_quantity()` use it.
9. **Exception hierarchy.** Every exception belongs to one of three categories: `DomainValidationError`, `EntityNotFoundError` or `BusinessRuleViolation`, all under `DomainError`.

   | Category | Exceptions |
   |---|---|
   | `DomainValidationError` | `InvalidQuantity` |
   | `EntityNotFoundError` | `UnknownOrderLine` |
   | `BusinessRuleViolation` | `DuplicateSku`, `OrderNotModifiable`, `EmptyOrder`, `OrderAlreadyPaid` |
10. **Dependency rule.** `domain.py` imports only `dataclasses`, `decimal`, `enum` and `uuid`.

### Design choices to check

- **`add_line(sku, quantity, unit_price) -> OrderLine`.** The root creates the line and gives it a `uuid4` id, instead of accepting an `OrderLine` built elsewhere. This keeps creation inside the aggregate. The other option is to pass in a line object.
- **Exception categories exist for the later API layer.** The plan is to map them to 400, 404 and 409 (ARCHITECTURE.md §9). If the lecturer wants a flat list of exceptions, they can be simplified.
- **`OrderAlreadyPaid` is raised for any status other than Placed**, which includes Allocated, Shipped and Delivered as well as Paid. A more specific exception may be needed once those transitions exist.
- **The order of checks in `pay()`.** "Already paid" is checked before "empty", so a paid order always raises `OrderAlreadyPaid`.
- ~~**`Order.id` must be passed in.**~~ Resolved in F6: `OrderFactory` generates the id.
- **Extra tests beyond the required list:**
  - `test_a_new_order_is_placed_and_empty`
  - `test_quantity_must_be_positive`
  - `test_subtotal_is_unit_price_times_quantity`
  - `test_total_amount_is_the_sum_of_subtotals`
  - `test_lines_cannot_be_modified_from_outside`
  - `test_changing_an_unknown_line_is_rejected`
  - `test_changing_to_a_non_positive_quantity_is_rejected`
  - `test_paying_moves_a_placed_order_to_paid`
- **Persistence later.** SQLAlchemy skips `__init__` when it loads rows, so `_lines` and `_status` must be mapped explicitly once the imperative mapping is added.
