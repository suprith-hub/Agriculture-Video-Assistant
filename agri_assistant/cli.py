"""Command line interface: `python -m agri_assistant.cli --help`."""

from __future__ import annotations

import argparse
import sys

from . import video
from .assistant import AgriAssistant
from .config import get_settings


def _report(assistant: AgriAssistant, diagnosis, question):
    print(diagnosis.markdown())
    soil = assistant.latest_soil()
    print("\n" + (soil.describe() if soil else "Soil sensors: not configured / no recent reading."))
    if question:
        print("\n" + assistant.ask(question, diagnosis, soil))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="agri_assistant", description="Agricultural Video Assistant")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("diagnose", help="diagnose a video or image file")
    d.add_argument("file")
    d.add_argument("-q", "--question", help="ask a follow-up question about the diagnosis")

    c = sub.add_parser("camera", help="diagnose from a live camera / stream URL")
    c.add_argument("--source", default="0", help="camera index (default 0) or RTSP/HTTP URL")
    c.add_argument("-q", "--question")

    sub.add_parser("sensors", help="print the latest soil sensor reading from ThingSpeak")

    args = p.parse_args(argv)
    assistant = AgriAssistant()

    if args.cmd == "sensors":
        soil = assistant.latest_soil()
        print(soil.describe() if soil else "No recent reading (check THINGSPEAK_CHANNEL_ID / key / gateway).")
        return 0 if soil else 1
    if args.cmd == "diagnose":
        _report(assistant, assistant.diagnose(args.file), args.question)
    else:
        s = get_settings()
        src = int(args.source) if args.source.isdigit() else args.source
        frames = video.grab_camera_frames(src, s.frames_sampled, s.frames_kept)
        _report(assistant, assistant.diagnose_frames(frames), args.question)
    return 0


if __name__ == "__main__":
    sys.exit(main())
