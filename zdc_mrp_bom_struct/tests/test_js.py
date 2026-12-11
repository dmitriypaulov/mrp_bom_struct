from odoo.tests import HttpCase, tagged

try:
    import websocket
except ImportError:
    websocket = None


def _hoot_id(name):
    """Identifier of a Hoot suite, as computed by the test runner of Odoo
    (see HOOTCommon._generate_hash in web/tests/test_js.py)."""
    value = 0
    for char in name:
        value = ((value << 5) - value + ord(char)) & 0xFFFFFFFF
    return f'{value:08x}'


@tagged('post_install', '-at_install')
class TestStructureWebClient(HttpCase):

    def test_hoot_unit_tests(self):
        """Hoot unit tests of the widgets (static/tests). They need Chrome and
        websocket-client: the test is skipped where they are not installed,
        the suite can then be run in a browser at /web/tests."""
        if websocket is None:
            self.skipTest("websocket-client is not installed, run the Hoot suite "
                          "in a browser at /web/tests instead")
        suite = _hoot_id('@zdc_mrp_bom_struct')
        self.browser_js(
            f'/web/tests?headless&loglevel=2&preset=desktop&timeout=15000&id={suite}',
            '', '', login='admin', timeout=300,
            success_signal='[HOOT] Test suite succeeded',
            error_checker=lambda message: '[HOOT]' not in message,
        )
