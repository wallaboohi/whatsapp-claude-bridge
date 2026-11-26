"""Hebrew niqqud (full vowel marks) for any text — owner 26.11.2026 ("ניקוד מלא בווצאפ כחלק ממנגנון ה🛞").

Usage: py -3.12 -X utf8 tools/nikud.py <utf8 text file>   (prints the text with niqqud; "-" reads stdin)
Needs Python 3.12 with `pip install nakdimon` (the package bundles the Nakdimon ONNX model; nakdimon-onnx on 3.13 has no model).
Used by the wheel (agent.read_other: a voice note's transcript is sent with niqqud) through agent.nikud_text()."""
import re
import sys


def nikud(text):
    from nakdimon.predict import predict
    from nakdimon import hebrew
    out = []
    for part in re.split(r"(\n+)", text):  # keep line breaks; non-Hebrew lines pass through untouched
        if re.search(r"[\u05d0-\u05ea]", part):
            part = predict(hebrew.remove_niqqud(part))
        out.append(part)
    return "".join(out)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "-"
    data = sys.stdin.read() if src == "-" else open(src, encoding="utf-8").read()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(nikud(data))
