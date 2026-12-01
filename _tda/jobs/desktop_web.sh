#!/bin/bash

if [ -n "$IS_CANARY" ]; then
  # Minimal canary (see canary.sh): check that all tests can be imported, then run 1 test
  # with 1 browser (conftest.py uses only the first browser when IS_CANARY is set),
  # so that the canary needs only 1 Sauce Labs session.
  pytest --collect-only -q desktop_web || exit 1
  exec pytest --timeout=600 -s --junitxml="$CANARY_JUNITXML" desktop_web/test_homepage.py
fi

DAY_TRACKING_FILE="/tmp/tda_loop_prev_day"

current_day=$(date +%j)
prev_day=""
if [ -f "$DAY_TRACKING_FILE" ]; then
    prev_day=$(cat "$DAY_TRACKING_FILE" 2>/dev/null || echo "")
fi
if [ -z "$prev_day" ] || [ "$current_day" != "$prev_day" ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [loop.sh] Day changed from '$prev_day' to '$current_day', setting IS_FIRST_RUN_OF_THE_DAY=1"
    echo "$current_day" > "$DAY_TRACKING_FILE" 2>/dev/null
    IS_FIRST_RUN_OF_THE_DAY=1 BATCH_SIZE=1 pytest --timeout=1200 -s desktop_web/test_cexp_checkout.py &
fi

# timeout is per-test, test_checkout is batch so can potentially take quite long
# BATCH_SIZE is the mean before seasonality (cexp: weekday+hour; other batched tests: hour+12)
BATCH_SIZE=normal_7_13 pytest --timeout=1200 -s -n 7 --ignore-glob='*_vue.py' desktop_web

