import ctypes
import json
import os
import queue
import threading
import time
import tkinter as tk
from contextlib import closing
from pathlib import Path
from tkinter import font as tkfont, ttk, messagebox
import uuid
import sys
import subprocess
from PIL import Image, ImageDraw

import beacon
from questions import Inbox
from activity import Activity, merge
from session_list import SessionList, conversation_key, available_actions
from read_state import ReadStateMonitor
import antigravity

if sys.platform == "win32":
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        ctypes.windll.user32.SetProcessDPIAware()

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
        self.session_list = SessionList(beacon.HOME)
        self.receipts, self.read_busy = {}, set()
        self.read_monitor = ReadStateMonitor(beacon.HOME)
        self.antigravity = antigravity.Monitor(beacon.DATA)
        self.activity = Activity(beacon.HOME)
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
        for title, fn in [("打开会话列表", self.show_panel), ("隐藏悬浮条", self.hide), ("启用 Antigravity 提醒", self.enable_antigravity), ("设置外观", self.settings), ("退出会话灯", self.quit)]:
            self.menu.add_command(label=title, command=fn)
        self.canvas.bind("<Button-3>", lambda e:self.menu.tk_popup(e.x_root,e.y_root))
        entries = [("打开会话列表", self.show_panel), ("显示悬浮条", self.show),
                   ("隐藏悬浮条", self.hide), ("启用 Antigravity 提醒", self.enable_antigravity), ("设置外观", self.settings), ("退出会话灯", self.quit)]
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
        self.read_monitor.close()
        self.antigravity.close()
        self.tray.stop()
        self.root.destroy()

    def enable_antigravity(self):
        try:
            antigravity.install_hook(beacon.SCRIPT)
            messagebox.showinfo("会话灯 · Antigravity", "提醒钩子已启用。请在 Antigravity 继续或新开对话。\n问题与批准仍需回 Antigravity 处理。", parent=self.root)
        except (OSError, ValueError):
            messagebox.showerror("会话灯 · Antigravity", "无法安装提醒钩子，请检查 ~/.gemini/config/hooks.json 的格式与写入权限。", parent=self.root)

    def mark_read(self, sid):
        value = self.receipts.get(sid)
        if not value or not value["unread"] or sid in self.read_busy:
            return
        self.read_busy.add(sid)
        self.read_monitor.mark_read(sid, value["revision"])
        if self.panel is not None and self.panel.winfo_exists():
            self.populate()

    def read_events(self):
        while not self.read_monitor.events.empty():
            kind, sid, value = self.read_monitor.events.get_nowait()
            if kind in ("receipt", "marked"):
                self.receipts[sid] = value
                if kind == "marked":
                    self.read_busy.discard(sid)
            elif kind == "unavailable":
                self.receipts.clear()
            elif kind == "error":
                self.read_busy.discard(sid)
                self.receipts.pop(sid, None)
                messagebox.showinfo("会话灯 · 已读状态", value, parent=self.root)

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
            self.read_events()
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
            self.rows = merge(self.rows, self.activity.recent())
            for r in self.rows:
                r["questions"]=self.inbox.pending(r["id"],r["transcript"]) if self.session_list.is_main(r) else []
                r["title"]=self.names.get(r["id"]) or "未命名对话 · " + r["id"][:6]
                r["project"]=Path(r["cwd"]).name or "Codex"
            # Include hidden tracked main conversations in background read-state checks.
            self.read_monitor.track(r["id"] for r in self.rows if self.session_list.is_main(r))
            self.rows.extend(self.antigravity.rows)
            self.rows = self.session_list.select(self.rows, receipts=self.receipts)
            self.draw()
            key=(self.pref.get("full"),[(conversation_key(r),r["updated"],r["title"],r["questions"],r["unread"],r["id"] in self.read_busy) for r in self.rows])
            if self.panel is not None and self.panel.winfo_exists() and self.panel_key!=key:
                self.populate()
            self.panel_key=key
        finally:
            self.root.after(1000,self.refresh)

    def draw(self):
        row=self.rows[0] if self.rows else None
        state=row["state"] if row else "空闲"
        color=STATE.get(state,"#6da6ff")
        text="Codex · 等待会话"
        if row:
            name=row["title"]
            label=row["project"]+(" · "+name[:3]+("…" if len(name)>3 else "") if name else "")
            if row.get("provider") == "antigravity":
                label = "A · " + label
            seconds=int(max(0,(row["updated"] if state in ("已完成","已中断") else time.time())-row["started"]))
            text=f"{label} | {state}"
            if row["started"]:
                text += f" | 耗时 {seconds//60:02}:{seconds%60:02}"
        count=sum(len(r["questions"])+(r["state"]=="等待批准") for r in self.rows)
        c=self.canvas
        c.delete("all")
        scale = self.root.winfo_fpixels("1i") / 96
        if sys.platform == "win32" and hasattr(ctypes.windll.user32, "GetDpiForWindow"):
            scale = (ctypes.windll.user32.GetDpiForWindow(self.root.winfo_id()) or 96) / 96
        def px(value):
            return max(1, round(value * scale))
        text_id=c.create_text(px(24),px(19),anchor="w",text=text,font=("Microsoft YaHei UI",-px(14),"bold"),fill=FG)
        width=c.bbox(text_id)[2]+px(12)
        c.config(width=width+(px(8) if count else 0),height=px(36))
        c.create_line(px(16),px(19),width-px(16),px(19),width=px(31),fill=BG,capstyle="round")
        c.tag_raise(text_id)
        c.create_oval(px(10),px(15),px(18),px(23),fill=color,outline="")
        if count:
            c.create_oval(width-px(12),0,width+px(7),px(19),fill="#c63448",outline="")
            c.create_text(width-px(2),px(9),text=str(count) if count<100 else "99+",fill="white",font=("Segoe UI",-px(11),"bold"))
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
        self.panel.overrideredirect(True)
        self.panel.attributes("-topmost", True)
        surface = self.canvas.cget("bg")
        self.panel.configure(bg=surface)
        if sys.platform == "darwin":
            self.panel.attributes("-transparent", True)
        else:
            self.panel.attributes("-transparentcolor", surface)
        self.panel.bind("<Escape>", lambda _: self.panel.destroy())
        self.panel.bind("<FocusOut>", self.dismiss_panel)
        self.populate()
        self.panel.focus_force()

    def dismiss_panel(self, event):
        panel = self.panel
        if event.widget == panel:
            def check_focus():
                if panel.winfo_exists() and panel.focus_displayof() is None:
                    panel.destroy()
            panel.after_idle(check_focus)

    def position_panel(self, width, height):
        r = self.root
        left = min(max(0,r.winfo_x()), max(0,r.winfo_screenwidth()-width))
        top = r.winfo_y()-height-4
        if top < 0:
            top = min(r.winfo_y()+r.winfo_height()+4, r.winfo_screenheight()-height)
        self.panel.geometry(f"{width}x{height}+{left}+{max(0,top)}")

    def mode(self, full):
        if bool(self.pref.get("full")) != full:
            self.pref["full"] = full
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
        full = bool(self.pref.get("full"))
        unit = self.panel.winfo_fpixels("1i") / 96
        def px(value):
            return max(1, round(value * unit))

        family = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
        font = tkfont.Font(family=family, size=-px(12))
        bold = tkfont.Font(family=family, size=-px(12), weight="bold")
        width = px(344 if full and self.rows else 264)
        shell = tk.Canvas(self.panel, bg=self.canvas.cget("bg"), highlightthickness=0)
        shell.pack(fill="both", expand=True)
        shell.fonts = (font, bold)
        body = tk.Canvas(shell, width=width-px(16), bg=BG, highlightthickness=0)
        inner = width-px(16)

        def rounded(canvas, x, y, w, h, radius, fill, outline="", tags=()):
            r = min(radius, h/2, w/2)
            points = (x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,
                      x+w-r,y+h,x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y)
            return canvas.create_polygon(points, smooth=True, splinesteps=20,
                                         fill=fill, outline=outline, tags=tags)

        def action(canvas, tag, callback):
            canvas.tag_bind(tag, "<Button-1>", lambda _: callback())
            canvas.tag_bind(tag, "<Enter>", lambda _: canvas.configure(cursor="hand2"))
            canvas.tag_bind(tag, "<Leave>", lambda _: canvas.configure(cursor=""))

        def fit(text, space):
            if font.measure(text) <= space and bold.measure(text) <= space:
                return text
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo+hi+1)//2
                if bold.measure(text[:mid]+"…") <= space:
                    lo = mid
                else:
                    hi = mid-1
            return text[:lo]+"…"

        y = 0
        if not self.rows:
            body.create_text(px(8),px(14),anchor="w",text="等待新的 Codex 会话",
                             fill="#bdc1c6",font=font)
            y = px(28)
        for i, row in enumerate(self.rows):
            sid = str(uuid.UUID(row["id"]))
            card = f"card{i}"
            top = y
            middle = y+px(16)
            right = inner-px(4)
            for symbol, callback in [("↗", open_thread), ("✓", self.review), ("✉", self.mark_read)]:
                if symbol not in available_actions(row):
                    continue
                if symbol == "✉" and (row.get("unread") is not True or sid in self.read_busy):
                    continue
                tag = f"{i}{symbol}"
                rounded(body,right-px(24),y+px(4),px(23),px(24),px(7),"#373a40",tags=tag)
                body.create_text(right-px(12),middle,text=symbol,fill=FG,font=bold,tags=tag)
                action(body,tag,lambda fn=callback,s=sid:fn(s))
                right -= px(27)
            state = f"待回答 {len(row['questions'])}" if row["questions"] else row["state"]
            body.create_text(right-px(2),middle,anchor="e",text=state,fill="#9dddc8",font=font)
            source = "A" if row.get("provider") == "antigravity" else "C"
            title = source + " · " + " · ".join(filter(None,[row["project"],row["title"]]))
            left = px(7)
            if row.get("unread") is True:
                body.create_oval(left,middle-px(3),left+px(6),middle+px(3),fill="#3986ff",outline="")
                left += px(11)
            body.create_text(left,middle,anchor="w",text=fit(title,right-font.measure(state)-left-px(9)),fill=FG,font=bold)
            y += px(32)
            if full:
                detail = "\n".join(row["questions"]) or row["reply"] or row["cwd"]
                if row.get("provider") == "antigravity":
                    detail = (detail + "\n" if detail else "") + "请回 Antigravity 回答或审批；暂不支持精准跳转和已读同步。"
                if detail:
                    item = body.create_text(px(8),y,anchor="nw",width=inner-px(16),
                                            text=detail,fill="#cfd3d8",font=font)
                    y = body.bbox(item)[3]+px(8)
            rounded(body,0,top,inner,y-top,px(9),"#2a2c30",tags=card)
            body.tag_lower(card)
            y += px(3)

        visible = min(y,px(250 if full else 204))
        height = px(40)+visible
        rounded(shell,1,1,width-2,height-2,px(14),BG,"#515458")
        for i,label in enumerate(("简洁","完整")):
            x = px(8+i*46)
            tag = f"tab{i}"
            rounded(shell,x,px(7),px(42),px(22),px(11),"#365b53" if i==full else "#292b2e",tags=tag)
            shell.create_text(x+px(21),px(18),text=label,font=font,fill=FG,tags=tag)
            action(shell,tag,lambda mode=bool(i):self.mode(mode))
        shell.create_text(width-px(18),px(17),text="×",font=bold,fill="#bdc1c6",tags="close")
        action(shell,"close",self.panel.destroy)
        body.configure(height=visible,scrollregion=(0,0,inner,y),yscrollincrement=px(12))
        shell.create_window(px(8),px(33),window=body,anchor="nw")
        if y > visible:
            body.bind("<MouseWheel>", lambda e: body.yview_scroll(-1 if e.delta>0 else 1,"units"))
        self.position_panel(width,height)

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
