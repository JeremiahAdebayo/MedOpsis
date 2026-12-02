# MedOpsis voice reply design

**Date:** 2026-12-02

**Status:** Design approved; implementation not approved yet.

## Goal

During a session the user starts, MedOpsis lets them ask a general health question by voice. It answers by showing an educational text reply on screen and reading those same words aloud. The current text service, sources and languages have not been clinically validated; demo replies must use fictional scenarios and must not be presented as patient care.

## Decisions

- The user can ask about any health topic. MedOpsis checks details that could change the meaning or safety of the answer before replying.
- The voice path is: spoken question → text transcript → confirm unclear important details → text reply → speech from that same reply.
- MedOpsis displays the exact text it speaks. Speech must not add, remove or change information.
- No hidden or always-on listening. The microphone works only during a session the user has started. The app shows when it is listening.
- The user can stop speech playback or switch to text input.

## Conversation flow

1. The user starts a voice session and speaks.
2. MedOpsis turns the speech into text.
3. MedOpsis looks for important details: numbers, time or duration, medicine names, words such as "not", body parts, pregnancy, or urgent warning signs.
4. If one of those details is uncertain, MedOpsis asks the user to repeat or confirm before answering. It never guesses a missing value.
5. Once the question is clear enough, MedOpsis prepares an educational text reply using the existing chat path.
6. The app shows that text, then reads it aloud.

## Safety boundaries

- Replies are educational information only. They do not diagnose, prescribe, give medication doses or replace a professional.
- If MedOpsis cannot answer safely or understand a critical detail, it says so and asks the user to repeat, use text, or contact a qualified health worker as appropriate.
- A generated voice is not treated as accurate until fluent speakers have checked that it says the displayed meaning.

## Current gaps

- The existing text API supports English, Yoruba, Igbo and Hausa, but not Nigerian Pidgin. Do not advertise Pidgin voice replies until text support and fluent-speaker checks exist.
- The Android app has no voice integration yet.
- Speech-recognition results so far come from 80 read-speech recordings, not real conversations or the Tecno Spark 10.
- The candidate Nigerian voice has no published fluent-speaker rating of naturalness.

## Checks before demo use

- Fluent speakers listen to real MedOpsis replies in each supported language and rate two separate things: whether the speech sounds natural and whether the spoken meaning matches the screen.
- Include numbers, durations, medicine names, negation and safety instructions in the test replies.
- Test on the Tecno Spark 10: listening start, stopping playback, switching to text, and the time from the end of speech to the first spoken reply.
