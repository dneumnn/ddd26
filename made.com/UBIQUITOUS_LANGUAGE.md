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

**Order status lifecycle:** `Placed → Paid → Allocated → Shipped → Delivered`