# Free HD • POD HD amp editor

Open a customized POD HD image, change one amp, and keep your earlier work. The editor reads the names and records in the file you open. You can start from an existing export without its project file or a stock copy.

**Research preview. Do not flash the exported files.** Device acceptance, on-device names, preset compatibility, DSP accounting after a swap, and audio are untested.

## Start

Use **Start HD Builder.cmd** in this source checkout with Python 3.11 and Tkinter on Windows. The [older Windows preview](https://github.com/GUMMIBRI/pod-hd-stock-builder/releases/tag/v0.2.0-preview.1) predates custom firmware import.

1. Click **Open firmware** or press Ctrl+O. Choose a .phf, .phf.offline or .phf.free file. Choose **All files** for another extension. The editor identifies the device from the file.
2. Look at **In file** for the current amp in each slot. **File details → All records** shows the full directory, including records outside the editable set.
3. Drag an amp from the library onto a slot. **Restore slot** returns to the amp in the opened file. **Changes only** shows this editing session's changes.
4. Choose **Build offline image** and pick a fresh filename. Open that new image directly the next time you want to change something.

**Save project** stores only your new assignments. To resume a project or a build report, open the same input firmware first, then click **Open project**. The editor checks the input fingerprint to avoid applying assignments to another version. Old projects still work with their original firmware.

## Supported files

| Tested HD layout | Example original filename |
| --- | --- |
| POD HD500X | P25-2.62.00.phf |
| POD HD Pro X | P26-2.62.00.phf |

The editor searches beside the app, in its `firmware` subfolder and in Downloads. At startup it prefers a known original, then a compatible custom file. **Open firmware** always uses your explicit selection. **File details → Rescan** looks for missing files while keeping your open work.

Editing is available on compatible HD500X and HD Pro X images with the recognized HD amp directory. The editor recognizes up to 30 full and 30 preamp destinations by menu ID. It preserves added records, other sections, and unfamiliar data outside the selected records. Shared destinations are read-only. A new name does not prove which model is running on hardware.

Other formats open in **Experimental • Read only**. This includes unverified HD300, HD400 and HD500 layouts. Compatible Firehawk and AMPLIFi TMF files also show a partial list of possible amp identifiers. Unknown formats receive a file summary. Closing inspection returns to your existing project. There is no NAM runtime or conversion. Files over 32 MiB receive a summary only. The editor limits decompressed payloads to 64 MiB.

## Choose your amps

1. Select your device, then **Full** or **Pre**. Each device keeps its own project in memory.
2. Select a slot on the left. The library shows amps in the opened image, numbered by source slot so you can tell duplicates apart. Search by name or clear **Fits** to see larger candidates and their byte overage.
3. Drag a library amp onto a slot, double-click a library row, or click **Assign amp**. For example, try Bomber Uber in the Tweed B-Man Nrm full slot. Its preamp is 552 bytes too large for the corresponding Pre slot. Select the Pre tab to make a separate choice.
4. **Undo** reverses the last edit for the selected device. Ctrl+F searches, Ctrl+S saves and Ctrl+O opens firmware or a project.
5. **Save project** creates a new JSON file. **Build offline image** creates a new `.phf.offline` file plus a JSON report you can reopen as a project. Choose fresh names for each export.

## How the preview works

Each assignment uses the source record as it appeared when the file opened. The destination keeps its menu ID. The builder can reuse zero padding within a known allocation left by a smaller replacement. It checks the directory bounds and overlap, rebuilds the outer container, verifies the payload length and checksum, and reads back the assignments. It compares every other decompressed byte with the opened image. The JSON report records the changes and both image fingerprints.

Stock tools and the diagnostic scripts below still check exact originals. Pack activation is outside this editor.

### DSP estimates

The DSP column uses the HD500X 2.62 weights published by u/atheeleon in [r/line6](https://www.reddit.com/r/line6/s/naKC3X6fbV) and the [linked data table](https://drive.google.com/file/d/1laEnSCl8Rj4VihdVLWic7LCKyeiqY6yn/view). The reported baseline is 11.6 out of 100, leaving 88.4 units across two amps, two cabs and eight effects. The preview compares the stock weights for one selected amp at a time. **Fits** checks storage in bytes. A storage match gives no assurance about runtime DSP load. The Pro X has no verified weights in this source.

## Stock tools

Open **Stock tools** to use the original utility.

1. Select your POD. The Pro X observations are from the 23 December 2026 hardware report in the original local workshop. The HD500X has no saved live reading.
2. **Turn on HD check** opens a read-only file picker. **Choose CFG or AET** lets you review another file. Only the first 64 KiB of a CFG are examined. The app identifies a Monkey catalog or reports recognized HD field names in text. AET identification uses the extension alone. No settings or license files are copied into a build or saved to a log.
3. **Build stock copy** saves a new file after verifying the exact stock SHA-256 for the selected device, rebuilding its compressed payload and comparing the result byte for byte. The app checks Downloads automatically. Use **Choose PHF** for another location. The originals are P26-2.62.00.phf for HD Pro X and P25-2.62.00.phf for HD500X. Neither is included.
4. **Open Line 6 License Manager** is optional. After confirmation this starts the installed program separately. That application may contact Line 6 or attached hardware. The builder supplies no file or account data.

## Pack status

The owner reports that Line 6 software writes the CFG and associates Hd1 with Metal and Hd3 with Bass. Hd2 is unconfirmed. The builder cannot tell which application wrote a supplied file, or verify that a purchase belongs to a particular device. Ownership and installation remain unverified for all three packs on both PODs. No firmware checks are changed. The next input needed for purchase verification is a documented Line 6 method for verifying a device-bound entitlement.

## Stock PHF diagnostics

Run these commands in the project folder with Python 3.11. The default input is P25 in Downloads. Use `--pod P26`, `--pod both`, or `--pod "path to a file.phf"` to change it. Each input must match a known stock SHA-256 and pass a byte-for-byte reconstruction.

```powershell
python -B parse_phf.py --pod both
python -B parse_phf2.py --pod P26
python -B build_custom.py --pod both --report inventory.csv
python -B test_phf_report.py
```

The summary reads the outer chunks and compressed data from the selected file. The inventory uses the verified image identity to select the **2.62 reference catalog**. The catalog comes from the December 23 model matrix (SHA-256 `f25816f9371dc4651ab66c5e65a133695f12365444428a64caa9c14d79acc556`). The two devices shared 91 model names, families and record hashes in that comparison. The reference hashes come from that earlier measurement. A listed model gives no indication of availability on a particular POD.

| Command | Output |
| --- | --- |
| `debug_phf.py` | Outer chunk sizes |
| `debug_phf2.py` | Chunk sizes and decompression summary |
| `debug_phf3.py`, `debug_phf4.py` | HEAD or dinf bytes |
| `debug_phf5.py` | Container and metadata headers |
| `debug_phf6.py`, `parse_phf.py` | Stock verification summary |
| `parse_phf2.py`, `build_custom.py` | Reference inventory on standard output or in a new CSV |

The legacy filename `build_custom.py` now opens the report command. The old `--pod-out` option never wrote firmware and now returns an explicit error. The report commands refuse to overwrite an existing CSV.

## Reproduce the offline checks

With both originals available, run `python -B -m unittest test_slots test_custom test_phf_report`. The tests generate temporary custom files for both devices, reopen them without a project, edit a different slot and compare the rest of the image. TMF name checks run when all three reference files are present. To rebuild the Windows preview with PyInstaller 6.22.3, run the following in PowerShell.

```powershell
python -m PyInstaller --onefile --windowed --name POD-HD-Amp-Editor --add-data "stock_catalog.csv:." "HD Builder.pyw"
```

The executable accepts `--self-test` to load both originals and verify one in-memory assignment per device, returning exit code zero on success.

With both original files in your Windows Downloads folder, run `python -B test_builder.py` from this directory. It uses a hidden window, temporary stock exports and synthetic file samples. The manager launch is mocked. See checks.log for the run results and SHA256SUMS.txt for the delivery hashes. Hardware, audio and activation were not tested in this run.
