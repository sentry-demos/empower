#!/bin/bash

# Installs the git hooks that keep local.env up to date with .local.env.base.
# It copies these files from _bin/ to the git hooks directory:
#   post-checkout, post-merge, merge-local-env
# It uses copies and not symlinks, because after you check out an older branch,
# _bin/ contains the older scripts.
# Safe to run more than one time.

set -e

REPO_ROOT=$(git rev-parse --show-toplevel)
BIN_DIR="$REPO_ROOT/_bin"
# --git-path also works in a git worktree, where .git is a file.
HOOKS_DIR=$(cd "$REPO_ROOT" && mkdir -p "$(git rev-parse --git-path hooks)" && cd "$(git rev-parse --git-path hooks)" && pwd)

changed=false
for name in post-checkout post-merge merge-local-env; do
    source_file="$BIN_DIR/$name"
    target_file="$HOOKS_DIR/$name"
    if [ ! -f "$source_file" ]; then
        echo "Warning: $source_file not found, skipping $name"
        continue
    fi
    # cmp follows symlinks, so a symlink from the old setup is also replaced.
    if [ -f "$target_file" ] && [ ! -L "$target_file" ] && cmp -s "$source_file" "$target_file"; then
        continue
    fi
    rm -f "$target_file"
    cp "$source_file" "$target_file"
    chmod +x "$target_file"
    echo "✓ Installed $name in $HOOKS_DIR"
    changed=true
done

if [ "$changed" = false ]; then
    echo "✓ Git hooks are already installed"
fi
echo "  • post-merge    - Runs after git merge, git pull (without --rebase)"
echo "  • post-checkout - Runs after git checkout, git switch, git pull --rebase, git clone"
echo "  Both rebuild local.env from .local.env.base and keep the values that you set."
