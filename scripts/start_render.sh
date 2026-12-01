#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
python="${UV_PROJECT_ENVIRONMENT:-$PWD/apps/api/.venv}/bin/python"
export PYTHONPATH="$PWD/apps/api"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1

runtime_dir=$(mktemp -d)
export MODEL_DIR="$runtime_dir/models"
secret="${CHURNBRIEF_MODEL_SECRET_FILE:-/etc/secrets/churnbrief-models.b64}"
"$python" scripts/render_model_bundle.py unpack --models "$MODEL_DIR" --secret "$secret"

case "${1:-}" in
  api)
    exec "$python" -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:?}"
    ;;
  worker)
    children=()
    stop_children() {
      local pid
      for pid in "${children[@]}"; do
        kill -TERM "$pid" 2>/dev/null || true
      done
      wait || true
    }
    trap stop_children EXIT
    trap 'exit 0' INT TERM

    celery=( "$python" -m celery -A app.workers.celery_app:celery_app )
    "${celery[@]}" worker --pool=solo --concurrency=1 --loglevel=INFO &
    children+=("$!")
    "${celery[@]}" beat --schedule "$runtime_dir/celerybeat" --loglevel=INFO &
    children+=("$!")

    # The ingress exposes a liveness file. Jobs still enter through the app's Redis broker.
    mkdir "$runtime_dir/public"
    printf '%s\n' 'ok' > "$runtime_dir/public/health"
    "$python" -m http.server --bind 0.0.0.0 --directory "$runtime_dir/public" "${PORT:?}" &
    children+=("$!")

    # Render should restart the service if any of the three processes exits.
    wait -n "${children[@]}"
    exit 1
    ;;
  *)
    echo 'Usage: bash scripts/start_render.sh api|worker' >&2
    exit 2
    ;;
esac
