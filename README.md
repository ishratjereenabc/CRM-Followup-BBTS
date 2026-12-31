# CRM Follow-up Management

Internal Django app for recording client follow-up calls and routing them through departments.

## Local setup
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    copy .env.example .env                # then edit it (macOS/Linux: cp)
    python scripts/tailwind.py            # add --watch while editing templates
    python manage.py migrate
    python manage.py createsuperuser      # the first Prime Admin
    python manage.py runserver
    python -m pytest

## Environment variables (.env)
| Name | Purpose |
|---|---|
| `SECRET_KEY` | Long random string. Never reuse across environments. |
| `DATABASE_URL` | Neon string, or `sqlite:///db.sqlite3` for a quick local trial. |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Your domain, e.g. `crm.example.com` and `https://crm.example.com`. |
| `SITE_URL` | Base address used in email links. |
| `EMAIL_URL` | `smtp+tls://user:password@host:587` (production only; development prints emails to the terminal). |
| `DEFAULT_FROM_EMAIL`, `SENTRY_DSN`, `ADMIN_URL` | Optional. Changing `ADMIN_URL` hides the admin from casual scanning. |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Profile pictures on S3-compatible storage. If unset, files stay on the server disk and are lost on redeploy. |

## Deploying
Set `DJANGO_SETTINGS_MODULE=config.settings.prod` and the variables above on the host, then run `./build.sh` on each deploy. Start with `gunicorn config.wsgi -c gunicorn.conf.py` (the `Procfile` does this). Static files are served by WhiteNoise. Point the host's health check at `/healthz/`. Run `python manage.py check --deploy` after changing settings. The GitHub Action in `.github/workflows/ci.yml` runs the tests and that check on every push.

## Scheduled reminders
Run once a day, early morning:

    python manage.py send_monitoring_reminders

Use cron (`0 7 * * * cd /app && .venv/bin/python manage.py send_monitoring_reminders`), your host's scheduler, or Windows Task Scheduler. It is safe to run more than once a day.

## Backups
Neon's free tier keeps only a short restore window, so keep your own copies. `scripts/backup.sh` writes a compressed `pg_dump` and deletes dumps older than 14 days. Schedule it nightly with `BACKUP_DATABASE_URL` set to Neon's **direct** (non-pooled) connection string, then copy the file to storage outside your host (another cloud bucket, for example). Test a restore once with `pg_restore --no-owner -d <empty-db> <file>`. Profile pictures live in your bucket, so back that up too.

## Roles
Prime Admin (created with `createsuperuser`), Dept Admin, CRM Employee and Dept Employee. Everyone else registers, completes a profile and waits in **Registrations** for approval. Departments, zones and client types are edited under **Lists**.

## Deploying on Vercel
1. Run `python scripts/tailwind.py` and commit `static/css/app.css` whenever templates change (Vercel does not build the CSS).
2. Push to GitHub, then import the repository in Vercel. It detects Django from `manage.py`.
3. Set these environment variables before the first deploy: `DJANGO_SETTINGS_MODULE=config.settings.prod`, `SECRET_KEY`, `DATABASE_URL` (Neon **pooled** string), `ALLOWED_HOSTS=.vercel.app`, `CSRF_TRUSTED_ORIGINS=https://*.vercel.app`, `SITE_URL`, `EMAIL_URL` (use `smtp+tls://`; URL-encode `@` in usernames as `%40`), `DEFAULT_FROM_EMAIL`, `CRON_SECRET`. Optional: the `AWS_*` bucket settings for profile photos.
4. Vercel does not run migrations. After any change to a `migrations` folder, run `python manage.py migrate` from your computer with the Neon **direct** string in `.env`.
5. `vercel.json` calls `/cron/reminders/` daily at 01:00 UTC (07:00 in Bangladesh). The endpoint is closed unless the request carries `CRON_SECRET`.
6. The `Backup` GitHub Action dumps the database; add a `BACKUP_DATABASE_URL` repository secret (Neon direct string).
