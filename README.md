# POD HD stock builder | 25 December 2026

This is an offline stock builder for HD Pro X and HD500X. No custom firmware or pack activation is included. The builder does not access a POD.

## Use

Extract the ZIP if necessary. Double-click **Start HD Builder.cmd** on Windows with Python 3.11 and Tkinter installed. Keep the files together.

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

With both original files in your Windows Downloads folder, run `python -B test_builder.py` from this directory. It uses a hidden window, temporary stock exports and synthetic file samples. The manager launch is mocked. See checks.log for the run results and SHA256SUMS.txt for the delivery hashes. Hardware, audio and activation were not tested in this run.
