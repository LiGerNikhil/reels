# NWX Reels — reels.nwxglobalservices.com

Instagram-style reels page for **NWX Global Services** (Django 5, light sky-blue glassmorphism, mobile first).
When a viewer plays a reel, the browser asks (with consent) for their current location. Staff see each play with a
**Google Maps link**, directions link and an embedded map preview.

## Features
- Vertical reels feed, autoplay when in view, tap to pause, mute toggle, share, progress bar
- Consent screen before any location request (choice stored in the browser, changeable from the footer)
- On play: `lat / lng / accuracy` saved with IP + device; status recorded if denied / unavailable / skipped
- `/dashboard/` (staff only): stats, filters, Open in Maps, Directions, Preview map, CSV export
- Django admin to upload reels and browse plays
- Logo inlined as base64 (`reels/logo_b64.txt`), also used as favicon

## Local run
```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
export DJANGO_DEBUG=1                               # Windows: set DJANGO_DEBUG=1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Open http://127.0.0.1:8000/ , upload reels at `/admin/` -> Reels, see locations at `/dashboard/`.
Geolocation works on `localhost` and on HTTPS only.
(Safari needs HTTP range requests for video; `runserver` doesn't support them well, so test video in Chrome locally. nginx below handles it in production.)

## Tests
```bash
DJANGO_DEBUG=1 python manage.py test
```

## Production (Ubuntu + gunicorn + nginx)
```bash
cp .env.example .env     # set DJANGO_SECRET_KEY etc.
set -a; source .env; set +a
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.wsgi:application -b 127.0.0.1:8001 --workers 3
```
nginx (HTTPS via certbot; media is served by nginx so videos can seek on iPhone):
```nginx
server {
    server_name reels.nwxglobalservices.com;
    client_max_body_size 200M;

    location /media/ { alias /var/www/nwx-reels/media/; add_header Cache-Control "public, max-age=604800"; }
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    # listen 443 ssl ... (certbot adds this)
}
```
Set `DJANGO_MEDIA_ROOT=/var/www/nwx-reels/media` so uploads land where nginx serves them.
DNS: add an `A` record `reels` -> your server IP.

## Privacy note
Location is collected only after the viewer taps **Allow & watch** and the browser permission prompt is accepted.
Add a line about this in your privacy policy (India's DPDP Act expects notice + consent for personal data).
