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

## Reproduce the offline checks

With both original files in your Windows Downloads folder, run `python -B test_builder.py` from this directory. It uses a hidden window, temporary stock exports and synthetic file samples. The manager launch is mocked. See checks.log for the run results and SHA256SUMS.txt for the delivery hashes. Hardware, audio and activation were not tested in this run.
