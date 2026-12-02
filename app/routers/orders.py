import uuid
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..auth import get_current_user
from ..database import get_db
from ..models import Order, OrderItem, OrderStatus, Product, User
from ..schemas import OrderCreate, OrderOut
from ..services import load_order, restore_stock

router = APIRouter(tags=["orders"])


@router.post("/orders", response_model=OrderOut, status_code=201)
def create_order(
    payload: OrderCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Place an order. Prices and totals are always computed here, never trusted from the client."""
    wanted: dict[uuid.UUID, int] = defaultdict(int)
    for item in payload.items:
        wanted[item.product_id] += item.quantity

    # Lock the product rows (in a fixed order to avoid deadlocks) so stock cannot be oversold.
    products = db.scalars(
        select(Product).where(Product.id.in_(wanted.keys())).order_by(Product.id).with_for_update()
    ).all()
    by_id = {p.id: p for p in products}

    problems = []
    for product_id, qty in wanted.items():
        product = by_id.get(product_id)
        if product is None or not product.is_available:
            problems.append({"product_id": str(product_id), "reason": "unavailable"})
        elif product.stock_quantity < qty:
            problems.append(
                {
                    "product_id": str(product_id),
                    "reason": "insufficient_stock",
                    "available": product.stock_quantity,
                }
            )
    if problems:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"message": "Some items cannot be ordered", "items": problems},
        )

    order = Order(
        user_id=user.id,
        status=OrderStatus.pending,
        total=Decimal("0.00"),
        delivery_name=payload.delivery_name,
        phone=payload.phone,
        delivery_address=payload.delivery_address,
        notes=payload.notes,
    )
    total = Decimal("0.00")
    for product_id, qty in wanted.items():
        product = by_id[product_id]
        product.stock_quantity -= qty
        order.items.append(
            OrderItem(
                product_id=product.id,
                product_name_en=product.name_en,
                product_name_he=product.name_he,
                quantity=qty,
                unit_price=product.price,
            )
        )
        total += product.price * qty
    order.total = total

    db.add(order)
    db.commit()
    return load_order(db, order.id)


@router.get("/orders/me", response_model=list[OrderOut])
def my_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()


def _own_order_or_404(db: Session, order_id: uuid.UUID, user: User) -> Order:
    order = load_order(db, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.get("/orders/me/{order_id}", response_model=OrderOut)
def my_order(order_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _own_order_or_404(db, order_id, user)


@router.post("/orders/me/{order_id}/cancel", response_model=OrderOut)
def cancel_my_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Customers can cancel only while the order is still pending."""
    order = _own_order_or_404(db, order_id, user)
    # Re-read with a row lock so a simultaneous admin status change cannot interleave.
    db.execute(select(Order.id).where(Order.id == order.id).with_for_update())
    db.refresh(order)
    if order.status != OrderStatus.pending:
        raise HTTPException(status_code=409, detail="Only pending orders can be cancelled")
    order.status = OrderStatus.cancelled
    restore_stock(db, order)
    db.commit()
    return load_order(db, order_id)
