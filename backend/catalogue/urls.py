from django.urls import path

from .views import (
    CustomInquiryCreateView,
    OrderCreateView,
    PaymentSubmissionView,
    ProductListView,
    payment_config_view,
    overview_view,
)

urlpatterns = [
    path("overview/", overview_view, name="catalogue-overview"),
    path("payment-config/", payment_config_view, name="catalogue-payment-config"),
    path("products/", ProductListView.as_view(), name="catalogue-products"),
    path("orders/", OrderCreateView.as_view(), name="catalogue-orders"),
    path(
        "orders/<int:order_id>/payment/",
        PaymentSubmissionView.as_view(),
        name="catalogue-order-payment-submissions",
    ),
    path("inquiries/", CustomInquiryCreateView.as_view(), name="catalogue-inquiries"),
]
