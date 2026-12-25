"""Pack the page and the drive into one file that opens anywhere. python -m drive.build"""

import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def page():
    from .signals import pack, signals

    read = lambda name: (HERE / name).read_text(encoding="utf-8")  # noqa: E731
    font = lambda name: base64.b64encode((HERE / "page" / name).read_bytes()).decode()  # noqa: E731
    code = re.sub(r"^export ", "", read("decide.js") + read("page/page.js"), flags=re.M)
    out = read("page/source.html")
    for key, value in {"@@SHOW@@": font("OleoScript.woff2"), "@@TEXT@@": font("Saira.woff2"), "@@DATA@@": pack(signals()), "@@CODE@@": code}.items():
        out = out.replace(key, value)
    return out


if __name__ == "__main__":
    (HERE / "index.html").write_text(page(), encoding="utf-8", newline="\n")
