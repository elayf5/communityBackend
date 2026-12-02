import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..auth import get_current_user
from ..database import get_db
from ..models import Favorite, Product, User
from ..schemas import FavoriteIn, ProductOut, UserOut, UserUpdate

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.put("", response_model=UserOut)
def update_me(
    payload: UserUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is None and key != "preferred_origin":
            continue  # only preferred_origin may be cleared
        setattr(user, key, value)
    db.commit()
    return user


def _favorite_products(db: Session, user: User) -> list[Product]:
    stmt = (
        select(Product)
        .join(Favorite, Favorite.product_id == Product.id)
        .options(joinedload(Product.category))
        .where(Favorite.user_id == user.id, Product.is_available.is_(True))
        .order_by(Favorite.created_at.desc())
    )
    return list(db.scalars(stmt).unique().all())


@router.get("/favorites", response_model=list[ProductOut])
def list_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _favorite_products(db, user)


@router.post("/favorites", status_code=204)
def add_favorite(
    payload: FavoriteIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = db.get(Product, payload.product_id)
    if product is None or not product.is_available:
        raise HTTPException(status_code=404, detail="Product not found")
    if db.get(Favorite, (user.id, product.id)) is None:
        db.add(Favorite(user_id=user.id, product_id=product.id))
        db.commit()
    return Response(status_code=204)


@router.delete("/favorites/{product_id}", status_code=204)
def remove_favorite(
    product_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    favorite = db.get(Favorite, (user.id, product_id))
    if favorite is not None:
        db.delete(favorite)
        db.commit()
    return Response(status_code=204)


@router.get("/recommendations", response_model=list[ProductOut])
def recommendations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Simple scoring: favorites' origins/types + the user's preferred origin."""
    favorites = _favorite_products(db, user)
    favorite_ids = {p.id for p in favorites}
    origin_weight = Counter(p.origin_country for p in favorites)
    type_weight = Counter(p.type for p in favorites)
    if user.preferred_origin:
        origin_weight[user.preferred_origin] += 2

    candidates = db.scalars(
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.is_available.is_(True), Product.stock_quantity > 0)
    ).unique().all()

    def score(p: Product) -> tuple:
        points = origin_weight[p.origin_country] * 2 + type_weight[p.type] + (1 if p.is_featured else 0)
        return (points, p.created_at)

    ranked = sorted((p for p in candidates if p.id not in favorite_ids), key=score, reverse=True)
    return ranked[:8]
