#!/usr/bin/env bash
# One command: sets everything up the first time, then runs the site.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
python manage.py makemigrations shop --noinput
python manage.py migrate --noinput
python manage.py import_products || true
# first time only: create the admin login
if ! python manage.py shell -c "import sys; from django.contrib.auth import get_user_model as g; sys.exit(0 if g().objects.filter(is_superuser=True).exists() else 1)"; then
  echo ""; echo "Create your admin login (username + password):"
  python manage.py createsuperuser
fi
echo ""
echo "Website : http://127.0.0.1:8000/"
echo "ADMIN   : http://127.0.0.1:8000/admin/"
echo ""
python manage.py runserver
