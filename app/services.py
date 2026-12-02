import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .models import Order, OrderStatus, Product

# Which status changes are allowed (admins). Customers may only cancel while pending.
ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.pending: {OrderStatus.confirmed, OrderStatus.cancelled},
    OrderStatus.confirmed: {OrderStatus.preparing, OrderStatus.cancelled},
    OrderStatus.preparing: {OrderStatus.shipped, OrderStatus.cancelled},
    OrderStatus.shipped: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}


def text_match(q: str):
    like = f"%{q}%"
    return or_(
        Product.name_en.ilike(like),
        Product.name_he.ilike(like),
        Product.description_en.ilike(like),
        Product.description_he.ilike(like),
        Product.tasting_notes_en.ilike(like),
        Product.tasting_notes_he.ilike(like),
    )


def restore_stock(db: Session, order: Order) -> None:
    """Give the stock of a cancelled order back to its products."""
    for item in order.items:
        if item.product_id is None:
            continue  # product was deleted
        product = db.get(Product, item.product_id, with_for_update=True)
        if product is not None:
            product.stock_quantity += item.quantity


def load_order(db: Session, order_id: uuid.UUID) -> Order | None:
    return db.scalar(
        select(Order)
        .options(selectinload(Order.items), joinedload(Order.user))
        .where(Order.id == order_id)
    )
