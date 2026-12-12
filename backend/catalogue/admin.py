import mimetypes

from django.contrib import admin, messages
from django.db import transaction
from django.http import FileResponse, Http404
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    Collection,
    CustomInquiry,
    Order,
    OrderItem,
    PaymentSubmission,
    Product,
)


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("display_order",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "burn_time", "is_featured", "display_order")
    list_filter = ("collections", "is_featured")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("collections",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_name",
        "customer_email",
        "customer_phone",
        "delivery_method",
        "delivery_fee",
        "total_amount",
        "payment_status",
        "created_at",
    )
    list_filter = ("payment_status", "delivery_method")
    search_fields = ("customer_name", "customer_email", "customer_phone")
    readonly_fields = ("payment_status", "created_at")
    inlines = [OrderItemInline]


@admin.register(PaymentSubmission)
class PaymentSubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "order_link",
        "customer_name",
        "customer_email",
        "customer_phone",
        "amount",
        "utr",
        "status",
        "submitted_at",
        "receipt_preview",
    )
    list_filter = ("status", "submitted_at")
    search_fields = (
        "utr",
        "order__customer_name",
        "order__customer_email",
        "order__customer_phone",
    )
    readonly_fields = (
        "order",
        "utr",
        "receipt_preview",
        "status",
        "rejection_reason",
        "submitted_at",
        "reviewed_at",
        "reviewed_by",
    )
    fields = readonly_fields
    actions = ("confirm_payments", "reject_payments")

    def get_urls(self):
        opts = self.model._meta
        receipt_url = path(
            "<int:submission_id>/receipt/",
            self.admin_site.admin_view(self.receipt_view),
            name=f"{opts.app_label}_{opts.model_name}_receipt",
        )
        return [receipt_url, *super().get_urls()]

    def receipt_view(self, request, submission_id):
        try:
            submission = self.get_queryset(request).get(pk=submission_id)
        except PaymentSubmission.DoesNotExist as exc:
            raise Http404 from exc
        if not self.has_view_permission(request, submission):
            raise Http404
        content_type = mimetypes.guess_type(submission.receipt.name)[0]
        return FileResponse(
            submission.receipt.open("rb"),
            content_type=content_type or "application/octet-stream",
        )

    @admin.display(description="Order")
    def order_link(self, submission):
        url = reverse("admin:catalogue_order_change", args=[submission.order_id])
        return format_html('<a href="{}">Order #{}</a>', url, submission.order_id)

    @admin.display(description="Customer")
    def customer_name(self, submission):
        return submission.order.customer_name

    @admin.display(description="Email")
    def customer_email(self, submission):
        return submission.order.customer_email

    @admin.display(description="Phone")
    def customer_phone(self, submission):
        return submission.order.customer_phone

    @admin.display(ordering="order__total_amount", description="Amount")
    def amount(self, submission):
        return f"₹{submission.order.total_amount}"

    @admin.display(description="Payment screenshot")
    def receipt_preview(self, submission):
        if not submission.receipt:
            return "No receipt uploaded"
        url = reverse(
            "admin:catalogue_paymentsubmission_receipt",
            args=[submission.pk],
        )
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">'
            '<img src="{}" alt="Payment receipt for order #{}" '
            'style="max-width:420px;max-height:600px;object-fit:contain">'
            "</a>",
            url,
            url,
            submission.order_id,
        )

    @admin.action(description="Confirm selected UPI payments")
    def confirm_payments(self, request, queryset):
        confirmed = 0
        with transaction.atomic():
            submissions = PaymentSubmission.objects.select_for_update().filter(
                pk__in=queryset.values("pk"),
                status=PaymentSubmission.STATUS_SUBMITTED,
            )
            for submission in submissions.select_related("order"):
                submission.status = PaymentSubmission.STATUS_CONFIRMED
                submission.reviewed_at = timezone.now()
                submission.reviewed_by = request.user
                submission.save(
                    update_fields=["status", "reviewed_at", "reviewed_by"]
                )
                Order.objects.filter(pk=submission.order_id).update(
                    payment_status="paid"
                )
                confirmed += 1
        self.message_user(
            request,
            f"{confirmed} payment(s) confirmed. Their orders are now paid.",
            messages.SUCCESS,
        )

    @admin.action(description="Reject selected UPI payments")
    def reject_payments(self, request, queryset):
        rejected = 0
        with transaction.atomic():
            submissions = PaymentSubmission.objects.select_for_update().filter(
                pk__in=queryset.values("pk"),
                status=PaymentSubmission.STATUS_SUBMITTED,
            )
            for submission in submissions:
                submission.status = PaymentSubmission.STATUS_REJECTED
                submission.rejection_reason = (
                    "We couldn't verify the payment. Please contact Bees Bloom."
                )
                submission.reviewed_at = timezone.now()
                submission.reviewed_by = request.user
                submission.save(
                    update_fields=[
                        "status",
                        "rejection_reason",
                        "reviewed_at",
                        "reviewed_by",
                    ]
                )
                rejected += 1
        self.message_user(
            request,
            f"{rejected} payment(s) rejected. Their orders remain unpaid.",
            messages.WARNING,
        )


@admin.register(CustomInquiry)
class CustomInquiryAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "occasion", "created_at")
