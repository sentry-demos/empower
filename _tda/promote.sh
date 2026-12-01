#!/bin/bash

# Run on the TDA host by deploy_project.sh, from the new release directory, after its
# canaries passed.
#
# Usage: ./promote.sh <live_dir>
#
# Stops the running TDA, moves the new release (the current directory) to <live_dir>,
# and starts it. The previous release is kept in <live_dir>.prev. If the new release
# does not start, the previous release is moved back and started again, so that a failed
# deploy does not leave the TDA stopped.

LIVE=$1
NEW=$(pwd)
PREV=$LIVE.prev
FAILED=$LIVE.failed

if [ -z "$LIVE" ] || [ "$NEW" == "$LIVE" ]; then
  echo "[ERROR] Usage: ./promote.sh <live_dir>, run from the new release directory."
  exit 1
fi

start_tda() {
  (
    cd "$1" || exit 1
    if [ -f entrypoint.sh ] && grep -q -- '--no-canary' entrypoint.sh; then
      ./entrypoint.sh --no-canary
    else
      # Releases from before this script existed only have run.sh, which always runs the
      # old canary. Start the jobs the same way as run.sh does, but without the canary.
      source env/bin/activate && source .sauce_credentials || exit 1
      export LATEST_REACT_NATIVE_GITHUB_RELEASE=$(python3 latest_github_release.py react_native)
      export LATEST_ANDROID_GITHUB_RELEASE=$(python3 latest_github_release.py android)
      for job in jobs/*.sh; do
        nohup ./loop.sh ./$job >>/var/log/tda.log 2>&1 &
      done
      sleep 1
    fi
  )
}

echo "Stopping the running TDA..."
"$NEW/stop.sh"

echo "Moving $NEW to $LIVE (previous release goes to $PREV)..."
sudo rm -rf "$PREV" || exit 1
if [ -d "$LIVE" ]; then
  sudo mv "$LIVE" "$PREV" || exit 1
fi
sudo mv "$NEW" "$LIVE" || exit 1

# The virtualenv has absolute paths, so it must be built again at its final location.
echo "Installing requirements in $LIVE ..."
if (cd "$LIVE" && rm -rf env && ./build.sh) && start_tda "$LIVE"; then
  echo "[OK] New release started from $LIVE."
  exit 0
fi

echo "[ERROR] The new release did not start. Moving the previous release back..."
"$LIVE/stop.sh"
if [ ! -d "$PREV" ]; then
  echo "[ERROR] There is no previous release to restore. The TDA is stopped."
  exit 1
fi
sudo rm -rf "$FAILED"
sudo mv "$LIVE" "$FAILED"
sudo mv "$PREV" "$LIVE"
# The previous release's virtualenv was built at $LIVE, so it works again after the move.
if start_tda "$LIVE"; then
  echo "[WARNING] The previous release is running again. The failed release is in $FAILED."
else
  echo "[ERROR] The previous release did not start either. The TDA is stopped."
fi
exit 1
