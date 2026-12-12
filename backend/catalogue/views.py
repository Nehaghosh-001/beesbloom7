import hashlib
import hmac
import secrets
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException, NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Collection, CustomInquiry, Order, PaymentSubmission, Product
from .serializers import (
    CollectionSummarySerializer,
    CustomInquirySerializer,
    OrderCreateSerializer,
    OrderSerializer,
    PaymentSubmissionSerializer,
    ProductSerializer,
    build_media_url,
)

WHATSAPP_NUMBER = "919123064524"


class PaymentConfigurationError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Direct UPI payment is not configured. Please contact Bees Bloom."
    default_code = "payment_not_configured"


def ensure_upi_configured():
    if not settings.UPI_ID:
        raise PaymentConfigurationError()


@api_view(["GET"])
def overview_view(request):
    collections = (
        Collection.objects.annotate(product_count=Count("products", distinct=True))
        .prefetch_related("products")
        .order_by("display_order", "id")
    )
    featured = (
        Product.objects.filter(is_featured=True)
        .prefetch_related("collections")
        .order_by("display_order", "id")[:8]
    )
    return Response(
        {
            "business": {
                "name": "Bees Bloom",
                "tagline": "Scented handmade affordable candle · Wax melts · Wax sachets",
                "whatsapp_number": WHATSAPP_NUMBER,
                "banner_url": build_media_url(request, "brand/bees_bloom_banner.jpg"),
            },
            "collections": CollectionSummarySerializer(
                collections, many=True, context={"request": request}
            ).data,
            "featured_products": ProductSerializer(
                featured, many=True, context={"request": request}
            ).data,
            "total_products": Product.objects.count(),
        }
    )


@api_view(["GET"])
def payment_config_view(request):
    return Response(
        {
            "upi_id": settings.UPI_ID,
            "payee_name": settings.UPI_PAYEE_NAME or "Bees Bloom",
            "enabled": bool(settings.UPI_ID),
        }
    )


class ProductListView(APIView):
    def get(self, request):
        qs = Product.objects.prefetch_related("collections").all()

        collection_slug = request.query_params.get("collection", "").strip()
        if collection_slug and collection_slug != "all":
            qs = qs.filter(collections__slug=collection_slug)

        query = request.query_params.get("q", "").strip()
        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(description__icontains=query)
                | Q(burn_time__icontains=query)
                | Q(collections__name__icontains=query)
            )

        min_price = request.query_params.get("min_price", "").strip()
        if min_price:
            try:
                qs = qs.filter(price__gte=Decimal(min_price))
            except InvalidOperation:
                pass

        max_price = request.query_params.get("max_price", "").strip()
        if max_price:
            try:
                qs = qs.filter(price__lte=Decimal(max_price))
            except InvalidOperation:
                pass

        sort = request.query_params.get("sort", "").strip()
        if sort == "price_asc":
            qs = qs.distinct().order_by("price", "display_order", "id")
        elif sort == "price_desc":
            qs = qs.distinct().order_by("-price", "display_order", "id")
        elif sort == "name_asc":
            qs = qs.distinct().order_by("name", "id")
        else:
            qs = qs.distinct().order_by("display_order", "id")

        serializer = ProductSerializer(qs, many=True, context={"request": request})
        return Response(serializer.data)


class OrderCreateView(APIView):
    def post(self, request):
        ensure_upi_configured()
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        access_token = secrets.token_urlsafe(32)
        order.payment_access_token_hash = hashlib.sha256(
            access_token.encode("utf-8")
        ).hexdigest()
        order.save(update_fields=["payment_access_token_hash"])
        return Response(
            {
                "order": OrderSerializer(order).data,
                "payment_access_token": access_token,
            },
            status=status.HTTP_201_CREATED,
        )


def verify_order_access(request, order):
    access_token = request.headers.get("X-Payment-Token", "")
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    if not access_token or not order.payment_access_token_hash or not hmac.compare_digest(
        token_hash, order.payment_access_token_hash
    ):
        raise NotFound("Order not found.")


def get_authorized_order(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    verify_order_access(request, order)
    return order


class PaymentSubmissionView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, order_id):
        order = get_authorized_order(request, order_id)
        submission = order.payment_submissions.first()
        return Response(
            {
                "order_id": order.id,
                "payment_status": order.payment_status,
                "submission_status": (
                    submission.status if submission else "awaiting_payment"
                ),
                "rejection_reason": (
                    submission.rejection_reason if submission else ""
                ),
            }
        )

    def post(self, request, order_id):
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update(), pk=order_id
            )
            verify_order_access(request, order)
            if order.payment_status == "paid":
                return Response(
                    {"detail": "This order has already been confirmed as paid."},
                    status=status.HTTP_409_CONFLICT,
                )
            latest_submission = order.payment_submissions.first()
            if (
                latest_submission
                and latest_submission.status == PaymentSubmission.STATUS_SUBMITTED
            ):
                return Response(
                    {"detail": "Your payment details are already awaiting review."},
                    status=status.HTTP_409_CONFLICT,
                )

            serializer = PaymentSubmissionSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            submission = serializer.save(order=order)

        return Response(
            {
                "order_id": order.id,
                "payment_status": order.payment_status,
                "submission_status": submission.status,
                "rejection_reason": "",
            },
            status=status.HTTP_201_CREATED,
        )


class CustomInquiryCreateView(APIView):
    def post(self, request):
        serializer = CustomInquirySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inquiry = serializer.save()

        lines = [
            f"Hello Bees Bloom! Custom order inquiry from {inquiry.name} ({inquiry.phone}):",
        ]
        if inquiry.occasion:
            lines.append(f"Occasion: {inquiry.occasion}")
        lines.append(f"Request: {inquiry.message}")
        whatsapp_url = f"https://wa.me/{WHATSAPP_NUMBER}?text={quote('\n'.join(lines))}"

        return Response(
            {
                "inquiry": CustomInquirySerializer(inquiry).data,
                "whatsapp_url": whatsapp_url,
            },
            status=status.HTTP_201_CREATED,
        )
