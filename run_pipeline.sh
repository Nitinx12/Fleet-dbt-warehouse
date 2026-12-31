#!/usr/bin/env bash
# =============================================================================
# run_pipeline.sh - Run the full Fleet warehouse pipeline in one go.
#
# Order of execution:
#   1. ingest          Load MySQL and MongoDB sources into bronze
#   2. dbt-silver      Build silver models
#   3. dbt-silver-tests Test silver models
#   4. dbt-gold        Build gold models
#   5. dbt-gold-tests  Test gold models
#   6. dbt-marts       Build mart models
#   7. dbt-marts-tests Test mart models
#   8. publish-marts   Publish approved marts to Databricks
#
# Each step calls the matching Makefile target, so every guard in the Makefile
# (ENV validation, production CONFIRM check, venv/version checks) still applies.
# The pipeline stops at the first failing step.
# Before the first step it preflights connectivity to the systems the
# requested steps need (postgres, mysql, mongo, databricks).
#
# Usage:
#   ./run_pipeline.sh                          # dev environment
#   ENV=ci ./run_pipeline.sh                   # CI environment
#   ENV=prod CONFIRM=yes ./run_pipeline.sh     # production (CONFIRM=yes required)
#   ./run_pipeline.sh --skip-ingest            # start from silver
#   ./run_pipeline.sh --skip-publish           # stop after marts tests
#   ./run_pipeline.sh --help
#
# Environment variables (passed through to make):
#   ENV      dev | ci | prod   (default: dev)
#   CONFIRM  yes               (required when ENV=prod)
#   SELECT   dbt selector      (optional, forwarded to dbt targets)
#   V        1                 (verbose make output)
# =============================================================================

set -euo pipefail

# --- Configuration -----------------------------------------------------------
ENV="${ENV:-dev}"
CONFIRM="${CONFIRM:-}"
SELECT="${SELECT:-}"
V="${V:-0}"

SKIP_INGEST=0
SKIP_PUBLISH=0

# Run from the directory containing this script so make finds the Makefile.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

# --- Helpers -----------------------------------------------------------------
log() {
  printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"
}

usage() {
  sed -n '2,34p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

format_duration() {
  local total="$1"
  printf '%dm %02ds' "$((total / 60))" "$((total % 60))"
}

# --- Argument parsing --------------------------------------------------------
while [ "$#" -gt 0 ]; do
  case "$1" in
    --skip-ingest)  SKIP_INGEST=1 ;;
    --skip-publish) SKIP_PUBLISH=1 ;;
    -h|--help)      usage; exit 0 ;;
    *)
      printf 'run_pipeline.sh: unknown option: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

# --- Pre-flight checks -------------------------------------------------------
case "${ENV}" in
  dev|ci|prod) ;;
  *)
    printf 'run_pipeline.sh: ENV must be dev, ci or prod, got "%s".\n' "${ENV}" >&2
    exit 1
    ;;
esac

if [ "${ENV}" = "prod" ] && [ "${CONFIRM}" != "yes" ]; then
  printf 'run_pipeline.sh: refusing production run; rerun with ENV=prod CONFIRM=yes.\n' >&2
  exit 1
fi

if ! command -v make >/dev/null 2>&1; then
  printf 'run_pipeline.sh: make not found on PATH.\n' >&2
  exit 1
fi

if [ ! -f Makefile ]; then
  printf 'run_pipeline.sh: Makefile not found in %s.\n' "${SCRIPT_DIR}" >&2
  exit 1
fi

# --- Pre-flight connectivity check -------------------------------------------
preflight_services() {
  local services="postgres"
  if [ "${SKIP_INGEST}" -eq 0 ]; then
    services="${services},mysql,mongo"
  fi
  if [ "${SKIP_PUBLISH}" -eq 0 ]; then
    services="${services},databricks"
  fi
  printf '%s' "${services}"
}

run_preflight() {
  local services
  services="$(preflight_services)"
  if [ ! -f helpers/check_health.sh ]; then
    printf 'run_pipeline.sh: helpers/check_health.sh not found.\n' >&2
    exit 1
  fi
  log "Pre-flight: checking ${services}"
  if ! bash helpers/check_health.sh --only "${services}" --strict; then
    log "Pre-flight failed: a required system is not reachable."
    log "Pipeline not started."
    exit 1
  fi
}

run_preflight

# --- Step runner -------------------------------------------------------------
MAKE_ARGS=(ENV="${ENV}" V="${V}")
if [ -n "${CONFIRM}" ]; then
  MAKE_ARGS+=(CONFIRM="${CONFIRM}")
fi
if [ -n "${SELECT}" ]; then
  MAKE_ARGS+=(SELECT="${SELECT}")
fi

STEP_NO=0
COMPLETED=()
PIPELINE_START="$(date +%s)"

on_exit() {
  local code=$?
  local elapsed=$(( $(date +%s) - PIPELINE_START ))
  if [ "${code}" -ne 0 ]; then
    log "PIPELINE FAILED after $(format_duration "${elapsed}") (exit code ${code})."
    if [ "${#COMPLETED[@]}" -gt 0 ]; then
      log "Completed steps before failure: ${COMPLETED[*]}"
    fi
  fi
}
trap on_exit EXIT

run_step() {
  local target="$1"
  local description="$2"
  local start end
  STEP_NO=$((STEP_NO + 1))

  log "---- Step ${STEP_NO}: ${description} (make ${target}) ----"
  start="$(date +%s)"
  make "${target}" "${MAKE_ARGS[@]}"
  end="$(date +%s)"
  log "Step ${STEP_NO} finished in $(format_duration $((end - start)))."
  COMPLETED+=("${target}")
}

# --- Pipeline ----------------------------------------------------------------
log "Starting Fleet pipeline (ENV=${ENV}${SELECT:+, SELECT=${SELECT}})"

if [ "${SKIP_INGEST}" -eq 0 ]; then
  run_step ingest          "Ingest MySQL and MongoDB sources into bronze"
else
  log "Skipping ingestion (--skip-ingest)."
fi

run_step dbt-silver        "Build silver models"
run_step dbt-silver-tests  "Test silver models"
run_step dbt-gold          "Build gold models"
run_step dbt-gold-tests    "Test gold models"
run_step dbt-marts         "Build mart models"
run_step dbt-marts-tests   "Test mart models"

if [ "${SKIP_PUBLISH}" -eq 0 ]; then
  run_step publish-marts   "Publish approved marts to Databricks"
else
  log "Skipping publish (--skip-publish)."
fi

# --- Summary -----------------------------------------------------------------
TOTAL=$(( $(date +%s) - PIPELINE_START ))
log "PIPELINE COMPLETE in $(format_duration "${TOTAL}")."
log "Steps run: ${COMPLETED[*]}"
