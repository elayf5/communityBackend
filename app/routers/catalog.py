import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Caffeine, Category, Origin, Product, ProductType
from ..schemas import CategoryOut, ProductOut
from ..services import text_match

router = APIRouter(tags=["catalog"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name_en)).all()


@router.get("/products", response_model=list[ProductOut])
def list_products(
    category: str | None = Query(None, description="Category slug, e.g. 'tea'"),
    origin: Origin | None = None,
    product_type: ProductType | None = Query(None, alias="type"),
    caffeine: Caffeine | None = None,
    featured: bool | None = None,
    q: str | None = Query(None, max_length=100),
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    db: Session = Depends(get_db),
):
    """The public menu: only products marked available."""
    stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.is_available.is_(True))
    )
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(Category.slug == category)
    if origin:
        stmt = stmt.where(Product.origin_country == origin)
    if product_type:
        stmt = stmt.where(Product.type == product_type)
    if caffeine:
        stmt = stmt.where(Product.caffeine_level == caffeine)
    if featured is not None:
        stmt = stmt.where(Product.is_featured.is_(featured))
    if q:
        stmt = stmt.where(text_match(q))

    order_by = {
        "newest": Product.created_at.desc(),
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "name": Product.name_en.asc(),
    }[sort]
    return db.scalars(stmt.order_by(order_by)).unique().all()


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: uuid.UUID, db: Session = Depends(get_db)):
    product = db.scalar(
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.id == product_id, Product.is_available.is_(True))
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
