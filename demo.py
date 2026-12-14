"""Replay fictional calls through Flask without opening a port or contacting a provider."""
from xml.etree import ElementTree

from twilio.request_validator import RequestValidator

from app import create_app


def replay():
    base, key = "https://example.invalid", "offline-demo"
    validator = RequestValidator(key)
    client = create_app(
        classify=lambda text, language: "orthopedics",
        auth_token=key, public_url=base,
    ).test_client(use_cookies=False)
    print("OFFLINE REPLAY | synthetic transcripts | fixed classifier: orthopedics")
    for digit, example in [("1", "My knee hurts."), ("2", "मेरे घुटने में दर्द है।")]:
        print("\nCall", digit)
        for path, prompt in [
            ("/voice", {}), ("/set_language", {"Digits": digit}),
            ("/process", {"SpeechResult": example}),
        ]:
            form = {"CallSid": "CA" + digit * 32, **prompt}
            signature = validator.compute_signature(base + path, form)
            reply = client.post(path, data=form, headers={"X-Twilio-Signature": signature})
            if reply.status_code != 200:
                raise RuntimeError(f"{path}: HTTP {reply.status_code}")
            root = ElementTree.fromstring(reply.data)
            print(path, *prompt.values())
            # A successful Gather transfers control to its action and skips fallback verbs.
            menu = root.find("Gather")
            for speech in (menu if menu is not None else root).iter("Say"):
                print("  ", speech.text)


if __name__ == "__main__":
    replay()
