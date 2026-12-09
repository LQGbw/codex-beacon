import ctypes
import json
import os
import queue
import threading
import time
import tkinter as tk
from contextlib import closing
from pathlib import Path
from tkinter import ttk
import uuid
import sys
import subprocess
from PIL import Image, ImageDraw

import beacon
from questions import Inbox

BG, PANEL, FG = "#202124", "#303237", "#f6f7fa"
COLORS = {"鸢尾紫": "#6953ce", "孔雀青": "#068581", "珊瑚红": "#c24e42"}
STATE = {"已完成": "#37c87c", "等待批准": "#ffbd50", "空闲": "#9ca4ad"}


def open_thread(sid):
    url = "codex://threads/" + str(uuid.UUID(sid))
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", url])
    else:
        os.startfile(url)


def approve(event):
    win = tk.Tk()
    win.title("会话灯 · 审批 " + str(uuid.UUID(event["session_id"])))
    win.configure(bg=BG)
    win.attributes("-topmost", True)
    label = f"等待你批准 · {event.get('tool_name', '')}\n{event.get('cwd', '')}"
    tk.Label(win, text=label, bg=BG, fg=FG, justify="left", wraplength=400).pack(anchor="w", padx=12, pady=8)
    box = tk.Text(win, width=54, height=10, bg=PANEL, fg=FG, wrap="word")
    box.pack(fill="both", expand=True, padx=10)
    box.insert("1.0", json.dumps(event["tool_input"], ensure_ascii=False, indent=2))
    box.config(state="disabled")
    choice = []
    def allow():
        choice.append(True)
        win.destroy()
    ttk.Button(win, text="批准本次", command=allow).pack(side="right", padx=8, pady=8)
    ttk.Button(win, text="交给 Codex 处理", command=win.destroy).pack(side="right")
    win.bind("<Escape>", lambda _: win.destroy())
    win.after(55000, win.destroy)
    win.mainloop()
    return bool(choice)


def icon_image(shape, color, status):
    image = Image.new("RGBA", (64,64))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((1,1,62,62), radius=15, fill=color, outline="#eee", width=2)
    if shape == "星芒":
        d.polygon([(30,8),(36,23),(51,29),(36,35),(30,50),(24,35),(9,29),(24,23)], fill="white")
    else:
        d.polygon([(13,24),(30,10),(47,24)], fill="white")
        d.rectangle((21,28,39,34), fill="white")
        d.polygon([(24,38),(36,38),(40,52),(20,52)], fill="white")
    d.ellipse((42,42,63,63), fill=status, outline="white", width=3)
    return image


