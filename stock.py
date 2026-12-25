"""Offline, stock-only main flash validation. No USB, network or license interaction."""
import hashlib
import re
import zlib
from pathlib import Path

MODELS = {
    "HD Pro X": ("P26", "241cc72f2cf2f025b95d0eeca27683a44e407bf2c038c0e3bfcf1ff114ee2b52"),
    "HD500X": ("P25", "53b5c201cb990e47ebdfbc08fe33399429f58e2544ceabea660e5ffa14691c05"),
}
PACKS = ("HD Metal", "HD Vintage", "HD Bass")
AMPS = ("PV Panama", "A30 Fawn Brt", "SVT Brt")

def stock_file(model):
    return MODELS[model][0] + "-2.62.00.phf"

def check_image(model, path):
    with Path(path).open("rb") as f:
        original = f.read(1_000_001)
    if hashlib.sha256(original).hexdigest() != MODELS[model][1]:
        raise ValueError("This is not the verified 2.62 stock file for " + model + ".")
    size = int.from_bytes(original[100:104], "big")
    end = 104 + size
    stock_data = zlib.decompress(original[104:end])
    rebuilt = original[:104] + zlib.compress(stock_data, 9) + original[end:]
    if rebuilt != original:
        raise ValueError("Stock reconstruction differs from the original. Export stopped.")
    return rebuilt

def export_stock(model, source, target):
    data = check_image(model, source)
    target = Path(target)
    with target.open("xb") as f:
        f.write(data)
    if target.read_bytes() != data:
        raise OSError("The saved file failed verification. Do not use it.")
    return hashlib.sha256(data).hexdigest()


def describe_file(path):
    # Identify formats by name only. Do not interpret or retain setting values.
    path = Path(path)
    if path.suffix.casefold() == ".aet":
        return "Authorization file extension detected. Validity and device binding are unknown."
    if path.suffix.casefold() != ".cfg":
        raise ValueError("Select a CFG or AET file.")
    with path.open("rb") as stream:
        prefix = stream.read(65536).lower()
    if not prefix:
        raise ValueError("The selected file is empty.")
    if b"<monkey" in prefix and b"<hardwaredef" in prefix:
        return "Line 6 Monkey update catalog. This file lists products and releases. It cannot verify ownership."
    encoding = "utf-16" if prefix.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    names = set(re.findall(r"(?im)^[ \t]*hd([123])[ \t]*=", prefix.decode(encoding, errors="replace")))
    if names:
        fields = ", ".join("Hd" + n for n in sorted(names))
        return f"CFG fields found: {fields}. File origin and pack ownership remain unverified."
    return "Unrecognized CFG. No supported license verification is available for this file."
