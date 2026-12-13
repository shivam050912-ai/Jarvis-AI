from core.brain import JARVISBrain
from config.settings import NAME, VERSION

def main():
    brain = JARVISBrain()

    print("=" * 42)
    print(f" {NAME}  |  Version {VERSION}")
    print(" OFFLINE MODE | NO THIRD-PARTY AI APIs")
    print("=" * 42)
    print("Stack Memory:", brain.memory.count(), "stored facts")
    print("Type 'help' to see commands.")
    print("")

    while True:
        try:
            user_text = input("You: ").strip()

            if not user_text:
                continue

            intent, answer = brain.process(user_text)

            print(f"\nJARVIS: {answer}\n")

            if intent == "exit":
                break

        except KeyboardInterrupt:
            print("\nJARVIS: Session stopped.")
            break

        except Exception as error:
            print("\nJARVIS: An internal error occurred.")
            print("Details:", error)
            print("")

if __name__ == "__main__":
    main()
