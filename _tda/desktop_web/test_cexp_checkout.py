import time
import sentry_sdk
from urllib.parse import urlencode
from conftest import CExp, BACKENDS, CONFIG
from selenium.webdriver.common.by import By
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# These parameters are picked to create different volume of issues of each type so that the flagship errors
# show up at the top of the Issues feed without being crowded out by less important (from demo POV) issues.
# See: https://github.com/sentry-demos/empower/pull/955
PRODUCTS_JOIN_RATIO = 0.5
CEXP_RATIO = 0.3
BYPASS_PREFERRED_BACKENDS_RATIO = 0.6 # backends that have a realistic autofixable error
BYPASS_PREFERRED_BACKENDS = ['flask', 'laravel']

CHECKOUT_RESULT_TIMEOUT = 30


def wait_for_checkout_result(driver, timeout=CHECKOUT_RESULT_TIMEOUT):
    # The checkout form only navigates to /complete or /error once its /checkout request settles.
    try:
        WebDriverWait(driver, timeout).until(
            EC.any_of(EC.url_contains("/complete"), EC.url_contains("/error"))
        )
    except TimeoutException:
        raise TimeoutException(
            f"Checkout did not reach /complete or /error within {timeout}s; current_url={driver.current_url}"
        )

def test_cexp_checkout(desktop_web_driver, endpoints, seasonal_batch_size, backend, random, sleep_length, cexp, is_first_run_of_the_day, current_browser):
    is_first_browser = CONFIG.browsers.index(current_browser) == 0
    
    for endpoint in [endpoints.react_endpoint]:
            
        endpoint_products = endpoint + "/products"

        sentry_sdk.set_tag("endpoint", endpoint_products)
        sentry_sdk.set_tag("batch_size", seasonal_batch_size)

        for b in range(seasonal_batch_size):
            query_string = {}
            
            if random.random() < CEXP_RATIO: # Determine if this iteration should use CExp flow
                current_backend = 'flask'
                ce = cexp()
                sentry_sdk.set_tag("cexp", ce)
            else:
                # For non-CExp flows, use CHECKOUT_FLASK_RATIO probabilities
                ce = None
                probs = {}
                for backend_name in BACKENDS:
                    if backend_name in BYPASS_PREFERRED_BACKENDS:
                        probs[backend_name] = BYPASS_PREFERRED_BACKENDS_RATIO / len(BYPASS_PREFERRED_BACKENDS)
                    else:
                        probs[backend_name] = (1.0 - BYPASS_PREFERRED_BACKENDS_RATIO) / (len(BACKENDS) - len(BYPASS_PREFERRED_BACKENDS))
                    
                current_backend = backend(probabilities=probs)


            # Only do for 1 browser (first browser run)
            if is_first_run_of_the_day and b == 0 and is_first_browser:
                apply_promo_code = True
                current_backend = 'flask' # not implemented in other backends
                ce = CExp.CHECKOUT_SUCCESS # avoid getting stuck early in the funnel
                query_string['userEmail']='John.Logs@example.com'
            else:
                apply_promo_code = False

            if ce not in [CExp.PRODUCTS_EXTREMELY_SLOW, CExp.PRODUCTS_BE_ERROR] and random.random() < PRODUCTS_JOIN_RATIO:
                query_string['api'] = 'join'
            
            # to generate more flagship errors than Slow DB Query, other performance issues
            checkout_attempts = 1 if ce and ce in [CExp.CHECKOUT_SUCCESS, CExp.ADD_TO_CART_JS_ERROR] else 3

            # TODO make a query_string builder function for sharing this across tests
            query_string['backend'] = current_backend
            if ce:
                query_string['cexp'] = ce
            
            url = endpoint_products + '?' + urlencode(query_string)

            
            sentry_sdk.metrics.incr(key="test_checkout.iteration.started", value=1, tags=query_string)

            # Buttons are not available if products didn't load before selection, so handle this
            try:
                desktop_web_driver.get(url)

                try:
                    # Wait up to 2 implicit waits (should be 20 seconds)
                    try:
                        add_to_cart_btn = desktop_web_driver.find_element(By.CSS_SELECTOR, '.products-list button')
                    except NoSuchElementException as err:
                        add_to_cart_btn = desktop_web_driver.find_element(By.CSS_SELECTOR, '.products-list button')

                    for i in range(random.randrange(4) + 1):
                        add_to_cart_btn.click()
                except NoSuchElementException as err:
                    sentry_sdk.metrics.incr(key="test_checkout.iteration.abandoned", value=1, tags=dict(query_string, reason="no_add_to_cart_btn"))
                    continue

                # Add 2 second sleep between the initial /products pageload
                #   and the navigation to the checkout cart
                #   to solve for web vitals issue as transaction may not be resolving
                time.sleep(2)

                for c in range(checkout_attempts):
                    desktop_web_driver.find_element(By.CSS_SELECTOR, '.show-desktop #top-right-links a[href="/cart"]').click()

                    time.sleep(sleep_length())

                    if (ce != CExp.ADD_TO_CART_JS_ERROR):
                        try:
                            desktop_web_driver.find_element(By.CSS_SELECTOR, 'a[href="/checkout-form"]').click()
                        except NoSuchElementException as err:
                            sentry_sdk.metrics.incr(key="test_checkout.iteration.abandoned", value=1, tags=dict(query_string, reason="no_proceed_to_checkout_btn"))
                            continue

                        time.sleep(sleep_length())
                        
                        desktop_web_driver.find_element(By.CSS_SELECTOR, '#email').send_keys("sampleEmail@email.com")

                        # Apply promo code only once per day, only for first browser, only on first checkout attempt
                        if apply_promo_code and c == 0:
                            desktop_web_driver.find_element(By.NAME, 'promoCode').send_keys("SAVE20")
                            desktop_web_driver.find_element(By.NAME, 'applyPromoCode').click()
                            time.sleep(10)

                        desktop_web_driver.find_element(By.CSS_SELECTOR, '.complete-checkout-btn').click()
                        wait_for_checkout_result(desktop_web_driver)
                        time.sleep(sleep_length())

                        sentry_sdk.metrics.incr(key="test_checkout.iteration.completed", value=1, tags=query_string)

            except Exception as err:
                sentry_sdk.metrics.incr(key="test_checkout.iteration.abandoned", value=1, tags=dict(query_string, reason=f"other({err.__class__.__name__})"))
                sentry_sdk.capture_exception(err)
                print(err)


            time.sleep(sleep_length())
