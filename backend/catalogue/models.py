from django.conf import settings
from django.db import models

from .storage import PrivatePaymentReceiptStorage


class Collection(models.Model):
    """A curated Bees Bloom candle or gypsum product collection."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    tagline = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    """An individual candle, wax melt, urli, or gypsum item."""

    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    burn_time = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    image = models.CharField(max_length=255)
    collections = models.ManyToManyField(Collection, related_name="products")
    display_order = models.PositiveIntegerField(default=0)
    is_featured = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return f"{self.name} (₹{self.price})"


class Order(models.Model):
    """Customer order and payment record."""

    DELIVERY_METHODS = [
        ("home_delivery", "Home delivery"),
        ("madhyamgram_station", "Madhyamgram Station pickup"),
        ("madhyamgram_chowmatha", "Madhyamgram Chowmatha pickup"),
    ]

    customer_name = models.CharField(max_length=120)
    customer_email = models.EmailField(default="")
    customer_phone = models.CharField(max_length=30)
    delivery_address = models.TextField(blank=True)
    delivery_method = models.CharField(
        max_length=32, choices=DELIVERY_METHODS, default="home_delivery"
    )
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_status = models.CharField(max_length=16, default="pending")
    payment_access_token_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Order #{self.pk} - {self.customer_name} (₹{self.total_amount})"


class PaymentSubmission(models.Model):
    """Customer-provided UPI receipt awaiting manual verification."""

    STATUS_SUBMITTED = "submitted"
    STATUS_CONFIRMED = "confirmed"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_SUBMITTED, "Awaiting review"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_REJECTED, "Rejected"),
    ]

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="payment_submissions"
    )
    utr = models.CharField(max_length=80, unique=True, blank=True, null=True)
    receipt = models.ImageField(
        upload_to="payment_receipts/",
        storage=PrivatePaymentReceiptStorage(),
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default=STATUS_SUBMITTED
    )
    rejection_reason = models.CharField(max_length=255, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_payment_submissions",
    )

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self) -> str:
        return f"Payment for order #{self.order_id} ({self.status})"


class OrderItem(models.Model):
    """Line item belonging to an Order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_items"
    )
    product_name = models.CharField(max_length=160)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    custom_preference = models.CharField(max_length=255, blank=True)

    def __str__(self) -> str:
        return f"{self.quantity}x {self.product_name}"


class CustomInquiry(models.Model):
    """Custom color, fragrance, or bulk return-favour inquiry."""

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30)
    occasion = models.CharField(max_length=120, blank=True)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Inquiry from {self.name} ({self.occasion})"
