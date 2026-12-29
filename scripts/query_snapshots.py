#!/usr/bin/env python3
"""Read-only cross-machine query tool for Antigravity per-host snapshots."""

import argparse
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path


def get_snapshots_root() -> Path:
    return Path(__file__).resolve().parent.parent / "gemini_sync" / "snapshots"


def query_host_db(db_path: Path, host: str, cutoff_iso: str, keyword: str | None, limit: int) -> list[str]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    lines: list[str] = []
    try:
        if keyword:
            sql = """
                SELECT s.last_modified_time, substr(s.conversation_id, 1, 8), s.title, s.step_count,
                       substr(replace(replace(f.user_body, char(10), ' '), char(13), ' '), 1, 100)
                FROM conversations_fts f
                JOIN conversation_summaries s ON s.conversation_id = f.conversation_id
                WHERE conversations_fts MATCH ? AND s.last_modified_time >= ?
                GROUP BY s.conversation_id
                ORDER BY s.last_modified_time DESC
                LIMIT ?
            """
            rows = conn.execute(sql, (keyword, cutoff_iso, limit)).fetchall()
        else:
            sql = """
                SELECT last_modified_time, substr(conversation_id, 1, 8), title, step_count,
                       substr(replace(replace(preview, char(10), ' '), char(13), ' '), 1, 100)
                FROM conversation_summaries
                WHERE last_modified_time >= ?
                ORDER BY last_modified_time DESC
                LIMIT ?
            """
            rows = conn.execute(sql, (cutoff_iso, limit)).fetchall()

        for mtime, cid, title, steps, preview in rows:
            ts = str(mtime)[:19].replace("T", " ")
            t_str = title.strip() if title else "(untitled)"
            p_str = (preview or "").strip()
            lines.append(f"[{host}] [{ts}] ({cid}, steps={steps}) {t_str} | {p_str}")
    finally:
        conn.close()
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Query per-host Antigravity read-only snapshots.")
    parser.add_argument("--host", help="Filter by specific host name (default: all hosts)")
    parser.add_argument("--days", type=int, default=3, help="Look back N days (default: 3)")
    parser.add_argument("--keyword", help="Full-text search keyword (FTS5)")
    parser.add_argument("--limit", type=int, default=20, help="Max results per host (default: 20)")
    args = parser.parse_args()

    root = get_snapshots_root()
    if not root.exists():
        print(f"Snapshots directory not found: {root}")
        return

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    cutoff_iso = cutoff.strftime("%Y-%m-%d %H:%M:%S")

    hosts = sorted(d for d in root.iterdir() if d.is_dir())
    if args.host:
        hosts = [d for d in hosts if d.name.lower() == args.host.lower()]

    if not hosts:
        print("No matching host snapshots found.")
        return

    total = 0
    for hdir in hosts:
        db = hdir / "conversation_summaries.db"
        if not db.exists():
            continue
        rows = query_host_db(db, hdir.name, cutoff_iso, args.keyword, args.limit)
        print(f"=== {hdir.name} ({len(rows)} matched) ===")
        for line in rows:
            print(line)
        total += len(rows)

    print(f"Total: {total} conversation(s) from {len(hosts)} host(s) (since {cutoff_iso} UTC).")


if __name__ == "__main__":
    main()
