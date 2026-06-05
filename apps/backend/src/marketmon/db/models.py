"""ORM-модели по схеме из docs/02-architecture.md."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="ru")
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_back_in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    default_notify_on: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="any_drop",
        # 'any_drop' | 'drop_5pct' | 'drop_10pct' | 'below_target'
    )
    referred_by: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_id", ondelete="SET NULL"),
        nullable=True,
    )
    slot_bonus: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ozon_checks_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    referral_activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("idx_users_referred_by", "referred_by"),)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    marketplace: Mapped[str] = mapped_column(String(32), nullable=False, default="wildberries")
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    brand: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_price: Mapped[int | None] = mapped_column(Integer, nullable=True)  # копейки
    last_in_stock: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("marketplace", "external_id", name="uq_products_marketplace_external_id"),
        Index("idx_products_last_checked", "last_checked_at"),
    )


class Subscription(Base):
    __tablename__ = "subscriptions"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_id", ondelete="CASCADE"),
        primary_key=True,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    added_price: Mapped[int] = mapped_column(Integer, nullable=False)  # копейки
    target_price: Mapped[int | None] = mapped_column(Integer, nullable=True)  # копейки
    notify_on: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="any_drop",
        # 'any_drop' | 'drop_5pct' | 'drop_10pct' | 'below_target' | 'back_in_stock'
    )
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_price_alert_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_price_alert_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    max_price_since_alert: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_alert_armed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="subscriptions")
    product: Mapped[Product] = relationship(back_populates="subscriptions")

    __table_args__ = (Index("idx_subs_product", "product_id"),)


class PriceHistory(Base):
    __tablename__ = "price_history"

    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    price: Mapped[int] = mapped_column(Integer, nullable=False)  # копейки
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False)


class AlertLog(Base):
    __tablename__ = "alerts_log"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False)
    triggered_price: Mapped[int] = mapped_column(Integer, nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("idx_alerts_user_product", "user_id", "product_id", "sent_at"),)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_id", ondelete="CASCADE"),
        nullable=True,
    )
    event_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    product_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("idx_analytics_event_created", "event_name", "created_at"),
        Index("idx_analytics_user_created", "user_id", "created_at"),
        Index("idx_analytics_created", "created_at"),
    )


class OzonCheckPurchase(Base):
    __tablename__ = "ozon_check_purchases"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_payment_charge_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    provider_payment_charge_id: Mapped[str] = mapped_column(Text, nullable=False)
    package_code: Mapped[str] = mapped_column(String(32), nullable=False)
    stars: Mapped[int] = mapped_column(Integer, nullable=False)
    checks: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("idx_ozon_check_purchases_user", "user_id", "created_at"),)
