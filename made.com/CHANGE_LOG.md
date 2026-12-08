# Change log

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
