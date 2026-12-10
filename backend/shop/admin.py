import json

from django import forms
from django.conf import settings
from django.utils.html import format_html_join
from django.utils.safestring import mark_safe
from django.contrib import admin, messages
from django.utils.html import format_html

from . import services
from .models import Brand, Category, Product, Review, SiteSettings


def _rebuild_with_messages(request):
    try:
        n_products, n_reviews, summary = services.rebuild_site()
    except Exception as exc:  # RebuildError, file permissions, missing source folder, ...
        messages.error(request, f"Website rebuild failed: {exc}")
    else:
        messages.success(
            request,
            f"Website rebuilt from {n_products} products and {n_reviews} reviews. {summary}".strip(),
        )


class NoDeleteMixin:
    """Hides every delete button/action in the admin."""

    def has_delete_permission(self, request, obj=None):
        return False


class RebuildMixin:
    actions = ["rebuild_website"]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if settings.AUTO_REBUILD_ON_SAVE:
            _rebuild_with_messages(request)

    @admin.action(description="Rebuild website now (applies all changes)")
    def rebuild_website(self, request, queryset):
        _rebuild_with_messages(request)


def _full_url(path):
    return settings.SITE_BASE_URL + path


def _product_url(sku):
    """Real page address of a product, from source/slug_map.json (falls back to a generic path)."""
    try:
        with open(settings.SITE_SOURCE_DIR / "slug_map.json", encoding="utf-8") as f:
            slug = json.load(f).get(sku)
    except (OSError, ValueError):
        slug = None
    return _full_url(f"/products/{slug}" if slug else "/products/")


def _length_badge(text, limit):
    ok = len(text) <= limit
    return format_html('<span style="color:{};font-size:11px"> {}/{} characters{}</span>',
                       "#188038" if ok else "#c5221f", len(text), limit,
                       "" if ok else " (Google may cut the end off)")


def google_preview(title, url, description, auto_title=False, auto_description=False):
    """Draws roughly how the search result will look on Google."""
    return format_html(
        '<div style="max-width:600px;font-family:Arial,sans-serif;background:#fff;border:1px solid #dfe1e5;'
        'border-radius:8px;padding:14px 16px">'
        '<div style="font-size:12px;color:#202124">{}</div>'
        '<div style="font-size:20px;line-height:1.3;color:#1a0dab;margin:2px 0">{}</div>'
        '<div style="font-size:14px;line-height:1.58;color:#4d5156">{}</div></div>'
        '<div style="margin-top:6px">Title{} &nbsp; Description{}</div>'
        '<div style="color:#999;font-size:11px;margin-top:4px">Preview of the saved version. '
        'Google decides the final look and may choose its own text.</div>',
        url, title, description,
        _length_badge(title, 60), _length_badge(description, 160),
    )


def _thumb(value):
    value = (value or "").strip()
    if not value:
        return "No picture set: the first product photo will be used."
    src = value if value.startswith(("http://", "https://")) else f"{settings.SITE_BASE_URL}/{value.lstrip('/')}"
    return format_html('<img src="{}" alt="" style="max-height:140px;max-width:220px;border:1px solid #ddd;'
                       'background:#fff;padding:4px">', src)


def _save_image(upload, name, current_url=""):
    """Save an uploaded photo into site/images/products/ (as .webp when Pillow is available)
    and return the address the website uses for it."""
    from django.utils.text import slugify

    folder = settings.SITE_DIR / "images" / "products"
    folder.mkdir(parents=True, exist_ok=True)
    base = slugify(name)[:70].strip("-") or "image"
    try:
        from PIL import Image, ImageOps

        img = ImageOps.exif_transpose(Image.open(upload))
        img.thumbnail((1000, 1000))
        has_alpha = img.mode in ("RGBA", "LA", "P")
        img = img.convert("RGBA" if has_alpha else "RGB")
        ext, save_kwargs, write = "webp", {"quality": 82, "method": 6}, lambda path: img.save(path, "WEBP", **save_kwargs)
    except Exception:  # Pillow missing or unreadable: keep the original file as it is
        upload.seek(0)
        ext = (upload.name.rsplit(".", 1)[-1] if "." in upload.name else "jpg").lower()

        def write(path):
            with open(path, "wb") as out:
                for chunk in upload.chunks():
                    out.write(chunk)

    name, n = f"{base}.{ext}", 2
    own = (current_url or "").rsplit("/", 1)[-1]
    while (folder / name).exists() and name != own:
        name, n = f"{base}-{n}.{ext}", n + 1
    write(folder / name)
    return f"{settings.SITE_BASE_URL}/images/products/{name}"


