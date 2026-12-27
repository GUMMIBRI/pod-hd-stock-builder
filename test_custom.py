"""Round trips through previously customized POD HD firmware, without a device."""
import hashlib
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch
import zlib

from bank import Bank, MODELS, SOURCES, discover
from firmware import inspect_file
from slot_editor import Editor


def section(tag, data):
    return tag + struct.pack(">I",len(data)) + data + bytes(len(data)%2)


def customized(bank, alias=False):
    """Independent fixture with a moved directory, custom name, extra row and opaque bytes."""
    payload = bytearray(bank.stream)
    base = payload.index(b"L6TD")
    directory = base + struct.unpack_from(">I",payload,base+28)[0]
    e = bank.entries["BF Double Nrm"]
    name = b"Custom 5150".ljust(32,b"\0")
    payload[e.start+48:e.start+80] = b"".join(name[n:n+4][::-1] for n in range(0,32,4))
    payload[e.end-1] ^= 1
    # Make a real 92nd row without displacing any descriptors or data.
    size = 91*16
    payload[directory-16:directory-16+size] = payload[directory:directory+size]
    struct.pack_into(">II", payload,base+24,92,directory-base-16)
    model = e if alias else bank.entries["Flip Top"]
    struct.pack_into(">4I",payload,directory-16+size,0x7FFFF,0,model.start-base,model.record-base)
    payload[500:508] = b"metadata"
    payload.extend(b"custom extension data")
    header = bytearray(bank.image[20:72])
    struct.pack_into(">I",header,16,len(payload))
    header[20:36] = hashlib.md5(payload,usedforsecurity=False).digest()
    details = bank.image[80:92]+struct.pack(">I",len(payload))
    chunks = (section(b"HEAD",header)+section(b"dinf",details)+section(b"TEST",b"keep this")
              +section(b"data",zlib.compress(payload,4))+section(b"TAIL",b"and this"))
    return b"FORM"+struct.pack(">I",len(chunks)+4)+b"L6FF"+chunks


class CustomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = discover()
        cls.banks = {d:Bank(d,cls.files[d]) for d in MODELS}

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)

    def test_reopen_twice_without_stock_or_sidecar(self):
        for device, original in self.banks.items():
            with self.subTest(device=device):
                first = self.tmp / (device+".phf.offline")
                original.export({"Tweed B-Man Nrm":"Super O"},first)
                Path(str(first)+".json").unlink()
                self.assertEqual(discover([self.tmp])[device],first)
                reopened = Bank(None,first)
                self.assertFalse(reopened.is_stock)
                self.assertEqual(reopened.label("Tweed B-Man Nrm"),"Super O")
                self.assertEqual(reopened.entries["Tweed B-Man Nrm"].capacity,
                                 original.entries["Tweed B-Man Nrm"].size)
                second = self.tmp / (device+"-second.phf.offline")
                plan = {"Tweed B-Man Nrm Pre":"Line 6 Doom Pre"}
                reopened.export(plan,second)
                side = Path(str(second)+".json")
                self.assertEqual(reopened.load(side),plan)
                with self.assertRaises(ValueError):
                    original.load(side)
                latest = Bank(device,second)
                self.assertEqual(latest.label("Tweed B-Man Nrm Pre"),"Line 6 Doom Pre")
                e = original.entries["Tweed B-Man Nrm Pre"]
                self.assertEqual(latest.stream[:e.start+4],reopened.stream[:e.start+4])
                self.assertEqual(latest.stream[e.end:],reopened.stream[e.end:])
                # The existing zero-filled space is enough to grow this slot again.
                image,_ = latest.assemble({"Tweed B-Man Nrm":"Bomber Uber"})
                first.write_bytes(image)
                self.assertEqual(Bank(None,first).label("Tweed B-Man Nrm"),"Bomber Uber")

    def test_opaque_content_and_custom_names_survive(self):
        for device, original in self.banks.items():
            with self.subTest(device=device):
                source = self.tmp/"renamed.bin"
                data = customized(original)
                source.write_bytes(data)
                bank = Bank(None,source)
                self.assertEqual(bank.device,device)
                self.assertEqual(len(bank.inventory),92)
                self.assertEqual(bank.label("BF Double Nrm"),"Custom 5150")
                self.assertNotIn("BF Double Nrm",bank.costs)
                image,_ = bank.assemble({"Tweed B-Man Nrm":"BF Double Nrm"})
                self.assertIn(section(b"TEST",b"keep this"),image)
                self.assertTrue(image.endswith(section(b"TAIL",b"and this")))
                target = self.tmp/"output.phf.free"
                target.write_bytes(image)
                result = Bank(None,target)
                self.assertEqual(result.label("Tweed B-Man Nrm"),"Custom 5150")
                e = original.entries["Tweed B-Man Nrm"]
                self.assertEqual(bank.stream[:e.start+4],result.stream[:e.start+4])
                self.assertEqual(bank.stream[e.end:],result.stream[e.end:])
                self.assertEqual(source.read_bytes(),data)
                self.assertTrue(bank.issue("Flip Top","Super O"))

    def test_shared_slot_and_changed_source(self):
        source = self.tmp/"test.phf"
        original = self.banks["HD500X"]
        source.write_bytes(customized(original,alias=True))
        bank = Bank(None,source)
        self.assertTrue(bank.entries["BF Double Nrm"].shared)
        with self.assertRaisesRegex(ValueError,"Shared"):
            bank.assemble({"BF Double Nrm":"Super O"})
        source.write_bytes(original.image)
        with self.assertRaisesRegex(ValueError,"Source file changed"):
            bank.assemble({"Tweed B-Man Nrm":"Super O"})

    def test_unfamiliar_record_kept_during_edit(self):
        original = self.banks["HD Pro X"]
        e = original.entries["BF Double Nrm"]
        stream = bytearray(original.stream)
        stream[e.record:e.record+4] = b"USER"
        source = self.tmp/"extended.phf"
        source.write_bytes(original.container.replace(stream))
        bank = Bank(None,source)
        self.assertNotIn("BF Double Nrm",bank.entries)
        self.assertEqual(len(bank.entries),59)
        out,_ = bank.assemble({"Tweed B-Man Nrm":"Super O"})
        source.write_bytes(out)
        self.assertEqual(Bank(None,source).stream[e.start:e.end],stream[e.start:e.end])

    def test_old_project_and_invalid_files(self):
        original = self.banks["HD500X"]
        project = self.tmp/"old.json"
        plan = {"Tweed B-Man Nrm":"Super O"}
        project.write_text(json.dumps(dict(format="pod-bank/1",device=original.device,
                                          stock=original.digest,assignments=plan)))
        self.assertEqual(original.load(project),plan)
        source = self.tmp/"unrecognized.bin"
        for bad in [b"", b"opaque", original.image[:-1], original.image[:40]+bytes(16)+original.image[56:]]:
            source.write_bytes(bad)
            self.assertTrue(inspect_file(source))
            with self.assertRaises(ValueError):
                Bank(None,source)
        stream = bytearray(original.stream)
        base = stream.index(b"L6TD")
        directory = base+struct.unpack_from(">I",stream,base+28)[0]
        struct.pack_into(">I",stream,directory+12,0xFFFFFFFF)
        source.write_bytes(original.container.replace(stream))
        with self.assertRaisesRegex(ValueError,"Invalid offsets"):
            Bank(None,source)

    def test_experimental_tmf(self):
        if not all(m in self.files for m in SOURCES):
            self.skipTest("Optional reference TMF files unavailable")
        for model in SOURCES:
            lines = inspect_file(self.files[model])
            self.assertIn("AngelPBall",lines)
            self.assertIn("MississippiCriminal",lines)

    def test_editor_open_preserves_drafts_and_uses_embedded_names(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root,folders=[self.tmp])
        source = self.tmp/"my image.phf.free"
        source.write_bytes(customized(self.banks["HD Pro X"]))
        with patch("tkinter.filedialog.askopenfilename",return_value=str(source)):
            editor.open_btn.invoke()
        root.update()
        self.assertEqual(editor.device,"HD Pro X")
        self.assertIn("Custom 5150",editor.slots.item("BF Double Nrm","values"))
        editor.query.set("5150")
        self.assertEqual(editor.donors.get_children(),("BF Double Nrm",))
        editor.assign()
        self.assertIn("Custom 5150",editor.slots.item("Tweed B-Man Nrm","values"))
        with patch("tkinter.filedialog.askopenfilename",return_value=str(self.files["HD Pro X"])), \
             patch("tkinter.messagebox.askyesno",return_value=False):
            editor.open_btn.invoke()
        self.assertEqual(editor.bank.source,source)
        self.assertTrue(editor.plan)
        bad = self.tmp/"mystery.bin"
        bad.write_bytes(b"unknown")
        with patch("tkinter.filedialog.askopenfilename",return_value=str(bad)), \
             patch.object(editor,"inspect") as inspect:
            editor.open_btn.invoke()
            inspect.assert_called_once()
        self.assertEqual(editor.bank.source,source)
        self.assertTrue(editor.plan)


if __name__ == "__main__":
    unittest.main(verbosity=2)
