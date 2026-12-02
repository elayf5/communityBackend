import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from ..auth import require_admin
from ..config import get_settings
from ..database import get_db
from ..models import Category, Order, OrderStatus, Product, Role, User
from ..schemas import (
    AdminOrderOut,
    CategoryIn,
    CategoryOut,
    CustomerOut,
    DashboardOut,
    ProductIn,
    ProductOut,
    ProductPatch,
    StatusUpdate,
    UploadOut,
    UploadRequest,
)
from ..services import ALLOWED_TRANSITIONS, load_order, restore_stock, text_match
from ..storage import create_upload_url

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


# ---------------- dashboard ----------------
@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db)):
    settings = get_settings()
    local_now = datetime.now(ZoneInfo(settings.timezone))
    start_of_day = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_of_day.astimezone(timezone.utc)

    active = Order.status != OrderStatus.cancelled
    orders_today = db.scalar(
        select(func.count(Order.id)).where(Order.created_at >= start_utc, active)
    )
    pending = db.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.pending))
    revenue_today = db.scalar(
        select(func.coalesce(func.sum(Order.total), 0)).where(Order.created_at >= start_utc, active)
    )
    revenue_total = db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(active))
    low_stock = (
        db.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.stock_quantity <= settings.low_stock_threshold)
            .order_by(Product.stock_quantity.asc(), Product.name_en.asc())
        )
        .unique()
        .all()
    )
    return DashboardOut(
        orders_today=orders_today or 0,
        pending_orders=pending or 0,
        revenue_today=float(revenue_today or 0),
        revenue_total=float(revenue_total or 0),
        low_stock=low_stock,
    )


# ---------------- products ----------------
def _load_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.scalar(
        select(Product).options(joinedload(Product.category)).where(Product.id == product_id)
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def _ensure_category(db: Session, category_id: uuid.UUID) -> None:
    if db.get(Category, category_id) is None:
        raise HTTPException(status_code=422, detail="Unknown category_id")


@router.get("/products", response_model=list[ProductOut])
def admin_list_products(q: str | None = Query(None, max_length=100), db: Session = Depends(get_db)):
    """All products, including hidden / out-of-stock ones."""
    stmt = select(Product).options(joinedload(Product.category)).order_by(Product.created_at.desc())
    if q:
        stmt = stmt.where(text_match(q))
    return db.scalars(stmt).unique().all()


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(payload: ProductIn, db: Session = Depends(get_db)):
    _ensure_category(db, payload.category_id)
    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    return _load_product(db, product.id)


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: uuid.UUID, payload: ProductIn, db: Session = Depends(get_db)):
    product = _load_product(db, product_id)
    _ensure_category(db, payload.category_id)
    for key, value in payload.model_dump().items():
        setattr(product, key, value)
    db.commit()
    return _load_product(db, product_id)


@router.patch("/products/{product_id}", response_model=ProductOut)
def patch_product(product_id: uuid.UUID, payload: ProductPatch, db: Session = Depends(get_db)):
    product = _load_product(db, product_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(product, key, value)
    db.commit()
    return _load_product(db, product_id)


@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: uuid.UUID, db: Session = Depends(get_db)):
    """Order history keeps working: order items keep a name/price snapshot."""
    product = _load_product(db, product_id)
    db.delete(product)
    db.commit()
    return Response(status_code=204)


@router.post("/uploads/presign", response_model=UploadOut)
def presign_upload(payload: UploadRequest):
    """Get a short-lived S3 URL; the browser PUTs the image there, then saves `public_url` on the product."""
    try:
        return create_upload_url(payload.content_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# ---------------- categories ----------------
def _commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A category with this slug already exists")


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryIn, db: Session = Depends(get_db)):
    category = Category(**payload.model_dump())
    db.add(category)
    _commit_or_conflict(db)
    return category


@router.put("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: uuid.UUID, payload: CategoryIn, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    for key, value in payload.model_dump().items():
        setattr(category, key, value)
    _commit_or_conflict(db)
    return category


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: uuid.UUID, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    in_use = db.scalar(select(func.count(Product.id)).where(Product.category_id == category_id))
    if in_use:
        raise HTTPException(status_code=409, detail="Category still has products")
    db.delete(category)
    db.commit()
    return Response(status_code=204)


# ---------------- orders ----------------
@router.get("/orders", response_model=list[AdminOrderOut])
def admin_list_orders(
    status_filter: OrderStatus | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Order)
        .options(selectinload(Order.items), joinedload(Order.user))
        .order_by(Order.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    return db.scalars(stmt).unique().all()


@router.get("/orders/{order_id}", response_model=AdminOrderOut)
def admin_get_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    order = load_order(db, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.patch("/orders/{order_id}/status", response_model=AdminOrderOut)
def update_order_status(order_id: uuid.UUID, payload: StatusUpdate, db: Session = Depends(get_db)):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if payload.status not in ALLOWED_TRANSITIONS[order.status]:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot change status from '{order.status.value}' to '{payload.status.value}'",
        )
    if payload.status == OrderStatus.cancelled:
        restore_stock(db, order)
    order.status = payload.status
    db.commit()
    return load_order(db, order_id)


# ---------------- customers ----------------
@router.get("/customers", response_model=list[CustomerOut])
def list_customers(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(User, func.count(Order.id))
        .outerjoin(Order, Order.user_id == User.id)
        .where(User.role == Role.customer)
        .group_by(User.id)
        .order_by(User.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        CustomerOut(
            id=u.id, email=u.email, full_name=u.full_name, created_at=u.created_at, order_count=count
        )
        for u, count in rows
    ]
