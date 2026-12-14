import unittest

from refresh_amc_factsheets import changed_document


class FactsheetFingerprintTests(unittest.TestCase):
    def test_extracts_new_and_replaced_documents_at_the_same_url(self):
        url = "https://example.com/factsheet.pdf"
        fingerprint = changed_document(url, b"%PDF original", {})
        self.assertIsNotNone(fingerprint)
        saved = {url: fingerprint}
        self.assertIsNone(changed_document(url, b"%PDF original", saved))
        self.assertNotEqual(changed_document(url, b"%PDF correction", saved), fingerprint)

    def test_first_seen_url_is_processed(self):
        fingerprint = changed_document("https://example.com/old.pdf", b"%PDF", {})
        self.assertEqual(changed_document(
            "https://example.com/new.pdf", b"%PDF", {"https://example.com/old.pdf": fingerprint},
        ), fingerprint)
