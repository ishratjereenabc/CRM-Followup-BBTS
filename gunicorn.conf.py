import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", 3))
timeout = 60  # leaves room for the first request after Neon wakes up
accesslog = "-"
