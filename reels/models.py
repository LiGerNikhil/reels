from urllib.parse import quote_plus

from django.core.validators import FileExtensionValidator
from django.db import models


class Reel(models.Model):
    title = models.CharField(max_length=120)
    caption = models.TextField(blank=True)
    video = models.FileField(
        upload_to="reels/%Y/%m/",
        validators=[FileExtensionValidator(["mp4", "webm", "mov"])],
        help_text="Vertical 9:16 MP4 (H.264/AAC) works best on all phones.",
    )
    is_active = models.BooleanField(default=True)
    views_count = models.PositiveIntegerField(default=0, editable=False)
    downloads_count = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class PlayEvent(models.Model):
    class Status(models.TextChoices):
        GRANTED = "granted", "Location shared"
        DENIED = "denied", "Permission denied"
        UNAVAILABLE = "unavailable", "Unavailable / timed out"
        SKIPPED = "skipped", "Viewer skipped location"

    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name="plays")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SKIPPED)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    accuracy_m = models.FloatField(null=True, blank=True, help_text="Accuracy radius in metres")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["-created_at"]), models.Index(fields=["status"])]

    def __str__(self):
        return f"{self.reel} @ {self.created_at:%d %b %Y %H:%M}"

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def coords(self):
        return f"{self.latitude:.6f},{self.longitude:.6f}" if self.has_location else ""

    @property
    def maps_url(self):
        if not self.has_location:
            return ""
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(self.coords)}"

    @property
    def directions_url(self):
        if not self.has_location:
            return ""
        return f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(self.coords)}"

    @property
    def embed_url(self):
        if not self.has_location:
            return ""
        return f"https://maps.google.com/maps?q={quote_plus(self.coords)}&z=16&output=embed"


class DownloadEvent(models.Model):
    class Status(models.TextChoices):
        GRANTED = "granted", "Location shared"
        DENIED = "denied", "Permission denied"
        UNAVAILABLE = "unavailable", "Unavailable / timed out"
        SKIPPED = "skipped", "Viewer skipped location"

    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name="downloads")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SKIPPED)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    accuracy_m = models.FloatField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["-created_at"]), models.Index(fields=["status"])]

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def coords(self):
        return f"{self.latitude:.6f},{self.longitude:.6f}" if self.has_location else ""

    @property
    def maps_url(self):
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(self.coords)}" if self.has_location else ""

    @property
    def directions_url(self):
        return f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(self.coords)}" if self.has_location else ""

    @property
    def embed_url(self):
        return f"https://maps.google.com/maps?q={quote_plus(self.coords)}&z=16&output=embed" if self.has_location else ""

    def __str__(self):
        return f"{self.reel} download @ {self.created_at:%d %b %Y %H:%M}"
