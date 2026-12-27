"""Offline regression checks. Requires stock P25 and P26 in a discovery folder."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, DSP, NAMES, PRE, discover
from slot_editor import Editor
from stock import MODELS, stock_file


class AmpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = discover()
        cls.banks = {device: Bank(device, cls.paths[device]) for device in MODELS}

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_discovery(self):
        first = self.folder / "app"
        second = self.folder / "downloads"
        first.mkdir()
        second.mkdir()
        self.assertEqual(discover((first, second)), {})
        for device in MODELS:
            target = first / stock_file(device)
            target.write_bytes(b"truncated")
            renamed = second / ("copy " + stock_file(device))
            shutil.copyfile(self.paths[device], renamed)
            self.assertEqual(discover((first, second))[device], renamed)
            shutil.copyfile(self.paths[device], target)
            self.assertEqual(discover((first, second))[device], target)
        with self.assertRaises(ValueError):
            Bank("HD500X", self.paths["HD Pro X"])

    def test_slots(self):
        for device, bank in self.banks.items():
            with self.subTest(device=device):
                self.assertEqual(len(bank.entries), 60)
                self.assertEqual(set(bank.entries), set(DSP))
                for dst in bank.entries:
                    for src in bank.entries:
                        fits = (dst.endswith(PRE) == src.endswith(PRE)
                                and bank.entries[dst].size >= bank.entries[src].size)
                        self.assertEqual(not bank.issue(dst, src), fits)
                for bad in [{}, {"Flip Top": "Class A-30TB"}, {"Flip Top": "Flip Top Pre"},
                            {"Flip Top": "Unknown"}, {"Unknown": "Flip Top"}, {"Flip Top": []}]:
                    with self.assertRaises(ValueError):
                        bank.assemble(bad)

    def test_export(self):
        for model, bank in self.banks.items():
            plan = {"Tweed B-Man Nrm": "Bomber Uber", "Tweed B-Man Nrm Pre": "Line 6 Doom Pre",
                    "Bomber Uber": "Super O"}
            target = self.folder / (model + ".phf.offline")
            report = bank.export(plan, target)
            side = Path(str(target)+".json")
            self.assertEqual(report, json.loads(side.read_text()))
            self.assertEqual(bank.load(side), plan)
            self.assertEqual(len(report["changes"]), 3)
            self.assertEqual(target.read_bytes(), bank.assemble(plan)[0])
            self.assertEqual(bank.source.read_bytes(), bank.image)
            other = next(b for m,b in self.banks.items() if m != model)
            with self.assertRaises(ValueError):
                other.load(side)
            with self.assertRaises(FileExistsError):
                bank.export(plan, target)
            side.unlink()
            with self.assertRaises(FileExistsError):
                bank.export(plan, target)
            self.assertFalse(side.exists())

    def test_editor(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root)
        root.update()
        for model in MODELS:
            editor.devices[model].invoke()
            root.update()
            self.assertFalse(editor.plan)
            editor.query.set("bomBER")
            root.update()
            self.assertEqual(editor.donors.selection(), ("Bomber Uber",))
            editor.assign_btn.invoke()
            self.assertEqual(editor.plan["Tweed B-Man Nrm"], "Bomber Uber")
            editor.modes[PRE].invoke()
            root.update()
            self.assertNotIn("Bomber Uber", editor.donors.get_children())
            editor.query.set("doom")
            editor.assign_btn.invoke()
            self.assertEqual(editor.plan["Tweed B-Man Nrm Pre"], "Line 6 Doom Pre")
            path = self.folder / (model + ".json")
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                editor.save()
            editor.restore()
            editor.undo()
            self.assertEqual(len(editor.plan), 2)
            editor.undo()
            editor.undo()
            self.assertFalse(editor.plan)
            with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
                editor.load()
            self.assertEqual(len(editor.plan), 2)
            image = self.folder / (model + ".phf.offline")
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(image)):
                editor.build_btn.invoke()
            self.assertTrue(image.exists())
            root.update()

    def test_drag(self):
        root = tk.Tk()
        root.attributes("-alpha", 0)
        self.addCleanup(root.destroy)
        editor = Editor(root)
        root.update()
        donors, slots = editor.donors, editor.slots
        sx, sy, _, _ = donors.bbox("Super O")
        dx, dy, _, _ = slots.bbox("Tweed B-Man Nrm")
        x = slots.winfo_rootx() + dx + 20 - donors.winfo_rootx()
        y = slots.winfo_rooty() + dy + 12 - donors.winfo_rooty()
        donors.event_generate("<ButtonPress-1>", x=sx+10, y=sy+10)
        root.update()
        donors.event_generate("<B1-Motion>", x=x, y=y)
        donors.event_generate("<ButtonRelease-1>", x=x, y=y)
        root.update()
        self.assertEqual(editor.plan, {"Tweed B-Man Nrm": "Super O"})

    def test_missing_files(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root, folders=[self.folder])
        root.update()
        self.assertIsNone(editor.bank)
        self.assertEqual(editor.build_btn["state"], "disabled")
        self.assertFalse(editor.donors.get_children())


if __name__ == "__main__":
    unittest.main(verbosity=2)
