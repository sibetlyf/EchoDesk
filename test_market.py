import unittest
import note_plugins
from unittest.mock import patch

class Marketplace(unittest.TestCase):
    def test_tamper(self):
        with patch.object(note_plugins,'fetch',side_effect=[b'{}',b'AAAA']):
            with self.assertRaisesRegex(ValueError,'签名'):
                note_plugins.catalog(refresh=True)
    def test_refuse_foreign_download(self):
        with patch.object(note_plugins,'catalog',return_value=[]),patch.object(note_plugins,'fetch') as fetch:
            with self.assertRaisesRegex(ValueError,'不兼容'):
                note_plugins.market_install('https://invalid.example','untrusted')
            fetch.assert_not_called()
    def test_bad_package_digest(self):
        package=dict(id='a',digest='invalid',compatible=True,url=note_plugins.ROOT+'packages/a')
        with patch.object(note_plugins,'catalog',return_value=[package]),patch.object(note_plugins,'fetch',return_value=b'zip'):
            with self.assertRaisesRegex(ValueError,'不符'):
                note_plugins.market_install('a','invalid')
