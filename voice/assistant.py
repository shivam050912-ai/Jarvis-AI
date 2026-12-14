"""Push-to-talk bridge between voice input and the existing JARVIS brain."""

from __future__ import annotations

from typing import Callable

from voice.errors import VoiceError
from voice.stt import TermuxMicrophone, VoskRecognizer
from voice.tts import PiperSpeaker
from music import MusicPlayer


class VoiceAssistant:
    def __init__(self, recognizer=None, speaker=None, music_player=None):
        self.recognizer = recognizer or VoskRecognizer()
        self.speaker = speaker or PiperSpeaker()
        self.music_player = music_player or MusicPlayer()

    def run(self, brain, input_fn: Callable[[str], str] = input) -> bool:
        """Run push-to-talk mode; return True only when the user exits JARVIS."""
        print("\nJARVIS voice mode is active (offline STT + offline TTS).")
        print("Press Enter to record. Press Enter again to stop recording.")
        print("Type 'text' to return to text mode, or 'exit' to close JARVIS.")
        try:
            self.recognizer.check_available()
            TermuxMicrophone().check_available()
            self.speaker.check_available()
            # Load the offline acoustic model before the first recording so
            # model initialization is not charged to the first transcription.
            loader = getattr(self.recognizer, "_load_model", None)
            if callable(loader):
                print("JARVIS: Preparing offline speech recognition...")
                loader()
        except VoiceError as error:
            print(f"JARVIS voice setup: {error}")
            print("Run 'bash scripts/setup_voice_termux.sh' from the JARVIS folder.")
            return False

        while True:
            try:
                command = input_fn("\n[Voice] Enter to speak | text | exit: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nJARVIS: Voice mode stopped.")
                return False

            normalized = command.casefold()
            if normalized in {"text", "voice off", "back"}:
                print("JARVIS: Returning to text mode.")
                return False
            if normalized in {"exit", "quit", "goodbye", "stop jarvis"}:
                intent, answer = brain.process("exit")
                print(f"\nJARVIS: {answer}\n")
                self._speak_safely(answer)
                return True

            if command:
                user_text = command
            else:
                try:
                    print("JARVIS: Listening...")
                    user_text = self.recognizer.listen(input_fn=input_fn)
                except VoiceError as error:
                    print(f"JARVIS voice input: {error}")
                    continue
                except KeyboardInterrupt:
                    print("\nJARVIS: Recording cancelled.")
                    continue

            if not user_text:
                print("JARVIS: I did not catch that. Please try again.")
                continue

            print(f"\nYou (voice): {user_text}")
            handled, music_answer = self.music_player.handle(user_text)
            if handled:
                print(f"\nJARVIS: {music_answer}\n")
                # Avoid speaking over the song; playback confirmations stay on screen.
                continue
            try:
                intent, answer = brain.process(user_text)
            except Exception as error:
                print("JARVIS: I could not process that request.")
                print(f"Details: {error}")
                continue

            # A one-provider answer may already have been displayed by the
            # brain's provisional-answer callback. Do not print it twice.
            if getattr(brain, "last_provisional_answer", None) == answer:
                brain.last_provisional_answer = None
            else:
                print(f"\nJARVIS: {answer}\n")
            self._speak_safely(answer)
            if intent == "exit":
                return True

    def _speak_safely(self, answer: str) -> None:
        try:
            self.speaker.speak(answer)
        except VoiceError as error:
            print(f"JARVIS voice output: {error}")
