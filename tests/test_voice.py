"""Exercise Twilio webhooks locally using signed, synthetic POST requests."""

import unittest
from unittest.mock import Mock
from xml.etree import ElementTree as ET

from twilio.request_validator import RequestValidator

from app import create_app


URL = "https://example.invalid"
TOKEN = "test-only"
CALL = "CA" + "1" * 32
OTHER_CALL = "CA" + "2" * 32


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.classify = Mock(return_value="orthopedics")
        app = create_app(classify=self.classify, auth_token=TOKEN, public_url=URL)
        app.testing = True
        self.client = app.test_client(use_cookies=False)
        self.validator = RequestValidator(TOKEN)

    def post(self, path, sid=CALL, **fields):
        form = {"CallSid": sid, **fields}
        signature = self.validator.compute_signature(URL + path, form)
        response = self.client.post(
            path, data=form, headers={"X-Twilio-Signature": signature}
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Set-Cookie", response.headers)
        root = ET.fromstring(response.data)
        self.assertEqual(root.tag, "Response")
        return root

    def choose(self, sid=CALL, **fields):
        self.post("/voice", sid)
        root = self.post("/set_language", sid, **fields)
        gather = root.find("Gather")
        self.assertIsNotNone(gather)
        self.assertEqual(gather.get("action"), "/process")
        return gather.get("language")

    def test_language_menu_accepts_speech_and_keypad(self):
        menu = self.post("/voice").find("Gather")
        self.assertIsNotNone(menu)
        self.assertEqual(menu.get("action"), "/set_language")
        self.assertEqual(set(menu.get("input", "").split()), {"speech", "dtmf"})
        self.assertEqual(self.choose(Digits="1"), "en-IN")
        self.assertEqual(self.choose(Digits="2"), "hi-IN")
        self.assertEqual(self.choose(SpeechResult="English"), "en-IN")
        self.assertEqual(self.choose(SpeechResult="Hindi"), "hi-IN")
        self.classify.assert_not_called()

    def test_interleaved_calls_retain_their_own_language(self):
        self.choose(CALL, Digits="1")
        self.choose(OTHER_CALL, Digits="2")
        for sid, language, utterance in (
            (CALL, "en-IN", "my knee hurts after running"),
            (OTHER_CALL, "hi-IN", "मेरे घुटने में दर्द है"),
        ):
            with self.subTest(language=language):
                root = self.post("/process", sid, SpeechResult=utterance)
                self.classify.assert_called_with(utterance, language)
                speech = " ".join(root.itertext())
                self.assertNotIn(utterance, speech)
                if language == "en-IN":
                    self.assertIn("orthopedics", speech.lower())
                else:
                    self.assertRegex(speech, r"[\u0900-\u097f]")
                self.assertIsNotNone(root.find("Hangup"))

    def test_missing_language_never_sends_text_to_classifier(self):
        self.choose(CALL, Digits="1")
        root = self.post("/process", OTHER_CALL, SpeechResult="unrelated caller")
        self.assertTrue(
            root.findtext("Redirect") == "/voice" or root.find("Gather") is not None
        )
        self.classify.assert_not_called()

    def test_invalid_signature_rejected_even_for_existing_call(self):
        self.choose(Digits="1")
        for path in ("/voice", "/process"):
            with self.subTest(path=path):
                result = self.client.post(
                    path,
                    data={"CallSid": CALL, "SpeechResult": "synthetic input"},
                    headers={"X-Twilio-Signature": "invalid"},
                )
                self.assertEqual(result.status_code, 403)
        self.classify.assert_not_called()

    def test_unknown_or_failed_model_never_speaks_untrusted_content(self):
        for result in (None, "invented-specialty", RuntimeError("private-error")):
            with self.subTest(result=result):
                self.choose(Digits="1")
                self.classify.reset_mock()
                self.classify.side_effect = result if isinstance(result, Exception) else None
                self.classify.return_value = result
                root = self.post("/process", SpeechResult="private-transcript")
                self.classify.assert_called_once()
                speech = " ".join(root.itertext()).lower()
                self.assertNotIn("private-transcript", speech)
                self.assertNotIn("private-error", speech)
                self.assertNotIn("invented-specialty", speech)
                self.assertNotIn("appointment is confirmed", speech)
                self.assertNotIn("successfully booked", speech)


if __name__ == "__main__":
    unittest.main()
