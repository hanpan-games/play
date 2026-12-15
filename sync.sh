#!/bin/sh
# Copy the three web apps into this published folder. Run before committing.
cd "$(dirname "$0")"
# game page closed 2026-12-15: uncomment to publish again
# rsync -a --delete --delete-excluded --exclude build.py --exclude "server*" --exclude "*.db" --exclude "*.log" --exclude "index_v*.html" ../tap-stop/ tap-stop/
rsync -a --delete --exclude build.py ../subway-more/ subway-more/
rsync -a --delete --exclude build.py ../nearby-toilet/ nearby-toilet/
