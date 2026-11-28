#!/usr/bin/env python3
"""
LFD Viewer - extraction script

Reads the resource archives (RESOURCE/*.LFD) of an original LucasArts space sim
(X-Wing, 1993, or TIE Fighter, 1994) and writes the files shown by the pages of this tool
to extracted/<game>/ (images, films, sounds, music, 3D models; see README.md).
The code lives in the package lfdview/; this file is only the command line entry point.

The tool contains no game data. You need your own copy of the game.

Usage:
    python extract.py <game folder>              # folder that contains RESOURCE/
    python extract.py <game folder> --no-films   # images and sounds only (faster)
    python extract.py <game folder> --game xwing # skip automatic detection
    python extract.py <game folder> --jobs 4     # number of worker processes

Requires Python 3.8+ and Pillow (pip install pillow).
"""
import sys

try:
    import PIL.Image  # noqa: F401
except ImportError:
    sys.exit("Pillow is missing. Install it with:  pip install pillow")

from lfdview.cli import main

if __name__ == '__main__':
    main()
