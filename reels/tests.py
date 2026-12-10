import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import PlayEvent, Reel

import tempfile

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA, STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class ReelTests(TestCase):
    def setUp(self):
        cache.clear()
        self.reel = Reel.objects.create(
            title="Launch reel",
            caption="Hello",
            video=SimpleUploadedFile("a.mp4", b"\x00\x00", content_type="video/mp4"),
        )

    def post(self, payload, **extra):
        return self.client.post(reverse("reels:track"), data=json.dumps(payload), content_type="application/json", **extra)

    def test_feed_renders_with_logo_and_reel(self):
        r = self.client.get(reverse("reels:feed"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Launch reel")
        self.assertContains(r, "data:image/png;base64,")

    def test_inactive_reel_hidden(self):
        self.reel.is_active = False
        self.reel.save()
        self.assertNotContains(self.client.get(reverse("reels:feed")), "Launch reel")

    def test_track_with_location(self):
        r = self.post({"reel_id": self.reel.pk, "lat": 28.5355, "lng": 77.391, "accuracy": 18.4})
        self.assertEqual(r.status_code, 200)
        ev = PlayEvent.objects.get()
        self.assertEqual(ev.status, "granted")
        self.assertIn("google.com/maps/search/?api=1&query=28.535500%2C77.391000", ev.maps_url)
        self.reel.refresh_from_db()
        self.assertEqual(self.reel.views_count, 1)

    def test_track_denied_has_no_coordinates(self):
        self.post({"reel_id": self.reel.pk, "status": "denied"})
        ev = PlayEvent.objects.get()
        self.assertEqual(ev.status, "denied")
        self.assertFalse(ev.has_location)
        self.assertEqual(ev.maps_url, "")

    def test_invalid_coordinates_rejected(self):
        for bad in ({"lat": 123, "lng": 10}, {"lat": "x", "lng": 1}, {"lat": 10}):
            r = self.post({"reel_id": self.reel.pk, **bad})
            self.assertEqual(r.status_code, 400, bad)
        self.assertEqual(PlayEvent.objects.count(), 0)

    def test_unknown_reel_and_bad_json(self):
        self.assertEqual(self.post({"reel_id": 9999}).status_code, 404)
        r = self.client.post(reverse("reels:track"), data="nope", content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_replay_within_a_minute_counts_once(self):
        self.post({"reel_id": self.reel.pk, "status": "skipped"})
        self.post({"reel_id": self.reel.pk, "status": "skipped"})
        self.assertEqual(PlayEvent.objects.count(), 1)

    def test_csrf_enforced(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        r = c.post(reverse("reels:track"), data="{}", content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_dashboard_requires_staff(self):
        r = self.client.get(reverse("reels:dashboard"))
        self.assertEqual(r.status_code, 302)
        User = get_user_model()
        User.objects.create_user("boss", password="pw12345!x", is_staff=True)
        self.client.login(username="boss", password="pw12345!x")
        PlayEvent.objects.create(reel=self.reel, status="granted", latitude=28.5, longitude=77.3, accuracy_m=10)
        r = self.client.get(reverse("reels:dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Open in Maps")
        self.assertContains(r, "output=embed")

    def test_csv_export_and_formula_guard(self):
        User = get_user_model()
        User.objects.create_user("boss", password="pw12345!x", is_staff=True)
        self.client.login(username="boss", password="pw12345!x")
        self.reel.title = "=HYPERLINK(1)"
        self.reel.save()
        PlayEvent.objects.create(reel=self.reel, status="granted", latitude=1.5, longitude=2.5)
        r = self.client.get(reverse("reels:export_csv"))
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn("'=HYPERLINK(1)", body)
        self.assertIn("google.com/maps", body)

    def test_healthz(self):
        self.assertEqual(self.client.get(reverse("reels:healthz")).content, b"ok")
