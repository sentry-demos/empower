import time
import sentry_sdk
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

ADD_TO_CART_XPATH = '(//android.view.ViewGroup[@content-desc="Add to cart"])[1]'


def click_add_to_cart(driver):
    # Re-locate the button before every click: adding an item re-renders the
    # React Native view, which invalidates previously found element references.
    WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((AppiumBy.XPATH, ADD_TO_CART_XPATH))
    ).click()


def test_checkout_react_native_android(android_react_native_emu_driver):

    try:
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.view.ViewGroup[@content-desc="Shop Now"]').click()

        for _ in range(3):
            click_add_to_cart(android_react_native_emu_driver)

        # Click cart at bottom
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.widget.TextView[@resource-id="bottom-tab-cart"]').click()

        # checkout button
        android_react_native_emu_driver.find_element(AppiumBy.ACCESSIBILITY_ID, 'CHECKOUT').click()

        # We need to find the elements before the placeholder text is replaced by the demo data
        top_of_screen_element = android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.widget.EditText[@text="email"]')
        bottom_of_screen_element = android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.widget.EditText[@text="country/region"]')

        # Click to fill in the demo data
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.widget.EditText[@text="email"]').click()
        if android_react_native_emu_driver.is_keyboard_shown():
            android_react_native_emu_driver.hide_keyboard()

        # Appium on android can't find the 'place your order' button
        # unless we scroll down to it
        android_react_native_emu_driver.scroll(bottom_of_screen_element, top_of_screen_element)

        # click 'Apply' promo code button
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.view.ViewGroup[@content-desc="Apply"]').click()
        time.sleep(3)

        # Place order button
        android_react_native_emu_driver.find_element(AppiumBy.XPATH, '//android.view.ViewGroup[@content-desc="Place your order"]').click()
        # text element of the button is '//android.widget.TextView[@text="Place your order"]'

        # needed for replay to get fully flushed (no missing segments - "Video Unavailable")
        # duration determined empirically for test_checkout
        time.sleep(14) 

    except Exception as err:
        sentry_sdk.capture_exception(err)
