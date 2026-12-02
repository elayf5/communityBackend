import enum
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    admin = "admin"
    customer = "customer"


class Origin(str, enum.Enum):
    india = "India"
    china = "China"
    vietnam = "Vietnam"
    europe = "Europe"


class ProductType(str, enum.Enum):
    black = "black"
    green = "green"
    oolong = "oolong"
    pu_erh = "pu-erh"
    white = "white"
    herbal = "herbal"
    blend = "blend"
    coffee_beans = "coffee-beans"
    ground_coffee = "ground-coffee"


class Caffeine(str, enum.Enum):
    none = "none"
    low = "low"
    medium = "medium"
    high = "high"


class OrderStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    preparing = "preparing"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


def enum_col(enum_cls: type[enum.Enum], length: int = 20) -> SAEnum:
    """Store enums as plain VARCHAR holding the enum *value* (easy to migrate)."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    cognito_sub: Mapped[str] = mapped_column(String(128), unique=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    avatar_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    role: Mapped[Role] = mapped_column(enum_col(Role), default=Role.customer)
    preferred_language: Mapped[str] = mapped_column(String(2), default="en")
    preferred_origin: Mapped[Origin | None] = mapped_column(enum_col(Origin), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name_en: Mapped[str] = mapped_column(String(100))
    name_he: Mapped[str] = mapped_column(String(100), default="")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price"),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock"),
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_origin_country", "origin_country"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"))
    origin_country: Mapped[Origin] = mapped_column(enum_col(Origin))
    region: Mapped[str] = mapped_column(String(100), default="")
    type: Mapped[ProductType] = mapped_column(enum_col(ProductType))

    name_en: Mapped[str] = mapped_column(String(200))
    name_he: Mapped[str] = mapped_column(String(200), default="")
    description_en: Mapped[str] = mapped_column(Text, default="")
    description_he: Mapped[str] = mapped_column(Text, default="")
    tasting_notes_en: Mapped[str] = mapped_column(Text, default="")
    tasting_notes_he: Mapped[str] = mapped_column(Text, default="")
    brewing_guide_en: Mapped[str] = mapped_column(Text, default="")
    brewing_guide_he: Mapped[str] = mapped_column(Text, default="")

    caffeine_level: Mapped[Caffeine] = mapped_column(enum_col(Caffeine), default=Caffeine.medium)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    size_label: Mapped[str] = mapped_column(String(20), default="")
    stock_quantity: Mapped[int] = mapped_column(Integer, default=0)
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    category: Mapped[Category] = relationship()


class Favorite(Base):
    __tablename__ = "favorites"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_user_id", "user_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    status: Mapped[OrderStatus] = mapped_column(enum_col(OrderStatus), default=OrderStatus.pending)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    delivery_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(40))
    delivery_address: Mapped[str] = mapped_column(String(500))
    notes: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    user: Mapped[User] = relationship()
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        Index("ix_order_items_order_id", "order_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    # Nullable so an admin can delete a product without losing order history.
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    # Snapshots taken at order time.
    product_name_en: Mapped[str] = mapped_column(String(200))
    product_name_he: Mapped[str] = mapped_column(String(200), default="")
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    order: Mapped[Order] = relationship(back_populates="items")
