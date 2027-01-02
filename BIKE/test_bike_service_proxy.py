import unittest
from unittest.mock import MagicMock

import requests

import bike_service_proxy as bsp

SERVICE_PAGE = (
    '<script src="/locations.js?key=JSKEY"></script>'
    '<a href="/maps/locations.txt?key=CSVKEY">csv</a>'
)
LOCATIONS_JS = "var a = 1;var b = '[{\"bike\": \"98614\", \"battery\": 77}]';"
LOCATIONS_CSV = '"NUMER STACJI","DOSTEPNE ROWERY"\n11001,0\n'


def fake_session(pages: dict[str, bytes]) -> MagicMock:
    def get(url, headers=None, timeout=None):
        response = MagicMock()
        response.timeout = timeout
        if url not in pages:
            response.raise_for_status.side_effect = requests.HTTPError("404")
        response.content = pages.get(url, b"")
        return response

    session = MagicMock()
    session.get.side_effect = get
    return session


PAGES = {
    bsp.SERVICE_URL: SERVICE_PAGE.encode(),
    bsp.LOCATIONS_CSV_URL_BASE + "CSVKEY": LOCATIONS_CSV.encode(),
    bsp.LOCATIONS_JS_URL_BASE + "JSKEY": LOCATIONS_JS.encode(),
}


class BikeServiceProxyTests(unittest.TestCase):
    def test_parses_batteries_and_locations(self) -> None:
        session = fake_session(PAGES)
        proxy = bsp.BikeServiceProxy(session)
        self.assertEqual(proxy.battery_info_for_bike("98614"), 77)
        self.assertIsNone(proxy.battery_info_for_bike("missing"))
        self.assertIn("11001", proxy.current_locations_file.read())
        for call in session.get.call_args_list:
            self.assertEqual(call.kwargs["timeout"], bsp.REQUEST_TIMEOUT_SECONDS)

    def test_missing_key_pattern_raises_clear_error(self) -> None:
        pages = dict(PAGES)
        pages[bsp.SERVICE_URL] = b"<html>redesigned</html>"
        with self.assertRaisesRegex(bsp.BikeServiceError, "no longer contains"):
            bsp.BikeServiceProxy(fake_session(pages))

    def test_http_error_raises_service_error(self) -> None:
        pages = dict(PAGES)
        del pages[bsp.LOCATIONS_JS_URL_BASE + "JSKEY"]
        with self.assertRaisesRegex(bsp.BikeServiceError, "failed"):
            bsp.BikeServiceProxy(fake_session(pages))

    def test_unexpected_js_format_raises_service_error(self) -> None:
        pages = dict(PAGES)
        pages[bsp.LOCATIONS_JS_URL_BASE + "JSKEY"] = b"var nothing = 1"
        with self.assertRaisesRegex(bsp.BikeServiceError, "Unexpected format"):
            bsp.BikeServiceProxy(fake_session(pages))


if __name__ == "__main__":
    unittest.main()
