import io
import json

import requests

LOCATIONS_JS_URL_BASE = 'https://rowermevo.pl/locations.js?key='
LOCATIONS_CSV_URL_BASE = 'https://rowermevo.pl/maps/locations.txt?key='
LOCATIONS_JS_KEY_PATTERN = 'src="/locations.js?key='
LOCATIONS_CSV_KEY_PATTERN = '<a href="/maps/locations.txt?key='
SERVICE_URL = 'https://rowermevo.pl/mapa-stacji/'
HEADERS = {
    'cookie': 'cookies-info=1',
    'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_14_3) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/73.0.3683.86 Safari/537.36'
}
REQUEST_TIMEOUT_SECONDS = 15


class BikeServiceError(RuntimeError):
    """The service is unreachable or its pages no longer have the expected format."""


class BikeServiceProxy:

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()

        service_page_content = self._get(SERVICE_URL).decode('utf-8')
        locations_csv_key = self._get_key_to_resource_from_service_page(service_page_content, LOCATIONS_CSV_KEY_PATTERN)
        locations_csv_binary = self._get(f'{LOCATIONS_CSV_URL_BASE}{locations_csv_key}')
        self.current_locations_file = io.StringIO(locations_csv_binary.decode('utf-8'))

        locations_js_key = self._get_key_to_resource_from_service_page(service_page_content, LOCATIONS_JS_KEY_PATTERN)
        batteries_data = self._parse_response_to_batteries_data(
            self._get(f'{LOCATIONS_JS_URL_BASE}{locations_js_key}')
        )

        self.parsed_batteries_info = {}
        for bike_data in batteries_data['data']:
            self.parsed_batteries_info[bike_data['bike']] = bike_data['battery']

    def _get(self, url):
        """GET with a timeout, so a stalled server cannot hang the program forever."""
        try:
            response = self.session.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
        except requests.RequestException as error:
            raise BikeServiceError(f'Request to {url} failed: {error}') from error
        return response.content

    def _get_key_to_resource_from_service_page(self, service_page_content, key_pattern):
        src_with_key_index = service_page_content.find(key_pattern)
        if src_with_key_index == -1:
            raise BikeServiceError(f'Service page no longer contains {key_pattern!r}')
        key_part_str = service_page_content[src_with_key_index + len(key_pattern):]
        key = key_part_str.split('"')[0]
        if not key:
            raise BikeServiceError(f'Empty key after {key_pattern!r}')
        return key

    def _parse_response_to_batteries_data(self, locations_content):
        try:
            locations_data = locations_content.decode('utf-8')
            batteries_data_line = locations_data.split(';')[1]
            batteries_data_str = batteries_data_line.split("'")[1]
            return json.loads('{"data":' + batteries_data_str + '}')
        except (IndexError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise BikeServiceError(f'Unexpected format of locations.js: {error}') from error

    def battery_info_for_bike(self, bike_id):
        return self.parsed_batteries_info.get(bike_id, None)
