"""Tests for the Bees Bloom catalogue and direct UPI payment review flow."""
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from .models import Collection, CustomInquiry, Order, PaymentSubmission, Product
from .storage import PrivatePaymentReceiptStorage


class BeesBloomApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue")

    def setUp(self):
        self.client = APIClient()

    def tearDown(self):
        for submission in PaymentSubmission.objects.all():
            submission.receipt.delete(save=False)

    def test_seeded_collections_and_products(self):
        self.assertEqual(Collection.objects.count(), 19)
        self.assertEqual(Product.objects.count(), 87)

    def test_overview_endpoint(self):
        response = self.client.get("/api/overview/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["business"]["name"], "Bees Bloom")
        self.assertEqual(len(data["collections"]), 19)
        self.assertEqual(data["total_products"], 87)
        self.assertEqual(
            {product["slug"] for product in data["featured_products"]},
            {
                "coffee-latte-small-80ml",
                "double-layer-sunflower-jar",
                "rose-urli-3-5-inch",
                "teddy-heart-in-a-tea-light-candle",
                "6-pieces-set-6-different-colours",
                "60-ml-scented-glass-candle",
                "two-teddy-love-in-glass-big",
                "tealight-small",
            },
        )

    @override_settings(UPI_ID="ngggg92959@okicici", UPI_PAYEE_NAME="Bees Bloom")
    def test_payment_config_endpoint(self):
        response = self.client.get("/api/payment-config/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "upi_id": "ngggg92959@okicici",
                "payee_name": "Bees Bloom",
                "enabled": True,
            },
        )

    def test_collection_filter_includes_shared_products(self):
        response = self.client.get("/api/products/?collection=mithai-candles")
        self.assertEqual(response.status_code, 200)
        names = {product["name"] for product in response.json()}
        self.assertIn("Mithai urli", names)
        self.assertIn("Barfi candle", names)
        self.assertIn("Modak candle", names)
        self.assertEqual(len(names), 8)

    def test_search_and_price_filter(self):
        response = self.client.get("/api/products/?q=sunflower&max_price=200")
        self.assertEqual(response.status_code, 200)
        items = response.json()
        self.assertGreaterEqual(len(items), 3)
        for item in items:
            self.assertLessEqual(float(item["price"]), 200.0)

    def make_order(self, product_slug="big-peony-flower", **overrides):
        product = Product.objects.get(slug=product_slug)
        payload = {
            "customer_name": "Neha",
            "customer_email": "neha@example.com",
            "customer_phone": "9876543210",
            "delivery_method": "home_delivery",
            "delivery_address": "12 Example Road, Kolkata",
            "items": [{"product_id": product.id, "quantity": 3}],
        }
        payload.update(overrides)
        with override_settings(UPI_ID="beesbloom@upi"):
            response = self.client.post("/api/orders/", payload, format="json")
        return response

    @override_settings(UPI_ID="beesbloom@upi")
    def test_order_is_created_unpaid_without_a_payment_gateway(self):
        response = self.make_order()
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(float(body["order"]["total_amount"]), 240.0)
        self.assertEqual(float(body["order"]["delivery_fee"]), 90.0)
        self.assertEqual(body["order"]["payment_status"], "pending")
        self.assertNotIn("payment", body)
        self.assertEqual(len(body["payment_access_token"]), 43)
        self.assertTrue(Order.objects.get().payment_access_token_hash)

    @override_settings(UPI_ID="")
    def test_order_requires_a_configured_upi_id(self):
        product = Product.objects.get(slug="big-peony-flower")
        response = self.client.post(
            "/api/orders/",
            {
                "customer_name": "Neha",
                "customer_email": "neha@example.com",
                "customer_phone": "9876543210",
                "delivery_method": "home_delivery",
                "delivery_address": "12 Example Road, Kolkata",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(Order.objects.count(), 0)

    def test_pickup_is_free_and_variable_fragrance_is_required(self):
        mini = Product.objects.get(slug="mini-candle")
        payload = {
            "customer_name": "Neha",
            "customer_email": "neha@example.com",
            "customer_phone": "9876543210",
            "delivery_method": "madhyamgram_station",
            "items": [{"product_id": mini.id, "quantity": 1}],
        }
        with override_settings(UPI_ID="beesbloom@upi"):
            missing_fragrance = self.client.post(
                "/api/orders/", payload, format="json"
            )
            self.assertEqual(missing_fragrance.status_code, 400)
            self.assertEqual(Order.objects.count(), 0)

            payload["items"][0]["custom_preference"] = "Mogra"
            response = self.client.post("/api/orders/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(float(response.json()["order"]["delivery_fee"]), 0.0)
        self.assertEqual(float(response.json()["order"]["total_amount"]), float(mini.price))
        self.assertEqual(response.json()["order"]["payment_status"], "pending")

    def test_fixed_fragrances_need_no_selection(self):
        products = Product.objects.filter(
            slug__in=[
                "rose-candle",
                "coffee-latte-small-80ml",
                "chocolate-crumble-cake-with-vanilla-cream",
            ]
        )
        with override_settings(UPI_ID="beesbloom@upi"):
            response = self.client.post(
                "/api/orders/",
                {
                    "customer_name": "Neha",
                    "customer_email": "neha@example.com",
                    "customer_phone": "9876543210",
                    "delivery_method": "madhyamgram_station",
                    "items": [
                        {"product_id": product.id, "quantity": 1}
                        for product in products
                    ],
                },
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            float(response.json()["order"]["total_amount"]),
            sum(float(product.price) for product in products),
        )

    def make_receipt(self):
        buffer = BytesIO()
        Image.new("RGB", (4, 4), "white").save(buffer, format="PNG")
        return SimpleUploadedFile(
            "upi-payment.png",
            buffer.getvalue(),
            content_type="image/png",
        )

    @override_settings(USE_VERCEL_BLOB=True)
    def test_private_receipt_storage_uses_private_vercel_blob(self):
        storage = PrivatePaymentReceiptStorage()
        blob_client = Mock()
        blob_client.put_blob.return_value = SimpleNamespace(
            pathname="payment_receipts/payment-receipt-random.png"
        )
        blob_client.get_blob.return_value = SimpleNamespace(body=b"receipt image")

        with patch.object(storage, "_blob_client", return_value=blob_client):
            name = storage._save(
                "payment_receipts/payment-receipt.png",
                ContentFile(b"receipt image"),
            )
            opened = storage._open(name)

        self.assertEqual(name, "payment_receipts/payment-receipt-random.png")
        self.assertEqual(opened.read(), b"receipt image")
        self.assertEqual(blob_client.put_blob.call_args.kwargs["access"], "private")
        self.assertEqual(blob_client.get_blob.call_args.kwargs["access"], "private")

    def submit_payment(self, order_response):
        order_data = order_response.json()
        return self.client.post(
            f"/api/orders/{order_data['order']['id']}/payment/",
            {"receipt": self.make_receipt()},
            format="multipart",
            HTTP_X_PAYMENT_TOKEN=order_data["payment_access_token"],
        )

    @override_settings(UPI_ID="beesbloom@upi")
    def test_payment_submission_is_private_and_never_marks_order_paid(self):
        order_response = self.make_order()
        submitted = self.submit_payment(order_response)
        self.assertEqual(submitted.status_code, 201)
        self.assertEqual(Order.objects.get().payment_status, "pending")

        submission = PaymentSubmission.objects.get()
        self.assertIsNone(submission.utr)
        self.assertTrue(
            submission.receipt.path.startswith(str(settings.PRIVATE_UPLOAD_ROOT))
        )

        status_url = f"/api/orders/{submission.order_id}/payment/"
        self.assertEqual(self.client.get(status_url).status_code, 404)
        customer_status = self.client.get(
            status_url,
            HTTP_X_PAYMENT_TOKEN=order_response.json()["payment_access_token"],
        )
        self.assertEqual(customer_status.status_code, 200)
        self.assertEqual(customer_status.json()["submission_status"], "submitted")
        self.assertNotIn("receipt", customer_status.json())

    @override_settings(UPI_ID="beesbloom@upi")
    def test_receipt_must_be_a_valid_small_image_and_no_utr_is_required(self):
        order_response = self.make_order()
        order_id = order_response.json()["order"]["id"]
        token = order_response.json()["payment_access_token"]
        invalid_receipt = self.client.post(
            f"/api/orders/{order_id}/payment/",
            {"receipt": SimpleUploadedFile(
                "fake.png", b"not an image", content_type="image/png"
            )},
            format="multipart",
            HTTP_X_PAYMENT_TOKEN=token,
        )
        self.assertEqual(invalid_receipt.status_code, 400)
        self.assertEqual(PaymentSubmission.objects.count(), 0)

        self.assertEqual(self.submit_payment(order_response).status_code, 201)
        another_order = self.make_order(product_slug="rose-candle")
        self.assertEqual(self.submit_payment(another_order).status_code, 201)

    @override_settings(UPI_ID="beesbloom@upi")
    def test_admin_rejection_keeps_order_unpaid_and_customer_can_resubmit(self):
        order_response = self.make_order()
        self.assertEqual(self.submit_payment(order_response).status_code, 201)
        submission = PaymentSubmission.objects.get()
        admin_user = get_user_model().objects.create_superuser(
            username="payment-admin", email="admin@example.com", password="test-pass"
        )
        self.client.force_login(admin_user)
        response = self.client.post(
            reverse("admin:catalogue_paymentsubmission_changelist"),
            {
                "action": "reject_payments",
                "_selected_action": [str(submission.pk)],
                "index": "0",
            },
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, PaymentSubmission.STATUS_REJECTED)
        self.assertEqual(submission.order.payment_status, "pending")

        self.client.logout()
        order_data = order_response.json()
        customer_status = self.client.get(
            f"/api/orders/{submission.order_id}/payment/",
            HTTP_X_PAYMENT_TOKEN=order_data["payment_access_token"],
        )
        self.assertEqual(customer_status.json()["submission_status"], "rejected")
        self.assertTrue(customer_status.json()["rejection_reason"])
        self.assertEqual(self.submit_payment(order_response).status_code, 201)

    @override_settings(UPI_ID="beesbloom@upi")
    def test_only_admin_confirmation_marks_order_paid_and_receipt_is_staff_only(self):
        order_response = self.make_order()
        self.assertEqual(self.submit_payment(order_response).status_code, 201)
        submission = PaymentSubmission.objects.get()
        receipt_url = reverse(
            "admin:catalogue_paymentsubmission_receipt",
            args=[submission.pk],
        )
        self.assertEqual(self.client.get(receipt_url).status_code, 302)

        admin_user = get_user_model().objects.create_superuser(
            username="confirm-admin", email="admin@example.com", password="test-pass"
        )
        self.client.force_login(admin_user)
        receipt_response = self.client.get(receipt_url)
        self.assertEqual(receipt_response.status_code, 200)
        self.assertEqual(receipt_response["Content-Type"], "image/png")
        receipt_response.close()
        response = self.client.post(
            reverse("admin:catalogue_paymentsubmission_changelist"),
            {
                "action": "confirm_payments",
                "_selected_action": [str(submission.pk)],
                "index": "0",
            },
        )
        self.assertEqual(response.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, PaymentSubmission.STATUS_CONFIRMED)
        self.assertEqual(submission.order.payment_status, "paid")

        self.client.logout()
        order_data = order_response.json()
        customer_status = self.client.get(
            f"/api/orders/{submission.order_id}/payment/",
            HTTP_X_PAYMENT_TOKEN=order_data["payment_access_token"],
        )
        self.assertEqual(customer_status.json()["payment_status"], "paid")
        self.assertEqual(customer_status.json()["submission_status"], "confirmed")

    def test_create_custom_inquiry(self):
        response = self.client.post(
            "/api/inquiries/",
            {
                "name": "Aarav",
                "phone": "9123456789",
                "occasion": "Return Favours",
                "message": "Need 50 rose candles in soft pink.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(CustomInquiry.objects.count(), 1)
