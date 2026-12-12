import json
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from catalogue.models import Collection, Product

FEATURED_SLUGS = {
    "coffee-latte-small-80ml",
    "double-layer-sunflower-jar",
    "rose-urli-3-5-inch",
    "teddy-heart-in-a-tea-light-candle",
    "6-pieces-set-6-different-colours",
    "60-ml-scented-glass-candle",
    "two-teddy-love-in-glass-big",
    "tealight-small",
}


class Command(BaseCommand):
    help = "Seed all 19 Bees Bloom collections and 87 catalog products into the database."

    def handle(self, *args, **options):
        data_path = Path(__file__).resolve().parents[2] / "data" / "catalog_data.json"
        if not data_path.exists():
            self.stderr.write(self.style.ERROR(f"Catalog data file not found: {data_path}"))
            return

        payload = json.loads(data_path.read_text(encoding="utf-8"))

        with transaction.atomic():
            collection_map = {}
            for col_data in payload["collections"]:
                col, _ = Collection.objects.update_or_create(
                    slug=col_data["slug"],
                    defaults={
                        "name": col_data["name"],
                        "tagline": col_data.get("tagline", ""),
                        "display_order": col_data.get("order", 0),
                    },
                )
                collection_map[col.slug] = col

            for prod_data in payload["products"]:
                prod, _ = Product.objects.update_or_create(
                    slug=prod_data["slug"],
                    defaults={
                        "name": prod_data["name"],
                        "price": Decimal(str(prod_data["price"])),
                        "burn_time": prod_data.get("burn_time", ""),
                        "description": prod_data.get("description", ""),
                        "image": prod_data["image"],
                        "display_order": prod_data.get("display_order", 0),
                        "is_featured": prod_data["slug"] in FEATURED_SLUGS,
                    },
                )
                prod.collections.set(
                    [collection_map[s] for s in prod_data["collections"] if s in collection_map]
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Collection.objects.count()} collections and {Product.objects.count()} products."
            )
        )
