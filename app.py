"""A bilingual Twilio Voice prototype. Use fictional scenarios only."""
from collections import OrderedDict
import os
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from flask import Flask, Response, abort, request
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

from classifier import GeminiClassifier, SPECIALTIES

EN, HI = "en-IN", "hi-IN"
# Locale and specialty labels are for a scripted phone demonstration only.
PROMPTS = {
    EN: "For this demo, describe a fictional symptom. Please do not share personal details.",
    HI: "इस डेमो के लिए एक काल्पनिक लक्षण बताएं। कृपया निजी जानकारी न दें।",
}
FINISH = {
    EN: "This is a demo. No appointment was booked.",
    HI: "यह एक डेमो है। कोई अपॉइंटमेंट बुक नहीं हुई है।",
}
SKIP = {
    EN: "I could not suggest a department.",
    HI: "मैं किसी विभाग का सुझाव नहीं दे पाया।",
}


class LanguageStore:
    """Single-worker demo state. Never store transcripts or contact details."""

    def __init__(self, ttl=180, limit=128, clock=monotonic):
        self.ttl, self.limit, self.clock = ttl, limit, clock
        self.lock = Lock()
        self.items = OrderedDict()

    def put(self, call, language):
        with self.lock:
            now = self.clock()
            self.items.pop(call, None)
            while self.items and (len(self.items) >= self.limit
                                  or next(iter(self.items.values()))[0] <= now):
                self.items.popitem(last=False)
            self.items[call] = (now + self.ttl, language)

    def take(self, call):
        with self.lock:
            expires, language = self.items.pop(call, (0, None))
            return language if expires > self.clock() else None


def twiml(response):
    return Response(str(response), mimetype="application/xml",
                    headers={"Cache-Control": "no-store"})


def speak(node, message, language):
    node.say(message, voice="Polly.Aditi", language=language)


def restart():
    response = VoiceResponse()
    response.redirect("/voice", method="POST")
    return twiml(response)


def create_app(*, classify, auth_token, public_url):
    """Inject the classification dependency for a fully offline demo and tests."""
    url = urlsplit(public_url)
    if not auth_token or not url.hostname or url.scheme != "https" or (
        url.username or url.password or url.path not in ("", "/") or url.query or url.fragment
    ):
        raise ValueError("Provide an HTTPS origin and a non-empty Twilio auth token")
    origin = public_url.rstrip("/")
    validator = RequestValidator(auth_token)
    languages = LanguageStore()
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024

    @app.before_request
    def verify():
        signature = request.headers.get("X-Twilio-Signature", "")
        if (request.method != "POST" or request.query_string
                or request.mimetype != "application/x-www-form-urlencoded"
                or not signature or not signature.isascii()
                or not validator.validate(origin + request.path, request.form, signature)):
            abort(403)
        if not re.fullmatch(r"CA[0-9a-fA-F]{32}", request.form.get("CallSid", "")):
            abort(400)

    @app.post("/voice")
    def voice():
        languages.take(request.form["CallSid"])
        response = VoiceResponse()
        menu = Gather(input="dtmf speech", num_digits=1, timeout=5, method="POST",
                      action="/set_language", language=EN, hints="English,Hindi")
        speak(menu, "Demo only. For English, press 1 or say English.", EN)
        speak(menu, "हिंदी के लिए दो दबाएँ या हिंदी कहें।", HI)
        response.append(menu)
        response.hangup()
        return twiml(response)

    @app.post("/set_language")
    def set_language():
        selection = (request.form.get("Digits") or request.form.get("SpeechResult", ""))
        selection = selection.strip().casefold().rstrip(".।")
        language = {"english": EN, "1": EN, "hindi": HI, "हिन्दी": HI, "हिंदी": HI,
                    "2": HI}.get(selection)
        if language is None:
            return restart()
        languages.put(request.form["CallSid"], language)
        response = VoiceResponse()
        gather = Gather(input="speech", action="/process", timeout=5,
                        speech_timeout="auto", language=language, method="POST")
        speak(gather, PROMPTS[language], language)
        response.append(gather)
        speak(response, FINISH[language], language)
        response.hangup()
        return twiml(response)

    @app.post("/process")
    def process():
        language = languages.take(request.form["CallSid"])
        if language is None:
            return restart()
        text = request.form.get("SpeechResult", "").strip()
        specialty = None
        if 0 < len(text) <= 400:
            try:
                label = classify(text, language)
                if isinstance(label, str):
                    specialty = SPECIALTIES.get(label, {}).get(language)
            except Exception:
                # Do not log payloads, caller data or upstream response bodies.
                app.logger.warning("Classification unavailable")
        message = SKIP[language]
        if specialty:
            message = (f"Suggested department for the example: {specialty}." if language == EN
                       else f"इस उदाहरण के लिए सुझाया गया विभाग है {specialty}।")
        response = VoiceResponse()
        speak(response, message, language)
        speak(response, FINISH[language], language)
        response.hangup()
        return twiml(response)

    return app


def configured_app():
    """Explicit opt-in. No .env is read, and importing this module makes no calls."""
    return create_app(
        classify=GeminiClassifier(os.environ["GEMINI_API_KEY"], os.environ["GEMINI_MODEL"]),
        auth_token=os.environ["TWILIO_AUTH_TOKEN"],
        public_url=os.environ["PUBLIC_BASE_URL"],
    )


if __name__ == "__main__":
    configured_app().run(host="127.0.0.1", port=5000, debug=False)
