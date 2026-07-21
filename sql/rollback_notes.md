# Version 4 migration rollback notes

The migration changes primary keys and adds project ownership. Do not attempt an automatic rollback after Version 4 has accepted multiple projects because that would collapse project-scoped identities back into a single `task_id` namespace.

Before applying the migration, create a full backup:

```bash
pg_dump -h localhost -U crd_app -d crd_dashboard -Fc > crd_dashboard_before_v4.dump
```

To return to Version 3.2 during the initial migration window, restore that backup into a fresh database rather than manually reversing the constraints:

```bash
createdb -h localhost -U postgres crd_dashboard_restore
pg_restore -h localhost -U postgres -d crd_dashboard_restore crd_dashboard_before_v4.dump
```
