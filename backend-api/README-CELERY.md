Celery worker and Redis (dev)

1) Start Redis (we provide a redis service in `docker-compose.dev.yml`):

```bash
docker compose -f docker-compose.dev.yml up -d redis
```

2) Export broker URL and start worker:

```bash
export CELERY_BROKER_URL=redis://127.0.0.1:6379/0
export CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/0
celery -A app.celery_app.celery_app worker --loglevel=info
```

3) Periodic tasks: use `celery beat` or a Kubernetes CronJob for scheduled jobs.

## Scheduled tasks

Neither is registered in a beat schedule here on purpose: the schedule belongs to
the deployment (`celery beat` or a Kubernetes CronJob), so it is not duplicated in
application code.

| Task | Suggested cadence | Why it exists |
|---|---|---|
| `placements.expire_finished` | every 15 min | Drops a finished featured-slot campaign out of the carousel. Reads are defended anyway (`list_deals` filters on live placements), so a missed run only leaves `Deal.is_featured` briefly stale. |
| `sale_events.report_quarantine` | daily | Logs a warning while migration `0014_sale_events` still has declared sales it could not attach to a venue. Those are real amounts belonging to nobody we can name and are excluded from every revenue figure — the count has to stay visible until it is zero. Resolve via `GET /api/admin/sale-events/quarantined`. |
| `auth.erase_outbox` | every 10 minutes (built in: `beat_schedule` in `app/celery_app.py`; start the worker with `-B -s /tmp/celerybeat-schedule`; `AUTH_ERASE_OUTBOX_SECONDS` changes it) | Retries telling the auth service about people fidelia erased while it was unreachable (`app/services/auth_erase.py`): the number is kept sealed until auth answers, blanked at once when done, and given up (logged `auth erase GIVEN UP`, erase her by hand) after `AUTH_ERASE_MAX_DAYS` (default 30). Only needed with SSO on. |
| `maintenance.purge_expired` | daily | Deletes app error reports older than `CLIENT_EVENTS_RETENTION_DAYS` (default 90) and usage events older than `USAGE_EVENTS_RETENTION_DAYS` (default 400), so stacks are kept only while useful. See `app/services/purge.py`. |

Run one by hand:

```bash
celery -A app.celery_app.celery_app call sale_events.report_quarantine
```
