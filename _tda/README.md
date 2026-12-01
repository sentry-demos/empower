Below is a bit out of date, please see 
https://github.com/sentry-demos/empower/pull/173

# Test Data Automation
Runs automted tests against Sentry demos on GCP, in order to generate errors and transactions to be sent to Sentry.io.

## Components / Moving parts
- `conftest.py` -> Sauce Labs configuration (browsers) for frontend_tests
- Selectors for button elements in the React Native app can be found via connecting an Appium Inspector to your Saucelabs instance.
- [SauceLabs Inspector](https://github.com/appium/appium-inspector) download and launch this Desktop program, get the JSON config from someone.

# How to run locally to verify a new test works

Run just 1 test locally:
```
./deploy _tda --env=local -- ./run_local.sh desktop_web/test_agent_cexp.py
```

Run entire suite locally:
```
./deploy _tda --env=local
```

Run only the native iOS tests on Sauce Labs. They target the `ios-demo-update` app (sentry-demos/ios#161).
To test a build that is not released yet, upload its simulator `.zip` (a zipped `EmpowerPlant.app` built
for `iphonesimulator`) to Sauce App Storage and point `IOS_APP_URL` at it. Without `IOS_APP_URL` the tests
install `EmpowerPlant_release.zip` from the newest `sentry-demos/ios` GitHub release, same as production.
`local.env` needs `TDA_SAUCELABS_USERNAME` and `TDA_SAUCELABS_ACCESS_KEY` (e.g. `=${__GCP_SECRET__}`).
```
IOS_APP_URL=storage:filename=EmpowerPlant_release.zip ./deploy _tda --env=local -- ./run_local.sh mobile_native/ios
```
Local runs are tagged with your system user name instead of `prod` in the `se` tag
(e.g. `<user>-tda-direct--mobile_native/ios/test_checkout_ios.py-sauce-ios15.5`), so filter
empower-tda by `se:<user>-tda*` to find your results.

# How to deploy to production

This will take care of everything
```
./deploy _tda --env=production
```

What `deploy_project.sh` does on the host (`$TDA_DIR`):
1. Copies the code to `$TDA_DIR.new` and installs the requirements there. The running TDA is not changed.
2. Runs the canaries from `$TDA_DIR.new` (`./entrypoint.sh --canary-only`). Each job runs 1 test on 1 Sauce Labs
   session (see `IS_CANARY` in `jobs/*.sh`). If a canary fails, the deploy stops and the running TDA is not changed.
   If Sauce Labs has no free sessions, the canaries retry for up to 1 hour and then pass (see `canary_verdict.py`).
3. `promote.sh` stops the running TDA, moves `$TDA_DIR` to `$TDA_DIR.prev` and `$TDA_DIR.new` to `$TDA_DIR`,
   and starts it. If the new release does not start, it moves `$TDA_DIR.prev` back and starts it again.

To deploy without canaries, run the `auto-deploy.yml` workflow manually with `project=_tda` and `skip_tda_canary` checked.

# Troubleshooting

### ssh: Could not resolve hostname empower-tda-and-crons-staging.${GCP_REGION}-a.sales-engineering-sf: nodename nor servname provided, or not known

1. Test that `gcloud compute ssh empower-tda-and-crons` works
2. Run `gcloud compute config-ssh` to add any new instances to your `~/.ssh/config`

### TypeError: required field "lineno" missing from alias
```
  File "/Users/kosty/home/empower/_tda/env/lib/python3.10/site-packages/_pytest/assertion/rewrite.py", line 360, in _rewrite_test
    co = compile(tree, fn_, "exec", dont_inherit=True)
TypeError: required field "lineno" missing from alias
```
You will need to downgrade your python version to fix this:
1. Install Python 3.10 with `brew install python@3.10` (macos) or google "install python 3.10 linux" for `apt-get` instructions for GCP VM.
2. Nuke your `venv`-created `env`: `deactivate && rm -rf env`
3. `pip3 install virtualenv` or `python3 -m pip install virtualenv`, etc.
4. Create a virtual environment that uses Python 3.10 instead of your global python `virtualenv --python="/opt/homebrew/Cellar/python@3.10/3.10.??/bin/python3.10" env` (exact path may differ, might be able to find it with `which python3.10` command)
5. The usual:
```
source env/bin/activate
pip install -r requirements.txt
```
6. Instead of using `py.test` or `pytest` executable that is probably global and points to your Python 3.10+ installation, use `python3 -m pytest` that will pick up the Python 3.10 from virtual environment. (Not an issue on GCP tda box)

Note that handled errors will not increment the crash counts in Release Health. But the Release Health UI does separate Handled from Unhandled Issues.

https://appium.io/docs/en/commands/device/app/launch-app/

Test names must begin with a prefix of `test_` or else they won't run.