class Desktop:
    def __init__(self):
        self.root = r = tk.Tk()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        surface = "systemTransparent" if sys.platform == "darwin" else "#ff00ff"
        r.configure(bg=surface)
        if sys.platform == "darwin":
            r.attributes("-transparent", True)
        else:
            r.attributes("-transparentcolor", surface)
        beacon.DATA.mkdir(parents=True, exist_ok=True)
        self.config_file = beacon.DATA / "appearance.json"
        try:
            self.pref = json.loads(self.config_file.read_text("utf8"))
        except (OSError, ValueError):
            self.pref = {}
        self.inbox = Inbox(beacon.HOME)
        self.names, self.rows = {}, []
        self.name_stamp = None
        self.panel = None
        self.panel_key = None
        self.commands = queue.Queue()
        self.icon_key = None
        self.canvas = tk.Canvas(r, bg=surface, highlightthickness=0, height=36)
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.menu = tk.Menu(r, tearoff=False)
        for title, fn in [("打开会话列表", self.show_panel), ("隐藏悬浮条", self.hide), ("设置外观", self.settings), ("退出会话灯", self.quit)]:
            self.menu.add_command(label=title, command=fn)
        self.canvas.bind("<Button-3>", lambda e:self.menu.tk_popup(e.x_root,e.y_root))
        entries = [("打开会话列表", self.show_panel), ("显示悬浮条", self.show),
                   ("隐藏悬浮条", self.hide), ("设置外观", self.settings), ("退出会话灯", self.quit)]
        if sys.platform == "darwin":
            from mac_menu import MacMenu
            self.canvas.bind("<Button-2>", lambda e:self.menu.tk_popup(e.x_root,e.y_root))
            self.canvas.bind("<Control-Button-1>", lambda e:self.menu.tk_popup(e.x_root,e.y_root))
            self.tray = MacMenu(entries)
        else:
            import pystray
            def tray_action(fn):
                return lambda icon,item:self.commands.put(fn)
            menu = [pystray.MenuItem(t,tray_action(f),default=i==0) for i,(t,f) in enumerate(entries)]
            self.tray = pystray.Icon("CodexBeacon", icon_image("灯塔", COLORS["鸢尾紫"], "#aaa"),
                                     "会话灯", pystray.Menu(*menu))
            threading.Thread(target=self.tray.run, daemon=True).start()
        self.refresh()
        r.update_idletasks()
        x,y=self.pref.get("pos",(r.winfo_screenwidth()-r.winfo_width()-24,r.winfo_screenheight()-98))
        r.geometry(f"+{max(0,min(x,r.winfo_screenwidth()-r.winfo_width()))}+{max(0,min(y,r.winfo_screenheight()-40))}")
        if self.pref.get("hidden"):
            r.withdraw()
        self.poll()

    def save(self):
        self.config_file.write_text(json.dumps(self.pref,ensure_ascii=False),encoding="utf8")

    def poll(self):
        while not self.commands.empty():
            fn=self.commands.get()
            fn()
            if fn==self.quit:
                return
        self.root.after(100,self.poll)

    def press(self,e):
        self.anchor=(e.x_root,e.y_root,self.root.winfo_x(),self.root.winfo_y())
        self.moved=False

    def drag(self,e):
        x,y,left,top=self.anchor
        dx,dy=e.x_root-x,e.y_root-y
        if self.moved or abs(dx)+abs(dy)>5:
            self.moved=True
            self.root.geometry(f"+{max(0,left+dx)}+{max(0,top+dy)}")

    def release(self,e):
        if self.moved:
            self.pref["pos"]=[self.root.winfo_x(),self.root.winfo_y()]
            self.save()
        else:
            self.show_panel()

    def show(self):
        self.root.deiconify()
        self.pref["hidden"]=False
        self.save()

    def hide(self):
        self.root.withdraw()
        self.pref["hidden"]=True
        self.save()

    def quit(self):
        self.tray.stop()
        self.root.destroy()

    def settings(self):
        win=tk.Toplevel(self.root)
        win.title("会话灯 · 外观")
        for key,values in [("标志",["灯塔","星芒"]),("底色",list(COLORS))]:
            tk.Label(win,text=key).pack(anchor="w",padx=10)
            combo=ttk.Combobox(win,values=values,state="readonly")
            combo.set(self.pref.get(key,values[0]))
            combo.pack(padx=10,pady=4)
            def changed(event,k=key):
                self.pref[k]=event.widget.get()
                self.save()
            combo.bind("<<ComboboxSelected>>",changed)

    def refresh(self):
        try:
            index=beacon.HOME/"session_index.jsonl"
            if index.exists() and index.stat().st_mtime_ns!=self.name_stamp:
                stamp=index.stat().st_mtime_ns
                with index.open(encoding="utf-8-sig") as lines:
                    for line in lines:
                        try:
                            item=json.loads(line)
                            self.names[item["id"]]=item["thread_name"]
                        except (ValueError,KeyError):
                            pass
                self.name_stamp=stamp
            with closing(beacon.database()) as db:
                self.rows=[dict(r) for r in db.execute("SELECT * FROM sessions ORDER BY updated DESC")]
            for r in self.rows:
                r["questions"]=self.inbox.pending(r["id"],r["transcript"])
                r["title"]=self.names.get(r["id"],"")
                r["project"]=Path(r["cwd"]).name or "Codex"
            self.rows.sort(key=lambda r:(r["state"]=="等待批准",bool(r["questions"]),r["state"]!="已完成",r["updated"]),reverse=True)
            self.draw()
            key=(self.pref.get("full"),[(r["id"],r["updated"],r["title"],r["questions"]) for r in self.rows])
            if self.panel is not None and self.panel.winfo_exists() and self.panel_key!=key:
                self.populate()
            self.panel_key=key
        finally:
            self.root.after(1000,self.refresh)

    def draw(self):
        row=self.rows[0] if self.rows else None
        state=row["state"] if row else "空闲"
        color=STATE.get(state,"#6da6ff")
        text="Codex · 空闲"
        if row:
            name=row["title"]
            label=row["project"]+(" · "+name[:3]+("…" if len(name)>3 else "") if name else "")
            seconds=int(max(0,(row["updated"] if state=="已完成" else time.time())-row["started"]))
            text=f"{label} | {state} | 耗时 {seconds//60:02}:{seconds%60:02}"
        count=sum(len(r["questions"])+(r["state"]=="等待批准") for r in self.rows)
        c=self.canvas
        c.delete("all")
        text_id=c.create_text(24,19,anchor="w",text=text,font=("Microsoft YaHei UI",10,"bold"),fill=FG)
        width=c.bbox(text_id)[2]+12
        c.config(width=width+(8 if count else 0))
        c.create_line(16,19,width-16,19,width=31,fill=BG,capstyle="round")
        c.tag_raise(text_id)
        c.create_oval(10,15,18,23,fill=color,outline="")
        if count:
            c.create_oval(width-12,0,width+7,19,fill="#c63448",outline="")
            c.create_text(width-2,9,text=str(count) if count<100 else "99+",fill="white",font=("Segoe UI",8,"bold"))
        key=(self.pref.get("标志","灯塔"),COLORS.get(self.pref.get("底色"),COLORS["鸢尾紫"]),color)
        if self.icon_key!=key:
            self.tray.icon=icon_image(*key)
            self.icon_key=key
        self.tray.title=("会话灯 · "+text)[:63]

    def show_panel(self):
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.lift()
            return
        self.panel=tk.Toplevel(self.root)
        self.panel.title("会话灯")
        self.panel.attributes("-topmost",True)
        self.panel.configure(bg=BG)
        self.populate()
        self.panel.update_idletasks()
        x=max(0,min(self.root.winfo_x(), self.root.winfo_screenwidth()-self.panel.winfo_width()))
        y=max(0,self.root.winfo_y()-self.panel.winfo_height()-4)
        self.panel.geometry(f"+{x}+{y}")

    def mode(self):
        self.pref["full"]=not self.pref.get("full",False)
        self.save()
        self.populate()

    def review(self, sid):
        if sys.platform == "darwin":
            open_thread(sid)
            return
        api = ctypes.windll.user32
        api.FindWindowW.restype = ctypes.c_void_p
        window = api.FindWindowW(None, "会话灯 · 审批 " + sid)
        if window:
            api.ShowWindow(ctypes.c_void_p(window), 9)
            api.SetForegroundWindow(ctypes.c_void_p(window))
        else:
            open_thread(sid)

    def populate(self):
        for child in self.panel.winfo_children():
            child.destroy()
        full=self.pref.get("full",False)
        ttk.Button(self.panel,text="切到简洁" if full else "切到完整",command=self.mode).pack(anchor="e")
        canvas=tk.Canvas(self.panel,width=410 if full else 285,height=min(350,max(46,len(self.rows)*(84 if full else 36))),bg=BG,highlightthickness=0)
        scroll=ttk.Scrollbar(self.panel,orient="vertical",command=canvas.yview)
        scroll.pack(side="right",fill="y")
        canvas.config(yscrollcommand=scroll.set)
        canvas.pack(fill="both",expand=True)
        body=tk.Frame(canvas,bg=BG)
        canvas.create_window(0,0,window=body,anchor="nw",width=410 if full else 285)
        if not self.rows:
            tk.Label(body,text="等待新的 Codex 会话",bg=BG,fg=FG).pack(pady=8)
        for row in self.rows:
            line=tk.Frame(body,bg=PANEL)
            line.pack(fill="x",padx=3,pady=2)
            sid=str(uuid.UUID(row["id"]))
            tk.Button(line,text="↗",command=lambda s=sid:open_thread(s)).pack(side="right")
            if row["state"] == "等待批准":
                tk.Button(line,text="✓",command=lambda s=sid:self.review(s)).pack(side="right")
            state=f"待回答 {len(row['questions'])}" if row["questions"] else row["state"]
            tk.Label(line,text=state,bg=PANEL,fg="#a4e2c9").pack(side="right")
            title=" · ".join(filter(None,[row["project"],row["title"]]))
            tk.Label(line,text=title,anchor="w",bg=PANEL,fg=FG).pack(fill="x")
            if full:
                tk.Label(body,text=" · ".join(row["questions"]) or row["reply"] or row["cwd"],wraplength=385,justify="left",bg=BG,fg=FG).pack(anchor="w",padx=6)
        body.update_idletasks()
        canvas.config(scrollregion=canvas.bbox("all"))


def start():
    if sys.platform == "darwin":
        lock = beacon.claim_mac_instance()
        if lock is not None:
            with lock:
                Desktop().root.mainloop()
        return
    kernel=ctypes.windll.kernel32
    kernel.CreateMutexW.restype=ctypes.c_void_p
    mutex=kernel.CreateMutexW(None,False,beacon.MUTEX)
    if not mutex or kernel.GetLastError()==183:
        return
    try:
        Desktop().root.mainloop()
    finally:
        kernel.CloseHandle(ctypes.c_void_p(mutex))
