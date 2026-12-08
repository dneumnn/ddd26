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

## slides