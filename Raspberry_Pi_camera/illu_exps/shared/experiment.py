"""Four-LED camera illumination experiments. Hardware is opened only in explicit Pi modes."""
import argparse
import csv
import json
import secrets
import signal
import socket
import time
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

import link
from board import Board, I2C_BUS, open_bus, read_mode1, wiring
from control import SIZE, decide, decode, network, windows


def config(channels, maximum, angle):
    if (not isinstance(channels,list) or len(channels)!=4 or
            any(type(x)!=int or not 0<=x<=15 for x in channels) or len(set(channels))!=4):
        raise ValueError("Use four distinct PCA channels from 0 to 15")
    if type(maximum)!=int or not 1<=maximum<=60 or type(angle)!=int or not -360<=angle<=360:
        raise ValueError("Expected MAX 1..60 and ANGLE -360..360")
    return dict(channels=channels, maximum=maximum, angle=angle)


def sample(n):
    # Four distinct brightness levels with texture for an offline check.
    y,x = np.indices((480,640))
    base = np.array([42,103,210,155])
    index = np.where(y<240, x>=320, 3-(x>=320)).astype(int)
    gray = (base[(index+(n-1)//3)%4]+(x*3+y*5)%27).astype(np.uint8)
    return cv2.imencode(".jpg",gray)[1].tobytes()


def capture(cam):
    import io
    buf = io.BytesIO()
    with cam.captured_request() as request:
        request.save("main",buf,format="JPEG")
    return buf.getvalue()


@contextmanager
def ownership(addr):
    """Prevent simultaneous LED writers, including processes in other experiment folders."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as guard:
        try:
            guard.bind(f"\0pi-illumination-bus{I2C_BUS}-{addr}")
        except OSError as exc:
            raise RuntimeError("Unable to reserve the driver. Stop the other Pi experiment first.") from exc
        yield


def camera(stack):
    from picamera2 import Picamera2
    cam = stack.enter_context(closing(Picamera2()))
    cam.configure(cam.create_video_configuration(main={"size":SIZE,"format":"RGB888"},
                                                buffer_count=4,queue=False))
    cam.options["quality"] = 88
    cam.start()
    return cam


def settle(cam, auto):
    time.sleep(1.2)
    if not auto:
        meta = cam.capture_metadata()
        cam.set_controls({"AeEnable":False,"ExposureTime":meta["ExposureTime"],
                          "AnalogueGain":meta["AnalogueGain"]})
        print("Locked exposure (us) and gain",meta["ExposureTime"],meta["AnalogueGain"])
        time.sleep(.25)


class Log:
    def __init__(self, stack, mode, cfg, save):
        self.folder = Path("sessions") / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.folder.mkdir(parents=True)
        self.save = save
        f = stack.enter_context((self.folder/"frames.csv").open("x",encoding="utf-8",newline="",buffering=1))
        self.writer = csv.writer(f)
        self.writer.writerow(["frame","time","processing_ms","channel","previous_pct","mean_luma","command_pct","status"])
        (self.folder/"settings.json").write_text(json.dumps(dict(mode=mode,**cfg),indent=2),encoding="utf-8")
        print("Session",self.folder.resolve())

    def record(self,n,elapsed,cfg,jpeg,old,duties,means,flags):
        stamp = datetime.now().isoformat(timespec="milliseconds")
        for i,ch in enumerate(cfg["channels"]):
            self.writer.writerow([n,stamp,round(elapsed*1000,1),ch,old[i],means[i],duties[i],flags[i]])
        if self.save:
            (self.folder/f"{n:06}.jpg").write_bytes(jpeg)
        print(n,"  ".join(f"CH{ch} {v:.1f}% {flag}" for ch,v,flag in zip(cfg["channels"],duties,flags)),flush=True)


def display(mode,image,cfg,duties,means):
    view = image.copy()
    for i,(x,y,s) in enumerate(windows(cfg["angle"])):
        color = (120,245,200)
        cv2.rectangle(view,(x,y),(x+s-1,y+s-1),color,1)
        cv2.rectangle(view,(x,y),(x+208,y+28),(42,31,13),-1)
        cv2.putText(view,f"CH{cfg['channels'][i]}   {duties[i]:.1f}%   Y {means[i]:.0f}",
                    (x+5,y+20),cv2.FONT_HERSHEY_SIMPLEX,.52,color,1,cv2.LINE_AA)
    title = mode+" | commanded PWM | Q to stop"
    cv2.imshow(title,view)
    return cv2.waitKey(1)&255 not in (27,ord("q")) and cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)>=1


def serve(conn,mode,code,show,save):
    link.authenticate(conn,mode,code)
    with ExitStack() as stack:
        if show:
            stack.callback(cv2.destroyAllWindows)
        n = 0
        while True:
            n += 1
            try:
                msg,jpeg = link.get_frame(conn,n)
            except ConnectionError:
                return
            started = time.monotonic()
            if n == 1:
                cfg = config(**msg["config"])
                log = Log(stack,mode,cfg,save)
            if msg["config"] != cfg:
                raise ValueError("Channel settings changed mid-session")
            image = decode(jpeg)
            duties,means,flags = decide(image,mode.endswith("_AI"),msg["old"],cfg["maximum"],cfg["angle"])
            if show and not display(mode,image,cfg,duties,means):
                return
            link.send(conn,dict(frame=n,pwm=duties,means=means,flags=flags))
            log.record(n,time.monotonic()-started,cfg,jpeg,msg["old"],duties,means,flags)


def laptop(args):
    ctx,pin = link.certificate()
    code = f"{secrets.randbelow(100000000):08d}"
    with socket.socket() as listener:
        listener.bind((args.ip,args.port))
        listener.listen(1)
        print(args.mode,"listening on",listener.getsockname(),flush=True)
        print("PC fingerprint",pin,"  Pairing code",code,flush=True)
        raw,address = listener.accept()
        print("Connection from",address)
        with raw:
            raw.settimeout(10)
            with ctx.wrap_socket(raw,server_side=True) as conn:
                serve(conn,args.mode,code,not args.headless,args.save)


def run_pi(args,cfg):
    remote = args.mode.startswith("Ras_PC")
    mock = args.action == "demo"
    live = args.action in ("run","test")
    with ExitStack() as stack:
        if live:
            stack.enter_context(ownership(args.addr))
        if remote:
            host = args.ip or input("Laptop Wi-Fi IPv4: ").strip()
            raw = stack.enter_context(socket.create_connection((host,args.port),timeout=8))
            conn = stack.enter_context(link.pair(raw,args.mode))
            conn.settimeout(2.5)
        log = Log(stack,args.mode,{**cfg,"action":args.action,"auto_exposure":args.auto},args.save)
        # Bring up camera before enabling the LEDs. Lock exposure after startup.
        if not mock:
            cam = camera(stack)
        board = stack.enter_context(Board(open_bus() if live else None,args.addr,cfg["channels"],cfg["maximum"]))
        board.apply([min(10,cfg["maximum"])]*4,initial=True)
        if not mock:
            settle(cam,args.auto)
        n = 0
        while not args.count or n < args.count:
            n += 1
            started = time.monotonic()
            jpeg = sample(n) if mock else capture(cam)
            old = board.values.copy()
            if remote:
                result = link.request(conn,n,jpeg,old,cfg)
            else:
                result = decide(decode(jpeg),args.mode.endswith("_AI"),old,cfg["maximum"],cfg["angle"])
            duties,means,flags = result
            elapsed = time.monotonic()-started
            if elapsed>2.5 or len(means)!=4 or len(flags)!=4:
                raise TimeoutError("Invalid or late control reply")
            board.apply(duties)
            log.record(n,elapsed,cfg,jpeg,old,duties,means,flags)
            if n != args.count:
                time.sleep(max(.10,args.interval-elapsed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["Ras_PC_AI","Ras_PC","Ras_AI","Ras"])
    p.add_argument("action",choices=["listen","demo","dry","test","run","identify","pins","check-pwm","check","off"])
    p.add_argument("--ip",default="")
    p.add_argument("--port",type=int,default=5010)
    p.add_argument("--channels",default="0,1,2,3")
    p.add_argument("--angle",type=int,default=-135)
    p.add_argument("--maximum",type=int,default=60)
    p.add_argument("--addr",type=lambda s:int(s,0),default=0x40)
    p.add_argument("--interval",type=float,default=.5)
    p.add_argument("--count",type=int,default=None)
    p.add_argument("--save",action="store_true")
    p.add_argument("--headless",action="store_true")
    p.add_argument("--auto",action="store_true")
    args = p.parse_args()
    if args.count is None:
        args.count = {"test":5,"demo":12,"dry":5}.get(args.action,0)
    if (args.count<0 or not .15<=args.interval<=2 or not 1<=args.port<=65535
            or not 0x40<=args.addr<=0x77 or args.addr==0x70):
        p.error("Check COUNT, INTERVAL, PORT and PCA address")
    cfg = config([int(x) for x in args.channels.split(",")],args.maximum,args.angle)
    if args.action in ("pins","check-pwm","check","identify","test","run"):
        print(wiring(args.addr,cfg["channels"]),flush=True)
    if args.action == "pins":
        return
    if args.action in ("check","check-pwm","off"):
        with closing(open_bus()) as bus:
            if args.action=="off":
                bus.write_byte_data(args.addr,0xfd,16)
            else:
                print("PCA MODE1 read",hex(read_mode1(bus,args.addr)))
            if args.action=="check":
                from picamera2 import Picamera2
                devices = Picamera2.global_camera_info()
                if not devices:
                    raise RuntimeError("No camera detected")
                print("Camera devices",devices)
        return
    if args.action=="identify":
        with ownership(args.addr), Board(open_bus(),args.addr,cfg["channels"],args.maximum) as board:
            for i,ch in enumerate(cfg["channels"]):
                print("Position",i+1,"CH",ch,flush=True)
                values = [0]*4
                values[i] = min(5,args.maximum)
                board.apply(values)
                time.sleep(1.5)
        return
    if args.mode.endswith("_AI") and (args.action=="listen" or args.mode=="Ras_AI"):
        network()
    if args.action=="listen":
        if not args.mode.startswith("Ras_PC"):
            p.error("Local modes need no laptop")
        laptop(args)
    else:
        run_pi(args,cfg)


if __name__=="__main__":
    def terminate(*_):
        raise SystemExit(1)
    signal.signal(signal.SIGTERM,terminate)
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped")
