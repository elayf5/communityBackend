import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from .models import Caffeine, Origin, OrderStatus, ProductType, Role

# Decimals are returned to the frontend as plain JSON numbers (not strings).
Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
Language = Literal["en", "he"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- users ----------
class UserBrief(ORM):
    id: uuid.UUID
    full_name: str
    email: str


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    avatar_url: str | None
    role: Role
    preferred_language: Language
    preferred_origin: Origin | None
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=200)
    preferred_language: Language | None = None
    preferred_origin: Origin | None = None


class CustomerOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    created_at: datetime
    order_count: int


# ---------- categories ----------
class CategoryIn(BaseModel):
    slug: str = Field(min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")
    name_en: str = Field(min_length=1, max_length=100)
    name_he: str = Field("", max_length=100)


class CategoryOut(ORM):
    id: uuid.UUID
    slug: str
    name_en: str
    name_he: str


# ---------- products ----------
class ProductIn(BaseModel):
    category_id: uuid.UUID
    origin_country: Origin
    region: str = Field("", max_length=100)
    type: ProductType

    name_en: str = Field(min_length=1, max_length=200)
    name_he: str = Field("", max_length=200)
    description_en: str = Field("", max_length=5000)
    description_he: str = Field("", max_length=5000)
    tasting_notes_en: str = Field("", max_length=2000)
    tasting_notes_he: str = Field("", max_length=2000)
    brewing_guide_en: str = Field("", max_length=2000)
    brewing_guide_he: str = Field("", max_length=2000)

    caffeine_level: Caffeine = Caffeine.medium
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    size_label: str = Field("", max_length=20)
    stock_quantity: int = Field(0, ge=0)
    image_url: str | None = Field(None, max_length=1000)
    is_available: bool = True
    is_featured: bool = False


class ProductPatch(BaseModel):
    """Quick admin toggles without resending the whole product."""

    is_available: bool | None = None
    is_featured: bool | None = None
    stock_quantity: int | None = Field(None, ge=0)
    price: Decimal | None = Field(None, ge=0, max_digits=10, decimal_places=2)


class ProductOut(ProductIn, ORM):
    id: uuid.UUID
    price: Money  # type: ignore[assignment]
    category: CategoryOut
    created_at: datetime
    updated_at: datetime


# ---------- favorites ----------
class FavoriteIn(BaseModel):
    product_id: uuid.UUID


# ---------- orders ----------
class OrderItemIn(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=100)


class OrderCreate(BaseModel):
    delivery_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    delivery_address: str = Field(min_length=1, max_length=500)
    notes: str = Field("", max_length=1000)
    items: list[OrderItemIn] = Field(min_length=1, max_length=100)


class OrderItemOut(ORM):
    id: uuid.UUID
    product_id: uuid.UUID | None
    product_name_en: str
    product_name_he: str
    quantity: int
    unit_price: Money


class OrderOut(ORM):
    id: uuid.UUID
    status: OrderStatus
    total: Money
    delivery_name: str
    phone: str
    delivery_address: str
    notes: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut]


class AdminOrderOut(OrderOut):
    user: UserBrief


class StatusUpdate(BaseModel):
    status: OrderStatus


# ---------- admin ----------
class DashboardOut(BaseModel):
    orders_today: int
    pending_orders: int
    revenue_today: float
    revenue_total: float
    low_stock: list[ProductOut]


class UploadRequest(BaseModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]


class UploadOut(BaseModel):
    upload_url: str
    method: Literal["PUT"] = "PUT"
    headers: dict[str, str]
    public_url: str
    key: str
