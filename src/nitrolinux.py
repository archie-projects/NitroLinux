#!/usr/bin/env python3
"""NitroLinux - private NitroSense replacement for Acer Nitro V 16S.
  GUI (normal user, no password):  nitrolinux
  Root service (systemd):          nitrolinux.py --daemon   -> applies saved settings at boot/resume
"""
import os, sys, glob, json, socket, struct, threading, time, subprocess, fcntl

SOCK = "/run/nitrolinux.sock"
CFG  = "/etc/nitrolinux.json"
PROFILE, PROFILES = "/sys/firmware/acpi/platform_profile", "/sys/firmware/acpi/platform_profile_choices"
ROOTS = ["/sys/devices/platform/acer-wmi", "/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"]

def rd(p):
    try: return open(p).read().strip()
    except Exception: return None
def wr(p, v):
    try:
        with open(p, "w") as f: f.write(str(v))
        return True
    except Exception as e:
        print("write fail", p, v, e, flush=True); return False
def find(*pats):
    for pat in pats:
        r = sorted(glob.glob(pat))
        if r: return r[0]
    return None
def ps(name):
    return find(*[f"{r}/{d}/{name}" for r in ROOTS for d in ("nitro_sense", "predator_sense")])
def find_hidraw():
    for u in sorted(glob.glob("/sys/class/hidraw/hidraw*/device/uevent")):
        t = rd(u) or ""
        if "0CF2" in t.upper() and "5130" in t: return "/dev/" + u.split("/")[4]
    return None
def load():
    try: return json.load(open(CFG))
    except Exception: return {}
def _rgb(h):
    h = h.lstrip("#"); return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
def temps():
    out = {}
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        n = rd(h + "/name") or h
        for t in glob.glob(h + "/temp*_input"):
            v = rd(t)
            if v and v.isdigit() and n in ("coretemp", "k10temp", "acer", "nvme"):
                out.setdefault(n, []).append(int(v) / 1000)
        for f in sorted(glob.glob(h + "/fan*_input")):
            v = rd(f)
            if v and v.isdigit(): out[f"fan:{n}:{os.path.basename(f)}"] = [int(v)]
    return out
def gpu_temp():
    try:
        return subprocess.check_output(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,power.draw",
                                        "--format=csv,noheader"], text=True, timeout=2).strip()
    except Exception: return "n/a"

FAN, BATLIM, HIDRAW = ps("fan_speed"), ps("battery_limiter"), find_hidraw()

# =====================================================================
# ROOT DAEMON
# =====================================================================
HID_MODE = {0: 0x02, 1: 0x04, 2: 0x05, 3: 0x07}   # static, breathing, neon, wave
def hid_send(mode, bright, r, g, b, zone):
    h = find_hidraw()
    if not h: return False
    buf = bytearray(20)
    buf[0], buf[1], buf[2], buf[3] = 0xA4, 0x21, mode, max(0, min(100, int(bright)))
    buf[6], buf[7], buf[8], buf[9] = r, g, b, zone
    try:
        fd = os.open(h, os.O_RDWR)
        try: fcntl.ioctl(fd, 0xC0144806, bytes(buf))
        finally: os.close(fd)
        return True
    except Exception as e:
        print("hid fail", e, flush=True); return False

