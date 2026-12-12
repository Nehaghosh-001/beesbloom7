from django.db import migrations


OLD_FEATURED_SLUGS = {
    "big-peony-flower",
    "peacock-urli-sunflower-version",
    "mithai-urli",
    "three-layer-big-sunflower-jar-200ml",
    "two-teddy-love-in-glass-big",
    "strawberry-jam-jar-medium-150ml",
    "coffee-latte-jar-big-200ml",
    "chocolate-crumble-cake-with-vanilla-cream",
}

NEW_FEATURED_SLUGS = {
    "coffee-latte-small-80ml",
    "double-layer-sunflower-jar",
    "rose-urli-3-5-inch",
    "teddy-heart-in-a-tea-light-candle",
    "6-pieces-set-6-different-colours",
    "60-ml-scented-glass-candle",
    "two-teddy-love-in-glass-big",
    "tealight-small",
}


def set_featured_products(apps, schema_editor, featured_slugs):
    product_model = apps.get_model("catalogue", "Product")
    database = schema_editor.connection.alias
    product_model.objects.using(database).update(is_featured=False)
    product_model.objects.using(database).filter(
        slug__in=featured_slugs
    ).update(is_featured=True)


def select_new_featured_products(apps, schema_editor):
    set_featured_products(apps, schema_editor, NEW_FEATURED_SLUGS)


def restore_old_featured_products(apps, schema_editor):
    set_featured_products(apps, schema_editor, OLD_FEATURED_SLUGS)


class Migration(migrations.Migration):
    dependencies = [
        ("catalogue", "0003_remove_order_razorpay_order_id_and_more"),
    ]

    operations = [
        migrations.RunPython(
            select_new_featured_products,
            restore_old_featured_products,
        ),
    ]
