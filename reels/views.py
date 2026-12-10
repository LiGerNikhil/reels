import csv
import json
import math
import os
import time

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import DownloadEvent, PlayEvent, Reel

DEDUPE_SECONDS = 60
RATE_LIMIT_PER_MIN = 60


def client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    if fwd:
        return fwd.split(",")[0].strip()[:45] or None
    return request.META.get("REMOTE_ADDR") or None


def _num(value, lo, hi):
    """Return float within [lo, hi] or None if missing/invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or not (lo <= num <= hi):
        return None
    return num


@require_GET
def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


@ensure_csrf_cookie
@require_GET
def feed(request):
    reels = Reel.objects.filter(is_active=True)
    return render(request, "reels/feed.html", {"reels": reels})


@require_POST
def track_download(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"ok": False, "error": "bad_json"}, status=400)

    try:
        reel = Reel.objects.get(pk=int(data.get("reel_id")), is_active=True)
    except (TypeError, ValueError, Reel.DoesNotExist):
        return JsonResponse({"ok": False, "error": "reel_not_found"}, status=404)

    lat = _num(data.get("lat"), -90, 90)
    lng = _num(data.get("lng"), -180, 180)
    if (data.get("lat") is not None or data.get("lng") is not None) and (lat is None or lng is None):
        return JsonResponse({"ok": False, "error": "bad_coordinates"}, status=400)

    if lat is not None and lng is not None:
        status = DownloadEvent.Status.GRANTED
        accuracy = _num(data.get("accuracy"), 0, 1_000_000)
    else:
        lat = lng = accuracy = None
        status = data.get("status")
        if status not in {
            DownloadEvent.Status.DENIED,
            DownloadEvent.Status.UNAVAILABLE,
            DownloadEvent.Status.SKIPPED,
        }:
            status = DownloadEvent.Status.SKIPPED

    DownloadEvent.objects.create(
        reel=reel,
        status=status,
        latitude=lat,
        longitude=lng,
        accuracy_m=accuracy,
        ip_address=client_ip(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:300],
    )
    return JsonResponse({"ok": True, "status": status})


@require_GET
def download_reel(request, reel_id):
    reel = Reel.objects.filter(pk=reel_id, is_active=True).first()
    if not reel or not reel.video:
        raise Http404("Reel not found")
    Reel.objects.filter(pk=reel.pk).update(downloads_count=F("downloads_count") + 1)
    return FileResponse(reel.video.open("rb"), as_attachment=True, filename=os.path.basename(reel.video.name))


@require_POST
def track_play(request):
    """Called by the browser when a reel starts playing."""
    ip = client_ip(request)

    # Simple per-IP rate limit
    key = f"rl:{ip}"
    count = cache.get(key, 0)
    if count >= RATE_LIMIT_PER_MIN:
        return JsonResponse({"ok": False, "error": "rate_limited"}, status=429)
    cache.set(key, count + 1, 60)

    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "bad_json"}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"ok": False, "error": "bad_json"}, status=400)

    try:
        reel = Reel.objects.get(pk=int(data.get("reel_id")), is_active=True)
    except (TypeError, ValueError, Reel.DoesNotExist):
        return JsonResponse({"ok": False, "error": "reel_not_found"}, status=404)

    lat = _num(data.get("lat"), -90, 90)
    lng = _num(data.get("lng"), -180, 180)
    if (data.get("lat") is not None or data.get("lng") is not None) and (lat is None or lng is None):
        return JsonResponse({"ok": False, "error": "bad_coordinates"}, status=400)

    if lat is not None and lng is not None:
        status = PlayEvent.Status.GRANTED
        accuracy = _num(data.get("accuracy"), 0, 1_000_000)
    else:
        lat = lng = accuracy = None
        status = data.get("status")
        if status not in {
            PlayEvent.Status.DENIED,
            PlayEvent.Status.UNAVAILABLE,
            PlayEvent.Status.SKIPPED,
        }:
            status = PlayEvent.Status.SKIPPED

    # Same visitor replaying the same reel within a minute counts once
    if not request.session.session_key:
        request.session.save()
    recent = request.session.get("recent_plays", {})
    now = time.time()
    recent = {k: v for k, v in recent.items() if now - v < DEDUPE_SECONDS}
    if str(reel.pk) in recent:
        return JsonResponse({"ok": True, "duplicate": True})
    recent[str(reel.pk)] = now
    request.session["recent_plays"] = recent

    PlayEvent.objects.create(
        reel=reel,
        status=status,
        latitude=lat,
        longitude=lng,
        accuracy_m=accuracy,
        ip_address=ip,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:300],
    )
    Reel.objects.filter(pk=reel.pk).update(views_count=F("views_count") + 1)
    return JsonResponse({"ok": True, "status": status})


def _filtered_events(request):
    event_type = request.GET.get("event", "visit")
    model = DownloadEvent if event_type == "download" else PlayEvent
    qs = model.objects.select_related("reel")
    reel_id = request.GET.get("reel", "")
    status = request.GET.get("status", "")
    if reel_id.isdigit():
        qs = qs.filter(reel_id=int(reel_id))
    if status in model.Status.values:
        qs = qs.filter(status=status)
    return qs, reel_id, status, event_type


def manage_reels_login(request):
    return redirect("/admin/login/?next=/manage/reels/")


@staff_member_required
def manage_reels(request):
    if request.method == "POST":
        action = request.POST.get("action")

        if action == "upload":
            reel = Reel(
                title=request.POST.get("title", "").strip(),
                caption=request.POST.get("caption", "").strip(),
                is_active=request.POST.get("is_active") == "on",
                video=request.FILES.get("video"),
            )
            try:
                reel.full_clean()
                reel.save()
                messages.success(request, f'Reel "{reel.title}" uploaded successfully.')
            except ValidationError as exc:
                for error in exc.message_dict.values():
                    messages.error(request, " ".join(error))
            except Exception:
                messages.error(request, "The reel could not be uploaded. Check the file and try again.")
            return redirect("reels:manage_reels")

        reel_id = request.POST.get("reel_id")
        reel = Reel.objects.filter(pk=reel_id).first() if reel_id else None
        if reel and action == "toggle":
            reel.is_active = not reel.is_active
            reel.save(update_fields=["is_active"])
            messages.success(request, f'Reel "{reel.title}" is now {"live" if reel.is_active else "hidden"}.')
        elif reel and action == "delete":
            reel_title = reel.title
            if reel.video:
                reel.video.delete(save=False)
            reel.delete()
            messages.success(request, f'Reel "{reel_title}" deleted.')
        return redirect("reels:manage_reels")

    reels = Reel.objects.all()
    return render(request, "reels/manage.html", {
        "reels": reels,
        "stats": {
            "all": reels.count(),
            "live": reels.filter(is_active=True).count(),
            "views": sum(reel.views_count for reel in reels),
            "downloads": sum(reel.downloads_count for reel in reels),
        },
    })


@staff_member_required
def dashboard(request):
    qs, reel_id, status, event_type = _filtered_events(request)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    visit_events = PlayEvent.objects.all()
    download_events = DownloadEvent.objects.all()
    stats = {
        "total": qs.count(),
        "located": qs.filter(status="granted").count(),
        "today": qs.filter(created_at__date=timezone.localdate()).count(),
        "reels": Reel.objects.filter(is_active=True).count(),
        "visits": visit_events.count(),
        "visits_today": visit_events.filter(created_at__date=timezone.localdate()).count(),
        "downloads": download_events.count(),
        "downloads_today": download_events.filter(created_at__date=timezone.localdate()).count(),
        "located_visits": visit_events.filter(status=PlayEvent.Status.GRANTED).count(),
        "located_downloads": download_events.filter(status=DownloadEvent.Status.GRANTED).count(),
    }
    query = request.GET.copy()
    query.pop("page", None)
    return render(
        request,
        "reels/dashboard.html",
        {
            "page": page,
            "stats": stats,
            "reel_options": Reel.objects.all(),
            "status_options": PlayEvent.Status.choices,
            "sel_reel": reel_id,
            "sel_status": status,
            "qs": query.urlencode(),
            "event_type": event_type,
        },
    )


def _csv_safe(value):
    """Neutralise spreadsheet formula injection in exported text."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@staff_member_required
def export_csv(request):
    qs, _, _, event_type = _filtered_events(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="nwx-reel-{event_type}s.csv"'
    writer = csv.writer(response)
    writer.writerow(["Time", "Activity", "Reel", "Status", "Latitude", "Longitude", "Accuracy (m)", "Google Maps", "IP", "Device"])
    for ev in qs.iterator():
        writer.writerow(
            [
                timezone.localtime(ev.created_at).strftime("%Y-%m-%d %H:%M:%S"),
                event_type,
                _csv_safe(ev.reel.title),
                ev.get_status_display(),
                ev.latitude if ev.has_location else "",
                ev.longitude if ev.has_location else "",
                round(ev.accuracy_m) if ev.accuracy_m is not None else "",
                ev.maps_url,
                ev.ip_address or "",
                _csv_safe(ev.user_agent),
            ]
        )
    return response
