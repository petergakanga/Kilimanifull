from django.core.exceptions import PermissionDenied
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ProductsCannotBeDeleted(PermissionDenied):
    pass


class ProtectedQuerySet(models.QuerySet):
    """Blocks bulk deletes (e.g. Product.objects.filter(...).delete())."""

    def delete(self):
        raise ProductsCannotBeDeleted(
            "Products can't be deleted. Untick 'Published' to hide a product instead."
        )


class Product(models.Model):
    """One row per entry in source/products.json.

    Products can be edited freely but never deleted: untick `published` to hide
    one from the website (its data stays saved, exactly like "Published": false
    in products.json).
    """

    # Order in products.json (kept so exports look the same as the original file)
    position = models.PositiveIntegerField(default=0, db_index=True, editable=False)

    # Internal ID. Created automatically - you never type or see it.
    sku = models.CharField("SKU", max_length=100, unique=True, blank=True, editable=False)
    name = models.CharField("Product name", max_length=255)
    brand = models.CharField("Brand / line", max_length=100, blank=True)
    flavor = models.CharField("Flavour", max_length=255, blank=True,
                              help_text="Flavour name, or 'All Flavours (N options)' for multi-flavour listings")
    flavor_options = models.JSONField("Flavour options", default=list, blank=True,
                                      help_text='List of flavours, e.g. ["Peach Ice", "Mint"]')
    price = models.PositiveIntegerField("Price (KES)", null=True, blank=True)
    original_price = models.PositiveIntegerField("Original price (KES)", null=True, blank=True)
    discount = models.CharField("Discount %", max_length=20, blank=True, help_text="e.g. 18%")
    puff_count = models.CharField(max_length=30, blank=True, help_text="e.g. 10,000")
    nicotine = models.CharField(max_length=60, blank=True)
    battery = models.CharField(max_length=100, blank=True)
    e_liquid_capacity = models.CharField("E-liquid capacity", max_length=50, blank=True)
    charging = models.CharField(max_length=50, blank=True)
    category = models.CharField(max_length=60, blank=True, db_index=True)
    # Bullet points shown on the product page (one per line in the admin). Blank = automatic bullets.
    details = models.JSONField("Product details", default=list, blank=True, editable=False)
    image_url = models.CharField("Image URL", max_length=500, blank=True)
    source_url = models.CharField("Product URL", max_length=500, blank=True)
    notes = models.TextField(blank=True,
                             help_text="Internal note. Containing the words 'Out of Stock' marks it out of stock on the site.")
    published = models.BooleanField(default=True,
                                    help_text="Untick to hide from the website. This is how you 'remove' a product.")
    seo_title = models.CharField("Google title", max_length=120, blank=True,
                                 help_text="How this product's title appears on Google. Leave blank to use the automatic one. Aim for under 60 characters.")
    seo_description = models.CharField("Google description", max_length=300, blank=True,
                                       help_text="The grey text under the title on Google. Leave blank for the automatic one. Aim for under 160 characters.")
    popularity = models.IntegerField(null=True, blank=True, help_text="Optional. Higher = shown earlier.")
    rating = models.FloatField(null=True, blank=True)
    rating_count = models.PositiveIntegerField(null=True, blank=True)

    # Any keys in products.json that this model doesn't know about, so nothing is lost on export.
    extra = models.JSONField(default=dict, blank=True, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedQuerySet.as_manager()

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name

    @staticmethod
    def _next_sku():
        import re
        nums = [int(m.group(1)) for v in Product.objects.values_list("sku", flat=True)
                if (m := re.fullmatch(r"prod_KV(\d+)", v or ""))]
        return f"prod_KV{(max(nums) + 1) if nums else 1:04d}"

    def save(self, *args, **kwargs):
        if not self.sku:
            self.sku = self._next_sku()
        if self._state.adding and not self.position:
            last = Product.objects.aggregate(m=models.Max("position"))["m"] or 0
            self.position = last + 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ProductsCannotBeDeleted(
            "Products can't be deleted. Untick 'Published' to hide this product instead."
        )


class Review(models.Model):
    """A REAL customer review (sent from the website, WhatsApp, Google...). Never add invented ones."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="reviews")
    author = models.CharField(max_length=80)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    text = models.TextField()
    date = models.DateField()
    source = models.CharField(max_length=60, blank=True, help_text="e.g. Website, WhatsApp, Google")
    approved = models.BooleanField(default=True, help_text="Reviews visitors send from the website wait here. Tick to show it.")

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.author} - {self.rating}/5 - {self.product.name}"


class Brand(models.Model):
    """A brand page on the website, e.g. /lost-mary-vapes/ (Lost Mary).

    Everything about how the page appears on Google, and the picture shown on it, is editable here.
    Leave a text field blank to use the automatic one. Brands can be edited but not deleted:
    untick `published` to hide the page.
    """

    position = models.PositiveIntegerField(default=0, db_index=True, editable=False)
    slug = models.SlugField(max_length=60, unique=True,
                            help_text="Used in the page address: slug 'lost-mary' gives /lost-mary-vapes/. "
                                      "Don't change it once Google has the page.")
    name = models.CharField("Brand name", max_length=100, help_text="Shown on the page, e.g. Lost Mary")
    product_brands = models.JSONField(
        "Product brand names", default=list, blank=True,
        help_text='Which products belong here: the "Brand / line" values of your products, as a list, '
                  'e.g. ["Nine Star Bar Plus"]. Leave empty to match the brand name.')
    image = models.CharField("Picture", max_length=500, blank=True,
                             help_text="Image URL or site path (e.g. images/products/lost-mary.webp). Shown big on the brand page, "
                                       "as the Google/WhatsApp share picture and in the home menu. Blank = first product photo.")
    image_alt = models.CharField("Picture description", max_length=150, blank=True,
                                 help_text="Describes the picture for Google Images and screen readers, "
                                           "e.g. Lost Mary disposable vapes in Nairobi. Blank = made automatically.")
    published = models.BooleanField(default=True, help_text="Untick to hide this brand page (nothing is deleted).")

    seo_title = models.CharField("Google title", max_length=120, blank=True,
                                 help_text="The blue clickable title on Google. Aim for under 60 characters.")
    seo_description = models.CharField("Google description", max_length=300, blank=True,
                                       help_text="The grey text under the title on Google. Aim for under 160 characters.")
    h1 = models.CharField("Page heading (H1)", max_length=150, blank=True,
                          help_text="The big heading at the top of the page.")
    intro = models.CharField("Intro line", max_length=300, blank=True, help_text="Short line under the heading.")
    about = models.TextField("About text", blank=True,
                             help_text="Longer text near the bottom of the page. Separate paragraphs with a blank line.")

    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedQuerySet.as_manager()

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "Brand page"
        verbose_name_plural = "Brand pages"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self._state.adding and not self.position:
            last = Brand.objects.aggregate(m=models.Max("position"))["m"] or 0
            self.position = last + 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ProductsCannotBeDeleted("Brands can't be deleted. Untick 'Published' to hide this brand page instead.")

    @property
    def url_path(self):
        return f"/{self.slug}-vapes/"


class SiteSettings(models.Model):
    """One row only: how the homepage and the 'all brands' page appear on Google."""

    home_title = models.CharField("Homepage Google title", max_length=120, blank=True,
                                  help_text="Blank = 'Buy Vapes in Kilimani, Nairobi | 15-30 Min Fast Delivery'")
    home_description = models.CharField("Homepage Google description", max_length=300, blank=True)
    brands_title = models.CharField("All-brands page Google title", max_length=120, blank=True)
    brands_description = models.CharField("All-brands page Google description", max_length=300, blank=True)
    brands_h1 = models.CharField("All-brands page heading", max_length=150, blank=True)
    brands_intro = models.CharField("All-brands page intro", max_length=300, blank=True)

    objects = ProtectedQuerySet.as_manager()

    class Meta:
        verbose_name = "Site settings (homepage & brands page)"
        verbose_name_plural = "Site settings (homepage & brands page)"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1  # always the same single row
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ProductsCannotBeDeleted("Site settings can't be deleted.")

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Category(models.Model):
    """A category page that ranks on Google, e.g. "Disposable Vapes" -> /disposable-vapes-nairobi/.

    Which products it shows is chosen by the product "Category" values you tick. Everything about how the
    page looks on Google, and its picture, is editable. Leave a text field blank to use the automatic one.
    Categories can be edited but not deleted: untick `published` to hide the page.
    """

    position = models.PositiveIntegerField(default=0, db_index=True, editable=False)
    slug = models.SlugField(max_length=60, unique=True, editable=False)
    name = models.CharField("Category name", max_length=100,
                            help_text="What shoppers search for, e.g. Disposable Vapes")
    product_categories = models.JSONField("Products in this category", default=list, blank=True, editable=False)
    image = models.CharField("Picture", max_length=500, blank=True)
    image_alt = models.CharField("Picture description", max_length=150, blank=True,
                                 help_text="Describes the picture for Google Images, e.g. Disposable vapes in Nairobi. "
                                           "Blank = made automatically.")
    published = models.BooleanField(default=True, help_text="Untick to hide this category page (nothing is deleted).")
    seo_title = models.CharField("Google title", max_length=120, blank=True,
                                 help_text="The blue clickable title on Google. Aim for under 60 characters.")
    seo_description = models.CharField("Google description", max_length=300, blank=True,
                                       help_text="The grey text under the title on Google. Aim for under 160 characters.")
    h1 = models.CharField("Page heading (H1)", max_length=150, blank=True)
    intro = models.CharField("Intro line", max_length=300, blank=True)
    about = models.TextField("Text for the bottom of the page", blank=True,
                             help_text="Optional. Separate paragraphs with a blank line. Blank = written automatically.")
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProtectedQuerySet.as_manager()

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "Category"
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name
