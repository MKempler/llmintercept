# Deployment and database migration

These are deployment notes from the code configuration. Live hosting, container builds, and PostgreSQL migration were not exercised during the local review.

## Gateway

The gateway image is defined by `Dockerfile.gateway`. It uses Python 3.11, installs `requirements.txt`, downloads `en_core_web_sm`, and starts Uvicorn on port 8000.

```bash
docker build -f Dockerfile.gateway -t llmintercept-gateway .
docker run --rm -p 8000:8000 \
  -e DEMO_MODE=true \
  -e DATABASE_URL=sqlite+aiosqlite:///./firewall.db \
  llmintercept-gateway
```

For a platform that supplies a `PORT` variable, use the included `Procfile` command:

```bash
uvicorn gateway.server:app --host 0.0.0.0 --port "$PORT"
```

Set `DEMO_MODE=false` and provide provider credentials only when intentionally enabling live forwarding. Review the authentication and streaming limitations in the README before exposing the service.

## Dashboard

The dashboard is a Vite/React application. `VITE_API_URL` must point to the gateway and is embedded at build time.

```bash
cd dashboard
VITE_API_URL=https://your-gateway.example npm ci
VITE_API_URL=https://your-gateway.example npm run build
```

Serve `dashboard/dist/` with a static host. The included `vercel.json` rewrites application routes to `index.html`. The production build was run locally; deployment to Vercel was not tested.

`docker-compose.yml` starts the gateway and dashboard for local evaluation. It defaults to demo mode and stores SQLite data under the gateway container's mounted `data` directory.

## PostgreSQL

Set a standard SQLAlchemy PostgreSQL URL before starting the gateway:

```bash
export DATABASE_URL='postgresql://user:password@host:5432/database'
```

The application calls `create_all` at startup, so empty databases receive the current tables automatically. This is schema creation, not a versioned migration system.

On Railway, add a PostgreSQL service and set the gateway's `DATABASE_URL` to that service's connection URL, commonly with a reference such as `${{Postgres.DATABASE_URL}}`. Redeploy after changing the variable and check `/health` plus the service logs.

## Copy existing SQLite audit logs

Back up both databases first. Then run:

```bash
export DATABASE_URL='postgresql://user:password@host:5432/database'
venv/bin/python migrate_to_postgres.py --sqlite ./firewall.db
```

The script copies `audit_logs` rows and skips rows with an existing `request_id` and timestamp. It does not copy users, password-reset tokens, or policy-change history. Test it on a copy before using production data.

To return to SQLite, stop the gateway, set `DATABASE_URL=sqlite+aiosqlite:///./firewall.db`, and restart. Rows written only to PostgreSQL are not copied back.

## Checks after deployment

```bash
curl https://your-gateway.example/health
```

Then send a known test secret to `/v1/chat/completions` and verify HTTP 403. Use a non-production credential and confirm that no unexpected live provider call occurs. Check database writes with an authenticated dashboard session, since anonymous dashboard requests intentionally receive generated demo data.
