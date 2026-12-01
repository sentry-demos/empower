#!/bin/bash 

if [[ "$LATEST_REACT_NATIVE_GITHUB_RELEASE" == "" || "$LATEST_ANDROID_GITHUB_RELEASE" == "" ]]; then
  echo "[ERROR] Both LATEST_REACT_NATIVE_GITHUB_RELEASE and LATEST_ANDROID_GITHUB_RELEASE must be set."
  exit 1
fi

# Note: BATCH_SIZE currently not implemented in mobile tests
# since using '-s' instead of '-s -n 1' to be able to capture output:
#   "Due to how pytest-xdist is implemented, the -s/--capture=no option does not work."
#   https://pytest-xdist.readthedocs.io/en/stable/
#
#   timeout is per test

if [ -n "$IS_CANARY" ]; then
  # Minimal canary (see canary.sh): check that all tests can be imported, then run 1 test
  # on 1 emulator, so that the canary needs only 1 Sauce Labs session.
  pytest --collect-only -q mobile_native || exit 1
  exec pytest --timeout=600 -s --junitxml="$CANARY_JUNITXML" mobile_native/android/test_handlederror_android.py
fi

pytest --timeout=600 -s mobile_native

