from django.contrib import admin
from django.utils.html import format_html

from .models import DownloadEvent, PlayEvent, Reel

admin.site.site_header = "NWX Reels Admin"
admin.site.site_title = "NWX Reels"
admin.site.index_title = "Manage reels & viewer locations"


@admin.register(Reel)
class ReelAdmin(admin.ModelAdmin):
    list_display = ("title", "is_active", "views_count", "downloads_count", "created_at")
    list_filter = ("is_active",)
    search_fields = ("title", "caption")
    readonly_fields = ("views_count", "downloads_count", "created_at")
    fieldsets = (
        ("Reel", {"fields": ("title", "caption", "video", "is_active")}),
        ("Activity", {"fields": ("views_count", "downloads_count", "created_at")}),
    )


@admin.register(PlayEvent)
class PlayEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "reel", "status", "coords", "accuracy_m", "maps_link", "ip_address")
    list_filter = ("status", "reel")
    date_hierarchy = "created_at"
    search_fields = ("ip_address", "reel__title")
    list_select_related = ("reel",)

    @admin.display(description="Google Maps")
    def maps_link(self, obj):
        if not obj.has_location:
            return "-"
        return format_html('<a href="{}" target="_blank" rel="noopener">Open in Maps</a>', obj.maps_url)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(DownloadEvent)
class DownloadEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "reel", "status", "download_coords", "accuracy_m", "download_maps", "ip_address")
    list_filter = ("status", "reel")
    date_hierarchy = "created_at"
    search_fields = ("ip_address", "reel__title")
    list_select_related = ("reel",)

    @admin.display(description="Coordinates")
    def download_coords(self, obj):
        return obj.coords or "-"

    @admin.display(description="Google Maps")
    def download_maps(self, obj):
        if not obj.has_location:
            return "-"
        return format_html('<a href="{}" target="_blank" rel="noopener">Open in Maps</a>', obj.maps_url)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
