# Ubiquitous language

| Term | Meaning | Code |
|---|---|---|
| Order | A customer's purchase, identified by an order reference | `Order`, `order.id` |
| Order line | One SKU with a quantity and a unit price on an order | `OrderLine` |
| SKU | Stock-keeping unit, identifies a product, e.g. `RED-CHAIR` | `sku: str` |
| Quantity | Number of units on an order line, always positive | `quantity: int` |
| Unit price | Price of one unit | `unit_price: Decimal` |
| Subtotal | `unit_price × quantity` of one line | `OrderLine.subtotal` |
| Total amount | Sum of all subtotals; computed, never stored | `Order.total_amount` |
| Order status | Lifecycle state of an order | `OrderStatus` |
| Customer | Another aggregate; referenced by ID only | `customer_id: str` |
| Cart | Input from the shop front end used to create an order | `items: list[dict]` with keys `sku`, `quantity`, `unit_price` |
| Order line id | Identity of an order line; two lines are equal iff their ids are equal | `OrderLine.id` |
| Add line | Put a new SKU on a placed order (through the root) | `Order.add_line()` |
| Change line quantity | Set a new quantity on an existing line of a placed order (through the root) | `Order.change_line_quantity()` |
| Pay | Move a placed, non-empty order to Paid | `Order.pay()` |
| Create order from cart | Turn a non-empty cart into a new Placed order with a generated order reference | `OrderFactory.create_from_cart()` |

## Domain exceptions

| Term | Rule broken | Code | Category |
|---|---|---|---|
| Invalid quantity | Quantity must be positive | `InvalidQuantity` | `DomainValidationError` |
| Empty cart | An order cannot be created from an empty cart | `EmptyCart` | `DomainValidationError` |
| Duplicate SKU | A SKU appears at most once per order | `DuplicateSku` | `BusinessRuleViolation` |
| Unknown order line | The order has no line with this id | `UnknownOrderLine` | `EntityNotFoundError` |
| Order not modifiable | Lines can only be added or changed while the order is Placed | `OrderNotModifiable` | `BusinessRuleViolation` |
| Empty order | An order without lines cannot be paid | `EmptyOrder` | `BusinessRuleViolation` |
| Order already paid | An order can be paid only once | `OrderAlreadyPaid` | `BusinessRuleViolation` |

**Order status lifecycle:** `Placed → Paid → Allocated → Shipped → Delivered`