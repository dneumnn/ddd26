"""End-to-end test: start the order management service with uvicorn and talk to it over HTTP.

The server runs as a subprocess in a temporary directory, so it writes its own
throwaway shop.db and never touches the developer's database. The HTTP client is
urllib from the standard library (no extra dependency).
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

_HINT = (
    f"needs fastapi and uvicorn, but this interpreter ({sys.executable}) does not have them; "
    "activate the made.com env and run: python -m pytest"
)
pytest.importorskip("fastapi", reason=_HINT)
pytest.importorskip("uvicorn", reason=_HINT)

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # the made.com folder
STARTUP_TIMEOUT_SECONDS = 15


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _request(method: str, url: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        url, data=data, method=method, headers={"content-type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.fixture
def base_url(tmp_path: Path) -> Iterator[str]:
    """Start uvicorn, wait until it answers, yield its URL, then stop it."""
    port = _free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "order_management.api:app", "--port", str(port)],
        cwd=tmp_path,  # shop.db is created here
        env={**os.environ, "PYTHONPATH": str(PROJECT_ROOT)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while True:
            if server.poll() is not None:
                pytest.fail(f"uvicorn exited during startup:\n{server.stdout.read()}")
            try:
                urllib.request.urlopen(f"{url}/openapi.json", timeout=1)
                break
            except OSError:
                if time.monotonic() > deadline:
                    pytest.fail("uvicorn did not start in time")
                time.sleep(0.1)
        yield url
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def test_created_orders_are_returned_with_their_order_lines(base_url: str) -> None:
    carts = [
        {
            "customer_id": "customer-1",
            "items": [
                {"sku": "RED-CHAIR", "quantity": 2, "unit_price": "10.00"},
                {"sku": "BLUE-SOFA", "quantity": 1, "unit_price": "299.99"},
            ],
        },
        {
            "customer_id": "customer-2",
            "items": [
                {"sku": "OAK-TABLE", "quantity": 1, "unit_price": "549.50"},
                {"sku": "GREY-LAMP", "quantity": 3, "unit_price": "24.90"},
                {"sku": "RED-CHAIR", "quantity": 4, "unit_price": "10.00"},
            ],
        },
    ]

    created: list[tuple[str, dict[str, Any]]] = []
    for cart in carts:
        status, body = _request("POST", f"{base_url}/orders", cart)
        assert status == 201, body
        created.append((body["order_id"], cart))

    assert len({order_id for order_id, _ in created}) == len(carts)

    for order_id, cart in created:
        status, order = _request("GET", f"{base_url}/orders/{order_id}")
        assert status == 200, order

        assert order["order_id"] == order_id
        assert order["customer_id"] == cart["customer_id"]
        assert order["status"] == "Paid"
        assert [
            (line["sku"], line["quantity"], Decimal(line["unit_price"])) for line in order["lines"]
        ] == [
            (item["sku"], item["quantity"], Decimal(item["unit_price"])) for item in cart["items"]
        ]
        for line in order["lines"]:
            assert line["id"]
            assert Decimal(line["subtotal"]) == Decimal(line["unit_price"]) * line["quantity"]
        assert Decimal(order["total_amount"]) == sum(
            (Decimal(item["unit_price"]) * item["quantity"] for item in cart["items"]),
            Decimal("0"),
        )
