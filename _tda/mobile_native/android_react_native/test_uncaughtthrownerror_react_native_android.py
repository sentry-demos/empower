import time
import sentry_sdk
from appium.webdriver.common.appiumby import AppiumBy
from conftest import rn_android_open_settings

def test_uncaughtthrownerror_react_native_android(android_react_native_emu_driver):

    try:
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.view.ViewGroup[@content-desc="Shop Now"]').click()

        # click into settings screen (retries the gear tap if it gets swallowed)
        btn = rn_android_open_settings(android_react_native_emu_driver, "Uncaught Thrown Error")

        # trigger error
        btn.click()

        # launch app again or the error does not get sent to Sentry
        # still ~ 83% success rate
        android_react_native_emu_driver.launch_app()
        
        time.sleep(10) # replay success rate is ~ 75% for sleep >= 10 seconds and ~ 50% for sleep = 5 seconds

    except Exception as err:
        sentry_sdk.capture_exception(err)
