# Reference only -- do not import this file directly.
#
# When you set up a "Manual configuration" web app on PythonAnywhere, it
# gives you an editable WSGI file at a path like:
#   /var/www/yourusername_pythonanywhere_com_wsgi.py
#
# Replace its contents with something like this (adjusting the username and
# path to wherever you cloned/uploaded this project). See the "Deploy for
# free" section of README.md for the full walkthrough.

import os
import sys

# 1. Make the project importable.
project_home = "/home/yourusername/hr_payroll_system"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# 2. Set secrets here since PythonAnywhere's free tier UI may not expose an
#    environment-variables section. Pick real values, not these placeholders.
os.environ.setdefault("SECRET_KEY", "change-this-to-a-long-random-string")
os.environ.setdefault("DEFAULT_ADMIN_USER", "admin")
os.environ.setdefault("DEFAULT_ADMIN_PASSWORD", "change-this-strong-password")
# Leave DATABASE_URL unset to use the bundled SQLite file at
# hr_payroll_system/instance/hr_payroll.db, which persists on PythonAnywhere's
# free-tier disk.

# 3. Import the Flask app object as `application` -- PythonAnywhere's WSGI
#    server looks for this exact name.
from app import app as application  # noqa: E402
