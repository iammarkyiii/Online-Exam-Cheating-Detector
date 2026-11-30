"""Vercel entry point. Vercel looks for a Flask object called `app`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exam_app import create_app  # noqa: E402

app = create_app()
