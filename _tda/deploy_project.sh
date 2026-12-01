#!/bin/bash

function ssh_cmd() {
    local host=$1
    shift
    gcloud compute ssh --tunnel-through-iap $host -- "$@"
}

HOST=$TDA_HOST
DIR=$TDA_DIR

export CLOUDSDK_CORE_PROJECT=$GCP_PROJECT
export CLOUDSDK_COMPUTE_ZONE=$TDA_HOST_ZONE

function cleanup {
  echo "NOTE: if ssh check hangs, re-run 'gcloud compute config-ssh; gcloud compute ssh --tunnel-through-iap $HOST -- exit' to fix"
}
trap cleanup EXIT

echo "[DEBUG] System information:"
ssh -V
ps aux | grep ssh-agent | grep -v grep > /dev/null && echo "ssh-agent is running" || echo "ssh-agent is NOT running"
rsync --version | head -1
gcloud --version

if [[ -n "$CI" && ( -z "$SSH_AUTH_SOCK" || ! -S "$SSH_AUTH_SOCK" ) ]]; then
  eval "$(ssh-agent -s)"
  gcloud compute config-ssh 
  ssh-add ~/.ssh/google_compute_engine
else
  gcloud compute config-ssh 
fi

gcloud compute ssh --tunnel-through-iap $HOST -- -o StrictHostKeyChecking=accept-new exit
if [ $? != "0" ]; then
  echo "[ERROR] Can't ssh into destination host. Please run 'gcloud compute config-ssh; gcloud compute ssh --tunnel-through-iap $HOST -- exit' to fix"
  exit 5 
fi

trap - EXIT

# Layout on the host:
#   $DIR       live release. The TDA runs from here.
#   $DIR.new   new release. It is built and checked by the canaries before it replaces $DIR.
#   $DIR.prev  previous release, kept for rollback.
# The running TDA is not stopped until the canaries of the new release pass.
NEW=$DIR.new

echo "Preparing $NEW ..."
ssh_cmd $HOST "sudo rm -rf $NEW && sudo mkdir -p $NEW && sudo chmod 777 $NEW"
if [ $? != 0 ]; then
  echo "[ERROR] Failed to prepare $NEW on the host."
  exit 1
fi

echo "Copying code to $NEW ..."
# './' and not '*' so that dotfiles (.sauce_credentials) are copied too.
export RSYNC_RSH='ssh -i ~/.ssh/google_compute_engine -o "ProxyCommand gcloud compute start-iap-tunnel '$HOST' %p --listen-on-stdin --verbosity=warning" -o "StrictHostKeyChecking=accept-new"'
rsync -rz --delete --force --exclude env/ --exclude __pycache__ --exclude .pytest_cache --exclude 'canary.*.stdout' --exclude 'canary.*.stderr' --exclude 'canary.*.xml' --exclude '.*.tmp' ./ $HOST:$NEW/
if [ $? != 0 ]; then
  echo "[ERROR] Failed to rsync code to $NEW."
  exit 1
fi
echo "Code copied."

echo "Copying logrotate configuration..."
ssh_cmd $HOST 'sudo cp '$NEW'/logrotate.d/tda /etc/logrotate.d/tda && sudo sed -i "s/create 0640 replace_with_user replace_with_user/create 0640 $USER $USER/" /etc/logrotate.d/tda && sudo sed -i "s/su replace_with_user replace_with_user/su $USER $USER/" /etc/logrotate.d/tda'
if [ $? != 0 ]; then
  echo "[ERROR] Failed to copy logrotate configuration to remote host."
  exit 1
fi
echo "Logrotate configuration copied."

echo "Testing logrotate configuration..."
ssh_cmd $HOST 'sudo logrotate -d /etc/logrotate.d/tda'
if [ $? != 0 ]; then
  echo "[ERROR] Logrotate configuration test failed."
  exit 1
fi
echo "Logrotate configuration test passed."

echo "Setting up log directory permissions..."
ssh_cmd $HOST 'sudo mkdir -p /var/log && sudo touch /var/log/tda.log && sudo chown $USER:$USER /var/log/tda.log'
ssh_cmd $HOST 'sudo chown $USER:$USER /var/log/tda.log*'
if [ $? != 0 ]; then
  echo "[ERROR] Failed to set up log directory permissions."
  exit 1
fi
echo "Log directory permissions set up."

echo "Setting up temporary file permissions..."
ssh_cmd $HOST 'sudo touch /tmp/tda_loop_prev_day && sudo chown $USER:$USER /tmp/tda_loop_prev_day'
if [ $? != 0 ]; then
  echo "[ERROR] Failed to set up temporary file permissions."
  exit 1
fi
echo "Temporary file permissions set up."

# setting permissions with rscync doesn't work, leaves 775 instead of 777 (umask?)
ssh_cmd $HOST 'find '$NEW' ! -path "*/__pycache__/*" ! -path "*/env/*" ! -path "*/canary.*.std*" ! -path "*/canary.*.xml" -exec sudo chmod 777 {} \;'

echo "Installing requirements in $NEW ..."
# Host must have python3.12 and virtualenv installed
ssh_cmd $HOST 'cd '$NEW' && ./build.sh'
if [ $? != 0 ]; then
  echo "[ERROR] Failed to install requirements. The running TDA was not changed."
  exit 1
fi

if [ "$TDA_SKIP_CANARY" == "true" ]; then
  echo "TDA_SKIP_CANARY=true, skipping canaries."
else
  echo "Running canaries in $NEW (the running TDA is not changed)..."
  ssh_cmd $HOST 'cd '$NEW' && ./entrypoint.sh --canary-only'
  if [ $? != 0 ]; then
    echo "[ERROR] Canary failed. The running TDA was not changed. The new release is in $NEW on the host."
    exit 1
  fi
fi

echo "Replacing the running TDA with the new release..."
ssh_cmd $HOST 'cd '$NEW' && ./promote.sh '$DIR
if [ $? != 0 ]; then
  echo "[ERROR] Failed to start the new release. See the output of promote.sh above."
  exit 1
fi

echo "________________________________________________________"
echo "[OK] TDA started!"
echo "Please verify manually:"
echo " . Own errors: https://team-se.sentry.io/explore/discover/homepage/?dataset=errors&queryDataset=error-events&project=5390094&query=se%3Aprod-tda-%2A&field=title&field=se&field=count%28%29&statsPeriod=1h&mode=aggregate"
echo " . Generated events: https://demo.sentry.io/discover/homepage/?display=top5&field=project&field=count%28%29&field=se&interval=10s&name=All+Events&project=-1&query=&sort=-count&statsPeriod=1h&yAxis=count%28%29"
echo " . Troubleshooting: canary.*.stdout and canary.*.stderr in $DIR on the host, /var/log/tda.log"
