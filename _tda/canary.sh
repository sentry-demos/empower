#!/bin/bash

# Run the canary of a job: the job script with IS_CANARY=1, which runs a minimal set of
# tests (see jobs/*.sh). Return 0 if the canary passes, 1 if it fails.
#
# If the only failures are because Sauce Labs has no free sessions (e.g. the running TDA
# uses all of them at a peak hour), that is not a problem with the code. Then retry until
# CANARY_CAPACITY_DEADLINE (epoch seconds, set by entrypoint.sh for all canaries together),
# or for CANARY_CAPACITY_RETRY_SECONDS if it is not set, and after that return 0 anyway.

job="$1"

if [ "$SKIP_CANARY" == "1" ]; then
  echo "SKIP_CANARY=1, skipping canary for $job."
  exit 0
fi

CANARY_TIMEOUT_SECONDS=${CANARY_TIMEOUT_SECONDS:-1500}                 # one canary attempt
CANARY_CAPACITY_RETRY_SECONDS=${CANARY_CAPACITY_RETRY_SECONDS:-3600}   # total time to retry when Sauce Labs has no free sessions
CANARY_CAPACITY_RETRY_INTERVAL=${CANARY_CAPACITY_RETRY_INTERVAL:-60}

job_display=$(echo $job | sed 's/\//_/g') # replace / with _
OUT=canary.$job_display.stdout
ERR=canary.$job_display.stderr
JUNITXML=canary.$job_display.xml

start=$(date +%s)
deadline=${CANARY_CAPACITY_DEADLINE:-$((start + CANARY_CAPACITY_RETRY_SECONDS))}
attempt=1
while true; do
  echo "Running canary for $job (attempt $attempt)..."
  rm -f $OUT $ERR $JUNITXML
  IS_CANARY=1 CANARY_JUNITXML=$PWD/$JUNITXML timeout $CANARY_TIMEOUT_SECONDS ./$job >$OUT 2>$ERR
  exit_code=$?
  verdict=$(python3 canary_verdict.py $exit_code $JUNITXML)
  echo " . exit code: $exit_code, verdict: $verdict"

  case "$verdict" in
    pass)
      echo "[OK] Canary for $job passed."
      exit 0
      ;;
    capacity)
      now=$(date +%s)
      elapsed=$((now - start))
      if [ $now -ge $deadline ]; then
        echo "[WARNING] Canary for $job could not get a Sauce Labs session for $elapsed seconds."
        echo "          This is a capacity problem, not a code problem. Treating the canary as passed."
        exit 0
      fi
      echo " . Sauce Labs has no free sessions. Retrying in $CANARY_CAPACITY_RETRY_INTERVAL seconds ($((deadline - now)) seconds left)..."
      sleep $CANARY_CAPACITY_RETRY_INTERVAL
      attempt=$((attempt + 1))
      ;;
    *)
      echo "[ERROR] Canary for $job failed."
      echo "$OUT (last 30 lines):"
      tail -30 $OUT 2>/dev/null
      echo "$ERR (last 30 lines):"
      tail -30 $ERR 2>/dev/null
      exit 1
      ;;
  esac
done
