# PSE Domain Driven Design

This repository contains materials used in the 2026 lectures about Domain Driven Design at University of Reutlingen.


## made.com code base

```bash
conda create --name made.com python=3.12
conda activate made.com
pip install pytest "sqlalchemy>=2.0"
cd made.com
pytest order_management/test_use_cases.py
python -m order_management.demo   # F10: writes and reads shop.db
```

## slides