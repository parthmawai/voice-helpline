import unittest
from unittest.mock import patch

from app import LanguageStore
from classifier import GeminiClassifier


class AdapterTests(unittest.TestCase):
    @patch("classifier.requests.post")
    def test_bounded_output(self, post):
        classify = GeminiClassifier("fake-key", "gemini-demo")
        for result, label in [
            ('{"specialty":"ent"}', "ent"),
            ('{"specialty":"unknown"}', None),
            ('{"specialty":"ent","say":"Booked"}', None),
            ("not-json", None),
            ('{"specialty":"other"}', None),
        ]:
            post.return_value.json.return_value = {"candidates": [{
                "finishReason": "STOP", "content": {"parts": [{"text": result}]}
            }]}
            self.assertEqual(classify("test", "en-IN"), label)
        self.assertNotIn("fake-key", post.call_args.args[0])
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        post.return_value.json.return_value = {"candidates": []}
        self.assertIsNone(classify("test", "hi-IN"))

    def test_call_state_is_bounded_consumed_and_expires(self):
        now = 0
        store = LanguageStore(ttl=20, limit=2, clock=lambda: now)
        for sid in "abc":
            store.put(sid, "hi-IN")
        self.assertIsNone(store.take("a"))
        self.assertEqual(store.take("b"), "hi-IN")
        self.assertIsNone(store.take("b"))
        now = 20
        self.assertIsNone(store.take("c"))

    def test_refuse_unexpected_model_path(self):
        with self.assertRaises(ValueError):
            GeminiClassifier("fake-key", "gemini-demo/other")
