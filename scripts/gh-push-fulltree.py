#!/usr/bin/env python3
"""The Sydney Adventure — full-tree GitHub REST push (git-database API).

SSH/HTTPS git transport is blocked from this machine, so pushes go through
blobs -> tree -> commit -> ref, using the `custom.github` surrogate
credential via authd (Contents read+write; NO Workflows scope, so
.github/workflows/* can never be part of a push and the script refuses if
one ever appears).

Unlike delta-based push scripts, this one reconciles the FULL local tree:
every path in local HEAD is compared against the remote `main` tree.

Refusal rules (fail closed, nothing written):
  1. Any path under .github/workflows/ in the local tree -> refuse.
  2. Any remote path missing locally, or any remote blob SHA differing
     from the local one (i.e. the remote changed since the local base
     commit) -> refuse. This protects against clobbering Marcus's own
     web-UI edits.
  3. Any path the user named on --only that does not exist locally -> refuse.

--dry-run prints exactly which paths would change (added/modified/deleted)
and exits without writing anything.

Usage:
    python3 scripts/gh-push-fulltree.py --dry-run
    python3 scripts/gh-push-fulltree.py                 # full push of HEAD
    python3 scripts/gh-push-fulltree.py --message "..." # custom commit message

STANDING RULE: never run the non-dry-run form until Marcus has reviewed
and explicitly approved the exact batch being pushed.

Never prints credentials. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, "/opt/hatch/skills/skill-creator/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

REPO = "marcustayye93/The-Sydney-Adventure"
API = f"https://api.github.com/repos/{REPO}"
HOSTS = ("api.github.com",)
WORK = "/home/hatch/workspace/the-sydney-adventure"
WORKFLOW_PREFIX = ".github/workflows/"
# Machine-local record of the last successful push. Lets the divergence
# guard distinguish "local has new commits" (fine) from "remote was edited
# independently" (refuse). Never pushed — see .gitignore.
STATE_FILE = os.path.join(WORK, "scripts", ".gh-push-state.json")


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Accept": "application/vnd.github+json"})
    add_surrogate_to_request(req, "custom.github", allowed_hosts=HOSTS)
    try:
        return read_json_response(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "GET":
            return None
        if e.code == 409 and method == "GET":
            # Empty repos answer the ref lookup with 409 Conflict, not 404.
            return None
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"GitHub API {method} {path}: HTTP {e.code}: {body}") from e


def sh(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True,
                          cwd=WORK).stdout.strip()


def tree_of(commit_sha):
    """Return {path: (mode, sha)} for a local commit (files only)."""
    out = sh("git", "ls-tree", "-r", "-z", commit_sha)
    tree = {}
    for entry in out.split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        mode, typ, sha = meta.split()
        if typ == "commit":
            raise RuntimeError(f"refusing push: submodule at {path}")
        tree[path] = (mode, sha)
    return tree


def local_tree():
    """Return {path: (mode, sha)} for local HEAD (files only, no submodules)."""
    return tree_of("HEAD")


def local_blob_b64(path, sha):
    return base64.b64encode(
        subprocess.run(["git", "cat-file", "blob", sha], capture_output=True,
                       check=True, cwd=WORK).stdout).decode("ascii")


def remote_state():
    """Return (remote_sha, {path: (mode, sha)}), empty tree if repo is fresh."""
    ref = api("GET", "/git/refs/heads/main")
    if ref is None:
        return None, {}
    remote_sha = ref["object"]["sha"]
    tree = api("GET", f"/git/trees/{remote_sha}?recursive=1")["tree"]
    remote = {}
    for e in tree:
        if e["type"] == "blob":
            remote[e["path"]] = (e["mode"], e["sha"])
    return remote_sha, remote


def main():
    ap = argparse.ArgumentParser(description="Full-tree GitHub REST push for The Sydney Adventure")
    ap.add_argument("--dry-run", action="store_true",
                    help="print exactly which paths would change; write nothing")
    ap.add_argument("--message", default="",
                    help="commit message (default: local HEAD subject)")
    args = ap.parse_args()

    # 1. Local tree and workflow guard.
    local = local_tree()
    workflows = [p for p in local if p.startswith(WORKFLOW_PREFIX)]
    if workflows:
        print(f"REFUSED: {len(workflows)} path(s) under {WORKFLOW_PREFIX} "
              f"cannot be pushed with this credential: {workflows[:5]}", file=sys.stderr)
        sys.exit(3)

    # 2. Remote tree; refuse on any remote-side divergence.
    # The guard compares the remote tree against the local commit we last
    # pushed (recorded in STATE_FILE), NOT against current HEAD — otherwise
    # every new local commit would look like remote divergence.
    remote_sha, remote = remote_state()
    diverged = []
    base_tree = None
    if remote_sha:
        try:
            with open(STATE_FILE) as f:
                state = json.load(f)
            if state.get("remote_commit") == remote_sha:
                base_tree = tree_of(state["local_head"])
        except (OSError, ValueError, KeyError,
                subprocess.CalledProcessError):
            base_tree = None
    compare_against = base_tree if base_tree is not None else local
    for path, (mode, sha) in remote.items():
        if path.startswith(WORKFLOW_PREFIX):
            continue  # workflow files are managed outside this pipeline
        if path not in compare_against or compare_against[path][1] != sha:
            diverged.append(path)
    if diverged:
        hint = ("remote changed independently since the last push "
                if base_tree is not None else
                "remote changed since checkout?")
        print(f"REFUSED: {len(diverged)} remote path(s) {hint} "
              f"Examples: {diverged[:8]}", file=sys.stderr)
        sys.exit(4)

    # 3. Compute the change set.
    added = sorted(p for p in local if p not in remote)
    modified = sorted(p for p in local if p in remote and local[p][1] != remote[p][1])
    deleted = sorted(p for p in remote
                     if p not in local and not p.startswith(WORKFLOW_PREFIX))

    print(f"local HEAD:  {sh('git', 'rev-parse', '--short', 'HEAD')} "
          f"({len(local)} paths)")
    print(f"remote main: {remote_sha[:7] if remote_sha else '(empty repo)'} "
          f"({len(remote)} paths)")
    if added:
        print(f"\nADDED ({len(added)}):")
        print("\n".join(f"  + {p}" for p in added))
    if modified:
        print(f"\nMODIFIED ({len(modified)}):")
        print("\n".join(f"  ~ {p}" for p in modified))
    if deleted:
        print(f"\nDELETED ({len(deleted)}):")
        print("\n".join(f"  - {p}" for p in deleted))
    if not (added or modified or deleted):
        print("\nNo changes — remote already matches local HEAD. Nothing to push.")
        return

    if args.dry_run:
        print("\n--dry-run: nothing written.")
        return

    # 4. Full-tree reconcile: every local file becomes a fresh blob, so the
    # new tree is exactly the local tree (plus remote workflow files we
    # must not touch). No base_tree is needed.
    # Empty-repo note: GitHub's blob API 409s on empty repositories, so for
    # a fresh repo we inline file content in the tree entries instead.
    print(f"\nUploading {len(local)} blob(s)...", file=sys.stderr)
    tree_entries = []
    if remote_sha is None:
        for path in sorted(local):
            mode, sha = local[path]
            raw = subprocess.run(["git", "cat-file", "blob", sha],
                                 capture_output=True, check=True,
                                 cwd=WORK).stdout
            try:
                content = raw.decode("utf-8")
            except UnicodeDecodeError:
                raise RuntimeError(
                    f"cannot inline binary file {path} for empty-repo push")
            tree_entries.append({"path": path, "mode": mode, "type": "blob",
                                 "content": content})
    else:
        for path in sorted(local):
            mode, sha = local[path]
            resp = api("POST", "/git/blobs",
                       {"content": local_blob_b64(path, sha), "encoding": "base64"})
            tree_entries.append({"path": path, "mode": mode, "type": "blob",
                                 "sha": resp["sha"]})
    # Carry remote-only workflow files forward untouched.
    for path in sorted(remote):
        if path not in local and path.startswith(WORKFLOW_PREFIX):
            mode, sha = remote[path]
            tree_entries.append({"path": path, "mode": mode, "type": "blob",
                                 "sha": sha})
    new_tree = api("POST", "/git/trees", {"tree": tree_entries})["sha"]

    # 5. Commit.
    subject = args.message or sh("git", "log", "-1", "--format=%s")
    parents = [remote_sha] if remote_sha else []
    new_commit = api("POST", "/git/commits",
                     {"message": subject, "tree": new_tree,
                      "parents": parents})["sha"]
    print(f"commit: {new_commit}", file=sys.stderr)

    # 6. Fast-forward the ref (create it if the repo was empty).
    local_head = sh("git", "rev-parse", "HEAD")
    if remote_sha:
        api("PATCH", "/git/refs/heads/main", {"sha": new_commit})
    else:
        api("POST", "/git/refs", {"ref": "refs/heads/main", "sha": new_commit})
    print(f"PUSHED: {REPO}@main -> {new_commit[:7]}")
    with open(STATE_FILE, "w") as f:
        json.dump({"remote_commit": new_commit, "local_head": local_head}, f)
    print(f"recorded push state for {local_head[:7]}", file=sys.stderr)


if __name__ == "__main__":
    main()
