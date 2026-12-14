import os
import secrets

from remote.server import create_server


def main():
    host = os.environ.get("JARVIS_REMOTE_HOST", "127.0.0.1")
    port = int(os.environ.get("JARVIS_REMOTE_PORT", "8765"))
    api_key = os.environ.get("JARVIS_REMOTE_KEY")

    if not api_key:
        api_key = secrets.token_urlsafe(32)
        print("Temporary JARVIS access key:", api_key)

    server = create_server(
        host=host,
        port=port,
        api_key=api_key,
    )

    print(f"JARVIS remote server listening on {host}:{port}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping JARVIS remote server...")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
