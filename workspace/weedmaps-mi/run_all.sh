#!/bin/bash
# Weedmaps step (see wm_pipeline.py). Then Joyology (Dutchie relay) stock counts. ~5-10 min.
cd "$(dirname "$0")" || exit 1
python3 -u wm_pipeline.py || exit 1
python3 -u qty_dutchie.py || echo "qty step failed (counts left as before)" >&2
exit 0
