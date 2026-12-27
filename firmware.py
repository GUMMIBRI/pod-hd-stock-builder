"""Lossless outer-container handling and read-only inspection of other layouts."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import zlib

PRODUCT = {"HD500X": 0x140005, "HD Pro X": 0x140006}
LABELS = {code: name for name, code in PRODUCT.items()}
LABELS.update({0x200004: "Firehawk FX", 0x200005: "AMPLIFi TT", 0x200006: "Firehawk 1500"})
MAX_IMAGE = 32 * 1024 * 1024
MAX_STREAM = 64 * 1024 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def word(data, offset):
    require(0 <= offset <= len(data)-4, "Truncated field.")
    return struct.unpack_from(">I", data, offset)[0]


def checksum(data):
    return hashlib.md5(data, usedforsecurity=False).digest()


def read_image(path):
    with Path(path).open("rb") as handle:
        data = handle.read(MAX_IMAGE+1)
    require(len(data) <= MAX_IMAGE, "Large file. Only a summary is available.")
    return data


@dataclass(frozen=True)
class Container:
    image: bytes
    head: int
    data: int
    length: int
    product: int

    @classmethod
    def parse(cls, image):
        require(image[:4] == b"FORM" and image[8:12] == b"L6FF",
                "Unrecognized file format.")
        require(word(image, 4) + 8 == len(image), "Incorrect container length.")
        parts = {}
        pos = 12
        while pos < len(image):
            tag, count = image[pos:pos+4], word(image, pos+4)
            start = pos+8
            pos = start + count + (count & 1)
            require(pos <= len(image), "Truncated container section.")
            if tag in (b"HEAD", b"data"):
                require(tag not in parts, "Multiple header or data sections.")
                parts[tag] = start, count
        require(b"HEAD" in parts and b"data" in parts, "Missing header or data.")
        head, size = parts[b"HEAD"]
        data, count = parts[b"data"]
        require(size >= 36 and head < data, "Unrecognized header layout.")
        return cls(image, head, data, count, word(image, head+8))

    @property
    def device(self):
        return LABELS.get(self.product, f"Product 0x{self.product:08X}")

    def unpack(self):
        size = word(self.image, self.head+16)
        require(0 < size <= MAX_STREAM, "Unsupported payload length.")
        z = zlib.decompressobj()
        try:
            stream = z.decompress(self.image[self.data:self.data+self.length], size+1)
        except zlib.error as exc:
            raise ValueError("Cannot read compressed firmware.") from exc
        require(z.eof and not z.unused_data and len(stream) == size,
                "Incomplete compressed data or unexpected payload length.")
        require(checksum(stream) == self.image[self.head+20:self.head+36],
                "Payload checksum mismatch.")
        return stream

    def replace(self, stream):
        require(len(stream) == word(self.image, self.head+16), "Payload size changed.")
        compressed = zlib.compress(stream, 9)
        end = self.data + self.length
        # Keep every unrelated chunk, including custom chunks after the payload.
        padding = self.image[end:end+(self.length & 1)]
        require(not any(padding) or len(compressed) % 2, "Cannot preserve nonstandard alignment byte.")
        image = bytearray(self.image[:self.data])
        image.extend(compressed)
        if len(compressed) & 1:
            image.extend(padding or b"\0")
        image.extend(self.image[end+(self.length & 1):])
        require(len(image) <= MAX_IMAGE, "Result exceeds the editor's input size limit.")
        struct.pack_into(">I", image, 4, len(image)-8)
        image[self.head+20:self.head+36] = checksum(stream)
        struct.pack_into(">I", image, self.data-4, len(compressed))
        return bytes(image)


def experimental_names(stream):
    """Recognize embedded amp identifiers in the observed TMF string pools."""
    if not stream.startswith(b"L6IA") or len(stream) % 4:
        return []
    # TMF stores string bytes reversed within each 32-bit word.
    text = bytearray(len(stream))
    for i in range(4):
        text[i::4] = stream[3-i::4]
    end = text.find(b"\0AngelPBall\0")
    if end < 0:
        return []
    pool = text[max(0,end-8192):end+12]
    names = re.findall(rb"\0((?:HD_Amp|Line6|BritGain|BritPlexi|Deity|Bomber|Cali|ClassA|"
                       rb"Angel|Mississippi|Treadplate|Blackface|Match|Solo100|Gibtone|"
                       rb"SuperO|Citrus|Hiway|DoubleVerb|DoubleShow|BritJMPre|L6TubePreamp)"
                       rb"[A-Za-z0-9_]{0,40})(?=\0)", pool)
    return sorted({n.decode("ascii") for n in names})


def inspect_file(path):
    """Show a summary even when the input has no supported amp directory."""
    path = Path(path)
    size = path.stat().st_size
    lines = [path.name, f"{size:,} bytes"]
    if size > MAX_IMAGE:
        return lines + ["File exceeds the 32 MiB editing limit."]
    image = read_image(path)
    lines.append("SHA-256  " + hashlib.sha256(image).hexdigest())
    try:
        container = Container.parse(image)
        lines.append(f"Line 6  •  {container.device}  •  Version field {word(image,container.head+4):08X}")
        stream = container.unpack()
        lines.append(f"Payload verified  •  {len(stream):,} bytes")
        names = experimental_names(stream)
        if names:
            lines.extend(["", "Possible amp names found in text • Partial list, no model conversion", *names])
    except ValueError as exc:
        lines.append(str(exc))
    return lines
