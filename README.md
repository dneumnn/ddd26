# PSE Domain Driven Design

This repository contains materials used in the 2026 lectures about Domain Driven Design at University of Reutlingen.


## made.com code base

```bash
conda create --name made.com python=3.12
conda activate made.com
pip install pytest "sqlalchemy>=2.0" fastapi uvicorn
cd made.com
python -m pytest order_management/test_use_cases.py   # domain + use cases (in-memory fakes)
python -m pytest order_management/test_api.py         # end-to-end: starts uvicorn on a free port with a temporary shop.db
python -m order_management.demo   # F10: writes and reads shop.db
python -m uvicorn order_management.api:app --reload --port 8001
# F11/F12: Swagger UI at http://127.0.0.1:8001/docs (8000 is used by oMLX)
```

### Architecture of `order_management`

In this diagram, solid arrows are imports and dashed arrows mean "implements". Every import points inward, towards the domain. Infrastructure and the test fakes implement the interfaces (abstract base classes) defined by the domain and the application layer. This is dependency inversion.

```mermaid
flowchart TB
    client(["HTTP client / Swagger UI"])

    subgraph api["api.py: composition root (FastAPI, Pydantic)"]
        endpoints["POST /orders<br/>GET /orders/{order_id}"]
        dtos["DTOs<br/>CreateOrderRequest, OrderResponse, ..."]
        handlers["Exception handlers<br/>EntityNotFoundError → 404<br/>DomainError → 400"]
        get_uow["get_uow → SqlAlchemyUnitOfWork"]
    end

    subgraph infrastructure["infrastructure.py (SQLAlchemy)"]
        sql_uow["SqlAlchemyUnitOfWork"]
        sql_repo["SqlAlchemyOrderRepository"]
        mapping["_to_orm / _to_domain"]
        orm["ORM models<br/>OrderModel, OrderLineModel"]
    end

    subgraph application["application.py"]
        uow["«interface» UnitOfWork"]
        use_cases["Use cases<br/>place_and_pay_order<br/>get_order_details"]
    end

    subgraph domain["domain.py (standard library only)"]
        order["«aggregate root» Order"]
        line["«entity» OrderLine"]
        status["«value object» OrderStatus"]
        factory["OrderFactory"]
        repo["«interface» OrderRepository"]
        errors["Domain exceptions"]
    end

    subgraph tests["tests"]
        test_use_cases["test_use_cases.py<br/>InMemoryOrderRepository, FakeUnitOfWork"]
        test_api["test_api.py<br/>uvicorn subprocess + urllib"]
    end

    db[("SQLite shop.db")]

    client -- HTTP --> endpoints
    endpoints --> use_cases
    endpoints --> dtos
    get_uow --> sql_uow

    use_cases --> uow
    use_cases --> factory
    use_cases --> repo
    factory --> order
    order --> line
    order --> status
    order --> errors

    sql_uow -. implements .-> uow
    sql_repo -. implements .-> repo
    sql_uow --> sql_repo
    sql_repo --> mapping
    mapping --> orm
    mapping --> order
    orm --> db

    test_use_cases -. fakes implement .-> uow
    test_use_cases -. fakes implement .-> repo
    test_use_cases --> use_cases
    test_api -- HTTP --> endpoints
```

| Module | May import |
|---|---|
| `domain.py` | Python standard library only |
| `application.py` | `domain` |
| `infrastructure.py` | `domain`, `application`, SQLAlchemy |
| `api.py` | `domain`, `application`, `infrastructure`, FastAPI, Pydantic |
| `test_use_cases.py` | `domain`, `application`, pytest |
| `test_api.py` | none of the project modules: it talks to the server over HTTP only |

## slides