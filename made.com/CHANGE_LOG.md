# Change log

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
- **`Order.id` must be passed in.** Nothing generates an order id yet; that is left to the `OrderFactory` that comes later.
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
