from core.brain import JARVISBrain
from config.settings import NAME, VERSION


def main(start_voice=False):
    def show_progress(message):
        marker = "__JARVIS_PROVISIONAL_ANSWER__\n"
        if message.startswith(marker):
            print(f"\nJARVIS: {message[len(marker):]}\n", flush=True)
            return
        print(f"\nJARVIS: {message}", flush=True)

    brain = JARVISBrain(progress_callback=show_progress)
    from music import MusicPlayer
    music_player = MusicPlayer()

    print("=" * 42)
    print(f" {NAME}  |  Version {VERSION}")
    print(" LOCAL-FIRST MODE | WEB RESEARCH AVAILABLE")
    print("=" * 42)
    print("Stack Memory:", brain.memory.count(), "stored facts")
    print("Type 'help' to see commands, or 'voice' for push-to-talk mode.")
    print("")

    if start_voice:
        from voice import VoiceAssistant
        if VoiceAssistant().run(brain):
            return

    while True:
        try:
            user_text = input("You: ").strip()

            if not user_text:
                continue

            if user_text.casefold() in {"voice", "/voice", "voice on"}:
                from voice import VoiceAssistant
                should_exit = VoiceAssistant().run(brain)
                if should_exit:
                    break
                continue

            handled, music_answer = music_player.handle(user_text)
            if handled:
                print(f"\nJARVIS: {music_answer}\n")
                continue

            intent, answer = brain.process(user_text)

            # A sole-provider answer is streamed provisionally before the
            # silent local comparison. Avoid printing the same final string twice.
            if brain.last_provisional_answer == answer:
                brain.last_provisional_answer = None
            else:
                print(f"\nJARVIS: {answer}\n")

            if intent == "exit":
                break

        except EOFError:
            print("\nJARVIS: Input stream closed. Goodbye.")
            break

        except KeyboardInterrupt:
            print("\nJARVIS: Session stopped.")
            break

        except Exception as error:
            print("\nJARVIS: An internal error occurred.")
            print("Details:", error)
            print("")


if __name__ == "__main__":
    import sys
    main(start_voice="--voice" in sys.argv[1:])
