#!/usr/bin/env bash
# =============================================================
# MessMate — Cloud Build Script
# =============================================================
# Used by Render / Railway / similar platforms as the build step.
# Set this as your Build Command in the cloud dashboard.
# =============================================================

set -o errexit  # Exit on error

pip install -r requirements.txt

# Collect static files (WhiteNoise will serve them)
python manage.py collectstatic --no-input

# Apply database migrations
python manage.py migrate