def daemon():
    if os.geteuid() != 0: sys.exit("daemon must run as root")
    lock = threading.Lock()
    CFGD = load()

    def savecfg():
        try:
            json.dump(CFGD, open(CFG, "w")); os.chmod(CFG, 0o644)
        except Exception as e: print("save fail", e, flush=True)

    def hw_profile(p):
        ch = (rd(PROFILES) or "").split()
        return p in ch and wr(PROFILE, p)
    def hw_fan(c, g):
        f = ps("fan_speed")
        return bool(f) and wr(f, f"{int(c)},{int(g)}")
    def hw_bat(on):
        f = ps("battery_limiter")
        return bool(f) and wr(f, 1 if on else 0)
    def hw_zones(cols, bright):
        ok = True
        for c, z in zip(cols, (1, 2, 4, 8)): ok &= hid_send(0x02, bright, *_rgb(c), z)
        return ok
    def hw_effect(mode, rgb, bright):
        return hid_send(HID_MODE.get(mode, 0x02), bright, *_rgb(rgb), 0x0F)
    def hw_kb(kb):
        if kb.get("type") == "zones": return hw_zones(kb["zones"], kb["bright"])
        if kb.get("type") == "effect": return hw_effect(kb["mode"], kb["rgb"], kb["bright"])
        return True

    def apply_all():
        with lock:
            c = CFGD
            if "profile" in c: hw_profile(c["profile"])
            if "fan" in c: hw_fan(*c["fan"])
            if "bat" in c: hw_bat(c["bat"])
            if "kb" in c: hw_kb(c["kb"])
        print("settings applied", flush=True)

    def hexok(h): 
        h = str(h).lstrip("#"); int(h, 16); return len(h) == 6 and h.upper()
    def handle(m):
        cmd = m.get("cmd")
        with lock:
            if cmd == "ping": return True
            if cmd == "profile":
                ok = hw_profile(m["value"])
                if ok: CFGD["profile"] = m["value"]
            elif cmd == "fan":
                c, g = int(m["cpu"]), int(m["gpu"]); assert 0 <= c <= 100 and 0 <= g <= 100
                ok = hw_fan(c, g)
                if ok: CFGD["fan"] = [c, g]
            elif cmd == "bat":
                ok = hw_bat(bool(m["on"]))
                if ok: CFGD["bat"] = bool(m["on"])
            elif cmd == "zones":
                cols = [hexok(x) for x in m["zones"]]; assert len(cols) == 4 and all(cols)
                b = max(0, min(100, int(m["bright"])))
                ok = hw_zones(cols, b)
                if ok: CFGD["zones"], CFGD["bright"], CFGD["kb"] = cols, b, {"type": "zones", "zones": cols, "bright": b}
            elif cmd == "effect":
                mode = int(m["mode"]); assert mode in HID_MODE
                rgb = hexok(m["rgb"]); assert rgb
                b = max(0, min(100, int(m["bright"])))
                ok = hw_effect(mode, rgb, b)
                if ok: CFGD["bright"], CFGD["kb"] = b, {"type": "effect", "mode": mode, "rgb": rgb, "bright": b}
            else: return False
            if ok: savecfg()
            return ok

    def client(conn):
        try:
            pid, uid, gid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
            if not (uid == 0 or uid >= 1000): conn.sendall(b'{"ok":false}\n'); return
            data = b""
            while not data.endswith(b"\n"):
                chunk = conn.recv(4096)
                if not chunk: break
                data += chunk
            try:
                m = json.loads(data)
                if m.get("cmd") == "state":
                    with lock: conn.sendall(json.dumps({"ok": True, "state": CFGD}).encode() + b"\n")
                    return
                ok = bool(handle(m))
            except Exception as e: print("bad cmd", e, flush=True); ok = False
            conn.sendall(json.dumps({"ok": ok}).encode() + b"\n")
        finally: conn.close()

    def boot_apply():
        # make sure driver is loaded, then wait for sysfs + keyboard controller
        if not ps("fan_speed"):
            try: subprocess.run(["modprobe", "linuwu_sense", "nitro_v4=1"], capture_output=True)
            except Exception: pass
        for _ in range(120):
            if ps("fan_speed") and find_hidraw() and os.path.exists(PROFILE): break
            time.sleep(1)
        apply_all(); time.sleep(8); apply_all()    # again: firmware may restart its wave effect
    def resume_watch():
        last = time.time()
        while True:
            time.sleep(5); now = time.time()
            if now - last > 25:                    # clock jump = suspend/resume
                time.sleep(4); apply_all()
            last = now
    threading.Thread(target=boot_apply, daemon=True).start()
    threading.Thread(target=resume_watch, daemon=True).start()

    try: os.unlink(SOCK)
    except FileNotFoundError: pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK); os.chmod(SOCK, 0o666); srv.listen(8)
    print("nitrolinux daemon ready", flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=client, args=(c,), daemon=True).start()

if "--daemon" in sys.argv:
    daemon(); sys.exit(0)

