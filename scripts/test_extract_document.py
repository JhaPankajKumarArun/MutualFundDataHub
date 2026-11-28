import tempfile
import unittest
from pathlib import Path
import pymupdf
from extract_document import extract

class ExtractionTest(unittest.TestCase):
    def test_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.pdf"
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_text((72, 72), "Unknown metric: 12.34%")
                doc.new_page()
                doc.save(path)
            result = extract(path)
            self.assertEqual(result["pageCount"], 2)
            self.assertEqual(result["coverage"]["pagesProcessed"], 2)
            self.assertEqual(result["coverage"]["pagesWithText"], 1)
            self.assertIn("Unknown metric: 12.34%", result["pages"][0]["text"])
            self.assertTrue(all(len(w["bbox"]) == 4 for w in result["pages"][0]["words"]))
            self.assertTrue(result["pages"][1]["requiresVisualReview"])
            self.assertEqual(len(result["sha256"]), 64)

if __name__ == "__main__":
    unittest.main()
