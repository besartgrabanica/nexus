#!/usr/bin/env python3
"""Start Nexus (local docker compose stack) and print the test login + link."""

import os
import subprocess
import time
import urllib.error
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
COMPOSE_PROJECT = "nexus"
COMPOSE_FILE = "docker-compose.local.yml"  # standalone local-preview stack (see its header comment)
URL = "http://localhost:3085"
USERNAME = "besartgrabanica"
PASSWORD = "besart"


def hyperlink(url: str) -> str:
    return f"\033]8;;{url}\033\\{url}\033]8;;\033\\"


def is_up() -> bool:
    try:
        urllib.request.urlopen(URL, timeout=2)
        return True
    except urllib.error.HTTPError:
        return True  # any HTTP response means the server answered
    except Exception:
        return False


def main() -> None:
    print("Starting Nexus...")
    subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, "-f", COMPOSE_FILE, "up", "-d"],
        cwd=APP_DIR,
        check=True,
    )

    for _ in range(30):
        if is_up():
            break
        time.sleep(1)
    else:
        print(f"Warning: {URL} did not respond in time - it may still be starting.")

    print()
    print("Nexus is ready:")
    print(f"  URL:      {hyperlink(URL)}")
    print(f"  Username: {USERNAME}")
    print(f"  Password: {PASSWORD}")


if __name__ == "__main__":
    main()
