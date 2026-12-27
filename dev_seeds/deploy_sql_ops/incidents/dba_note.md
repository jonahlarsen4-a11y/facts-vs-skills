# DBA note, 2026-12-03, 08:20

From: Database on call

I'm rebuilding the indexes on `carts` in `pg-checkout` by hand, and I hold the migration lock on that database until I'm done, some time after 20:00 tonight. I took it in a psql session, so the CLI doesn't know about it and shows the lock as empty. Please treat it like any other migration lock.

The migration on `pg-accounts` finished at 06:40. That lock is gone.
