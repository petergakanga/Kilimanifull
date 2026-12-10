@echo off
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -q -r requirements.txt
python manage.py makemigrations shop --noinput
python manage.py migrate --noinput
python manage.py import_products
python manage.py shell -c "import sys; from django.contrib.auth import get_user_model as g; sys.exit(0 if g().objects.filter(is_superuser=True).exists() else 1)"
if errorlevel 1 (
  echo.
  echo Create your admin login - username and password:
  python manage.py createsuperuser
)
echo.
echo Website: http://127.0.0.1:8000/
echo ADMIN:   http://127.0.0.1:8000/admin/
echo.
python manage.py runserver
