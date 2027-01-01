"""Create private Docker settings and validate/start the complete local stack."""
import argparse
from pathlib import Path
import secrets
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    root = folder.parent.parent
    project_env = root / ".env"
    docker_env = folder / ".env"
    if not project_env.is_file():
        raise SystemExit("Create Legal_AI/.env with GROQ_API_KEY before starting Docker.")
    if not docker_env.exists():
        # Exclusive creation prevents accidentally replacing an existing DB password.
        with docker_env.open("x", encoding="utf-8") as file:
            file.write(f"POSTGRES_PASSWORD={secrets.token_hex(24)}\nAPP_PORT=8080\n")
        print("Created private Docker settings in backend/docker/.env.", flush=True)
    command = ["docker", "compose", "--env-file", str(project_env),
               "--env-file", str(docker_env), "-f", str(folder / "compose.yaml")]
    subprocess.run([*command, "config", "--quiet"], check=True)
    print("Compose configuration is valid.", flush=True)
    if args.validate_only:
        return
    subprocess.run([*command, "up", "-d", "--build", "--wait", "--wait-timeout", "900"], check=True)
    print("Stack started. Default URL: http://127.0.0.1:8080 (see APP_PORT if changed).")


if __name__ == "__main__":
    main()
