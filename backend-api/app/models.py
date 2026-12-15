from sqlalchemy import Column, Integer, String, Numeric, DateTime, ForeignKey, func, Text, Boolean, Index
from sqlalchemy.orm import relationship
from .db import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_owner_created_at", "created_by", "created_at"),
        Index("ix_payments_external_status", "external_id", "status"),
    )
    id = Column(Integer, primary_key=True, index=True)
    amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False)
    recipient_id = Column(String(128), nullable=False)
    country_code = Column(String(2), nullable=False, default="CI")
    provider = Column(String(64), nullable=False, default="sandbox")
    external_id = Column(String(255), nullable=True, unique=True, index=True)
    checkout_url = Column(String(1024), nullable=True)
    idempotency_key = Column(String(128), nullable=True, unique=True, index=True)
    status = Column(String(32), nullable=False, default="created", index=True)
    provider_status = Column(String(32), nullable=True)
    error_code = Column(String(64), nullable=True)
    created_by = Column(String(128), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PaymentReconciliation(Base):
    __tablename__ = "payment_reconciliations"
    id = Column(Integer, primary_key=True, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=True, index=True)
    external_id = Column(String(255), nullable=False, index=True)
    provider = Column(String(64), nullable=False)
    provider_status = Column(String(32), nullable=False)
    amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False)
    raw_reference = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PaymentRefund(Base):
    __tablename__ = "payment_refunds"
    id = Column(Integer, primary_key=True, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    amount = Column(Numeric, nullable=False)
    idempotency_key = Column(String(128), nullable=False, unique=True)
    external_id = Column(String(255), nullable=True, unique=True)
    status = Column(String(32), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PaymentDispute(Base):
    __tablename__ = "payment_disputes"
    id = Column(Integer, primary_key=True, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    reason = Column(String(255), nullable=False)
    status = Column(String(32), nullable=False, default="open")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Merchant(Base):
    __tablename__ = "merchants"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    external_id = Column(String(255), nullable=True, unique=True)
    description = Column(Text, nullable=True)
    # relationships
    transactions = relationship("Transaction", back_populates="merchant")


class Transaction(Base):
    """DEPRECATED: the merchant-declared half of the old two-stream design.

    Superseded by `SaleEvent` (migration `0014_sale_events` backfills it). Kept
    so a rollback has the rows to fall back on and so the quarantine in that
    migration can be resolved against the originals. Nothing reads it for
    revenue any more: `/api/export`, `/api/merchant/stats` and the statement all
    read `sale_events`. Do not add a caller.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_merchant_timestamp", "merchant_id", "timestamp"),
        Index("ix_transactions_merchant_user_timestamp", "merchant_id", "user_id", "timestamp"),
    )
    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    user_id = Column(String(128), nullable=True, index=True)
    amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False)
    type = Column(String(32), nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    idempotency_key = Column(String(128), nullable=True, unique=True, index=True)
    idempotency_hash = Column(String(64), nullable=True)

    merchant = relationship("Merchant", back_populates="transactions")


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (Index("ix_consents_user_merchant_scope", "user_id", "merchant_id", "scope"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), nullable=False, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False)
    scope = Column(String(255), nullable=False)
    granted_at = Column(DateTime(timezone=True), server_default=func.now())

    merchant = relationship("Merchant")


class ExportAudit(Base):
    """One row per consented export, so a data transfer is always attributable.

    A partner will ask who took what and under which consent, and an export that
    cannot answer that is an undocumented transfer of other people's transaction
    data rather than a consented one (docs/business/CONCEPT.md § 8).
    Append-only: an audit trail that can be edited is not one.
    """

    __tablename__ = "export_audits"
    __table_args__ = (Index("ix_export_audits_occurred_at", "occurred_at"),)
    id = Column(Integer, primary_key=True, index=True)
    exported_by = Column(String(128), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=True, index=True)
    merchant_id = Column(Integer, nullable=True, index=True)
    kind = Column(String(32), nullable=False)  # revenue_summary | customer_rows
    scope = Column(String(255), nullable=True)
    consent_id = Column(Integer, ForeignKey("consents.id"), nullable=True)
    # How many data subjects the export covered: 0 for an aggregate, which is
    # the difference that makes an aggregate safe to hand over.
    subject_count = Column(Integer, nullable=False, default=0)
    row_count = Column(Integer, nullable=False, default=0)
    period_start = Column(DateTime, nullable=True)
    period_end = Column(DateTime, nullable=True)
    occurred_at = Column(DateTime, nullable=False)


class TontineGroup(Base):
    __tablename__ = "tontine_groups"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    organizer_id = Column(String(128), nullable=False, index=True)
    contribution_amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False, default="XOF")
    frequency = Column(String(32), nullable=False, default="monthly")
    max_members = Column(Integer, nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    members = relationship("TontineMember", back_populates="group")
    cycles = relationship("TontineCycle", back_populates="group")


class TontineMember(Base):
    __tablename__ = "tontine_members"
    __table_args__ = (Index("ix_tontine_members_group_user_active", "group_id", "user_id", "active"),)
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("tontine_groups.id"), nullable=False, index=True)
    user_id = Column(String(128), nullable=False, index=True)
    joined_at = Column(DateTime(timezone=True), server_default=func.now())
    is_admin = Column(Boolean, default=False)
    active = Column(Boolean, default=True)

    group = relationship("TontineGroup", back_populates="members")
    contributions = relationship("Contribution", back_populates="member")


class TontineCycle(Base):
    __tablename__ = "tontine_cycles"
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("tontine_groups.id"), nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False, default=1)
    start_at = Column(DateTime(timezone=True), nullable=True)
    end_at = Column(DateTime(timezone=True), nullable=True)
    payout_member_id = Column(Integer, ForeignKey("tontine_members.id"), nullable=True)
    status = Column(String(32), nullable=False, default="open")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("TontineGroup", back_populates="cycles")
    contributions = relationship("Contribution", back_populates="cycle")


class Contribution(Base):
    __tablename__ = "tontine_contributions"
    __table_args__ = (Index("ix_contributions_group_member_paid_at", "group_id", "member_id", "paid_at"),)
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("tontine_groups.id"), nullable=False, index=True)
    cycle_id = Column(Integer, ForeignKey("tontine_cycles.id"), nullable=True, index=True)
    member_id = Column(Integer, ForeignKey("tontine_members.id"), nullable=False, index=True)
    amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False)
    paid_at = Column(DateTime(timezone=True), server_default=func.now())
    payment_reference = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="received")

    member = relationship("TontineMember", back_populates="contributions")
    cycle = relationship("TontineCycle", back_populates="contributions")


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    id = Column(Integer, primary_key=True, index=True)
    external_id = Column(String(255), nullable=False, unique=False, index=True)
    payload = Column(Text, nullable=False)
    received_at = Column(DateTime(timezone=True), server_default=func.now())


class WebhookProcessingLog(Base):
    __tablename__ = "webhook_processing_log"
    id = Column(Integer, primary_key=True, index=True)
    external_id = Column(String(255), nullable=False, index=True)
    status = Column(String(50), nullable=False)
    processed_at = Column(DateTime(timezone=True), server_default=func.now())


class WebhookIdempotency(Base):
    __tablename__ = "webhook_idempotency"
    external_id = Column(String(255), primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)


# --- Customer side: places, on-duty pharmacies, payments, loyalty -----------
#
# Datetimes below are naive UTC. Abidjan is UTC+0 all year, so "now" on the
# server and on a customer's phone agree without conversion, and SQLite (the
# dev default) drops tzinfo anyway.


class Venue(Base):
    """A place a customer can find and pay: a maquis, a pharmacy, a shop...

    `payout_provider`/`payout_account` are the merchant's OWN mobile-money
    wallet. A customer payment goes straight there through the licensed
    aggregator; Fidelia never holds the money (docs/business/CONCEPT.md § 6).
    """

    __tablename__ = "venues"
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(32), nullable=False, index=True)  # a key of app.api.customer.CATEGORIES
    name = Column(String(255), nullable=False)
    commune = Column(String(64), nullable=False, index=True)
    address = Column(String(255), nullable=True)
    latitude = Column(Numeric, nullable=True)
    longitude = Column(Numeric, nullable=True)
    # Where the coordinates came from, so anyone reading them can tell a GPS
    # fix taken inside the shop from a guess: "merchant_gps" (the merchant app,
    # standing in the shop) or "admin".
    location_source = Column(String(16), nullable=True)
    location_accuracy_m = Column(Integer, nullable=True)
    location_set_at = Column(DateTime, nullable=True)
    phone = Column(String(32), nullable=True)
    description = Column(Text, nullable=True)
    specialties = Column(String(255), nullable=True)
    opening_hours = Column(String(255), nullable=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=True)
    # The login that runs this venue from the merchant app. Skeleton auth has
    # no user table, so the username is the link.
    owner_username = Column(String(128), nullable=True, index=True)
    # The field agent or admin who enrolled the shop (`tel:` key), for an
    # agent's "my shops" and per-enrollment pay. Follows them to a new number.
    enrolled_by = Column(String(128), nullable=True, index=True)
    payout_provider = Column(String(16), nullable=True)
    payout_account = Column(String(32), nullable=True)
    # When the CURRENT wallet became active through the wallet-change process (app/services/wallet_change.py): the first-week payout
    # cap runs from here. NULL = wallet set before that process existed (or by an admin at enrolment): no cap.
    wallet_active_since = Column(DateTime, nullable=True)
    # Printed in the venue's payment QR code (see app/api/customer.py). Random
    # and unguessable, so a QR cannot be forged by counting up ids; rotating it
    # voids a stolen or tampered sticker.
    pay_code = Column(String(16), nullable=True, unique=True, index=True)
    # Loyalty points earned per 100 XOF paid. 0 = venue not in the programme.
    points_per_100 = Column(Integer, nullable=False, default=1)
    # Seeded demo data. Shown as such in the app so nobody mistakes a sample
    # pharmacy for a real one open tonight.
    is_sample = Column(Boolean, nullable=False, default=False)
    # "Payer en plusieurs fois" (layaway). Off by default and switched on by an
    # admin, shop by shop: it is a pilot test with a few merchants whose goods
    # suit it, not a feature every outlet gets (docs/business/ROADMAP.md).
    layaway_enabled = Column(Boolean, nullable=False, default=False)

    duties = relationship("PharmacyDuty", back_populates="venue")
    rewards = relationship("LoyaltyReward", back_populates="venue")
    deals = relationship("Deal", back_populates="venue")


class Deal(Base):
    """A time-limited offer a venue publishes ("bon plan"): a discount, a
    reduced price or something free with a purchase.

    The merchant writes and runs their own deals. `is_featured` is the paid
    publicity slot (home carousel, top of the list): only an admin sets it, so
    placement is sold, not self-granted.
    """

    __tablename__ = "deals"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    # Any combination may be set; the app shows the strongest one as the badge.
    discount_percent = Column(Integer, nullable=True)
    price = Column(Integer, nullable=True)  # XOF, the deal price
    original_price = Column(Integer, nullable=True)  # XOF, struck through
    # The corner banner on the deal's image: "bon_plan", "flash" (short and
    # urgent) or "promo" (the sticker look). The merchant's choice; it only
    # changes how the card is drawn, never the price.
    ribbon = Column(String(16), nullable=False, default="bon_plan", server_default="bon_plan")
    starts_at = Column(DateTime, nullable=False, index=True)
    ends_at = Column(DateTime, nullable=False, index=True)
    is_featured = Column(Boolean, nullable=False, default=False, index=True)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False)
    # The push alert announcing the deal (app/services/push.py): when it went
    # out, and what happened -- sent | skipped_recent | skipped_future |
    # skipped_sample | failed. Null until the attempt. At most one alert per
    # venue per day, so `skipped_recent` is the anti-spam rule doing its job.
    notified_at = Column(DateTime, nullable=True)
    notify_status = Column(String(16), nullable=True)

    venue = relationship("Venue", back_populates="deals")
    placements = relationship("DealPlacement", back_populates="deal")


class DealPlacement(Base):
    """A sold run of the featured slot: which deal, for which window, at what price.

    `Deal.is_featured` is the read flag the apps already use; it is *derived*
    from an active placement rather than set by hand, so a slot stops being
    featured when its window ends instead of running forever unpaid. The
    placement is the commercial record (who bought it, what they owe, whether
    they settled) and stays after the window for the books.
    """

    __tablename__ = "deal_placements"
    __table_args__ = (Index("ix_deal_placements_window", "starts_at", "ends_at"),)
    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    starts_at = Column(DateTime, nullable=False)
    ends_at = Column(DateTime, nullable=False)
    price = Column(Integer, nullable=False)  # XOF has no minor unit
    currency = Column(String(8), nullable=False, default="XOF")
    # reserved -> active -> expired, or cancelled from either. Only `active`
    # inside its window puts the deal in the carousel.
    status = Column(String(16), nullable=False, default="reserved", index=True)
    # Settled out of band in the pilot (direct mobile-money transfer), so an
    # admin records it here. Unpaid does not un-feature: chasing payment is a
    # commercial matter, not a reason to break a live campaign.
    paid_at = Column(DateTime, nullable=True)
    payment_reference = Column(String(64), nullable=True)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)

    deal = relationship("Deal", back_populates="placements")
    venue = relationship("Venue")


class DealUse(Base):
    """A customer came to the counter with a deal seen in the customer app.

    The merchant taps the deal and answers one question: is this a new
    customer? That count is what proves the app's value to the merchant
    ("new customers brought by Fidelia", docs/business/CONCEPT.md § 12).

    Deliberately holds no customer: no phone, no account. It is the merchant's
    own declaration about their counter, so it needs no consent and leaves
    nothing to erase when a customer deletes their account.
    """

    __tablename__ = "deal_uses"
    __table_args__ = (Index("ix_deal_uses_venue_created_at", "venue_id", "created_at"),)
    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    # Declared by the merchant: first visit to this shop, or a known face.
    new_customer = Column(Boolean, nullable=False)
    # The merchant app's key for this tap, so a retry after a dropped
    # connection records one use, not two. Namespaced by venue in the index.
    idempotency_key = Column(String(160), nullable=False, unique=True, index=True)
    recorded_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)

    deal = relationship("Deal")


class PharmacyDuty(Base):
    """One on-duty ("de garde") period. The rotation changes weekly."""

    __tablename__ = "pharmacy_duties"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    starts_at = Column(DateTime, nullable=False, index=True)
    ends_at = Column(DateTime, nullable=False, index=True)

    venue = relationship("Venue", back_populates="duties")


class CustomerPayment(Base):
    """A customer paying a venue with mobile money.

    Lifecycle: pending -> succeeded | failed. Only the aggregator decides the
    outcome (synchronously for the fake provider, by webhook for a real one);
    loyalty points are granted exactly once, on the transition to succeeded.
    """

    __tablename__ = "customer_payments"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(String(128), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)  # XOF has no minor unit
    currency = Column(String(8), nullable=False, default="XOF")
    wallet_provider = Column(String(16), nullable=False)
    payer_msisdn = Column(String(32), nullable=False)
    status = Column(String(16), nullable=False, default="pending", index=True)
    failure_reason = Column(String(255), nullable=True)
    provider_reference = Column(String(64), nullable=True, index=True)
    # Wave (option B): the page the customer's phone opens to pay in the Wave
    # app, and Wave's own transaction id once paid. The id also stops the same
    # money from being counted again if the merchant's account reports it as a
    # plain merchant payment too.
    checkout_url = Column(String(512), nullable=True)
    external_transaction_id = Column(String(64), nullable=True, index=True)
    # Client-generated, so a retry after a dropped connection cannot charge twice.
    idempotency_key = Column(String(64), nullable=False, unique=True)
    points_awarded = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    venue = relationship("Venue")


class WaveAccount(Base):
    """A merchant's own Wave Business account, connected to Fidelia (option B).

    Two levels, the merchant's choice:

    * **Points only** (the default): a webhook in the merchant's Wave Business
      portal tells Fidelia about every payment to their ordinary Wave QR, and
      the payer earns points. Fidelia stores only the webhook signing secret,
      which can verify messages but cannot create or move any payment.
    * **In-app payment** (optional): the merchant also gives an API key with
      Checkout access, so customers can pay the shop from the Fidelia app.

    Secrets are stored sealed (app/core/secretbox.py). `webhook_token` is the
    random part of the webhook URL given to Wave, and identifies the venue
    without exposing its id.
    """

    __tablename__ = "wave_accounts"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, unique=True, index=True)
    # Null for a points-only connection: no key that can create payments.
    api_key_sealed = Column(Text, nullable=True)
    api_key_hint = Column(String(8), nullable=True)
    webhook_secret_sealed = Column(Text, nullable=True)
    webhook_token = Column(String(48), nullable=False, unique=True, index=True)
    connected_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)
    updated_at = Column(DateTime, nullable=False)
    last_event_at = Column(DateTime, nullable=True)

    venue = relationship("Venue")


class LoyaltyReward(Base):
    """Something a venue offers in exchange for points. Never cash."""

    __tablename__ = "loyalty_rewards"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    cost_points = Column(Integer, nullable=False)
    active = Column(Boolean, nullable=False, default=True)

    venue = relationship("Venue", back_populates="rewards")


class LoyaltyEntry(Base):
    """Append-only points ledger. A balance is always a SUM, never a stored total."""

    __tablename__ = "loyalty_entries"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(String(128), nullable=False, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    points = Column(Integer, nullable=False)  # + earned, - redeemed
    reason = Column(String(16), nullable=False)  # "payment" | "redeem"
    payment_id = Column(Integer, ForeignKey("customer_payments.id"), nullable=True, unique=True)
    reward_id = Column(Integer, ForeignKey("loyalty_rewards.id"), nullable=True)
    voucher_code = Column(String(16), nullable=True)
    created_at = Column(DateTime, nullable=False)

    venue = relationship("Venue")
    reward = relationship("LoyaltyReward")


class PaymentRequest(Base):
    """A one-time QR the merchant shows at the counter, for a fixed amount.

    open -> processing -> paid, or back to open if the customer's wallet
    declines; open -> expired | cancelled. `processing` is taken with a
    conditional UPDATE so two customers scanning the same QR cannot both pay it.
    """

    __tablename__ = "payment_requests"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(16), nullable=False, unique=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default="open", index=True)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    payment_id = Column(Integer, ForeignKey("customer_payments.id"), nullable=True)

    venue = relationship("Venue")
    payment = relationship("CustomerPayment")


class MerchantSubscription(Base):
    """What a venue is on, and whether they are paying for it.

    One live subscription per venue. The plan gates *paid* features only --
    recording a sale and issuing points are never behind it, because the share
    of real transactions recorded is the metric every other feature and the
    whole financing case depend on (docs/fidelia-product-concept-v2.md).
    """

    __tablename__ = "merchant_subscriptions"
    __table_args__ = (Index("ix_merchant_subscriptions_venue_status", "venue_id", "status"),)
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    plan = Column(String(16), nullable=False, default="starter")  # starter | pilot | growth | network
    # trialing -> active <-> past_due -> cancelled. A venue with no row at all is
    # treated as starter: the pilot signs merchants up before it bills them.
    status = Column(String(16), nullable=False, default="trialing", index=True)
    amount = Column(Integer, nullable=False, default=0)  # XOF per period
    currency = Column(String(8), nullable=False, default="XOF")
    period = Column(String(16), nullable=False, default="monthly")
    current_period_start = Column(DateTime, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    started_at = Column(DateTime, nullable=False)
    cancelled_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)

    venue = relationship("Venue")
    events = relationship("BillingEvent", back_populates="subscription")


class BillingEvent(Base):
    """Append-only billing history: what was due, what was paid, what failed.

    Append-only for the same reason the loyalty ledger is: MRR, paid conversion
    and renewal have to be answerable from the record months later, and a
    mutable status column cannot answer them.
    """

    __tablename__ = "billing_events"
    __table_args__ = (Index("ix_billing_events_subscription_occurred", "subscription_id", "occurred_at"),)
    id = Column(Integer, primary_key=True, index=True)
    subscription_id = Column(Integer, ForeignKey("merchant_subscriptions.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=False, index=True)  # invoice_due | paid | failed | refunded
    amount = Column(Integer, nullable=False)
    currency = Column(String(8), nullable=False, default="XOF")
    # The mobile-money reference the merchant settled with. Collected by hand in
    # the pilot, so it is whatever the admin was given.
    payment_reference = Column(String(64), nullable=True)
    period_start = Column(DateTime, nullable=True)
    period_end = Column(DateTime, nullable=True)
    note = Column(String(255), nullable=True)
    occurred_at = Column(DateTime, nullable=False)
    recorded_by = Column(String(128), nullable=False)

    subscription = relationship("MerchantSubscription", back_populates="events")


class SupportRequest(Base):
    __tablename__ = "support_requests"
    __table_args__ = (
        Index("ix_support_requests_user_created_at", "user_id", "created_at"),
        Index("ix_support_requests_country_status", "country_code", "status"),
    )
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), nullable=False, index=True)
    country_code = Column(String(2), nullable=False)
    language = Column(String(16), nullable=False)
    channel = Column(String(32), nullable=False)
    category = Column(String(64), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="open", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class IdentityProfile(Base):
    __tablename__ = "identity_profiles"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(128), nullable=False, unique=True, index=True)
    country_code = Column(String(2), nullable=False)
    phone_e164 = Column(String(16), nullable=False)
    operator = Column(String(64), nullable=False)
    verification_tier = Column(Integer, nullable=False, default=0)
    verification_status = Column(String(32), nullable=False, default="tier_0_pending")
    verification_provider = Column(String(128), nullable=True)
    attestation_reference = Column(String(255), nullable=True)
    consent_version = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SaleEvent(Base):
    """The single stream of "this venue sold something", whatever the evidence.

    Before this table there were two unrelated ones: `Transaction` (whatever the
    retailer app typed in, keyed on a client-supplied `merchant_id`) and
    `CustomerPayment` (confirmed by the aggregator, linked to a venue and to
    points). The credit export read the *unverified* one, so what a lender would
    have received was a list of numbers a merchant typed
    (docs/optimization_claude_fidelia.md, finding 2).

    One stream, one `source` field. A merchant's cash business is real and must
    be recordable, so `cash_declared` is a first-class row -- but it is never
    silently mixed with `mobile_money_confirmed`, because an aggregator
    confirmation and a typed figure are not the same evidence and the first
    partner to audit the difference will find it.

    Append-only, like `LoyaltyEntry`: a total is always a SUM over rows.
    """

    __tablename__ = "sale_events"
    __table_args__ = (
        Index("ix_sale_events_venue_occurred_at", "venue_id", "occurred_at"),
        Index("ix_sale_events_venue_source", "venue_id", "source"),
    )
    id = Column(Integer, primary_key=True, index=True)
    # Nullable only for quarantined rows: the old stream carried no venue link,
    # so a backfilled declared sale may belong to nobody we can name.
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=True, index=True)
    # mobile_money_confirmed -> the aggregator said the money moved.
    # cash_declared          -> the merchant says they took cash. Unverified.
    source = Column(String(24), nullable=False, index=True)
    # recorded | quarantined. A quarantined row is history we could not attach
    # to a venue; it is counted and reported, never guessed at and never summed
    # into anyone's revenue.
    status = Column(String(16), nullable=False, default="recorded", index=True)
    # Numeric, not Integer: XOF has no minor unit, but the declared stream it
    # absorbs allowed decimals and other currencies, and rounding a migration
    # loses money that was really taken.
    amount = Column(Numeric, nullable=False)
    currency = Column(String(8), nullable=False, default="XOF")
    # What the merchant calls it ("sale", "credit"...). Carried over from the
    # declared stream, which already collected it.
    type = Column(String(32), nullable=True)
    # When the sale happened, per the merchant or the aggregator.
    occurred_at = Column(DateTime, nullable=False, index=True)
    # When it reached us. The gap is the offline window, and is itself a signal:
    # a sale queued overnight on a dead cell is normal, a month-old batch is not.
    recorded_at = Column(DateTime, nullable=False)
    # Nullable: a cash sale across a counter is usually anonymous.
    customer_id = Column(String(128), nullable=True, index=True)
    # Unique, so one confirmed payment can never produce two events -- the
    # database enforces it even if a replayed webhook tries.
    payment_id = Column(Integer, ForeignKey("customer_payments.id"), nullable=True, unique=True)
    loyalty_entry_id = Column(Integer, ForeignKey("loyalty_entries.id"), nullable=True)
    # Namespaced by source ("pay:12", "sale:<client key>") so a client-chosen
    # key can never collide with an internally derived one.
    idempotency_key = Column(String(160), nullable=False, unique=True, index=True)
    # Fingerprint of the declared payload, so replaying a key with a different
    # amount is refused instead of silently returning someone else's sale.
    idempotency_hash = Column(String(64), nullable=True)
    # The merchant login that declared a cash sale. Not a customer: the old
    # `transactions.user_id` held this, and mapping it to `customer_id` would
    # have invented customers out of merchant accounts.
    recorded_by = Column(String(128), nullable=True, index=True)
    # Quarantine forensics: what the old row claimed, so a human can resolve it.
    legacy_merchant_id = Column(Integer, nullable=True, index=True)
    legacy_transaction_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False)

    venue = relationship("Venue")
    payment = relationship("CustomerPayment")


class User(Base):
    """A person who signs in with a phone number they proved they hold.

    The token subject is `phone_key(phone_e164)` ("tel:+225..."), the same key
    the counter uses for loyalty (`app/core/phone.py`), so points a customer
    earned at a counter before installing the app are theirs on first sign-in.
    One person, one row: a merchant who also shops holds both roles.
    """

    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    phone_e164 = Column(String(16), nullable=False, unique=True, index=True)
    # Comma-separated subset of "customer,merchant,cashier,agent,admin".
    # "merchant", "agent" and "admin" are granted by an admin (or an agent, for
    # "merchant" at enrollment); "cashier" by a shop owner. Never by signing in.
    roles = Column(String(64), nullable=False, default="customer")
    disabled = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False)
    last_login_at = Column(DateTime, nullable=True)

    def role_set(self) -> set[str]:
        return {role for role in (self.roles or "").split(",") if role}


class OtpChallenge(Base):
    """One code sent to one phone. Only an HMAC of the code is stored."""

    __tablename__ = "otp_challenges"
    __table_args__ = (Index("ix_otp_challenges_phone_created", "phone_e164", "created_at"),)
    id = Column(Integer, primary_key=True, index=True)
    phone_e164 = Column(String(16), nullable=False)
    # "sign_in", "change_number" or "recovery": a code only works for what it
    # was sent for, so a number-change code can never open a session.
    purpose = Column(String(16), nullable=False, default="sign_in")
    code_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime, nullable=False)
    consumed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)


class RefreshToken(Base):
    """A long-lived, single-use, revocable credential that mints access tokens.

    Only a SHA-256 of the token is stored. Each use rotates it; presenting an
    already-rotated token means it was copied, and revokes the whole family.
    """

    __tablename__ = "refresh_tokens"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    # Every token descended from one sign-in shares a family, so theft
    # detection can revoke that device's session without touching the others.
    family = Column(String(32), nullable=False, index=True)
    # The role this session was opened for ("customer" or "merchant").
    role = Column(String(16), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    rotated_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)

    user = relationship("User")


class ClientEvent(Base):
    """An error reported by one of our own apps (mobile or web).

    No user id, no phone number, no amounts: a stack trace and the build that
    produced it is enough to fix a bug, and anything more is a liability.
    Identical errors from one device arrive as one row with a `count`.
    """

    __tablename__ = "client_events"
    __table_args__ = (Index("ix_client_events_app_received", "app", "received_at"),)
    id = Column(Integer, primary_key=True, index=True)
    app = Column(String(16), nullable=False)  # "user" | "retailer" | "web"
    app_version = Column(String(32), nullable=False)
    platform = Column(String(16), nullable=False)  # "android" | "ios" | "web"
    os_version = Column(String(64), nullable=True)
    kind = Column(String(16), nullable=False)  # "crash" | "error"
    # Hash of kind + first stack lines, so one bug groups into one line.
    fingerprint = Column(String(64), nullable=False, index=True)
    message = Column(String(512), nullable=False)
    stack = Column(Text, nullable=True)
    count = Column(Integer, nullable=False, default=1)
    occurred_at = Column(DateTime, nullable=False)
    received_at = Column(DateTime, nullable=False)


class UsageEvent(Base):
    """What people do in our apps, for the pilot's product questions.

    Separate from `client_events` on purpose: errors are anonymous, usage is
    tied to an *install* (a random id the app makes on first launch, not a
    device id or phone number) so installs and active users can be counted.
    For the merchant app the shop (`venue_id`) is attached when signed in,
    because the pilot is measured per merchant. Customers are never linked
    to an account: the install id is all we keep for them.

    Same-day repeats of one event arrive as one row with a `count`.
    """

    __tablename__ = "usage_events"
    __table_args__ = (
        Index("ix_usage_events_app_occurred", "app", "occurred_at"),
        Index("ix_usage_events_install", "install_id"),
    )
    id = Column(Integer, primary_key=True, index=True)
    app = Column(String(16), nullable=False)  # "user" | "retailer"
    install_id = Column(String(40), nullable=False)
    venue_id = Column(Integer, ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(32), nullable=False)
    # JSON object of at most a few short, scrubbed values (see the API).
    props = Column(Text, nullable=True)
    count = Column(Integer, nullable=False, default=1)
    app_version = Column(String(32), nullable=False)
    platform = Column(String(16), nullable=False)
    os_version = Column(String(64), nullable=True)
    occurred_at = Column(DateTime, nullable=False)
    received_at = Column(DateTime, nullable=False)


class AuthEraseOutbox(Base):
    """A person fidelia erased whose identity in the auth service could not be erased yet (auth unreachable). The number is kept ONLY until
    auth answers (sealed at rest, blanked at once when done) and for at most AUTH_ERASE_MAX_DAYS: it is the only way to find her there."""

    __tablename__ = "auth_erase_outbox"
    id = Column(Integer, primary_key=True, index=True)
    phone_sealed = Column(Text, nullable=False, default="")  # core.secretbox.seal(e164); "" once done or given up
    created_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime, nullable=False, index=True)
    status = Column(String(12), nullable=False, default="pending")  # pending | done | gave_up
    finished_at = Column(DateTime, nullable=True)


class AccountNumberChange(Base):
    """Every time an account moved to another phone number, and how.

    Kept for support and disputes: "my points vanished" is answered here.
    """

    __tablename__ = "account_number_changes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    old_phone_e164 = Column(String(16), nullable=False, index=True)
    new_phone_e164 = Column(String(16), nullable=False, index=True)
    method = Column(String(16), nullable=False)  # "self_service" | "recovery" | "auth"
    recovery_request_id = Column(Integer, ForeignKey("recovery_requests.id"), nullable=True)
    created_at = Column(DateTime, nullable=False)


class RecoveryRequest(Base):
    """Someone lost their number and asks for their account on a new one.

    The new number is proven by SMS code when the request is filed; the claim
    on the old one is checked by a person (an admin), never automatically.
    """

    __tablename__ = "recovery_requests"
    id = Column(Integer, primary_key=True, index=True)
    old_phone_e164 = Column(String(16), nullable=False, index=True)
    new_phone_e164 = Column(String(16), nullable=False, index=True)
    # What the person says to prove it is theirs: shop name, last purchase...
    details = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="pending", index=True)  # pending | approved | rejected
    decision_note = Column(String(500), nullable=True)
    decided_by = Column(String(128), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)


class AccountDeletionRequest(Base):
    """A merchant, cashier or field agent asking for their account to go.

    Customers delete their own account at once (services/account_delete.py).
    Staff ask instead: the shop's records and its team are the shop's, so an
    admin closes or hands over the shop first, then deletes the account. The
    request names the number, not a key, so it outlives the account.
    """

    __tablename__ = "account_deletion_requests"
    id = Column(Integer, primary_key=True, index=True)
    phone_e164 = Column(String(16), nullable=False, index=True)
    role = Column(String(16), nullable=False)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=True)
    reason = Column(String(500), nullable=True)
    status = Column(String(16), nullable=False, default="pending", index=True)  # pending | done | rejected
    decision_note = Column(String(500), nullable=True)
    decided_by = Column(String(128), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)


class PartnerRequest(Base):
    """A merchant asking to join, from the Fidelia Pro sign-in screen.

    The phone is proven by SMS code when the request is filed, and becomes the
    merchant's login once an admin approves and the shop is created.
    """

    __tablename__ = "partner_requests"
    id = Column(Integer, primary_key=True, index=True)
    phone_e164 = Column(String(16), nullable=False, index=True)
    country_code = Column(String(2), nullable=False, default="CI")
    contact_name = Column(String(120), nullable=False)
    shop_name = Column(String(255), nullable=False)
    category = Column(String(32), nullable=False)
    commune = Column(String(64), nullable=False)
    address = Column(String(255), nullable=True)
    # The wallet customers pay into: provider and number. Optional.
    wallet_provider = Column(String(16), nullable=True)
    wallet_number = Column(String(16), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(16), nullable=False, default="pending", index=True)  # pending | approved | rejected
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=True)
    decision_note = Column(String(500), nullable=True)
    # The checks the approving admin confirmed, comma-separated (see
    # app/api/onboarding.py APPROVAL_CHECKS).
    review_checks = Column(String(96), nullable=True)
    decided_by = Column(String(128), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False)


class VenueStaff(Base):
    """A cashier: someone the owner lets work the shop from Fidelia Pro.

    A cashier records sales, requests payments and serves points, but never
    reaches Wave, payouts, deals, photos, location, statements or staff. A
    number works at one shop at a time; removal sets `removed_at` and keeps the
    row, so sales recorded by that number still say who they were.
    """

    __tablename__ = "venue_staff"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    user_key = Column(String(128), nullable=False, index=True)  # `tel:` key
    name = Column(String(80), nullable=True)
    role = Column(String(16), nullable=False, default="cashier")
    added_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)
    removed_by = Column(String(128), nullable=True)
    removed_at = Column(DateTime, nullable=True)
    # The person's id at the platform `auth` service, kept to take the role away when she is removed.
    auth_user_id = Column(String(64), nullable=True)

    venue = relationship("Venue")


class VenueMedia(Base):
    """A photo or short video of a shop, as customers see it.

    Uploads are never served as sent. Photos become three WebP sizes with
    their metadata (GPS included) stripped; videos become one small H.264 MP4
    (short side 480 px, ~600 kbit/s) plus a WebP poster. The original is
    deleted once processed. `variants` (JSON) maps each size to its storage
    key, pixel size and byte count, so the apps can show the cost before
    downloading a video on prepaid data.
    """

    __tablename__ = "venue_media"
    __table_args__ = (Index("ix_venue_media_venue_position", "venue_id", "position"),)
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False)
    kind = Column(String(8), nullable=False)  # "image" | "video"
    status = Column(String(12), nullable=False, default="processing")  # processing | ready | failed
    position = Column(Integer, nullable=False, default=0)
    variants = Column(Text, nullable=True)
    duration_s = Column(Integer, nullable=True)
    error = Column(String(255), nullable=True)
    # Who added it: the merchant's `tel:` key or an admin. History, not ownership.
    uploaded_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)

    venue = relationship("Venue")


class LoyaltyConsent(Base):
    """A customer's agreement that Fidelia keeps their number to count points.

    Law 2013-450 (art. 14) makes consent the basis for processing, so no
    payment or sale is tied to a phone number without one of these rows
    (docs/Reglementation/ARTCI.md). Given in the customer app at sign-in
    (`source="app"`) or at a counter, where the merchant asks and ticks the box
    (`source="counter"`, with the venue). Withdrawing erases the points and
    unlinks past sales; the row stays, withdrawn, as proof of what was done.
    """

    __tablename__ = "loyalty_consents"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(String(128), nullable=False, unique=True, index=True)
    source = Column(String(16), nullable=False)  # "app" | "counter"
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=True)
    consent_version = Column(String(64), nullable=False)
    granted_at = Column(DateTime, nullable=False)
    withdrawn_at = Column(DateTime, nullable=True)


class LayawayPlan(Base):
    """A customer paying for one named good in several installments.

    Layaway, not credit: the customer pays *before* taking the good, and nobody
    lends anything. The money goes straight to the merchant (cash, or their own
    wallet); Fidelia only keeps the record both sides can point to. That is why
    the plan is one named good at a price fixed at the start, with an end date:
    an open-ended refundable balance would start to look like taking deposits,
    which only a licensed institution may do.

    open -> completed (fully paid, waiting for handover) -> delivered,
    or open | completed -> cancelled, with what the merchant handed back.
    """

    __tablename__ = "layaway_plans"
    __table_args__ = (Index("ix_layaway_plans_venue_status", "venue_id", "status"),)
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    # The customer's phone key (`tel:+225...`), the same one loyalty and sign-in
    # use, so the plan shows in their app as soon as they sign in.
    customer_id = Column(String(128), nullable=False, index=True)
    item = Column(String(120), nullable=False)
    price = Column(Integer, nullable=False)  # XOF has no minor unit
    currency = Column(String(8), nullable=False, default="XOF")
    status = Column(String(16), nullable=False, default="open", index=True)
    due_by = Column(DateTime, nullable=False)
    # Which wording of the terms the merchant showed and the customer agreed to.
    terms_version = Column(String(64), nullable=False)
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    # The sale the handover produced, so the good counts once in the history.
    sale_event_id = Column(Integer, ForeignKey("sale_events.id"), nullable=True, unique=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancelled_by = Column(String(128), nullable=True)
    cancel_reason = Column(String(255), nullable=True)
    # What the merchant says they handed back on cancelling. Recorded, never
    # moved by Fidelia.
    refunded_amount = Column(Integer, nullable=True)

    venue = relationship("Venue")
    installments = relationship(
        "LayawayInstallment", back_populates="plan", order_by="LayawayInstallment.paid_at"
    )


class LayawayInstallment(Base):
    """One payment towards a plan. Append-only: the amount paid is a SUM."""

    __tablename__ = "layaway_installments"
    id = Column(Integer, primary_key=True, index=True)
    plan_id = Column(Integer, ForeignKey("layaway_plans.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    # Same evidence labels as `SaleEvent`. Only `cash_declared` for now: the
    # merchant records it at the counter.
    source = Column(String(24), nullable=False)
    # Client-generated, so a retry after a dropped connection cannot count one
    # payment twice.
    idempotency_key = Column(String(160), nullable=False, unique=True, index=True)
    recorded_by = Column(String(128), nullable=False)
    paid_at = Column(DateTime, nullable=False)

    plan = relationship("LayawayPlan", back_populates="installments")


class PilotMerchant(Base):
    """What the team records by hand about a pilot merchant, for the gate review.

    The platform measures what happens after a merchant joins; it cannot know
    how the shop did before. The baseline is the merchant's own estimate, asked
    in the Phase 0 interview and recorded before their first Fidelia sale,
    because a repeat-visit "lift" with no before-figure is a number nobody can
    defend (docs/business/KPI.md § 12). One row per venue; a venue with a row
    is in the pilot scorecard.

    `owner_gender` is self-declared and optional ("undisclosed" when the owner
    prefers not to say, NULL when not asked). It is reported in aggregate only
    and never feeds any score (docs/business/CONCEPT.md § 8).

    The day-45 commitment is the merchant's answer to the paid-plan offer made
    before the free pilot ends. It is a signed intention, not a payment: the
    pilot stays free, and billing starts only when it ends (app/api/billing.py).
    """

    __tablename__ = "pilot_merchants"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, unique=True, index=True)
    baseline_recorded_at = Column(DateTime, nullable=True)
    baseline_tickets_per_day = Column(Integer, nullable=True)
    baseline_average_basket = Column(Integer, nullable=True)  # XOF
    baseline_mobile_money_pct = Column(Integer, nullable=True)  # 0-100
    # Of this month's customers, how many came back within 30 days, per the
    # merchant. Compared with the measured rate of identified customers.
    baseline_repeat_pct = Column(Integer, nullable=True)  # 0-100
    owner_gender = Column(String(16), nullable=True)  # woman | man | undisclosed
    commitment = Column(String(16), nullable=True)  # committed | declined | undecided
    commitment_plan = Column(String(16), nullable=True)
    commitment_price = Column(Integer, nullable=True)  # XOF per month
    commitment_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    updated_by = Column(String(128), nullable=False)
    updated_at = Column(DateTime, nullable=False)

    venue = relationship("Venue")



class WalletChange(Base):
    """A merchant's request to change where customers' payments are paid out (docs: plan section 6e).

    pending_confirmation -> (an admin sends a WhatsApp code, the merchant types it) -> confirmed_waiting -> 24 h -> active
    Side exits: frozen ("this wasn't me", waits for an admin), rejected (an admin), cancelled (the merchant), or activated at once by
    an admin after a phone call (activation_mode "admin_call"). The old wallet keeps working until activation.
    """

    __tablename__ = "wallet_changes"
    id = Column(Integer, primary_key=True, index=True)
    venue_id = Column(Integer, ForeignKey("venues.id"), nullable=False, index=True)
    provider = Column(String(16), nullable=False)
    account = Column(String(32), nullable=False)
    prev_provider = Column(String(16), nullable=True)
    prev_account = Column(String(32), nullable=True)
    status = Column(String(24), nullable=False, default="pending_confirmation", index=True)
    requested_by = Column(String(128), nullable=False)
    requested_at = Column(DateTime, nullable=False)
    code_hash = Column(String(64), nullable=True)
    code_expires_at = Column(DateTime, nullable=True)
    code_attempts = Column(Integer, nullable=False, default=0)
    code_sent_by = Column(String(128), nullable=True)
    code_sent_at = Column(DateTime, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    activates_at = Column(DateTime, nullable=True)
    activated_at = Column(DateTime, nullable=True)
    activated_by = Column(String(128), nullable=True)
    activation_mode = Column(String(16), nullable=True)  # auto | first_wallet | admin_call
    call_note = Column(Text, nullable=True)
    frozen_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(128), nullable=True)
    resolved_reason = Column(String(255), nullable=True)
    venue = relationship("Venue")


class WalletChangeEvent(Base):
    """Append-only trail of a wallet change: who did what, when. Never holds codes, full numbers or secrets."""

    __tablename__ = "wallet_change_events"
    id = Column(Integer, primary_key=True, index=True)
    change_id = Column(Integer, ForeignKey("wallet_changes.id"), nullable=False, index=True)
    at = Column(DateTime, nullable=False)
    actor = Column(String(128), nullable=False)
    action = Column(String(32), nullable=False)
    detail = Column(String(255), nullable=True)
