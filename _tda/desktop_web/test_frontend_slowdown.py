import time
import sentry_sdk
from urllib.parse import urlencode

def test_frontend_slowdown(desktop_web_driver, endpoints, random, batch_size, backend, sleep_length):

    for endpoint in [endpoints.react_endpoint]:
        endpoint_frontend_slowdown = endpoint + "/products-fes"
        sentry_sdk.set_tag("endpoint", endpoint_frontend_slowdown)

        for i in range(batch_size):
            # Ensures a different backend endpoint gets picked each time
            url = ""
            # TODO make a query_string builder function for sharing this across tests
            query_string = {
                # spring-boot and spring-boot-otlp do not serve /compressed_assets and
                # /uncompressed_assets, which /products-fes loads. A request for them
                # sends a NoResourceFoundException to Sentry.
                'backend': backend(exclude=['laravel', 'aspnetcore', 'spring-boot', 'spring-boot-otlp'])
            }
            url = endpoint_frontend_slowdown + '?' + urlencode(query_string)

            desktop_web_driver.get(url)
            time.sleep(sleep_length() + sleep_length() + 1)

        # Checkout button not clicked yet in frontend slowdown flow
