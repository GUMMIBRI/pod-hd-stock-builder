"""Offline, stock-to-stock experiments for the 30 original HD amp pairs.

Adapted from the workshop's pro_bank and codec. Only pristine P25/P26 2.62
images are inputs. A project contains amp names, never binary edits.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import struct
import sys
import zlib

from phf_report import load_catalog, read_chunks
from stock import MODELS, check_image, stock_file

APP = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
PRODUCT = {"HD500X": 0x140005, "HD Pro X": 0x140006}
REFERENCE = load_catalog()
NAMES = tuple(row["model"] for row in REFERENCE[:30])
PRE = " Pre"
# Community HD500X 2.62 budget units, u/atheeleon • https://www.reddit.com/r/line6/s/naKC3X6fbV
FULL_COST = (19.7,20.3,18.3,12.3,21,21.1,21.1,21.2,20.1,21.1,18.6,17.8,20.5,20.1,20.4,
             20.8,20.8,20.4,20.4,19.1,20.2,19.6,21,18.9,19,19,20.9,21.6,20.8,20.6)
PRE_COST = (11.8,12.6,14.3,14.9,14.5,11.8,11.8,12,14,14.4,9.2,14.2,17.9,12,12.3,
            14.6,14.3,12.9,12.9,15,16.4,15.2,16.8,14.6,14.3,14.3,14.5,12.3,17.5,11.2)
DSP = dict(zip(NAMES + tuple(n + PRE for n in NAMES), FULL_COST + PRE_COST, strict=True))
SOURCES = {
    "Firehawk FX 1.30": ("Firehawk_FX_v1_30_00.tmf", "83853713851cf4cc96449d07dee11b6722b706ede4831020c765a26660c7cab0"),
    "Firehawk 1500 1.30": ("Firehawk_1500_v1_30_00.tmf", "571c94e8c41c856720bbb9ca54ea6ccb64badba1337002d2bd61215a23ef3f45"),
    "AMPLIFi TT 2.61": ("ToneMatchDesktop_v2_61_00.tmf", "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"),
}


def discover(folders=None):
    """Prefer the first verified file. An invalid duplicate cannot hide a valid one."""
    if folders is None:
        folders = (APP, APP / "firmware", Path.home() / "Downloads")
    targets = {name: (stock_file(name), digest) for name, (_, digest) in MODELS.items()}
    targets.update(SOURCES)
    by_digest = {digest: name for name, (_, digest) in targets.items()}
    by_filename = {filename.casefold(): name for name, (filename, _) in targets.items()}
    sizes = {912996, 915214, 1135120, 1079988, 711670}
    found = {}
    for folder in folders:
        try:
            candidates = sorted(
                (p for p in folder.iterdir() if p.suffix.lower() in (".phf", ".tmf")),
                key=lambda p: (p.name.casefold() not in by_filename, p.name.casefold()),
            )
        except OSError:
            continue
        for path in candidates:
            try:
                if path.is_symlink() or not path.is_file() or path.stat().st_size not in sizes:
                    continue
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                continue
            name = by_digest.get(digest)
            if name and name not in found and path.suffix.lower() == Path(targets[name][0]).suffix:
                if by_filename.get(path.name.casefold(), name) == name:
                    found[name] = path
    return found


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def word(data, offset):
    return struct.unpack_from(">I", data, offset)[0]


def checksum(data):
    return hashlib.md5(data, usedforsecurity=False).digest()


def unpack(image, device):
    chunks = read_chunks(image)
    require(word(image, 28) == PRODUCT[device], "Product mismatch")
    stream = zlib.decompress(chunks[b"data"])
    require(len(stream) == word(image, 36) and checksum(stream) == image[40:56],
            "Image length or checksum mismatch")
    return stream


@dataclass(frozen=True)
class Entry:
    code: int
    start: int
    record: int
    end: int
    name: str

    @property
    def size(self):
        return self.end - self.record - 8


def read_bank(stream):
    """Read just the original full and preamp pairs in the verified 2.62 layout."""
    base = len(stream) - 1_035_904
    require(stream[base:base+4] == b"L6TD" and word(stream, base+24) == 91, "Wrong catalog")
    directory = base + word(stream, base+28)
    entries = {}
    for i, name in enumerate(NAMES):
        for slot, label in ((i, name), (i+50, name+PRE)):
            code, _, start, record = struct.unpack_from(">4I", stream, directory + slot*16)
            start += base
            record += base
            end = record + 8 + word(stream, record+4)
            require(directory+91*16 <= start < record < end <= len(stream)
                    and word(stream, start) == code and stream[record:record+4] == b"6SMD",
                    "Invalid slot structure")
            raw = b"".join(stream[p:p+4][::-1] for p in range(start+48, start+80, 4))
            entries[label] = Entry(code, start, record, end, raw.split(b"\0")[0].decode("ascii"))
    ordered = sorted(entries.values(), key=lambda e: e.start)
    require(all(a.end <= b.start for a, b in zip(ordered, ordered[1:])), "Overlapping slots")
    return entries


def write_new(path, payload):
    with path.open("xb") as f:
        try:
            f.write(payload)
            f.flush()
        except OSError:
            f.close()
            path.unlink(missing_ok=True)
            raise


class Bank:
    def __init__(self, device, path):
        self.device = device
        self.source = Path(path)
        self.image = check_image(device, path)
        self.stream = unpack(self.image, device)
        self.entries = read_bank(self.stream)
        by_name = {row["model"]: row["reference_sha256"] for row in REFERENCE}
        for name, entry in self.entries.items():
            digest = hashlib.sha256(self.stream[entry.record:entry.end]).hexdigest()
            require(entry.name == name and digest == by_name[name], f"Unexpected stock record for {name}")

    def issue(self, target, source):
        if not isinstance(source, str) or target not in self.entries or source not in self.entries:
            return "Choose an original base amp."
        a, b = self.entries[target], self.entries[source]
        if target.endswith(PRE) != source.endswith(PRE) or a.record-a.start != b.record-b.start:
            return "Choose the same amp type."
        if b.size > a.size:
            return f"{target} needs {b.size-a.size:,} more bytes."
        return ""

    def validate(self, plan):
        require(type(plan) is dict, "Invalid assignments")
        for target, source in plan.items():
            problem = self.issue(target, source)
            require(not problem, problem)
            require(target != source, "Remove redundant assignments.")

    def load(self, path):
        require(path.stat().st_size < 65536, "Oversized project")
        doc = json.loads(path.read_text(encoding="utf-8"))
        require(type(doc) is dict and doc.get("format") == "pod-bank/1"
                and doc.get("device") == self.device and doc.get("stock") == MODELS[self.device][1],
                "Select a project for this device and firmware.")
        self.validate(doc.get("assignments"))
        return doc["assignments"]

    def project(self, plan):
        self.validate(plan)
        return dict(format="pod-bank/1", device=self.device, stock=MODELS[self.device][1],
                    assignments=dict(plan))

    def assemble(self, plan):
        self.validate(plan)
        require(plan, "Assign an amp before building.")
        require(hashlib.sha256(self.source.read_bytes()).hexdigest() == MODELS[self.device][1],
                "Stock file changed. Rescan the firmware folders.")
        modified = bytearray(self.stream)
        for target, source in plan.items():
            dst, src = self.entries[target], self.entries[source]
            # Keep the menu ID. Always read from the original for multi-slot plans.
            blob = self.stream[src.start+4:src.end]
            modified[dst.start+4:dst.end] = blob.ljust(dst.end-dst.start-4, b"\0")
        compressed = zlib.compress(modified, 9)
        image = bytearray(self.image[:104] + compressed + bytes(len(compressed) % 2))
        struct.pack_into(">I", image, 4, len(image)-8)
        image[40:56] = checksum(modified)
        struct.pack_into(">I", image, 100, len(compressed))
        result = bytes(image)
        after = unpack(result, self.device)
        require(after == modified, "Container round trip failed")
        actual = read_bank(after)
        reversed_stream = bytearray(after)
        changes = []
        for name, dst in self.entries.items():
            src = self.entries[plan.get(name, name)]
            entry = actual[name]
            require((entry.start, entry.record, entry.code) == (dst.start, dst.record, dst.code)
                    and entry.name == src.name and entry.size == src.size
                    and after[entry.start+4:entry.end] == self.stream[src.start+4:src.end]
                    and not any(after[entry.end:dst.end]), f"Readback failed for {name}")
            if name in plan:
                reversed_stream[dst.start+4:dst.end] = self.stream[dst.start+4:dst.end]
                changes.append(dict(slot=name, amp=src.name, parameter_bytes=src.size,
                                    padding_bytes=dst.size-src.size))
        require(reversed_stream == self.stream, "Unexpected change outside the selected slots")
        report = self.project(plan)
        report.update(changes=changes, output_sha256=hashlib.sha256(result).hexdigest(),
                      checks="60 base entries reread. All other uncompressed bytes match stock.",
                      status="Offline experiment only. Device acceptance, DSP limits and audio untested.")
        return result, report

    def export(self, plan, target):
        require(target.name.lower().endswith(".phf.offline"), "Use a new .phf.offline file.")
        image, report = self.assemble(plan)
        side = Path(str(target) + ".json")
        write_new(side, json.dumps(report, indent=2).encode())
        try:
            write_new(target, image)
        except Exception:
            side.unlink(missing_ok=True)
            raise
        require(target.read_bytes() == image, "Disk readback failed. Discard the export.")
        return report
