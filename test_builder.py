from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import tkinter as tk
from unittest.mock import patch
from stock import *
root=tk.Tk()
root.withdraw()
app=runpy.run_path(str(Path(__file__).with_name("HD Builder.pyw")))["Builder"](root)
with TemporaryDirectory() as temp:
    tmp=Path(temp)
    for m in MODELS:
        app.buttons[m].invoke()
        src=Path.home()/"Downloads"/stock_file(m)
        dst=tmp/stock_file(m)
        assert app.model==m and app.source==src and app.save['state']=='normal'
        with patch('tkinter.filedialog.asksaveasfilename',return_value=str(dst)):
            app.save.invoke()
            assert src.read_bytes()==dst.read_bytes()
            app.save.invoke()
            assert 'already exists' in app.status['text']
        app.attach(Path.home()/'Downloads'/stock_file(next(x for x in MODELS if x!=m)))
        assert app.source is None and app.save['state']=='disabled'
        bad=tmp/'bad.phf'
        bad.write_bytes(src.read_bytes()[:-1])
        app.attach(bad)
        assert app.save['state']=='disabled'
        print(m,'stock build verified, overwrite, wrong-device and truncated file rejected')
    cfg=tmp/'catalog.cfg'
    cfg.write_text('<monkey><hardwaredef/></monkey>')
    with patch('tkinter.filedialog.askopenfilename',return_value=str(cfg)):
        app.enable.invoke()
        assert app.active and 'catalog' in app.result['text'] and app.file['state']=='normal'
    unknown=tmp/'sample.cfg'
    unknown.write_text('HD Metal Pack = true')
    with patch('tkinter.filedialog.askopenfilename',return_value=str(unknown)):
        app.file.invoke()
        assert 'Unrecognized' in app.result['text']
    for encoding in ('utf-8-sig','utf-16'):
        unknown.write_text('  Hd3 = private\n;Hd2=ignored\nHd1=private\nHd10=ignored',encoding=encoding)
        with patch('tkinter.filedialog.askopenfilename',return_value=str(unknown)):
            app.file.invoke()
            assert 'Hd1, Hd3.' in app.result['text'] and 'private' not in app.result['text']
            assert 'unverified' in app.result['text']
    print('CFG field names only, UTF-8 and UTF-16, comments, unrelated keys and value redaction passed')
    with patch('tkinter.filedialog.askopenfilename',return_value=str(tmp/'test.aet')):
        app.file.invoke()
        assert 'unknown' in app.result['text']
    with patch('tkinter.messagebox.askokcancel',return_value=False),patch('subprocess.Popen') as launch:
        app.open_manager()
        launch.assert_not_called()
    for m in MODELS:
        app.select(m)
        assert check_image(m,app.source)==app.source.read_bytes()
    root.update_idletasks()
    print('HD check button, file selection and Manager cancel passed. Requested dimensions:',app.content.winfo_reqwidth(),app.content.winfo_reqheight())
root.destroy()