def _product_thumb(value):
    value = (value or "").strip()
    if not value:
        return "No image yet. Upload one above."
    if value.startswith(settings.SITE_BASE_URL):
        src = value[len(settings.SITE_BASE_URL):]  # served by Django itself, so it shows before going live
    elif value.startswith(("http://", "https://", "/")):
        src = value
    else:
        src = "/" + value
    return format_html('<img src="{}" alt="" style="max-height:160px;max-width:240px;border:1px solid #ddd;'
                       'background:#fff;padding:4px">', src)


class DatalistInput(forms.TextInput):
    """One box: click it to choose from your existing list, or just type a new one."""

    def __init__(self, choices=(), attrs=None):
        super().__init__(attrs)
        self.choices = list(choices)

    def render(self, name, value, attrs=None, renderer=None):
        attrs = dict(attrs or {})
        list_id = f"{attrs.get('id', name)}_list"
        attrs.update({"list": list_id, "autocomplete": "off", "class": "vTextField",
                      "placeholder": "Click to choose, or type a new one"})
        box = super().render(name, value, attrs, renderer)
        options = format_html_join("", '<option value="{}">', ((c,) for c in self.choices))
        return mark_safe(box + format_html('<datalist id="{}">{}</datalist>', list_id, options))


def _match(value, options):
    """Reuse the spelling you already have (voom -> Voom) so lists never get duplicates."""
    value = (value or "").strip()
    return {o.lower(): o for o in options}.get(value.lower(), value)