# =====================================================================
# GUI CLIENT (normal user)
# =====================================================================
def call(msg):
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(5)
        s.connect(SOCK); s.sendall(json.dumps(msg).encode() + b"\n")
        r = s.recv(4096); s.close()
        return bool(json.loads(r).get("ok"))
    except Exception as e:
        print("service error:", e); return False
def ping(): return call({"cmd": "ping"})
def get_state():
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(5)
        s.connect(SOCK); s.sendall(b'{"cmd":"state"}\n'); r = s.recv(65536); s.close()
        return json.loads(r).get("state", {})
    except Exception: return load()
def save(_): pass
def set_profile(p): return call({"cmd": "profile", "value": p})
def set_fan(c, g):  return call({"cmd": "fan", "cpu": int(c), "gpu": int(g)})
def set_batlim(on): return call({"cmd": "bat", "on": bool(on)})
def set_zones(cols, bright): return call({"cmd": "zones", "zones": [c.lstrip("#") for c in cols], "bright": int(bright)})
def set_effect(mode, speed, bright, direction, rgb):
    return call({"cmd": "effect", "mode": int(mode), "rgb": "%02X%02X%02X" % tuple(rgb), "bright": int(bright)})

# ---------- GUI ----------
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser

BG, SIDE, CARD, CARD2, LINE = "#0b0c10", "#0f1116", "#14171e", "#1d212b", "#262b37"
FG, MUT, DIM = "#f2f4f8", "#8d95a5", "#566073"
RED, OK, BAD, TRACK = "#ff2e3d", "#27d17f", "#ff5c5c", "#232836"

root = tk.Tk()
_fams = set(tkfont.families())
FONT = next((f for f in ("Inter", "Segoe UI", "Noto Sans", "Ubuntu", "Cantarell", "DejaVu Sans") if f in _fams), "TkDefaultFont")
def fnt(size, bold=False): return (FONT, size, "bold" if bold else "normal")

root.title("NitroLinux")
root.geometry("1040x700"); root.minsize(960, 660)
root.configure(bg=BG)

state = get_state() or {}
cfg = state
status = tk.StringVar(value="Ready")

def say(ok, what):
    status.set(("●  " if ok else "✕  Failed: ") + what)
    sbar.config(fg=OK if ok else BAD)

def mix(c1, c2, t):
    a, b = _rgb(c1), _rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def button(parent, text, cmd, bg=CARD2, fg=FG, pad=(18, 10), font=None, hover=True):
    b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=mix(bg, "#ffffff", .15),
                  activeforeground=fg, relief="flat", bd=0, cursor="hand2", font=font or fnt(10, True),
                  padx=pad[0], pady=pad[1], highlightthickness=0)
    if hover:
        b.bind("<Enter>", lambda e: b.config(bg=mix(b._base, "#ffffff", .10)))
        b.bind("<Leave>", lambda e: b.config(bg=b._base))
    b._base = bg
    return b
def rebase(b, bg, fg=None):
    b._base = bg; b.config(bg=bg, activebackground=mix(bg, "#ffffff", .15))
    if fg: b.config(fg=fg, activeforeground=fg)

def card(parent, pad=18):
    return tk.Frame(parent, bg=CARD, padx=pad, pady=pad, highlightthickness=1, highlightbackground=LINE)

def heading(parent, text, sub):
    f = tk.Frame(parent, bg=BG); f.pack(fill="x", pady=(0, 16))
    tk.Frame(f, bg=RED, width=4, height=34).pack(side="left", padx=(0, 12))
    t = tk.Frame(f, bg=BG); t.pack(side="left")
    tk.Label(t, text=text, bg=BG, fg=FG, font=fnt(20, True)).pack(anchor="w")
    tk.Label(t, text=sub, bg=BG, fg=MUT, font=fnt(10)).pack(anchor="w")

