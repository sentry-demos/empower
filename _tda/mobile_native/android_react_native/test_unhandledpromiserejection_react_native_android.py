import time
import sentry_sdk
from appium.webdriver.common.appiumby import AppiumBy
from conftest import rn_android_open_settings

def test_unhandledpromiserejection_react_native_android(android_react_native_emu_driver):

    try:
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.view.ViewGroup[@content-desc="Shop Now"]').click()

        # click into settings screen (retries the gear tap if it gets swallowed)
        btn = rn_android_open_settings(android_react_native_emu_driver, "Unhandled Promise Rejection")

        # trigger error
        btn.click()
        
        time.sleep(2) # sufficient for error + replay to go through > 90% of the time

    except Exception as err:
        sentry_sdk.capture_exception(err)
