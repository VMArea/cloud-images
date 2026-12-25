"""Problems as files, one each with title, first step and detail. The image rollout reads the folder and sends the mail."""
import os
import re

NAME = re.compile(r"[a-z0-9][a-z0-9.-]{0,60}")


def line(text):
    return re.sub(r"[^ -~]", " ", str(text)).strip()[:500]


def report(folder, problems):
    """Writes the present problems and removes the solved ones. The file .seen shows that the service still runs."""
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        if not name.startswith(".") and name not in problems:
            os.unlink(os.path.join(folder, name))
    for name, parts in problems.items():
        if not NAME.fullmatch(name):
            raise ValueError(f"unusable problem name {name!r}")
        tmp = os.path.join(folder, ".part")
        with open(tmp, "w") as f:
            f.write("".join(line(p) + "\n" for p in parts))
        os.replace(tmp, os.path.join(folder, name))
    with open(os.path.join(folder, ".seen"), "w"):
        pass