def slider(parent, var, command=None, to=100):
    c = tk.Canvas(parent, height=46, bg=CARD, highlightthickness=0, cursor="hand2")
    pad = 14
    def draw(*_):
        w = max(c.winfo_width(), 100); x = pad + (w - 2 * pad) * var.get() / to
        c.delete("all")
        c.create_line(pad, 32, w - pad, 32, width=6, fill=TRACK, capstyle="round")
        if x > pad: c.create_line(pad, 32, x, 32, width=6, fill=RED, capstyle="round")
        c.create_oval(x - 10, 22, x + 10, 42, fill="#ffffff", outline=RED, width=3)
        c.create_text(x, 9, text=str(var.get()), fill=FG, font=fnt(10, True))
    def setv(e):
        w = max(c.winfo_width(), 100)
        var.set(int(round(max(0, min(1, (e.x - pad) / (w - 2 * pad))) * to))); draw()
    var.trace_add("write", lambda *a: draw())
    c.bind("<Configure>", draw); c.bind("<Button-1>", setv); c.bind("<B1-Motion>", setv)
    if command: c.bind("<ButtonRelease-1>", lambda e: command())
    return c

# ---------------- gauge ----------------
class Gauge:
    def __init__(self, parent, label, vmax, unit, temp=True, size=166):
        self.vmax, self.unit, self.temp, self.size = vmax, unit, temp, size
        self.c = tk.Canvas(parent, width=size, height=size, bg=CARD, highlightthickness=0)
        p = 16
        self.box = (p, p, size - p, size - p)
        self.c.create_arc(*self.box, start=225, extent=-270, style="arc", width=12, outline=TRACK)
        self.arc = self.c.create_arc(*self.box, start=225, extent=-0.5, style="arc", width=12, outline=RED)
        self.val = self.c.create_text(size / 2, size / 2 - 6, text="–", fill=FG, font=fnt(26, True))
        self.un = self.c.create_text(size / 2, size / 2 + 22, text=unit, fill=MUT, font=fnt(10))
        self.c.create_text(size / 2, size - 12, text=label, fill=MUT, font=(FONT, 9, "bold"))
    def set(self, v):
        if v is None:
            self.c.itemconfig(self.val, text="–"); self.c.itemconfig(self.arc, extent=-0.5); return
        frac = max(0.002, min(1.0, v / self.vmax))
        if self.temp:
            col = OK if v < 60 else ("#ffb02e" if v < 80 else RED)
        else:
            col = "#35c7ff"
        self.c.itemconfig(self.arc, extent=-270 * frac, outline=col)
        self.c.itemconfig(self.val, text=f"{v:.0f}")

# ---------------- layout ----------------
side = tk.Frame(root, bg=SIDE, width=210); side.pack(side="left", fill="y"); side.pack_propagate(False)
logo = tk.Frame(side, bg=SIDE); logo.pack(fill="x", padx=22, pady=(26, 30))
tk.Label(logo, text="NITRO", bg=SIDE, fg=RED, font=fnt(24, True)).pack(anchor="w")
tk.Label(logo, text="L I N U X   S E N S E", bg=SIDE, fg=DIM, font=fnt(8, True)).pack(anchor="w")

main = tk.Frame(root, bg=BG); main.pack(side="left", fill="both", expand=True, padx=30, pady=26)
foot = tk.Frame(main, bg=BG); foot.pack(side="bottom", fill="x", pady=(10, 0))
sbar = tk.Label(foot, textvariable=status, bg=BG, fg=MUT, font=fnt(9), anchor="w"); sbar.pack(side="left")
svc = tk.Label(foot, text="", bg=BG, fg=MUT, font=fnt(9)); svc.pack(side="right")

pages, navs = {}, {}
def show(name):
    for p in pages.values(): p.pack_forget()
    pages[name].pack(fill="both", expand=True)
    for n, (b, bar) in navs.items():
        on = n == name
        b.config(bg=CARD if on else SIDE, fg=FG if on else MUT); bar.config(bg=RED if on else SIDE)
def nav(name, icon, label):
    pages[name] = tk.Frame(main, bg=BG)
    row = tk.Frame(side, bg=SIDE); row.pack(fill="x", pady=1)
    bar = tk.Frame(row, bg=SIDE, width=3); bar.pack(side="left", fill="y")
    b = tk.Button(row, text=f"  {icon}   {label}", anchor="w", bg=SIDE, fg=MUT, activebackground=CARD,
                  activeforeground=FG, relief="flat", bd=0, font=fnt(11, True), pady=13, padx=14,
                  cursor="hand2", highlightthickness=0, command=lambda: show(name))
    b.pack(side="left", fill="x", expand=True); navs[name] = (b, bar)
    return pages[name]

