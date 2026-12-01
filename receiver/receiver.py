import asyncio, json, io, os, socket, sys, threading, tkinter as tk
from tkinter import ttk
import numpy as np, sounddevice as sd, websockets
from PIL import Image, ImageTk
from pynput.mouse import Controller as M, Button
from pynput.keyboard import Controller as K, Key
try: import pyvirtualcam
except Exception: pyvirtualcam = None

def res(p): return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), p)
mouse, kb = M(), K()
cam = None; cam_on = True
if sys.platform == "win32":
    import ctypes
    for _f in ("L", "R", "S"): ctypes.windll.gdi32.AddFontResourceExW(res("fonts/AgravePro%s.ttf" % _f), 0x10, 0)
FL, FR, FS = "Agrave Pro L", "Agrave Pro R", "Agrave Pro S"
BG, FG, DIM, SR = "#000000", "#ececf0", "#7d7d86", 48000
MODS = {"ctrl": Key.ctrl, "shift": Key.shift, "alt": Key.alt, "cmd": Key.cmd}

def press(k, mods):
    ms = [MODS[m] for m in mods if m in MODS]
    ko = k if len(k) == 1 else getattr(Key, k, None)
    if ko is None: return
    for m in ms: kb.press(m)
    kb.press(ko); kb.release(ko)
    for m in reversed(ms): kb.release(m)

def show_frame(data):
    global cam
    if not cam_on or pyvirtualcam is None: return
    try:
        img = Image.open(io.BytesIO(data)).convert("RGB").resize((1280, 720))
        if cam is None:
            cam = pyvirtualcam.Camera(1280, 720, 30, fmt=pyvirtualcam.PixelFormat.RGB)
            ui_status("Virtual camera: " + cam.device)
        cam.send(np.array(img))
    except Exception as e:
        ui_status("Camera: install OBS Studio (" + str(e)[:40] + ")")

# ---- audio: phone mic or any PC input -> chosen output (e.g. VB-Cable) ----
buf = bytearray(); lock = threading.Lock(); out_s = None; in_s = None; source = "Off"
def push(mono):
    st = np.repeat(np.frombuffer(mono, dtype="<i2"), 2).tobytes()
    with lock:
        buf.extend(st)
        keep = int(SR * 0.2) * 4
        if len(buf) > SR * 4 * 0.4: del buf[:len(buf) - keep]
def out_cb(outdata, frames, t, status):
    need = frames * 4
    with lock:
        n = min(need, len(buf)); outdata[:n] = bytes(buf[:n]); del buf[:n]
    if n < need: outdata[n:need] = b"\x00" * (need - n)
def devices(kind):
    h = {i: a["name"] for i, a in enumerate(sd.query_hostapis())}
    out = []
    for i, d in enumerate(sd.query_devices()):
        if d["max_%s_channels" % kind] > 0 and h[d["hostapi"]] == "MME": out.append((i, d["name"]))
    return out
ins, outs = devices("input"), devices("output")

def apply_audio(*_):
    global out_s, in_s, source
    for s in (out_s, in_s):
        if s:
            try: s.stop(); s.close()
            except Exception: pass
    out_s = in_s = None; source = src_var.get()
    if source == "Off": return
    try:
        oi = dict((n, i) for i, n in outs)[out_var.get()]
        with lock: buf.clear()
        out_s = sd.RawOutputStream(samplerate=SR, channels=2, dtype="int16", device=oi, callback=out_cb); out_s.start()
        if source != "Phone microphone":
            ii = dict((n, i) for i, n in ins)[source]
            in_s = sd.RawInputStream(samplerate=SR, channels=1, dtype="int16", device=ii, callback=lambda d, f, t, s: push(bytes(d))); in_s.start()
        ui_status("Audio: " + source + " -> " + out_var.get())
    except Exception as e:
        ui_status("Audio error: " + str(e)[:50])

