"""Validate configuration before any process or external effect starts."""

import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]


def read_environment(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or key in result or key != key.strip():
            raise ValueError(f"Invalid or duplicate environment key on line {number}")
        result[key] = value
    return result


def validate(values: dict[str, str]) -> list[str]:
    schema = json.loads(
        (ROOT / "infrastructure/compose/environment.schema.json").read_text(encoding="utf-8-sig")
    )
    errors = [
        f"Invalid setting: {'.'.join(str(part) for part in error.path) or 'environment'}"
        for error in Draft202012Validator(schema).iter_errors(values)
    ]
    # Provider and policy evidence validation is not implemented yet. Never permit
    # real delivery merely because someone supplied nonempty evidence identifiers.
    if values.get("PROVIDER_MODE") == "live" or values.get("APP_ENV") == "production":
        errors.append("Live/production startup requires the unimplemented release-evidence gate")
    if values.get("LIVE_PAYMENTS_ENABLED") == "true":
        errors.append("Live delivery is disabled until release-evidence verification exists")
    # Account email may use a real relay, but never without credentials or TLS.
    if values.get("LIVE_EMAIL_ENABLED") == "true" and (
        not values.get("SMTP_USERNAME")
        or not values.get("SMTP_PASSWORD")
        or "true" not in (values.get("SMTP_USE_TLS"), values.get("SMTP_USE_SSL"))
    ):
        errors.append("Live email requires SMTP_USERNAME, SMTP_PASSWORD and TLS")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        errors = validate(read_environment(args.path))
    except (OSError, ValueError) as error:
        print(f"Cannot validate environment: {type(error).__name__}")
        return 1
    for message in errors:
        print(message)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
