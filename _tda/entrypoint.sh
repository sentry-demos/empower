#!/bin/bash

# Run each script in jobs/ directory as a background job, in an infinite loop.
#
# Usage:
#   ./entrypoint.sh                # run the canaries, then start the jobs
#   ./entrypoint.sh --canary-only  # only run the canaries (deploy_project.sh runs this in the new release directory)
#   ./entrypoint.sh --no-canary    # start the jobs without canaries (promote.sh runs this after the canaries passed)

set -e

mode="${1:-}"
if [[ -n "$mode" && "$mode" != "--canary-only" && "$mode" != "--no-canary" ]]; then
  echo "[ERROR] Unknown option: $mode"
  exit 1
fi

# Validation
if [ $(ls jobs/*.sh | wc -l) == 0 ]; then
  echo "[ERROR] No jobs found in jobs/ directory. Exiting."
  exit 1
fi

# Set up environment:
# fetch and set release version upfront to reduce unnecessary API calls and avoid Github API rate limiting
source env/bin/activate
source .sauce_credentials
export LATEST_REACT_NATIVE_GITHUB_RELEASE=$(python3 latest_github_release.py react_native)
export LATEST_ANDROID_GITHUB_RELEASE=$(python3 latest_github_release.py android)

if [[ "$mode" != "--no-canary" ]]; then
  # If Sauce Labs has no free sessions, canaries retry until this time, for all canaries together.
  export CANARY_CAPACITY_DEADLINE=$(( $(date +%s) + ${CANARY_CAPACITY_RETRY_SECONDS:-3600} ))
  # Run ALL canaries first. set -e makes the script exit if one of them fails.
  for job in jobs/*.sh; do
    ./canary.sh $job
  done
  echo "[OK] All canaries passed."
fi

if [[ "$mode" == "--canary-only" ]]; then
  exit 0
fi

for job in jobs/*.sh; do
  echo "Starting $job to run continuously in background..."
  nohup ./loop.sh ./$job >>/var/log/tda.log 2>&1 &
done

sleep 1 # give a chance for the background jobs to start