# ================= HOME =================
ph = nav("home", "◉", "Home")
heading(ph, "Performance", "Choose how your laptop balances power, heat and noise")

MODES = [("Quiet", "quiet", "Low noise,\nlower power", "#35a7ff"),
         ("Balanced", "balanced", "Everyday\nuse", "#27d17f"),
         ("Performance", "balanced-performance", "Faster, still\ncontrolled", "#ffb02e"),
         ("Turbo", "performance", "Maximum\npower", RED)]
avail = (rd(PROFILES) or "").split()
mrow = tk.Frame(ph, bg=BG); mrow.pack(fill="x")
mcards = {}
def set_mode(key):
    ok = set_profile(key)
    name = next(m[0] for m in MODES if m[1] == key)
    say(ok, f"Mode: {name}"); paint_modes()
def paint_modes():
    cur = rd(PROFILE)
    for name, key, desc, col in MODES:
        f, t, d, bar = mcards[key]
        on = key == cur
        f.config(bg=mix(CARD, col, .16) if on else CARD, highlightbackground=col if on else LINE)
        for w in (t, d): w.config(bg=f["bg"])
        t.config(fg=col if on else FG); bar.config(bg=col if on else CARD)
for i, (name, key, desc, col) in enumerate(MODES):
    f = tk.Frame(mrow, bg=CARD, highlightthickness=2, highlightbackground=LINE, cursor="hand2")
    f.grid(row=0, column=i, sticky="nsew", padx=5); mrow.columnconfigure(i, weight=1, uniform="m")
    bar = tk.Frame(f, bg=CARD, height=4); bar.pack(fill="x")
    t = tk.Label(f, text=name.upper(), bg=CARD, fg=FG, font=fnt(13, True), pady=14, cursor="hand2"); t.pack()
    d = tk.Label(f, text=desc, bg=CARD, fg=MUT, font=fnt(9), cursor="hand2"); d.pack(pady=(0, 16))
    mcards[key] = (f, t, d, bar)
    if key in avail:
        for w in (f, t, d, bar): w.bind("<Button-1>", lambda e, k=key: set_mode(k))
    else:
        t.config(fg=DIM)

grow = tk.Frame(ph, bg=BG); grow.pack(fill="x", pady=(18, 0))
gauges = {}
for i, (k, label, vmax, unit, temp) in enumerate((("cpu", "CPU TEMP", 100, "°C", True), ("gpu", "GPU TEMP", 100, "°C", True),
                                                   ("f1", "CPU FAN", 7000, "RPM", False), ("f2", "GPU FAN", 7000, "RPM", False))):
    c = card(grow, pad=6); c.grid(row=0, column=i, sticky="nsew", padx=5); grow.columnconfigure(i, weight=1, uniform="g")
    g = Gauge(c, label, vmax, unit, temp); g.c.pack(); gauges[k] = g

bar_ = card(ph, pad=16); bar_.pack(fill="x", pady=(18, 0))
bl = tk.Frame(bar_, bg=CARD); bl.pack(side="left")
tk.Label(bl, text="Battery charge limit", bg=CARD, fg=FG, font=fnt(11, True)).pack(anchor="w")
tk.Label(bl, text="Stop charging at 80% to extend battery lifespan", bg=CARD, fg=MUT, font=fnt(9)).pack(anchor="w")
bv = tk.BooleanVar(value=bool(cfg.get("bat", False)))
bbtn = button(bar_, "", None, pad=(22, 9), hover=False); bbtn.pack(side="right")
def paint_bat():
    rebase(bbtn, OK if bv.get() else CARD2, "#08110c" if bv.get() else FG)
    bbtn.config(text="ON" if bv.get() else "OFF")
def toggle_bat():
    new = not bv.get()
    if set_batlim(new): bv.set(new)
    else: say(False, "Battery limit")
    paint_bat(); say(True, f"Battery limit {'on' if bv.get() else 'off'}")
bbtn.config(command=toggle_bat); paint_bat()
if not BATLIM: bbtn.config(state="disabled")
info = tk.StringVar()
tk.Label(ph, textvariable=info, bg=BG, fg=MUT, font=fnt(9)).pack(anchor="w", pady=(10, 0))

