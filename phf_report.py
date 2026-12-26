"""Read-only diagnostics for the two pinned 2.62 stock images."""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import struct
import sys
import zlib

from stock import MODELS, check_image, stock_file

CATALOG = Path(__file__).with_name("stock_catalog.csv")
CATALOG_SHA256 = "702f6a963eb18179e7c4978d4e73cea78f53b4b125b19ead993bf8b8dbc03da9"
PRODUCTS = {code: model for model, (code, _) in MODELS.items()}


def load_catalog():
    raw = CATALOG.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError("Reference catalog differs from the verified 2.62 inventory.")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))


def verify(source):
    """Resolve a product shortcut or a file and repeat the stock round trip."""
    if source in PRODUCTS:
        model = PRODUCTS[source]
        path = Path.home() / "Downloads" / stock_file(model)
    else:
        path = Path(source).expanduser()
        with path.open("rb") as stream:
            digest = hashlib.sha256(stream.read(1_000_001)).hexdigest()
        model = next((m for m, (_, sha) in MODELS.items() if sha == digest), None)
        if not model:
            raise ValueError(f"{path.name} does not match either stock 2.62 image.")
        for other in MODELS:
            if other != model and path.name.casefold() == stock_file(other).casefold():
                raise ValueError(f"{path.name} is labeled for the wrong device.")
    return model, check_image(model, path)


def read_chunks(image):
    magic, size, kind = struct.unpack_from(">4sI4s", image)
    if magic != b"FORM" or kind != b"L6FF" or size + 8 != len(image):
        raise ValueError("Invalid stock container header.")
    chunks = {}
    position = 12
    while position < len(image):
        if len(image) - position < 8:
            raise ValueError("Incomplete chunk header.")
        tag, length = struct.unpack_from(">4sI", image, position)
        start = position + 8
        end = start + length
        position = end + (length % 2)
        if position > len(image) or tag in chunks:
            raise ValueError("Truncated or duplicate chunk.")
        chunks[tag] = image[start:end]
    if list(chunks) != [b"HEAD", b"dinf", b"data"]:
        raise ValueError("Unexpected stock chunk layout.")
    return chunks


def describe(model, image, view):
    chunks = read_chunks(image)
    product, digest = MODELS[model]
    lines = [f"{product}  {model}  2.62  |  {len(image):,} bytes  |  Stock round trip passed"]
    if view in ("summary", "chunks", "compression"):
        lines.append(f"SHA-256  {digest}")
        lines.append("FORM / L6FF   " + "   ".join(
            f"{tag.decode('ascii')} {len(content):,} bytes" for tag, content in chunks.items()
        ))
    if view in ("compression", "summary"):
        unpacked = zlib.decompress(chunks[b"data"])
        lines.append(f"Decompressed size  {len(unpacked):,} bytes")
    if view in ("HEAD", "dinf", "header"):
        if view == "header":
            lines.append(f"Container header  {image[:12].hex(' ')}")
            fields = ("HEAD", "dinf")
        else:
            fields = (view,)
        for field in fields:
            lines.append(f"{field}  {chunks[field.encode('ascii')].hex(' ')}")
    return "\n".join(lines)


def inventory(models):
    catalog = load_catalog()
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["product", "device", "stock_sha256", "source", *catalog[0]])
    for model in models:
        code, digest = MODELS[model]
        for row in catalog:
            writer.writerow([code, model, digest, "2.62 reference catalog", *row.values()])
    return output.getvalue()


def main(view="summary", argv=None):
    parser = argparse.ArgumentParser(description=f"Stock POD HD 2.62 {view} report")
    parser.add_argument("--pod", default="P25", help="P25 (default), P26, both, or a stock PHF path")
    if view == "inventory":
        parser.add_argument("--report", type=Path, help="Create a new CSV instead of printing it")
        parser.add_argument("--pod-out", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if view == "inventory" and args.pod_out is not None:
        parser.error("Firmware export is unavailable here. Use --report with a new .csv filename.")
    try:
        sources = ("P25", "P26") if args.pod == "both" else (args.pod,)
        verified = [verify(source) for source in sources]
        if view == "inventory":
            report = inventory([model for model, _ in verified])
            if args.report:
                if args.report.suffix.casefold() != ".csv":
                    raise ValueError("Choose a new .csv report filename.")
                with args.report.open("x", encoding="utf-8", newline="") as output:
                    output.write(report)
                print(f"Saved reference inventory to {args.report}")
            else:
                sys.stdout.write(report)
        else:
            print("\n\n".join(describe(model, image, view) for model, image in verified))
    except (OSError, ValueError, zlib.error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
