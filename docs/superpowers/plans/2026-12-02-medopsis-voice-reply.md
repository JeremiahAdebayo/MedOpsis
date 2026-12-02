# MedOpsis Voice Reply Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task.

**Goal:** Build a foreground-only Android voice demo that confirms what it heard before asking the existing text service for an educational answer, then shows and speaks that answer.

**Architecture:** One Android activity owns one voice session. It keeps only the current turn in memory and uses the existing authenticated `POST /chat`; it does not send audio to that endpoint. Verify the installed Android speech services on the Tecno before picking them for the demo. A locale that fails either speech input or output remains text-only; selecting another speech engine is a separate, evidence-driven decision.

**Tech Stack:** Kotlin, Android Views, Gradle wrapper, Android speech and text-to-speech APIs, FastAPI `/chat` (unchanged), local JVM tests and Tecno Spark 10 device checks.

## Global Constraints

From the approved spec (`1bf527d`):

- The user can ask about any health topic. MedOpsis checks details that could change the meaning or safety of the answer before replying.
- The voice path is: spoken question → text transcript → confirm unclear important details → text reply → speech from that same reply.
- MedOpsis displays the exact text it speaks. Speech must not add, remove or change information.
- No hidden or always-on listening. The microphone works only during a session the user has started. The app shows when it is listening.
- The user can stop speech playback or switch to text input.
- Replies are educational information only. They do not diagnose, prescribe, give medication doses or replace a professional.
- If MedOpsis cannot answer safely or understand a critical detail, it says so and asks the user to repeat, use text, or contact a qualified health worker as appropriate.
- A generated voice is not treated as accurate until fluent speakers have checked that it says the displayed meaning.

Fictional scenarios only. Do not use Modal, pay for compute, upload real health data, log raw speech/transcripts/credentials, or change existing auth and source checks. Do not advertise Nigerian Pidgin replies: `/chat` does not accept Pidgin. No account creation, background service, storage, mixed-language support, model integration, or voice-over-voice interruption in this slice. Stop playback by tapping **Stop**.

## 1. Prove the phone path before integrating it

**Files:** `android/settings.gradle.kts`, `android/build.gradle.kts`, `android/gradlew`, `android/gradlew.bat`, `android/gradle/wrapper/`, `android/app/build.gradle.kts`, `android/app/src/main/AndroidManifest.xml`, `android/app/src/main/java/org/medopsis/demo/MainActivity.kt`, `docs/voice-demo-checks.md`.

