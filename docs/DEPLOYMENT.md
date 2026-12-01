# ChurnBrief cloud demo

Vercel serves Next.js with Node.js 24. Render runs one Free web service for FastAPI
and one for Celery worker and Beat. The worker service receives a request when
FastAPI dispatches a scoring or preview job. Its health endpoint reports readiness
after Celery connects to Render Key Value. Neon stores
batches, predictions, campaigns and feedback in PostgreSQL.

The API and worker share a model bundle through a Render secret file. Use the same
current model version as the database and retain the bundle for every historical
batch you migrate. Use public benchmark data in the hosted demo and a small
synthetic CSV for the smoke test.

## Prepare an empty smoke-test database

1. Create a Neon Free project and copy its direct connection URL. Use PostgreSQL 16
   if available to match the local environment.
2. In a fresh PowerShell session, set `DATABASE_URL` to the Neon URL with
   `postgresql+psycopg://` as the scheme. Keep the TLS query parameters.
   Set `COOKIE_SECURE=true`, `DEMO_ANALYST_PASSWORD` and `DEMO_MANAGER_PASSWORD`.
   Use fresh passwords for the cloud accounts.
3. Run the existing setup tasks from the repository root against this empty database.
   Ensure `DATABASE_URL` points to the smoke-test database before running them.

   ```powershell
   python scripts/run.py migrate
   python scripts/run.py promote
   python scripts/run.py seed
   python scripts/render_model_bundle.py pack
   ```

## Connect Render and Vercel

1. Import the repository in Vercel and set **Root Directory** to `apps/web`.
   Use Node.js 24 and note the project's production URL from **Domains**.
2. Choose **New → Blueprint** in the Render Dashboard. Select the ChurnBrief
   repository and a branch containing `render.yaml`. Use the same Neon
   `DATABASE_URL` for both web services and the Vercel URL for `WEB_ORIGIN`.
3. In Render's `churnbrief-cloud` environment group, create a secret file named
   `churnbrief-models.b64`. Upload or paste the contents of
   `.pids/churnbrief-models.b64`, then deploy both services. Check the API's
   `/ready` and the jobs service's `/health`. The same environment group is
   linked to both services by the Blueprint.
4. Set `CHURNBRIEF_API_ORIGIN` in Vercel to the Render API URL and
   `NEXT_PUBLIC_API_URL` to `/`. Deploy and confirm the Vercel hostname exactly
   matches Render's `WEB_ORIGIN`. The app proxies `/api/v1/*` and `/ready`
   so browser cookies and the CSRF header use the Vercel origin.

## Test and migrate

1. Wait for the backend to become ready after a cold start. Sign in and upload a
   small public or synthetic Telco CSV. Check that the batch goes from queued to
   completed, scores and SHAP explanations open, and a manager can approve a
   test campaign. Verify the worker wakes on a job after Render spins it down.
2. For the existing dataset, use `pg_dump` to make a snapshot of the local database
   and `pg_restore` into a separate empty Neon database. Use the plain
   `postgresql://` URL for PostgreSQL CLI tools. Compare row counts and model
   versions before changing both Render services' `DATABASE_URL` to the restored
   database. The current local database can stay available during verification.
3. Repeat sign-in and the dashboard check against the restored database. Check a
   historical sample batch, its customer explanations and an existing campaign.

Each Render web service has a 512 MB limit. The workspace shares its free instance hours
across services. Idle services can take about a minute to wake. Reconciliation runs
while the jobs service is awake. PostgreSQL stores the job state so the worker can
recover queued and expired claims after restarting. Render Key Value may lose its
queue on restart.

[Render Blueprints](https://render.com/docs/infrastructure-as-code) ·
[Render Free limits](https://render.com/docs/free) · [Neon Free](https://neon.com/pricing)
