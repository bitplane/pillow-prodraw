#!/bin/sh

set -e

# Variables
PROJECT_NAME=$(basename "$(pwd)")
MODULE_NAME=$(echo "$PROJECT_NAME" | tr '-' '_')
REPO_URL="ssh://git@github.com/bitplane/bitplane.net.git"
WEBSITE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/bitplane.net"
SRC_PATH="docs"
DEST_PATH="dev/python/$PROJECT_NAME"
COMMIT_MSG="Update $PROJECT_NAME docs"

# Build the pydocs
. .venv/bin/activate

mkdir -p docs/pydoc
cd src
pydoc-markdown -p "$MODULE_NAME" > ../docs/pydoc/index.md
cd ..

# Reuse the cached website checkout
if [ -d "$WEBSITE_DIR/.git" ]; then
    echo "Updating $WEBSITE_DIR..."
    git -C "$WEBSITE_DIR" pull --ff-only
else
    echo "Cloning $REPO_URL into $WEBSITE_DIR..."
    mkdir -p "$(dirname "$WEBSITE_DIR")"
    git clone --depth=1 "$REPO_URL" "$WEBSITE_DIR"
fi

# Set up the destination path
FULL_DEST_PATH="$WEBSITE_DIR/$DEST_PATH"

# Copy files from source to destination
echo "Copying files from $SRC_PATH to $FULL_DEST_PATH..."
mkdir -p "$FULL_DEST_PATH"
cp -r "$SRC_PATH/." "$FULL_DEST_PATH/"

# Remove symlinks in the destination
echo "Removing symlinks in $FULL_DEST_PATH..."
find "$FULL_DEST_PATH" -type l -exec rm {} +

# Replace symlinks with file contents
echo "Replacing symlinks with file contents..."
cd "$SRC_PATH"
find . -type l -exec sh -c 'cat "$1" > "$2/$1"' _ {} "$FULL_DEST_PATH" \;

# Commit and push
echo "Committing and pushing changes..."
cd "$WEBSITE_DIR"
git add "$DEST_PATH"
if ! git diff --cached --quiet -- "$DEST_PATH"; then
    git commit -m "$COMMIT_MSG"
fi
git push

echo "Docs published!"
