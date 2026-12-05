#!/bin/sh
set -eu
python manage.py demo_setup
exec python manage.py runserver 0.0.0.0:8000 --noreload
