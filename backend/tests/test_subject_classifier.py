import unittest

from backend.services.subject_classifier import predict_subject


class SubjectClassifierTests(unittest.TestCase):
    def test_known_sourced_title_returns_suggestion_for_admin_review(self):
        result = predict_subject("Introduction to Algorithms", "Thomas Cormen")
        self.assertEqual(result["status"], "suggested")
        self.assertEqual(result["predicted_subject"], "Data Structures and Algorithms")
        self.assertEqual(result["predicted_branch"], "Computer Science and Engineering")
        self.assertTrue(result["requires_admin_review"])
        self.assertNotIn("probability", result)

    def test_empty_ocr_text_requires_manual_selection(self):
        result = predict_subject("", "")
        self.assertEqual(result["status"], "insufficient")
        self.assertTrue(result["needs_manual_selection"])
        self.assertIsNone(result["predicted_subject"])


if __name__ == "__main__":
    unittest.main()