async def handler(ws):
    ui_status("Phone connected")
    try:
        async for m in ws:
            if isinstance(m, bytes):
                if m[0] == 0: show_frame(m[1:])
                elif m[0] == 1 and source == "Phone microphone": push(m[1:])
                continue
            d = json.loads(m); t = d["t"]
            if t == "mv": mouse.move(d["dx"], d["dy"])
            elif t == "click": mouse.click(Button.left if d["b"] == "left" else Button.right)
            elif t == "btn":
                b = Button.left if d["b"] == "left" else Button.right
                mouse.press(b) if d["d"] else mouse.release(b)
            elif t == "scroll": mouse.scroll(d["dx"] / 20, d["dy"] / 8)
            elif t == "zoom":
                kb.press(Key.ctrl); mouse.scroll(0, d["d"]); kb.release(Key.ctrl)
            elif t == "key": press(d["k"], d.get("m", []))
    finally:
        ui_status("Waiting for phone")

def ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(("8.8.8.8", 80)); return s.getsockname()[0]
    except Exception: return "127.0.0.1"
    finally: s.close()
async def serve():
    async with websockets.serve(handler, "0.0.0.0", 8765, max_size=10_000_000): await asyncio.Future()

root = tk.Tk(); root.title("PC Remote"); root.configure(bg=BG); root.geometry("460x640")
lg = Image.open(res("logo.png")); root.iconphoto(True, ImageTk.PhotoImage(lg))
logo = ImageTk.PhotoImage(lg.resize((120, 120), Image.LANCZOS))
tk.Label(root, image=logo, bg=BG).pack(pady=(22, 4))
tk.Label(root, text="PC REMOTE", bg=BG, fg=FG, font=(FL, 26)).pack()
tk.Label(root, text="Enter this address on your phone", bg=BG, fg=DIM, font=(FR, 11)).pack(pady=(8, 0))
tk.Label(root, text=ip(), bg=BG, fg="#d9dbe1", font=(FS, 28)).pack(pady=8)
status = tk.Label(root, text="Waiting for phone", bg=BG, fg=DIM, font=(FR, 11)); status.pack()
def ui_status(t): root.after(0, lambda: status.config(text=t))
st = ttk.Style(); st.theme_use("clam")
st.configure("TCombobox", fieldbackground="#111114", background="#222", foreground=FG, arrowcolor=FG, bordercolor="#232327")
st.configure("TCombobox", font=(FR, 10))
st.map("TCombobox", fieldbackground=[("readonly", "#111114")], foreground=[("readonly", FG)])
root.option_add("*TCombobox*Listbox.background", "#111114"); root.option_add("*TCombobox*Listbox.foreground", FG); root.option_add("*TCombobox*Listbox.font", (FR, 10))
def row(label, var, vals):
    tk.Label(root, text=label, bg=BG, fg=DIM, font=(FR, 10)).pack(pady=(14, 2))
    c = ttk.Combobox(root, textvariable=var, values=vals, state="readonly", width=44); c.pack(); c.bind("<<ComboboxSelected>>", apply_audio)
cable = next((n for _, n in outs if "CABLE Input" in n), None)
src_var = tk.StringVar(value="Phone microphone" if cable else "Off")
out_var = tk.StringVar(value=cable or (outs[0][1] if outs else ""))
row("AUDIO SOURCE  (phone microphone or a PC input)", src_var, ["Phone microphone", "Off"] + [n for _, n in ins])
row("SEND AUDIO TO", out_var, [n for _, n in outs])
tk.Label(root, text="Tip: install VB-Cable, send audio to 'CABLE Input', then choose\n'CABLE Output' as the microphone in Zoom / Meet.", bg=BG, fg=DIM, font=(FR, 9)).pack(pady=8)
def toggle():
    global cam_on; cam_on = not cam_on
    btn.config(text="Virtual camera: " + ("ON" if cam_on else "OFF"))
btn = tk.Button(root, text="Virtual camera: ON", command=toggle, bg="#1a1a1d", fg=FG, relief="flat", padx=16, pady=8, font=(FS, 10)); btn.pack(pady=10)
apply_audio()
threading.Thread(target=lambda: asyncio.run(serve()), daemon=True).start()
root.mainloop()
