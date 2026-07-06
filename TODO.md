# TODO

## Next Update

- Add an in-app ZIP cache health check for `books_folder`.
- Reuse the logic from `scripts/check_zip_cache.py` to detect corrupt cached ZIP files before users hit `/jm`.
- Decide whether startup should only warn or also auto-delete invalid ZIP caches.
- Add an admin-only command or REST endpoint to trigger cache health checks on demand.
