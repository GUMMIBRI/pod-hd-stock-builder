"""Offline assignments relative to an immutable snapshot of the opened HD image."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import struct
import sys
from firmware import Container, PRODUCT, read_image, require, word
from phf_report import load_catalog
from stock import MODELS, stock_file

APP = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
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
    """Prefer stock for startup, then use the first readable custom HD image."""
    if folders is None:
        folders = (APP, APP / "firmware", Path.home() / "Downloads")
    targets = {name: (stock_file(name), digest) for name, (_, digest) in MODELS.items()}
    targets.update(SOURCES)
    by_digest = {digest: name for name, (_, digest) in targets.items()}
    by_filename = {filename.casefold(): name for name, (filename, _) in targets.items()}
    found = {}
    custom = {}
    for folder in folders:
        try:
            candidates = sorted(
                (p for p in folder.iterdir() if p.name.lower().endswith(
                    (".phf", ".tmf", ".phf.offline", ".phf.free"))),
                key=lambda p: (p.name.casefold() not in by_filename, p.name.casefold()),
            )
        except OSError:
            continue
        for path in candidates:
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                image = read_image(path)
                digest = hashlib.sha256(image).hexdigest()
                name = by_digest.get(digest)
                if name:
                    if by_filename.get(path.name.casefold(), name) == name:
                        found.setdefault(name,path)
                elif path.suffix.lower() != ".tmf":
                    device = Container.parse(image).device
                    if device in MODELS and device not in found and device not in custom:
                        Bank(device,path)
                        custom[device] = path
            except (OSError,ValueError):
                continue
    return {**custom, **found}


def unpack(image, device):
    container = Container.parse(image)
    require(container.device == device and device in PRODUCT, "Product mismatch")
    return container.unpack()


@dataclass(frozen=True)
class Entry:
    code: int
    start: int
    record: int
    end: int
    name: str
    capacity: int
    shared: bool

    @property
    def size(self):
        return self.end - self.record - 8


# IDs identify destinations even when their names, contents or directory order change.
FULL_IDS = (5,6,8,14,20,1,2,3,4,18,0,16,17,9,10,85,88,12,13,21,23,11,25,82,94,97,100,103,106,91)
SLOT_KEYS = {0x70000 + code + (27 if code < 32 else 1) * bool(suffix): name+suffix
             for code,name in zip(FULL_IDS,NAMES,strict=True) for suffix in ("",PRE)}
STOCK_SIZES = dict(zip(NAMES + tuple(n+PRE for n in NAMES), (
    5040,5424,5448,4032,5040,6128,6144,5448,5912,5840,4896,4264,6464,5984,6048,
    6456,6320,6016,6016,5312,5912,6464,5728,5200,5592,5672,6392,5776,6384,5320,
    3072,3504,3928,3568,3256,3952,3968,3488,3856,3984,3056,2928,4904,4072,4136,
    4224,3832,4296,4296,3880,4504,4728,4152,3680,3736,3744,4800,3776,4760,3248
), strict=True))


def embedded_name(stream, start):
    raw = b"".join(stream[p:p+4][::-1] for p in range(start+48, start+80, 4))
    text = raw.split(b"\0", 1)[0].decode("utf-8", errors="replace")
    return "".join(c if c.isprintable() else "?" for c in text).strip() or "(unnamed)"


def read_directory(stream):
    # A rebuilt image can have extra data either side of the model section.
    candidates = []
    require(stream.count(b"L6TD") <= 256, "Too many candidate amp directories.")
    pos = stream.find(b"L6TD")
    while pos != -1 and pos+40 <= len(stream):
        count, offset, _, limit = struct.unpack_from(">4I", stream, pos+24)
        if 1 <= count <= 4096 and 40 <= offset and offset+16*count <= limit <= len(stream)-pos:
            candidates.append((pos, count, pos+offset, pos+limit))
            require(len(candidates) == 1, "Ambiguous amp directories.")
        pos = stream.find(b"L6TD", pos+4)
    require(candidates, "No compatible HD amp directory found.")
    base, count, directory, limit = candidates[0]
    floor = directory + count*16
    records = []
    for i in range(count):
        code, _, descriptor, data = struct.unpack_from(">4I", stream, directory+i*16)
        start, record = base+descriptor, base+data
        require(floor <= start <= limit-80 and floor <= record <= limit-8,
                f"Invalid offsets in directory entry {i+1}.")
        end = record + 8 + word(stream, record+4)
        require(record+8 <= end <= limit, f"Invalid record length in entry {i+1}.")
        records.append((code,start,record,end))

    # Other rows may share a descriptor or data. Never edit through an alias.
    occurrences = Counter(row[0] for row in records)
    entries = {}
    inventory = []
    for index,(code,start,record,end) in enumerate(records):
        key = SLOT_KEYS.get(code)
        name = embedded_name(stream,start)
        if (occurrences[code] != 1 or start+80 > record or word(stream,start) != code
                or stream[record:record+4] != b"6SMD" or end == record+8):
            # A custom directory can include nonstandard rows alongside ordinary
            # HD amps. Keep them visible and account for their space, but do not
            # interpret their contents as interchangeable descriptors.
            key = None
        inventory.append((index+1, code, name, key))
        if key is None:
            continue
        boundary = limit
        shared = False
        for j,(_,h,r,e) in enumerate(records):
            if j == index:
                continue
            # Bound an opaque descriptor by its record, or at least its name area.
            for lo,hi in ((h,max(h+80,r)),(r,e)):
                if lo < end and hi > start:
                    shared = True
                if lo >= end:
                    boundary = min(boundary,lo)
        size = end-record-8
        capacity = size
        # Prior editor exports zero-fill smaller replacements. Reuse only the
        # original allocation, never alignment bytes or nonzero extensions.
        original_end = record+8+STOCK_SIZES[key]
        if end < original_end <= boundary and not any(stream[end:original_end]):
            capacity = STOCK_SIZES[key]
        entries[key] = Entry(code,start,record,end,name,capacity,shared)
    require(entries, "This image uses a different HD slot layout.")
    return entries, inventory


def read_bank(stream):
    return read_directory(stream)[0]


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
        self.source = Path(path)
        self.image = read_image(path)
        self.container = Container.parse(self.image)
        self.device = self.container.device
        require(self.device in PRODUCT, "Experimental format. No compatible HD editor for this product.")
        require(device is None or self.device == device, "Product mismatch")
        self.digest = hashlib.sha256(self.image).hexdigest()
        self.is_stock = self.digest == MODELS[self.device][1]
        self.stream = self.container.unpack()
        self.entries, self.inventory = read_directory(self.stream)
        self.costs = {}
        references = {row["model"]:row["reference_sha256"] for row in REFERENCE}
        for key, entry in self.entries.items():
            if (entry.name in DSP and hashlib.sha256(self.stream[entry.record:entry.end]).hexdigest()
                    == references[entry.name]):
                self.costs[key] = DSP[entry.name]

    def label(self, key):
        return self.entries[key].name

    def issue(self, target, source):
        if not isinstance(source, str) or target not in self.entries or source not in self.entries:
            return "Choose a slot in the opened image."
        a, b = self.entries[target], self.entries[source]
        if a.shared:
            return "Shared record. This slot is read-only."
        if target.endswith(PRE) != source.endswith(PRE) or a.record-a.start != b.record-b.start:
            return "Choose the same amp type."
        if b.size > a.capacity:
            return f"{a.name} needs {b.size-a.capacity:,} more bytes."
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
        require(type(doc) is dict and doc.get("device") == self.device and
                ((doc.get("format") == "pod-bank/1" and self.is_stock and doc.get("stock") == self.digest)
                 or (doc.get("format") == "pod-bank/2" and doc.get("source_sha256") == self.digest)),
                "Open the exact source image used for this project first.")
        self.validate(doc.get("assignments"))
        return doc["assignments"]

    def project(self, plan):
        self.validate(plan)
        return dict(format="pod-bank/2", device=self.device, source_sha256=self.digest,
                    source_filename=self.source.name,
                    assignments=dict(plan))

    def assemble(self, plan):
        self.validate(plan)
        require(plan, "Assign an amp before building.")
        require(read_image(self.source) == self.image, "Source file changed. Reopen it before building.")
        modified = bytearray(self.stream)
        for target, source in plan.items():
            dst, src = self.entries[target], self.entries[source]
            # Keep the menu ID. Always read from the original for multi-slot plans.
            blob = self.stream[src.start+4:src.end]
            end = dst.record+8+max(dst.size,src.size)
            modified[dst.start+4:end] = blob.ljust(end-dst.start-4, b"\0")
        result = self.container.replace(modified)
        after = unpack(result, self.device)
        require(after == modified, "Container round trip failed")
        actual = read_bank(after)
        require(actual.keys() == self.entries.keys(), "Slot layout changed during export.")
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
                end = max(entry.end,dst.end)
                reversed_stream[dst.start+4:end] = self.stream[dst.start+4:end]
                changes.append(dict(slot=name, previous_amp=dst.name, amp=src.name,
                                    parameter_bytes=src.size, padding_bytes=dst.capacity-src.size))
        require(reversed_stream == self.stream, "Unexpected change outside the selected slots")
        report = self.project(plan)
        report.update(changes=changes, output_sha256=hashlib.sha256(result).hexdigest(),
                      checks=f"{len(actual)} base entries reread. All other uncompressed bytes match the opened image.",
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