- [ ] Open a native Empty Views Activity in Android Studio for `org.medopsis.demo`, Kotlin, minimum SDK 31. Pin the generated wrapper, Android plugin and compile SDK versions in the checked-in project. Do not commit `local.properties` or build outputs. `cd android && ./gradlew :app:assembleDebug` must produce `app/build/outputs/apk/debug/app-debug.apk`.
- [ ] In the debug activity, request `RECORD_AUDIO` only when **Start voice** is tapped. Declare Android recognition and text-to-speech service queries. Use `SpeechRecognizer.createOnDeviceSpeechRecognizer` only if `isOnDeviceRecognitionAvailable` is true; never fall back silently to its network variant. Make one `startListening` call per spoken turn, with a `RecognizerIntent.EXTRA_LANGUAGE` locale selected out of `yo-NG`, `ha-NG`, `ig-NG`, `en-NG`. Capture final `RESULTS_RECOGNITION`, errors and the time of `onEndOfSpeech`; don't use guesses from partial results. Destroy recognizers when finished. A missing or failing language stays unavailable.
- [ ] At text-to-speech initialization, find an installed voice whose locale language matches the request and whose `isNetworkConnectionRequired` is false. Speak a fixed, nonmedical trial sentence; verify actual playback in airplane mode and no silent switch to a different language. Record working input and output separately. A locale setting by itself is not evidence of recognition or pronunciation quality.
- [ ] Run `adb shell getprop ro.product.model`, `adb shell getprop ro.build.version.sdk`, then `adb install -r app/build/outputs/apk/debug/app-debug.apk` from `android/`. Save the model, API level, installed engines and pass/fail per locale in `docs/voice-demo-checks.md`. If no target Nigerian language passes both paths, stop and report. English may prove plumbing but cannot substitute for a Nigerian-language demo. Keep [Android speech recognition](https://developer.android.com/reference/android/speech/SpeechRecognizer) and [Android text-to-speech](https://developer.android.com/reference/android/speech/tts/TextToSpeech) contracts at hand.

## 2. Confirm the exact question before sending

**Files:** `android/app/src/main/java/org/medopsis/demo/VoiceTurn.kt`, `MainActivity.kt` in the same package, `android/app/src/test/java/org/medopsis/demo/VoiceTurnTest.kt`.

- [ ] Add tests before the coordinator. `VoiceTurn` consumes `start(locale: String): Long`, `heard(turn: Long, transcript: String): Unit`, `confirm(turn: Long, text: String): String?`, and `end(): Unit`. Result of `confirm` is the exact edited transcript or null: accept only the current turn in review, on deliberate confirmation, with nonblank text of at most 4,000 Unicode code points and 8,192 UTF-8 bytes; atomically consume the turn's confirmation. `heard` opens review only once for the current listening turn and never sends. `end` invalidates callbacks from that turn. Model state is idle, listening, reviewing, waiting for reply or speaking. Tests must fail before implementation and pass with `cd android && ./gradlew :app:testDebugUnitTest`.
- [ ] Show the full editable transcript every turn as the first safety check instead of guessing whether recognition confidence is trustworthy. Highlight that durations, numbers, medicine names and words like “not” should be checked. **Confirm**, **Say again** and **Use text** must be labelled for TalkBack and usable without speech. On no match, blank transcript, permission denial or unexpected error, do not send; keep text entry accessible. Allow a deliberate typed submission through the same limit checks. Never keep listening while displaying the confirmation screen or playing a reply.
- [ ] Test empty and oversized input, repeat, correction of “ten” to “two”, double confirmation, late callbacks after cancel or a new turn, and permission denial. On switching to text, stopping the session, or `onStop`, cancel recognition, stop playback and prevent late callbacks from changing the screen or speaking. After a reply finishes normally, start the next single listen only if the foreground session is still active. Verify that **Stop** cancels playback and ends listening until a new explicit start.

## 3. Connect the existing text service and play the displayed answer

**Files:** `android/app/src/main/java/org/medopsis/demo/ChatClient.kt`, `MainActivity.kt`, `android/app/src/test/java/org/medopsis/demo/ChatClientTest.kt`, `docs/voice-demo-checks.md`. No backend edits.

- [ ] Write client tests first. `ChatClient.send(language: String, confirmedText: String): String` runs off the UI thread and uses `POST /chat` over HTTPS (no redirects), an existing short-lived application bearer token and a single message: `{"language":"yo","messages":[{"role":"user","content":"<confirmed text>"}]}`. Map verified Android locales to `yo`, `ha`, `ig`, `en` exactly; reject unsupported locales, including `pcm`. Use platform `HttpsURLConnection` with 5 s connect and 25 s read timeouts. Decode a successful response as an object with a nonblank `answer` string; reject malformed or oversized responses. Treat non-200 or invalid output as a visible text error without repeating server bodies or auto-retrying. Test parsed success, denial, timeout, malformed JSON, and exact transcript transmission. Use a controlled response in tests, not a real provider.
- [ ] Use one immutable `answer` string for rendering and speech. In testing, speakers may hear fictional fixture text; fixture mode must be explicitly labelled and must not be represented as a live health reply. For live demo testing, stop if there is no authorized HTTPS service, short-lived RS256 app token, and appropriate reference pack. Do not embed or log a token, disable authentication, turn test fixtures into clinical references, or expose the local backend. On network or speech failure keep the reply on screen if one was received. If text exceeds the engine's speech limit, don't truncate it; show it as text and report audio unavailable.
- [ ] Verify at the current turn ID before displaying or speaking. Publish the text before calling `TextToSpeech.speak(answer, QUEUE_FLUSH, null, turn.toString())`. Test that the speech argument equals the displayed text, no speech on failed responses or stale callbacks, and stop works even while a response is pending. Run `cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug`; from the repo root, regress the existing backend with `.venv/bin/python -m pytest tests -q --basetemp="$TMPDIR/medopsis-voice-pytest"` (no live provider requests).

## 4. Decide which languages can go in the demo

**File:** `docs/voice-demo-checks.md` (continued).

- [ ] For each candidate locale, have two fluent listeners independently hear ten fictional replies over the Tecno speaker before seeing their text. Include at least one number, duration, medicine name, negation and safety instruction. Ask listeners to repeat the key detail and separately record naturalness (1 = hard to follow, 5 = sounds conversational). Recommended first demo gate: no meaning-changing speech errors on those examples and median naturalness at least 4/5 per locale. This is a local smoke gate, not a safety or reliability claim.
- [ ] Run ten complete fictional turns per enabled locale, including at least two intentional transcript corrections, one stop mid-reply and one switch to text. Log timings without content: `onEndOfSpeech` to first audible audio (includes user confirmation), plus confirmation to first audible audio. Use an external timer/recording of the fictional checks for audible onset; label engine callbacks as proxies if used. Report median and range, failures and repeat count. No placeholder values for checks that did not run.
- [ ] Demo only passing locales. If recognition or playback is unavailable, a safety-critical detail is misheard, or the voice doesn't meet the listening gate, retain text-only and assess one alternative engine after the user sees the results. Existing Pocket recognition and Dynamic Accent audio are candidates, not approved dependencies. No expansion or patient-use claim follows from these tests.
