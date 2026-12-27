"""POD HD offline editor and original stock utility."""
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox
from stock import MODELS, PACKS, AMPS, stock_file, check_image, export_stock, describe_file

BG, CARD, TEXT, MUTED, GOLD, BLUE = "#131719","#21272b","#f5f3ed","#b9c6cb","#f3be6b","#a1e4ce"
MANAGER = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))/"Line6/Tools/Line 6 License Manager/L6LicenseManager.exe"

class Builder:
    def __init__(self, root):
        self.root=root
        root.title("POD HD   /   Stock builder")
        root.configure(bg=BG)
        root.resizable(True,True)
        self.model="HD Pro X"
        self.source=None
        self.active=False
        self.content=tk.Frame(root,bg=BG,padx=22,pady=14)
        self.content.pack(fill="both",expand=True)
        def row(host,bg=None,pad=0):
            frame=tk.Frame(host,bg=bg or host["bg"],padx=pad,pady=pad)
            frame.pack(fill="x",pady=4)
            return frame
        def label(host,text,color=TEXT,size=10,bold=False,**kw):
            l=tk.Label(host,text=text,fg=color,bg=host["bg"],font=("Segoe UI",size,"bold" if bold else "normal"),
                       justify="left",anchor="w",**kw)
            l.pack(fill="x",pady=1)
            return l
        def button(host,text,action,primary=False):
            bg=GOLD if primary else "#37444b"
            b=tk.Button(host,text=text,command=action,bg=bg,fg=BG if primary else TEXT,activebackground=BLUE,
                        activeforeground=BG,relief="flat",bd=0,padx=13,pady=6,font=("Segoe UI",10,"bold"),cursor="hand2",
                        disabledforeground="#8d979a",highlightthickness=0)
            b.pack(side="left",padx=(0,7))
            return b
        label(self.content,"POD HD     /     OFFLINE     /     2.62",GOLD,10,True)
        label(self.content,"Stock firmware builder",TEXT,20,True)
        devices=row(self.content)
        self.buttons={m:button(devices,m,lambda m=m:self.select(m)) for m in MODELS}
        self.snapshot=label(self.content,"",MUTED,10,wraplength=630)
        info=row(self.content,CARD,13)
        label(info,"HD model packs",TEXT,14,True)
        label(info,"Local file review only. Device licensing stays unchanged.",MUTED)
        bar=row(info)
        self.enable=button(bar,"Turn on HD check",self.turn_on,True)
        self.file=button(bar,"Choose CFG or AET",self.choose)
        self.file.config(state="disabled")
        self.result=label(info,"Off   ·   File review has not run.",GOLD,10,True,wraplength=605)
        self.lines=[]
        for pack,amp in zip(PACKS,AMPS):
            r=row(info)
            for txt,width,tint in [(pack,13,TEXT),(amp,18,MUTED),("Ownership unknown",22,GOLD),("",18,MUTED)]:
                l=tk.Label(r,text=txt,width=width,anchor="w",bg=CARD,fg=tint,font=("Segoe UI",10))
                l.pack(side="left")
            self.lines.append(l)
        label(info,"Reported CFG labels   ·   Hd1  Metal     /     Hd3  Bass     /     Hd2  Unconfirmed",MUTED,9,wraplength=605)
        self.manager=button(row(info),"Open Line 6 License Manager",self.open_manager)
        if not MANAGER.is_file():
            self.manager.config(state="disabled")
        stock=row(self.content,CARD,13)
        label(stock,"Main flash   /   Stock only",TEXT,14,True)
        label(stock,"Export requires an exact match to the original 2.62 image. No USB or device writes.",MUTED,9,wraplength=610)
        buttons=row(stock)
        button(buttons,"Choose PHF",self.pick)
        self.save=button(buttons,"Build stock copy",self.build)
        self.status=label(stock,"",BLUE,10,True,wraplength=605)
        self.select(self.model)

    def select(self,model):
        self.model=model
        for m,b in self.buttons.items():
            b.config(bg=BLUE if m==model else "#37444b",fg=BG if m==model else TEXT)
        pro=model=="HD Pro X"
        self.snapshot.config(text=("Dec 23, 2026   ·   Main flash 2.62   /   USB 1.04   ·   Saved Pro X observations" if pro
                                   else "HD500X   ·   No saved hardware reading. Firmware and USB versions unknown."))
        for l in self.lines:
            l.config(text="Absent in Edit" if pro else "No live check")
        self.attach(Path.home()/"Downloads"/stock_file(model))

    def attach(self,path):
        self.source=None
        self.save.config(state="disabled")
        try:
            check_image(self.model,path)
        except (OSError,ValueError) as exc:
            self.status.config(text=str(exc) if isinstance(exc,ValueError) else "Choose "+stock_file(self.model)+" to begin.")
            return
        self.source=Path(path)
        self.save.config(state="normal")
        self.status.config(text=self.source.name+"   ·   Original verified   ·   Byte-for-byte rebuild passed")

    def turn_on(self):
        self.active=True
        self.enable.config(text="HD check ON",state="disabled",bg=BLUE,disabledforeground=BG)
        self.file.config(state="normal")
        self.result.config(text="On   ·   Choose a file to identify its format. This check cannot activate packs.")
        self.choose()

    def choose(self):
        if not self.active:
            return
        path=filedialog.askopenfilename(title="Identify a local file",filetypes=[("Line 6 files","*.cfg *.aet")])
        if path:
            try:
                self.result.config(text=describe_file(path))
            except (OSError,ValueError) as exc:
                self.result.config(text=str(exc) if isinstance(exc,ValueError) else "File could not be read.")

    def open_manager(self):
        if not messagebox.askokcancel("Open Line 6 License Manager?",
            "This opens the installed legacy app separately. It may contact Line 6 or detect connected devices. No file will be passed to it."):
            return
        try:
            subprocess.Popen([str(MANAGER)],cwd=MANAGER.parent)
        except OSError:
            messagebox.showerror("License Manager","Could not open the installed application.")

    def pick(self):
        p=filedialog.askopenfilename(title="Choose "+stock_file(self.model),filetypes=[("Stock firmware","*.phf")])
        if p:
            self.attach(Path(p))

    def build(self):
        if not self.source:
            return
        p=filedialog.asksaveasfilename(title="Save a new, identical stock image",defaultextension=".phf",
                initialfile=stock_file(self.model).replace(".phf","-stock-copy.phf"),filetypes=[("Main firmware","*.phf")],confirmoverwrite=False)
        if p:
            try:
                if Path(p).suffix.lower()!=".phf":
                    raise ValueError("Choose a new filename ending in .phf.")
                export_stock(self.model,self.source,p)
                self.status.config(text="Verified stock copy saved   ·   "+Path(p).name)
            except FileExistsError:
                self.status.config(text="File already exists. Choose a new name. Nothing was replaced.")
            except (ValueError,OSError) as exc:
                self.status.config(text=str(exc))

if __name__=="__main__":
    import sys
    from slot_editor import Editor
    root=tk.Tk()
    testing = "--self-test" in sys.argv
    if testing:
        root.withdraw()
    editor=Editor(root, Builder)
    if testing:
        for device in MODELS:
            editor.select(device)
            root.update()
            if not editor.bank or len(editor.slots.get_children()) != 30:
                raise SystemExit(2)
            editor.put("Tweed B-Man Nrm", "Bomber Uber")
            editor.bank.assemble(editor.plan)
        root.destroy()
    else:
        root.mainloop()

