#!/usr/bin/env bash
# A pipeline run takes up to an hour, and PRs can merge into the branch meanwhile. This keeps
# what they merged: every file that changed on the branch since the run started (or since the
# last sync) is taken from the branch, replacing whatever the run had for it, so a run's commit
# can never undo merged work (hand-kept game files, new code, fixes to generated files).
#
#   take_merged_changes.sh start   remember the commit the run started from
#   take_merged_changes.sh sync    take the files merged since then
#
# The run's own output for a file it regenerates after a sync (games, race) is kept, because each
# sync moves the starting point forward to what it just took.
set -euo pipefail

base_file="${RUNNER_TEMP:-/tmp}/pipeline_base_commit"
branch="${GITHUB_REF_NAME:-main}"

case "${1:-}" in
  start)
    git rev-parse HEAD > "$base_file"
    ;;
  sync)
    base=$(cat "$base_file")
    git fetch -q origin "$branch"
    upstream=$(git rev-parse FETCH_HEAD)
    git diff --name-only --no-renames "$base" "$upstream" | while IFS= read -r path; do
      [ -n "$path" ] || continue
      if git cat-file -e "$upstream:$path" 2>/dev/null; then
        git checkout "$upstream" -- "$path"
      else
        git rm -q --cached --ignore-unmatch -- "$path"
        rm -f -- "$path"
      fi
      echo "Kept the branch's version of $path (merged during this run)"
    done
    echo "$upstream" > "$base_file"
    ;;
  *)
    echo "usage: $0 start|sync" >&2
    exit 2
    ;;
esac
