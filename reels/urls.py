from django.urls import path

from . import views

app_name = "reels"

urlpatterns = [
    path("", views.feed, name="feed"),
    path("api/track/", views.track_play, name="track"),
    path("api/download-track/", views.track_download, name="track_download"),
    path("reels/<int:reel_id>/download/", views.download_reel, name="download"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/export.csv", views.export_csv, name="export_csv"),
    path("manage/login/", views.manage_reels_login, name="manage_reels_login"),
    path("manage/reels/", views.manage_reels, name="manage_reels"),
    path("healthz", views.healthz, name="healthz"),
]
