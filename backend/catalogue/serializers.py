from decimal import Decimal

from django.conf import settings
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

from .models import Collection, CustomInquiry, Order, OrderItem, PaymentSubmission, Product

FRAGRANCES = [
    "Mogra",
    "Rose",
    "Orange",
    "Lemon",
    "Sandalwood",
    "Apple Cinnamon",
    "Almond",
    "Citrus Burst",
    "Lavender",
    "Vanilla",
    "Lilly",
    "Citronella",
    "Kashmiri Touch",
    "Temptation",
    "Jasmine",
    "White Rose",
    "White Sandalwood",
]
NO_FRAGRANCE_COLLECTIONS = {
    "flower-candles",
    "coffee",
    "cake-and-cream",
    "wax-melts",
}


def build_media_url(request, rel_path: str) -> str:
    """Return an absolute or relative media URL for a stored media path."""
    if not rel_path:
        return ""
    media_url = settings.MEDIA_URL.rstrip("/")
    path = f"{media_url}/{rel_path.lstrip('/')}"
    if request is not None:
        return request.build_absolute_uri(path)
    return path


class CollectionSummarySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True)
    preview_image = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = ["id", "name", "slug", "tagline", "display_order", "product_count", "preview_image"]

    def get_preview_image(self, obj):
        request = self.context.get("request")
        first_product = obj.products.order_by("display_order", "id").first()
        if not first_product:
            return ""
        return build_media_url(request, first_product.image)


class CollectionRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Collection
        fields = ["id", "name", "slug"]


class ProductSerializer(serializers.ModelSerializer):
    collections = CollectionRefSerializer(many=True, read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "price",
            "burn_time",
            "description",
            "image",
            "image_url",
            "collections",
            "display_order",
            "is_featured",
        ]

    def get_image_url(self, obj):
        return build_media_url(self.context.get("request"), obj.image)


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "product", "product_name", "unit_price", "quantity", "custom_preference"]


class OrderItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, default=1)
    custom_preference = serializers.ChoiceField(
        choices=FRAGRANCES, required=False, allow_blank=True, default=""
    )

    def validate(self, attrs):
        try:
            product = Product.objects.prefetch_related("collections").get(
                id=attrs["product_id"]
            )
        except Product.DoesNotExist as exc:
            raise serializers.ValidationError(
                {"product_id": "This product is no longer available."}
            ) from exc

        fragrance_can_change = not product.collections.filter(
            slug__in=NO_FRAGRANCE_COLLECTIONS
        ).exists()
        preference = attrs.get("custom_preference", "")
        if fragrance_can_change and not preference:
            raise serializers.ValidationError(
                {"custom_preference": "Choose a fragrance for this product."}
            )
        if not fragrance_can_change and preference:
            raise serializers.ValidationError(
                {"custom_preference": "This product has its own fragrance."}
            )
        attrs["product"] = product
        return attrs


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "customer_name",
            "customer_email",
            "customer_phone",
            "delivery_address",
            "delivery_method",
            "delivery_fee",
            "notes",
            "total_amount",
            "payment_status",
            "created_at",
            "items",
        ]


class PaymentSubmissionSerializer(serializers.ModelSerializer):
    receipt = serializers.ImageField(write_only=True)

    class Meta:
        model = PaymentSubmission
        fields = ["id", "receipt", "status", "submitted_at"]
        read_only_fields = ["id", "status", "submitted_at"]

    def validate_receipt(self, uploaded_file):
        if uploaded_file.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("The payment receipt must be 5 MB or smaller.")
        uploaded_file.seek(0)
        try:
            image = Image.open(uploaded_file)
            image_format = image.format
            image.verify()
        except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as exc:
            raise serializers.ValidationError(
                "Upload a valid JPEG, PNG, or WebP payment screenshot."
            ) from exc
        finally:
            uploaded_file.seek(0)
        if image_format not in {"JPEG", "PNG", "WEBP"}:
            raise serializers.ValidationError(
                "Upload a JPEG, PNG, or WebP payment screenshot."
            )
        extension = "jpg" if image_format == "JPEG" else image_format.lower()
        uploaded_file.name = f"payment-receipt.{extension}"
        return uploaded_file


class OrderCreateSerializer(serializers.Serializer):
    customer_name = serializers.CharField(max_length=120)
    customer_email = serializers.EmailField()
    customer_phone = serializers.CharField(max_length=30)
    delivery_method = serializers.ChoiceField(
        choices=[choice[0] for choice in Order.DELIVERY_METHODS]
    )
    delivery_address = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderItemInputSerializer(many=True, min_length=1)

    def validate(self, attrs):
        if (
            attrs["delivery_method"] == "home_delivery"
            and not attrs.get("delivery_address", "").strip()
        ):
            raise serializers.ValidationError(
                {"delivery_address": "Enter the complete delivery address."}
            )
        return attrs

    def create(self, validated_data):
        items_data = validated_data.pop("items")
        delivery_method = validated_data["delivery_method"]
        delivery_fee = Decimal("90.00") if delivery_method == "home_delivery" else Decimal("0.00")
        total = delivery_fee
        resolved_items = []

        for item in items_data:
            product = item["product"]
            unit_price = product.price
            qty = item["quantity"]
            total += unit_price * qty
            resolved_items.append(
                {
                    "product": product,
                    "product_name": product.name,
                    "unit_price": unit_price,
                    "quantity": qty,
                    "custom_preference": item.get("custom_preference", ""),
                }
            )

        order = Order.objects.create(
            total_amount=total,
            delivery_fee=delivery_fee,
            **validated_data,
        )
        for line in resolved_items:
            OrderItem.objects.create(order=order, **line)
        return order


class CustomInquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomInquiry
        fields = ["id", "name", "phone", "occasion", "message", "created_at"]
        read_only_fields = ["id", "created_at"]
