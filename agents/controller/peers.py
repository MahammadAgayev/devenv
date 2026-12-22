#!/usr/bin/env python3
"""Print the live Claude Code sessions on this host as JSON, keyed by Rex block id.

scan.py runs this here, or on a remote host with `ssh HOST python3 - < peers.py`.
It reads Claude Code's own session registry (~/.claude/sessions/<pid>.json), the
REX_BLOCK of each process, and the last assistant message from the session log.
"""
import glob, json, os, platform, re, subprocess

HOME = os.path.expanduser("~")
LOG_TAIL = 300_000  # bytes: the last message is near the end of a long log


def rex_block(pid):
    try:
        if platform.system() == "Linux":
            env = open(f"/proc/{pid}/environ", "rb").read().split(b"\0")
            hit = [e for e in env if e.startswith(b"REX_BLOCK=")]
            return hit[0].decode().split("=", 1)[1] if hit else None
        out = subprocess.run(["ps", "-Eww", "-p", str(pid), "-o", "command="],
                             capture_output=True, text=True).stdout
        m = re.search(r"REX_BLOCK=(block:[0-9a-f-]+)", out)
        return m and m.group(1)
    except OSError:
        return None


def last_message(session_id):
    logs = glob.glob(f"{HOME}/.claude/projects/*/{session_id}.jsonl")
    if not logs:
        return {}
    with open(logs[0], "rb") as f:
        f.seek(max(0, os.path.getsize(logs[0]) - LOG_TAIL))
        lines = f.read().decode("utf-8", "replace").splitlines()
    out = {}
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") != "assistant":
            continue
        msg = e.get("message", {})
        if "ctx_tokens" not in out and msg.get("usage"):
            u = msg["usage"]
            out["ctx_tokens"] = sum(u.get(k, 0) for k in
                                    ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        text = [c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text"]
        if text and text[-1].strip():
            out.update(last=text[-1].strip()[-400:], last_ts=e.get("timestamp"), branch=e.get("gitBranch"))
            break
    return out


def main():
    peers = {}
    for f in glob.glob(f"{HOME}/.claude/sessions/*.json"):
        try:
            d = json.load(open(f))
            os.kill(d["pid"], 0)  # the registry keeps files of dead sessions
        except (OSError, ValueError, KeyError):
            continue
        blk = rex_block(d["pid"])
        if not blk:
            continue
        peers[blk] = {"peer": d.get("name"), "status": d.get("status"), "claude_session": d.get("sessionId"),
                      **last_message(d.get("sessionId"))}
    print(json.dumps(peers))


if __name__ == "__main__":
    main()
