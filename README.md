# A bilingual healthcare helpline for basic phones

A caller has a keypad phone and knows what hurts, but may not know which department to ask for. This prototype lets them choose English or Hindi, describe a fictional symptom by voice and hear a suggested department. The caller only needs a phone connection. The server uses Twilio Voice and, in live test mode, Gemini.

**Demo only.** Use synthetic examples. The system cannot diagnose, assess urgency, find a doctor, reserve a slot or confirm an appointment.

## Try two calls offline

Use Python 3.12 in a fresh virtual environment. Once the dependencies are installed, the replay and tests require no account, microphone, API key or internet access.

```bash
python -m pip install -r requirements.txt
python -X utf8 demo.py
python -m unittest discover -s tests -v
```

The replay sends signed requests to Flask's test client. It supplies sample transcripts and a fixed model response so anyone can inspect the call flow without dialing a number. It does not test speech recognition or Gemini accuracy.

| Stage | English example | Hindi example |
| --- | --- | --- |
| Select a language | Press 1 or say “English” | Press 2 or say “Hindi” |
| Fictional caller | My knee hurts. | मेरे घुटने में दर्द है। |
| Scripted department | Orthopedics | अस्थि रोग विभाग |
| Closing message | No appointment was booked. | कोई अपॉइंटमेंट बुक नहीं हुई है। |

## How a call works

1. `POST /voice` returns TwiML with a speech and keypad menu. Starting over clears the previous language selection.
2. `POST /set_language` chooses the recognition language and prompts for one short fictional example.
3. `POST /process` consumes the language selection, passes the transcript to a classifier and speaks a fixed phrase in the selected language. Empty or oversized input skips classification.
4. If the model returns an unknown label, extra fields or an error, the caller hears that a department could not be suggested. The call ends without a booking.

The [Flask routes](app.py) own the conversation. The [Gemini adapter](classifier.py) can only select a label from four departments or abstain. It has no tool access. Generated prose never goes straight to the caller.

## What changed for this demo

The original prototype explored a longer appointment intake. It had no verified connection to a provider's schedule. This version ends at the point the prototype can demonstrate reliably. It omits the outbound dialer, personal-detail collection, speculative booking confirmations, web frontend and tunnel configuration.

The app checks [Twilio request signatures](https://www.twilio.com/docs/usage/webhooks/webhooks-security) against a configured HTTPS origin. A single worker holds up to 128 call IDs and language preferences for three minutes. A selection is consumed once. No transcript is written to a file, session cookie or application log by this code. Live test calls still pass through external services, which may retain data under their own settings.

## Optional provider test

Use an isolated test account with **fictional inputs only**. The offline demo above is the default way to review the project.

| Environment variable | Value |
| --- | --- |
| `PUBLIC_BASE_URL` | Exact HTTPS origin of a controlled test endpoint, with no path or query |
| `TWILIO_AUTH_TOKEN` | Active auth token for the test account, supplied outside the repository |
| `GEMINI_MODEL` | A supported bare Gemini model ID with JSON output enabled |
| `GEMINI_API_KEY` | A test key for the [Gemini API](https://ai.google.dev/api/generate-content) |

Run `python app.py` to bind the development process to loopback port 5000. Use an approved test relay for HTTPS and point Twilio's incoming voice webhook at `/voice` using POST. Keep the origin consistent for all three routes. Leave debug mode off and keep secrets out of files, logs and commits. Live requests can incur charges.

## Verification and limits

Eight offline tests cover signed webhooks, language selection, interleaved calls, missing or expired state, invalid signatures, malformed model responses and service failures. The tests use mocks. Live telephony, voice quality, multilingual recognition and model performance remain unverified.

A practical next evaluation would compare a fixed set of English and Hindi paraphrases, ambiguous requests and unrelated statements. Score both correct labels and correct abstentions. Count any false booking confirmation as a failure.
