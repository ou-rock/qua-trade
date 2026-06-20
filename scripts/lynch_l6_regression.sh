#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ -n "${PYTHONPATH:-}" ]]; then
  export PYTHONPATH="$PWD/src:$PYTHONPATH"
else
  export PYTHONPATH="$PWD/src"
fi

python3 -m pytest \
  tests/test_sim_run_ingest.py::test_reference_fixture_passes \
  tests/test_sim_run_ingest.py::test_driver_replay_floor_holds \
  -q

echo "lynch_l6_regression: fixture and driver replay passed"
