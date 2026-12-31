#!/usr/bin/env bash
# Run on every deploy. Set DJANGO_SETTINGS_MODULE=config.settings.prod first.
set -euo pipefail
pip install -r requirements.txt
python scripts/tailwind.py
python manage.py collectstatic --noinput
python manage.py migrate --noinput
