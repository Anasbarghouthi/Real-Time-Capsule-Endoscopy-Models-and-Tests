from contextlib import nullcontext
import csv
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"shared"))
import board
import control
import experiment as app
import link


class FakeBus:
    def __init__(self):
        self.writes = []
        self.closed = False

    def write_byte_data(self,addr,reg,val):
        self.writes.append((addr,reg,val))

    def write_i2c_block_data(self,addr,reg,val):
        self.writes.append((addr,reg,val.copy()))

    def close(self):
        self.closed = True


class ControllerTests(unittest.TestCase):
    def test_pin_map_uses_configured_channels_without_hardware(self):
        with patch.object(sys, "argv", ["experiment.py","Ras_PC","pins","--channels","3,2,1,0"]), \
             patch.object(app, "open_bus") as op, patch("builtins.print") as output:
            app.main()
        op.assert_not_called()
        description = output.call_args.args[0]
        for part in ("/dev/i2c-1", "GPIO2/SDA1", "GPIO3/SCL1", "CH3, CH2, CH1, CH0"):
            self.assertIn(part, description)

    def test_board_check_only_reads_configured_address(self):
        bus = MagicMock()
        bus.read_byte_data.return_value = 1
        with patch.object(sys, "argv", ["experiment.py","Ras_AI","check-pwm","--addr","0x41"]), \
             patch.object(app, "open_bus", return_value=bus), patch("builtins.print"):
            app.main()
        bus.read_byte_data.assert_called_once_with(0x41, 0)
        bus.write_byte_data.assert_not_called()
        bus.write_i2c_block_data.assert_not_called()
        bus.close.assert_called_once()

    def test_missing_i2c_bus(self):
        driver = MagicMock()
        driver.SMBus.side_effect = FileNotFoundError()
        with patch.dict(sys.modules, {"smbus": driver}), self.assertRaisesRegex(SystemExit, "raspi-config"):
            board.open_bus()
        driver.SMBus.assert_called_once_with(1)

    def test_actual_model_dark_and_bright(self):
        gray = np.tile(np.arange(40,dtype=np.uint8),(240,6))
        self.assertGreater(control.infer(gray+30)[0],control.infer(gray+185)[0])

    def test_map_and_rule(self):
        self.assertEqual(list(control.windows(-135)),[(102,22,240),(298,22,240),(298,218,240),(102,218,240)])
        im = control.decode(app.sample(1))
        duties,means,_ = control.decide(im,False,[30]*4,60,-135)
        self.assertGreater(duties[0],duties[2])
        self.assertEqual(duties[0],35)
        self.assertEqual(duties[2],25)
        self.assertEqual(control.decide(im,False,[30]*4,60,-45)[1],means[1:]+means[:1])

    def test_quality_policy(self):
        for output,expected in [((60,.8,.0,.9),25),((60,.0,.8,.9),25),((60,.0,.0,.1),30)]:
            with patch.object(control,"infer",return_value=output):
                result = control.decide(control.decode(app.sample(1)),True,[30]*4,60,-135)
                self.assertEqual(result[0],[expected]*4)

    def test_bad_commands(self):
        for values in ([0]*3,[0,0,0,61], [-1]*4,[float("nan")]*4,[True]*4):
            with self.assertRaises(ValueError):
                control.check_vector(values,60)
        for mapping in ([0,1,1,2],[0,1,2,16],[0,1]):
            with self.assertRaises(ValueError):
                app.config(mapping,60,-135)
        with self.assertRaises(ValueError):
            app.config([0,1,2,3],99,-135)

    def test_registers_and_failure_off(self):
        bus = FakeBus()
        with self.assertRaises(ValueError):
            with board.Board(bus,0x40,[5,1,8,15],60) as driver:
                driver.apply([10,5,0,10],initial=True)
                self.assertIn((0x40,254,5),bus.writes)
                self.assertEqual([x[1] for x in bus.writes[-4:]],[26,10,38,66])
                self.assertEqual(bus.writes[-4][2],[0,0,154,1])
                self.assertEqual(bus.writes[-2][2],board.OFF)
                driver.apply([50]*4)
        self.assertEqual(bus.writes[-1],(0x40,253,16))
        self.assertTrue(bus.closed)

    def test_watchdog(self):
        bus = FakeBus()
        with board.Board(bus,64,[0,1,2,3],60,timeout=.05) as driver:
            driver.apply([5]*4)
            self.assertTrue(driver.stop.wait(1))
            with self.assertRaises(TimeoutError):
                driver.apply([5]*4)
            self.assertEqual(bus.writes[-1],(64,253,16))

    def test_stale_frame(self):
        with patch.object(link,"send"),patch.object(link,"receive",return_value={"frame":1}):
            with self.assertRaisesRegex(ValueError,"order"):
                link.request(MagicMock(),2,b"data",[],{})

    def test_mismatched_modes(self):
        with patch.object(link,"receive",return_value={"mode":"Ras_PC","code":"12345678"}):
            with self.assertRaises(ValueError):
                link.authenticate(MagicMock(),"Ras_PC_AI","12345678")

    def test_local_camera_error(self):
        with patch.object(app,"ownership",return_value=nullcontext()), patch.object(app,"camera",return_value=None), \
             patch.object(app,"settle"),patch.object(app,"capture",side_effect=OSError("camera")), \
             patch.object(app,"open_bus",return_value=FakeBus()) as bus, patch.object(app,"Log"):
            args=SimpleNamespace(mode="Ras",action="test",addr=64,auto=False,count=1,save=False)
            with self.assertRaisesRegex(OSError,"camera"):
                app.run_pi(args,app.config([0,1,2,3],60,-135))
            self.assertEqual(bus.return_value.writes[-1],(64,253,16))

    def test_connection_loss_and_timeout(self):
        for cause in (ConnectionError("PC stopped"),TimeoutError("late")):
            bus = FakeBus()
            with patch.object(app,"ownership",return_value=nullcontext()), patch.object(app,"camera"), \
                 patch.object(app,"settle"),patch.object(app,"capture",return_value=app.sample(1)), \
                 patch.object(app,"open_bus",return_value=bus),patch.object(app,"Log"), \
                 patch.object(socket,"create_connection"),patch.object(link,"pair"), \
                 patch.object(link,"request",side_effect=cause):
                args=SimpleNamespace(mode="Ras_PC",ip="localhost",port=5010,action="test",addr=64,
                                     auto=False,count=1,save=False)
                with self.assertRaises(type(cause)):
                    app.run_pi(args,app.config([0,1,2,3],60,-135))
                self.assertEqual(bus.writes[-1],(64,253,16))
                self.assertTrue(bus.closed)

    def test_camera_to_registers(self):
        mock_cam = MagicMock()
        mock_cam.capture_metadata.return_value={"ExposureTime":4000,"AnalogueGain":1.5}
        request=mock_cam.captured_request.return_value.__enter__.return_value
        request.save.side_effect=lambda stream, buf, format:buf.write(app.sample(1))
        bus=FakeBus()
        with patch.dict(sys.modules,{"picamera2":SimpleNamespace(Picamera2=lambda:mock_cam)}), \
             patch.object(app,"ownership",return_value=nullcontext()),patch.object(app,"Log"), \
             patch.object(app,"open_bus",return_value=bus),patch.object(time,"sleep"):
            args=SimpleNamespace(mode="Ras_AI",action="test",addr=64,auto=False,count=3,save=False,interval=.5)
            app.run_pi(args,app.config([0,1,2,3],60,-135))
        mock_cam.set_controls.assert_called_once_with({"AeEnable":False,"ExposureTime":4000,"AnalogueGain":1.5})
        self.assertEqual(request.save.call_count,3)
        self.assertEqual(len([w for w in bus.writes if type(w[-1])==list]),16)
        self.assertEqual(bus.writes[-1],(64,253,16))
        mock_cam.close.assert_called_once()

    def test_pc_and_pi_end_to_end(self):
        for ai in (False,True):
            with self.subTest(ai=ai), tempfile.TemporaryDirectory() as tmp:
                prev = Path.cwd()
                try:
                    os.chdir(tmp)
                    self.compare_loop(ai)
                finally:
                    os.chdir(prev)

    def compare_loop(self,ai):
        mode="Ras_PC_AI" if ai else "Ras_PC"
        ctx,pin = link.certificate()
        cfg=app.config([4,7,1,9],60,-135)
        errors=[]
        with socket.socket() as server:
            server.bind(("127.0.0.1",0))
            server.listen()
            server.settimeout(5)
            def listen():
                try:
                    raw,_ = server.accept()
                    with raw, ctx.wrap_socket(raw,server_side=True) as conn:
                        app.serve(conn,mode,"12345678",False,False)
                except Exception as exc:
                    errors.append(exc)
            thread = threading.Thread(target=listen,daemon=True)
            thread.start()
            args=SimpleNamespace(mode=mode,ip="127.0.0.1",port=server.getsockname()[1],
                                 count=5,interval=.15,action="demo",save=True,auto=False,addr=64)
            original=link.pair
            with patch.object(link,"pair",side_effect=lambda raw,m: original(raw,m,pin,"12345678")):
                app.run_pi(args,cfg)
            thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors,errors)
            args.mode="Ras_AI" if ai else "Ras"
            app.run_pi(args,cfg)
            sessions=sorted(Path("sessions").glob("*/frames.csv"))
            self.assertEqual(len(sessions),3)
            readings=[]
            for path in sessions:
                with path.open() as f:
                    rows=list(csv.DictReader(f))
                self.assertEqual(len(rows),20)
                readings.append([(r["frame"],r["channel"],r["mean_luma"],r["command_pct"]) for r in rows])
            self.assertEqual(readings[0],readings[1])
            self.assertEqual(readings[0],readings[2])
            self.assertEqual(len(list(Path("sessions").glob("*/*.jpg"))),10)

if __name__=="__main__":
    unittest.main()