def tick():
    t = temps()
    core = t.get("coretemp", [])
    gauges["cpu"].set(max(core) if core else None)
    g = gpu_temp().split(",")
    try: gauges["gpu"].set(float(g[0]))
    except Exception: gauges["gpu"].set(None)
    fans = [v[0] for k, v in sorted(t.items()) if k.startswith("fan:")]
    gauges["f1"].set(fans[0] if len(fans) > 0 else None)
    gauges["f2"].set(fans[1] if len(fans) > 1 else None)
    info.set("GPU load / power:" + (g[1] + " /" + g[2] if len(g) > 2 else " n/a"))
    paint_modes()
    ok = ping()
    svc.config(text=("● Service running" if ok else "● Service stopped"), fg=OK if ok else BAD)
    root.after(2000, tick)

# ================= FAN =================
pf = nav("fan", "✻", "Fan")
heading(pf, "Fan Control", "Fixed fan speed or firmware automatic control")
fc = card(pf, pad=22); fc.pack(fill="x")
fan0 = cfg.get("fan", [0, 0])
cf, gf = tk.IntVar(value=fan0[0]), tk.IntVar(value=fan0[1])
def fan_apply(cpu=None, gpu=None):
    a = cf.get() if cpu is None else cpu; b = gf.get() if gpu is None else gpu
    cf.set(a); gf.set(b)
    say(set_fan(a, b), "Fan: Auto" if a == 0 and b == 0 else f"Fan: CPU {a}%   GPU {b}%")
for name, var in (("CPU FAN  (%)", cf), ("GPU FAN  (%)", gf)):
    tk.Label(fc, text=name, bg=CARD, fg=MUT, font=fnt(9, True)).pack(anchor="w", pady=(8, 0))
    slider(fc, var, fan_apply).pack(fill="x")
tk.Label(fc, text="0 = automatic.  Release the slider to apply.", bg=CARD, fg=DIM, font=fnt(9)).pack(anchor="w", pady=(8, 0))
fr = tk.Frame(pf, bg=BG); fr.pack(anchor="w", pady=16)
for t, a, b_, col in (("AUTO", 0, 0, OK), ("QUIET  35%", 35, 35, "#35a7ff"), ("MEDIUM  60%", 60, 60, "#ffb02e"), ("MAX  100%", 100, 100, RED)):
    button(fr, t, lambda a=a, b_=b_: fan_apply(a, b_), bg=mix(CARD2, col, .25)).pack(side="left", padx=(0, 10))
if not FAN: tk.Label(pf, text="Fan interface not found", bg=BG, fg=BAD, font=fnt(10)).pack(anchor="w")

# ================= KEYBOARD =================
pk = nav("kb", "⌨", "Keyboard")
heading(pk, "Keyboard Lighting", "Click a zone to change its color. Changes apply instantly and are remembered")
zc = [c.lstrip("#").upper() for c in cfg.get("zones", ["FF2E3D", "FF2E3D", "FF2E3D", "FF2E3D"])]
bright = tk.IntVar(value=cfg.get("bright", 100))
kb_card = card(pk, pad=22); kb_card.pack(fill="x")
cv = tk.Canvas(kb_card, height=120, bg=CARD, highlightthickness=0); cv.pack(fill="x")
zrects = []
def contrast(h):
    r, g, b = _rgb(h); return "#000" if (r * 299 + g * 587 + b * 114) / 1000 > 150 else "#fff"
def draw_zones(_=None):
    cv.delete("all")
    w = max(cv.winfo_width(), 700); gap = 10; zw = (w - gap * 3) / 4
    zrects.clear()
    for i in range(4):
        x0 = i * (zw + gap)
        r = cv.create_rectangle(x0, 4, x0 + zw, 116, fill="#" + zc[i], outline=LINE, width=1)
        cv.create_text(x0 + zw / 2, 60, text=f"ZONE {i+1}", fill=contrast(zc[i]), font=fnt(11, True))
        cv.tag_bind(r, "<Button-1>", lambda e, i=i: pick(i)); zrects.append(r)
cv.bind("<Configure>", draw_zones)
def kb_apply():
    say(set_zones(zc, bright.get()), "Keyboard colors applied"); paint_fx(None)