class ProductAdminForm(forms.ModelForm):
    """Short form. Everything for Google (title, description, address, page text) is automatic."""

    in_stock = forms.BooleanField(label="In stock", required=False, initial=True)
    details_text = forms.CharField(
        label="Product details", required=False, widget=forms.Textarea(attrs={"rows": 6}),
        help_text="One point per line. Each line becomes a bullet on the product page. "
                  "Leave empty and the website makes the bullets from the details you entered.")
    more_flavours = forms.CharField(
        label="Other flavours", required=False, widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Only if this one listing has several flavours: one per line.")
    image_file = forms.FileField(
        label="Image", required=False,
        help_text="Choose a photo from your computer (JPG, PNG or WebP). That's all - it is saved and used automatically.")

    class Meta:
        model = Product
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._lists = {"brand": services.brand_choices(), "category": services.category_choices(),
                       "flavor": services.flavour_choices()}
        for name, options in self._lists.items():
            current = (getattr(self.instance, name, "") or "").strip() if self.instance.pk else ""
            if current and current not in options:
                options.append(current)
            self.fields[name].widget = DatalistInput(options)
        self.fields["brand"].label = "Brand"
        self.fields["flavor"].label = "Flavour"
        if self.instance.pk:
            self.initial["in_stock"] = "out of stock" not in (self.instance.notes or "").lower()
            self.initial["more_flavours"] = "\n".join(self.instance.flavor_options or [])
            self.initial["details_text"] = "\n".join(self.instance.details or [])

    def _clean_choice(self, name):
        return _match(self.cleaned_data.get(name), self._lists[name])

    def clean_brand(self):
        return self._clean_choice("brand")

    def clean_category(self):
        return self._clean_choice("category")

    def clean_flavor(self):
        return self._clean_choice("flavor")

    def clean_image_file(self):
        f = self.cleaned_data.get("image_file")
        if f:
            if not f.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
                raise forms.ValidationError("Please choose a JPG, PNG or WebP picture.")
            if f.size > 15 * 1024 * 1024:
                raise forms.ValidationError("That picture is over 15 MB. Please choose a smaller one.")
        return f


@admin.register(Product)
class ProductAdmin(NoDeleteMixin, RebuildMixin, admin.ModelAdmin):
    form = ProductAdminForm
    list_display = ("name", "brand", "price", "category", "published", "in_stock", "updated_at")
    list_editable = ("price", "published")
    list_filter = ("published", "brand", "category")
    search_fields = ("name", "brand", "flavor")
    ordering = ("position", "id")
    list_per_page = 50
    actions = ["publish_selected", "unpublish_selected", "rebuild_website"]
    readonly_fields = ("created_at", "updated_at", "google_preview", "image_preview")
    fieldsets = (
        (None, {"fields": ("name", "brand", "category", "flavor", "price", "original_price",
                           "details_text", "image_file", "image_preview", "in_stock", "published")}),
        ("More details (optional)", {
            "classes": ("collapse",),
            "fields": ("puff_count", "nicotine", "battery", "e_liquid_capacity", "charging", "more_flavours"),
            "description": "Not needed to publish. Anything you fill in is added to the product page automatically.",
        }),
        ("Advanced: your own Google text (optional)", {
            "classes": ("collapse",),
            "fields": ("google_preview", "seo_title", "seo_description"),
            "description": "Not needed. The website writes the Google title, description and page address by itself "
                           "from the name, brand, flavour and price.",
        }),
    )

    @admin.display(description="Current image")
    def image_preview(self, obj):
        return _product_thumb(obj.image_url if obj else "")

    def save_model(self, request, obj, form, change):
        import re

        upload = form.cleaned_data.get("image_file")
        if upload:
            obj.image_url = _save_image(upload, obj.name, obj.image_url)
        # In stock tick box <-> the "Out of Stock" note the website already understands
        notes = re.sub(r"\s*out of stock\s*[-:.]?\s*", " ", obj.notes or "", flags=re.I).strip()
        if not form.cleaned_data.get("in_stock", True):
            notes = ("Out of Stock. " + notes).strip()
        obj.notes = notes
        # bullet points: one per line (a leading "-", "*" or bullet is ignored)
        obj.details = [l.strip().lstrip("-*\u2022 ").strip() for l in (form.cleaned_data.get("details_text") or "").splitlines()
                       if l.strip().lstrip("-*\u2022 ").strip()]
        # several flavours in one listing
        extra = [f.strip() for f in (form.cleaned_data.get("more_flavours") or "").splitlines() if f.strip()]
        if "more_flavours" in form.changed_data or not change:
            obj.flavor_options = extra
            if extra and not obj.flavor:
                obj.flavor = f"All Flavours ({len(extra)} options)"
        # discount shown on the card is worked out from the two prices
        if obj.price and obj.original_price and obj.original_price > obj.price:
            obj.discount = f"{round((1 - obj.price / obj.original_price) * 100)}%"
        elif not obj.original_price:
            obj.discount = ""
        super().save_model(request, obj, form, change)

    @admin.display(boolean=True, description="In stock")
    def in_stock(self, obj):
        return "out of stock" not in (obj.notes or "").lower()

    @admin.display(description="Google preview")
    def google_preview(self, obj):
        if not obj or not obj.pk:
            return "Save the product first to see a preview."
        if not (obj.seo_title or obj.seo_description):
            return "No custom Google text: the automatic title and description are used."
        return google_preview(obj.seo_title or obj.name, _product_url(obj.sku),
                              obj.seo_description or "(automatic description)")

    @admin.action(description="Show selected products on the website")
    def publish_selected(self, request, queryset):
        n = queryset.update(published=True)
        messages.success(request, f"{n} product(s) published. Use 'Rebuild website' to push it live.")

    @admin.action(description="Hide selected products from the website (data is kept)")
    def unpublish_selected(self, request, queryset):
        n = queryset.update(published=False)
        messages.success(request, f"{n} product(s) hidden. Use 'Rebuild website' to push it live.")


class BrandAdminForm(forms.ModelForm):
    """Short form: name, picture, which products. Google text and page text are automatic."""

    product_brands = forms.MultipleChoiceField(
        label="Products in this brand", required=False, widget=forms.CheckboxSelectMultiple,
        help_text="Tick the product lines that belong on this brand page. Leave all unticked to use the brand name.")
    image_file = forms.FileField(
        label="Upload picture", required=False,
        help_text="Optional. Shown on the brand page and when the link is shared. Blank = first product photo.")

    class Meta:
        model = Brand
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        names = services.brand_choices()
        current = list(self.instance.product_brands or []) if self.instance and self.instance.pk else []
        names += [c for c in current if c not in names]
        self.fields["product_brands"].choices = [(n, n) for n in names]
        self.initial["product_brands"] = current

    def clean_product_brands(self):
        return list(self.cleaned_data.get("product_brands") or [])

    def clean_image_file(self):
        f = self.cleaned_data.get("image_file")
        if f and not f.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            raise forms.ValidationError("Please choose a JPG, PNG or WebP picture.")
        return f


def _brand_auto_text(brand):
    """The title/description the website writes by itself (same wording as the page generator)."""
    names = set(brand.product_brands or [brand.name])
    items = Product.objects.filter(published=True, brand__in=names)
    prices = [int(p.price) for p in items if p.price]
    frm = f" from KES {min(prices):,}" if prices else ""
    title = f"Buy {brand.name} Vapes in Nairobi | 15-30 Min Delivery"
    desc = (f"Shop {items.count()} {brand.name} vapes in Nairobi{frm}. "
            "Fast 15-30 min delivery, pay on delivery. Order via WhatsApp.")
    return title, desc[:160]


@admin.register(Brand)
class BrandAdmin(NoDeleteMixin, RebuildMixin, admin.ModelAdmin):
    """Categories = the pages that rank on Google (e.g. /lost-mary-vapes/)."""

    form = BrandAdminForm
    list_display = ("name", "page_address", "product_count", "has_own_google_text", "published", "updated_at")
    list_editable = ("published",)
    search_fields = ("name", "slug")
    ordering = ("position", "id")
    readonly_fields = ("google_preview", "picture_preview", "page_address", "updated_at")
    fieldsets = (
        (None, {"fields": ("name", "product_brands", "published")}),
        ("How it shows on Google", {
            "fields": ("google_preview", "seo_title", "seo_description"),
            "description": "Leave empty and the website writes a good title and description by itself (shown in the "
                           "preview). Type your own to change exactly what people read on Google. "
                           "Title: about 50-60 characters. Description: about 120-160.",
        }),
        ("Picture (also ranks in Google Images)", {
            "fields": ("image_file", "picture_preview", "image_alt"),
            "description": "This picture is on the category page, in the Google image list and when the link is "
                           "shared. Use a clear photo of the products. Describe it in a few words.",
        }),
        ("Advanced (optional)", {"classes": ("collapse",), "fields": ("image",)}),
    )

    @admin.display(boolean=True, description="Own Google text")
    def has_own_google_text(self, obj):
        return bool(obj.seo_title or obj.seo_description)

    @admin.display(description="Google preview")
    def google_preview(self, obj):
        if not obj or not obj.pk:
            return "Save the category first to see how it will look on Google."
        auto_title, auto_desc = _brand_auto_text(obj)
        url = f"{settings.SITE_BASE_URL}/{obj.slug}-vapes/"
        return google_preview(obj.seo_title or auto_title, url, obj.seo_description or auto_desc,
                              auto_title=not obj.seo_title, auto_description=not obj.seo_description)

    def get_readonly_fields(self, request, obj=None):
        return list(super().get_readonly_fields(request, obj))

    def save_model(self, request, obj, form, change):
        from django.utils.text import slugify

        if not obj.slug:  # automatic address: "Lost Mary" -> /lost-mary-vapes/
            base = slugify(obj.name).removesuffix("-vapes") or "brand"
            slug, n = base, 2
            while Brand.objects.filter(slug=slug).exclude(pk=obj.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            obj.slug = slug
        upload = form.cleaned_data.get("image_file")
        if upload:
            obj.image = _save_image(upload, f"{obj.name} vapes nairobi", obj.image)
        super().save_model(request, obj, form, change)

    @admin.display(description="Page address")
    def page_address(self, obj):
        return obj.url_path if obj and obj.pk else "-"

    @admin.display(description="Products")
    def product_count(self, obj):
        return Product.objects.filter(published=True, brand__in=(obj.product_brands or [obj.name])).count()

    @admin.display(boolean=True, description="Custom Google text")
    def custom_google_text(self, obj):
        return bool(obj.seo_title or obj.seo_description)

    @admin.display(description="Picture")
    def picture_preview(self, obj):
        return _product_thumb(obj.image) if obj and obj.pk else "Save first to see the picture."


class CategoryAdminForm(forms.ModelForm):
    product_categories = forms.MultipleChoiceField(
        label="Products in this category", required=False, widget=forms.CheckboxSelectMultiple,
        help_text="Tick the product categories whose products should be listed on this page.")
    image_file = forms.FileField(
        label="Upload picture", required=False,
        help_text="Optional. Blank = the first product photo is used.")

    class Meta:
        model = Category
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        names = services.category_choices()
        current = list(self.instance.product_categories or []) if self.instance and self.instance.pk else []
        names += [c for c in current if c not in names]
        self.fields["product_categories"].choices = [(n, n) for n in names]
        self.initial["product_categories"] = current

    def clean_product_categories(self):
        return list(self.cleaned_data.get("product_categories") or [])

    def clean_image_file(self):
        f = self.cleaned_data.get("image_file")
        if f and not f.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            raise forms.ValidationError("Please choose a JPG, PNG or WebP picture.")
        return f


def _category_url_name(slug):
    return slug if slug.endswith("nairobi") else f"{slug}-nairobi"


def _category_auto_text(cat):
    items = Product.objects.filter(published=True, category__in=(cat.product_categories or [cat.name]))
    prices = [int(p.price) for p in items if p.price]
    frm = f" from KES {min(prices):,}" if prices else ""
    title = f"Buy {cat.name} in Nairobi | 15-30 Min Delivery"
    desc = (f"Shop {items.count()} {cat.name.lower()} in Nairobi{frm}. "
            "Fast 15-30 min delivery, pay on delivery. Order via WhatsApp.")
    return title, desc[:160]


@admin.register(Category)
class CategoryAdmin(NoDeleteMixin, RebuildMixin, admin.ModelAdmin):
    """Category pages that rank on Google, e.g. Disposable Vapes."""

    form = CategoryAdminForm
    list_display = ("name", "page_address", "product_count", "has_own_google_text", "published", "updated_at")
    list_editable = ("published",)
    search_fields = ("name", "slug")
    ordering = ("position", "id")
    readonly_fields = ("google_preview", "picture_preview", "page_address", "updated_at")
    fieldsets = (
        (None, {"fields": ("name", "product_categories", "published")}),
        ("How it shows on Google", {
            "fields": ("google_preview", "seo_title", "seo_description"),
            "description": "Leave empty and the website writes a good title and description by itself (shown in the "
                           "preview). Type your own to change exactly what people read on Google. "
                           "Title: about 50-60 characters. Description: about 120-160.",
        }),
        ("Picture (also ranks in Google Images)", {
            "fields": ("image_file", "picture_preview", "image_alt"),
            "description": "Used on the category page, in the Google image list and when the link is shared.",
        }),
        ("Advanced (optional)", {"classes": ("collapse",), "fields": ("h1", "intro", "about", "image"),
                                 "description": "Not needed. The page heading, intro and text are written automatically."}),
    )

    @admin.display(boolean=True, description="Own Google text")
    def has_own_google_text(self, obj):
        return bool(obj.seo_title or obj.seo_description)

    @admin.display(description="Google preview")
    def google_preview(self, obj):
        if not obj or not obj.pk:
            return "Save the category first to see how it will look on Google."
        auto_title, auto_desc = _category_auto_text(obj)
        url = f"{settings.SITE_BASE_URL}/{_category_url_name(obj.slug)}/"
        return google_preview(obj.seo_title or auto_title, url, obj.seo_description or auto_desc,
                              auto_title=not obj.seo_title, auto_description=not obj.seo_description)

    @admin.display(description="Page address")
    def page_address(self, obj):
        return f"/{_category_url_name(obj.slug)}/" if obj.slug else "(created when you save)"

    @admin.display(description="Products")
    def product_count(self, obj):
        return Product.objects.filter(published=True, category__in=(obj.product_categories or [obj.name])).count()

    @admin.display(description="Current picture")
    def picture_preview(self, obj):
        return _product_thumb(obj.image) if obj and obj.pk else "Save first to see the picture."

    def save_model(self, request, obj, form, change):
        from django.utils.text import slugify

        if not obj.slug:  # "Disposable Vapes" -> disposable-vapes -> /disposable-vapes-nairobi/
            base = slugify(obj.name).removesuffix("-nairobi") or "category"
            slug, n = base, 2
            while Category.objects.filter(slug=slug).exclude(pk=obj.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            obj.slug = slug
        upload = form.cleaned_data.get("image_file")
        if upload:
            obj.image = _save_image(upload, f"{obj.name} nairobi", obj.image)
        super().save_model(request, obj, form, change)


@admin.register(SiteSettings)
class SiteSettingsAdmin(NoDeleteMixin, RebuildMixin, admin.ModelAdmin):
    readonly_fields = ("google_preview",)
    fieldsets = (
        ("Homepage on Google", {"fields": ("google_preview", "home_title", "home_description")}),
        ("'All brands' page on Google", {"fields": ("brands_title", "brands_description", "brands_h1", "brands_intro")}),
    )

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    @admin.display(description="Google preview")
    def google_preview(self, obj):
        title = (obj.home_title if obj else "") or "Buy Vapes in Kilimani, Nairobi | 15-30 Min Fast Delivery"
        desc = (obj.home_description if obj else "") or (
            "Buy vapes online in Kilimani, Nairobi with fast 15-30 min delivery. Pay on delivery. "
            "Shop Lost Mary, Elfbar, Solobar, Al Fakher & more - order via WhatsApp.")
        return google_preview(title, _full_url("/"), desc)


@admin.register(Review)
class ReviewAdmin(RebuildMixin, admin.ModelAdmin):
    list_display = ("product", "author", "rating", "short_text", "date", "source", "approved")
    list_filter = ("approved", "rating", "source")
    list_editable = ("approved",)
    search_fields = ("author", "text", "product__name")
    autocomplete_fields = ("product",)
    ordering = ("approved", "-date", "-id")  # waiting reviews first
    actions = ["approve_selected", "rebuild_website"]

    @admin.display(description="Review")
    def short_text(self, obj):
        return (obj.text[:80] + "...") if len(obj.text) > 80 else obj.text

    @admin.action(description="Approve selected reviews (show them on the website)")
    def approve_selected(self, request, queryset):
        n = queryset.update(approved=True)
        self.message_user(request, f"{n} review(s) approved. Use Rebuild website so they appear.", messages.SUCCESS)
        if settings.AUTO_REBUILD_ON_SAVE:
            _rebuild_with_messages(request)
