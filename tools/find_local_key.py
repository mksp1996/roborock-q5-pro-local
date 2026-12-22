"""Read-only helper for an existing Home Assistant Roborock device cache.

Run on the HA host or over a local backup. No network calls.
Never paste the displayed key into a public issue or chat.
"""
import argparse
import json
from pathlib import Path


def walk(obj):
    if isinstance(obj, dict):
        key = obj.get("local_key") or obj.get("localKey")
        if isinstance(key, str) and len(key.encode()) == 16:
            yield obj.get("name", "Unbekannt"), obj.get("duid", ""), key
        for value in obj.values():
            yield from walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from walk(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("/config"))
    args = parser.parse_args()
    storage = args.config / ".storage"
    if not storage.is_dir():
        parser.exit(1, "Kein .storage-Ordner gefunden. --config prüfen.\n")
    found = set()
    for path in sorted(storage.glob("*roborock*")):
        if not path.is_file():
            continue
        try:
            values = list(walk(json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
        for name, duid, key in values:
            if key not in found:
                found.add(key)
                print(f"Gerät: {name} | ID: {duid} | Local Key: {key}")
    if not found:
        parser.exit(1, "Kein lokaler Schlüssel im vorhandenen Cache. Siehe README.\n")


if __name__ == "__main__":
    main()
