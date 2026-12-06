from typing import Protocol

from app.schemas.order import OrderCreate


class BDPAdapter(Protocol):
    """Internal POS boundary; it contains no assumed BDP wire contract."""

    def list_menu(self, restaurant_id: str) -> list[dict[str, object]]: ...

    def submit_order(self, restaurant_id: str, order: OrderCreate) -> str: ...

    def get_order_status(self, restaurant_id: str, external_order_id: str) -> str: ...

    def update_order_status(
        self, restaurant_id: str, external_order_id: str, status: str
    ) -> None: ...
