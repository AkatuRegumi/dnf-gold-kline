"""Merge real browser captures onto the newest repository history, without rebase.

A GitHub runner keeps two copies made at checkout: base and captured. The
collector may append observations to captured only. This module reads the
updated main checkout after 'git fetch && git reset --hard origin/main' and
adds only truly new captured samples and attempts.

No network access. No generated prices, time interpolation, or deletion of
existing remote samples. When another commit already captured this UTC hour,
the remote snapshot wins; the duplicate staged sample is not published.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path


def _load(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError(f"Invalid schema: {path.name}")
    return value


def _timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Missing quote or attempt timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _hour(row: dict) -> datetime:
    return _timestamp(row["observed_at"]).replace(minute=0, second=0, microsecond=0)


def _checked_rows(doc: dict, region: str) -> list[dict]:
    if doc.get("region") != region or not isinstance(doc.get("samples"), list):
        raise ValueError(f"Invalid history for {region}")
    rows = doc["samples"]
    prev = None
    for row in rows:
        if not isinstance(row, dict) or row.get("region", region) != region:
            raise ValueError(f"Invalid observation region for {region}")
        at = _timestamp(row["observed_at"])
        if prev is not None and at <= prev:
            raise ValueError(f"Unsorted or repeated observation timestamps for {region}")
        prev = at
    return rows


def _save(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def _region_ids(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = [r["id"] for r in data["regions"]]
    if len(ids) != 9 or len(set(ids)) != 9 or any(
            not isinstance(x, str) or not x.startswith("kua") for x in ids):
        raise ValueError("Unexpected region manifest")
    return ids


def _merge_quotes(base: dict, captured: dict, remote: dict, region: str) -> tuple[dict, int, int]:
    original = _checked_rows(base, region)
    staged = _checked_rows(captured, region)
    live = _checked_rows(remote, region)
    # Only additions in captured are ever eligible. Never rewrite old history
    # from a stale checkout; never accept untrusted replacement/corruption.
    if staged[:len(original)] != original:
        raise ValueError(f"Captured {region} history modified its original records")
    if live[:len(original)] != original:
        raise ValueError(f"Remote {region} history changed original records; manual reconciliation required")
    incoming = staged[len(original):]
    seen_hours = {_hour(row) for row in live}
    seen_times = {_timestamp(row["observed_at"]): row for row in live}
    merged = list(live)
    added = skipped = 0
    for row in incoming:
        at = _timestamp(row["observed_at"])
        if at in seen_times and seen_times[at] != row:
            raise ValueError(f"Conflicting content at {region} observation timestamp")
        if _hour(row) in seen_hours:
            skipped += 1
            continue
        merged.append(row)
        seen_hours.add(_hour(row))
        seen_times[at] = row
        added += 1
    if added:
        merged.sort(key=lambda row: _timestamp(row["observed_at"]))
        remote["samples"] = merged
    return remote, added, skipped


def _attempts(doc: dict) -> tuple[dict, dict]:
    regions = doc.get("regions")
    history = doc.get("history", {})
    if not isinstance(regions, dict) or not isinstance(history, dict):
        raise ValueError("Invalid collection status")
    return regions, history


def _merge_status(base: dict, captured: dict, remote: dict, ids: list[str]) -> bool:
    bregs, _ = _attempts(base)
    cregs, _ = _attempts(captured)
    rregs, rhistory = _attempts(remote)
    changed = False
    for region in ids:
        new = cregs.get(region)
        old = bregs.get(region)
        if new == old:
            continue
        if not isinstance(new, dict):
            raise ValueError(f"Missing new collection attempt for {region}")
        stamp = _timestamp(new["attempted_at"])
        if old and stamp < _timestamp(old["attempted_at"]):
            raise ValueError(f"Captured attempt predates baseline for {region}")
        current = rregs.get(region)
        # Keep the most recent true attempt summary without overwriting a
        # newer attempt committed by a different (or manual) runner.
        if not current or stamp > _timestamp(current["attempted_at"]):
            rregs[region] = new
            changed = True
        entries = rhistory.setdefault(region, [])
        if not isinstance(entries, list):
            raise ValueError(f"Invalid attempt history for {region}")
        key = json.dumps(new, sort_keys=True, ensure_ascii=False)
        if all(json.dumps(e, sort_keys=True, ensure_ascii=False) != key for e in entries):
            entries.append(new)
            entries.sort(key=lambda e: _timestamp(e["attempted_at"]))
            rhistory[region] = entries[-40:]
            changed = True
    return changed


def reconcile(base_dir: Path, captured_dir: Path, dest_dir: Path) -> dict:
    ids = _region_ids(base_dir / "regions.json")
    if _region_ids(captured_dir / "regions.json") != ids:
        raise ValueError("Captured region manifest differs from checkout")
    if _region_ids(dest_dir / "regions.json") != ids:
        raise ValueError("Remote region manifest changed; manual reconciliation required")

    # Validate ALL regions and status before writing ANY file; a mismatch
    # cannot leave a partially reconciled local checkout.
    writes: list[tuple[Path, dict]] = []
    added = skipped = 0
    for region in ids:
        path = f"{region}.json"
        remote, n, duplicates = _merge_quotes(
            _load(base_dir / path), _load(captured_dir / path),
            _load(dest_dir / path), region
        )
        added += n
        skipped += duplicates
        if n:
            writes.append((dest_dir / path, remote))
    base_status = _load(base_dir / "collection_status.json")
    stage_status = _load(captured_dir / "collection_status.json")
    live_status = _load(dest_dir / "collection_status.json")
    if _merge_status(base_status, stage_status, live_status, ids):
        writes.append((dest_dir / "collection_status.json", live_status))
    for path, data in writes:
        _save(path, data)
    return {"added": added, "duplicate_hour_skipped": skipped,
            "files_changed": len(writes)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Append only real captured DNF quotes onto newest origin/main")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--captured", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    stats = reconcile(args.base, args.captured, args.dest)
    print("CAPTURE_RECONCILE " + json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