def pick(i):
    c = colorchooser.askcolor(color="#" + zc[i], parent=root)[1]
    if c:
        zc[i] = c.lstrip("#").upper(); draw_zones(); kb_apply()
tk.Label(kb_card, text="BRIGHTNESS", bg=CARD, fg=MUT, font=fnt(9, True)).pack(anchor="w", pady=(14, 0))
slider(kb_card, bright, kb_apply).pack(fill="x")

pr = card(pk, pad=16); pr.pack(fill="x", pady=(14, 0))
tk.Label(pr, text="COLOR PRESETS", bg=CARD, fg=MUT, font=fnt(9, True)).pack(anchor="w", pady=(0, 8))
prow = tk.Frame(pr, bg=CARD); prow.pack(anchor="w")
PRESETS = [("Nitro Red", ["FF2E3D"] * 4), ("Ice", ["35A7FF"] * 4), ("Toxic", ["27D17F"] * 4), ("White", ["FFFFFF"] * 4),
           ("Sunset", ["FF2E3D", "FF7A1A", "FFB02E", "FFE066"]), ("Rainbow", ["FF0000", "FFD000", "00D060", "0080FF"])]
def preset(cols):
    zc[:] = cols; draw_zones(); kb_apply()
for n, cols in PRESETS:
    button(prow, n, lambda c=cols: preset(c), bg=mix(CARD2, "#" + cols[0], .22), pad=(14, 8), font=fnt(9, True)).pack(side="left", padx=(0, 8))

ef = card(pk, pad=16); ef.pack(fill="x", pady=(14, 0))
tk.Label(ef, text="EFFECTS   (uses Zone 1 color)", bg=CARD, fg=MUT, font=fnt(9, True)).pack(anchor="w", pady=(0, 8))
erow = tk.Frame(ef, bg=CARD); erow.pack(anchor="w")
FX = [(0, "Static"), (1, "Breathing"), (2, "Neon"), (3, "Wave")]
fxb = {}
def paint_fx(active):
    kbs = (get_state() or {}).get("kb", {}) if active is None else {}
    cur = kbs.get("mode") if kbs.get("type") == "effect" else (active if active is not None else None)
    for m, b in fxb.items():
        rebase(b, RED if m == cur else CARD2, "#fff" if m == cur else FG)
def eff(m, n):
    ok = set_effect(m, 0, bright.get(), 1, _rgb(zc[0])); say(ok, f"Effect: {n}")
    if ok: paint_fx(m)
for m, n in FX:
    b = button(erow, n, lambda m=m, n=n: eff(m, n), pad=(18, 9)); b.pack(side="left", padx=(0, 8)); fxb[m] = b
paint_fx(None)
if not HIDRAW: tk.Label(pk, text="Keyboard controller (ENE5130) not found", bg=BG, fg=BAD, font=fnt(10)).pack(anchor="w", pady=8)

# ================= STATUS =================
pi = nav("info", "ⓘ", "Status")
heading(pi, "System Status", "What this laptop exposes to NitroLinux")
ic = card(pi, pad=22); ic.pack(fill="x")
for name, val in (("Performance modes", PROFILE if os.path.exists(PROFILE) else None), ("Fan control", FAN),
                  ("Battery limiter", BATLIM), ("Keyboard RGB", HIDRAW), ("Background service", SOCK if ping() else None)):
    r = tk.Frame(ic, bg=CARD); r.pack(fill="x", pady=6)
    tk.Label(r, text="●", bg=CARD, fg=OK if val else BAD, font=fnt(11)).pack(side="left")
    tk.Label(r, text="   " + name, bg=CARD, fg=FG, font=fnt(11, True), width=22, anchor="w").pack(side="left")
    tk.Label(r, text=val or "not available", bg=CARD, fg=MUT, font=fnt(10)).pack(side="left")
tk.Label(pi, text="Driver: Linuwu-Sense (nitro_v4=1)  ·  Settings: /etc/nitrolinux.json  ·  Service: systemctl status nitrolinux",
         bg=BG, fg=DIM, font=fnt(9)).pack(anchor="w", pady=14)

show("home"); tick()
root.mainloop()
