#!/usr/bin/env python3
"""Simulate N devices speaking the same topic contract as the ESP32 firmware.

Lets you exercise the broker, the access-control setup and the fleet monitor
before any hardware exists. Each simulated device is its own MQTT client with
its own LWT, so killing the script with SIGKILL shows "offline" in the monitor.

  python3 simulator/device_sim.py mqtt.example.com --cafile certs/ca_cert.pem -n 5
"""
import argparse
import json
import random
import ssl
import time

import paho.mqtt.client as mqtt


def make_device(args, i):
    device_id = f"{args.id_prefix}{i:03d}"
    base = f"{args.prefix}/{device_id}"
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=device_id)
    if args.password:
        c.username_pw_set(device_id, args.password)
    if not args.no_tls:
        ctx = ssl.create_default_context(cafile=args.cafile) if args.cafile else ssl.create_default_context()
        c.tls_set_context(ctx)
    c.will_set(f"{base}/status", json.dumps({"online": False, "device_id": device_id}), qos=1, retain=True)

    def on_connect(client, userdata, flags, rc, props=None):
        if rc != 0:
            print(f"{device_id}: connect refused ({rc})")
            return
        client.publish(f"{base}/status", json.dumps({"online": True, "device_id": device_id}), qos=1, retain=True)
        client.subscribe(f"{base}/command", qos=1)

    def on_message(client, userdata, msg):
        print(f"{device_id}: command {msg.payload.decode(errors='replace')}")

    c.on_connect, c.on_message = on_connect, on_message
    c.connect(args.host, args.port, keepalive=30)
    c.loop_start()
    return device_id, base, c


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("host")
    p.add_argument("--port", type=int)
    p.add_argument("--no-tls", action="store_true")
    p.add_argument("--cafile", help="broker CA/cert (certs/ca_cert.pem); omit for a publicly trusted broker")
    p.add_argument("-n", "--devices", type=int, default=3)
    p.add_argument("--interval", type=float, default=5.0, help="seconds between telemetry messages")
    p.add_argument("--password", help="shared test password if the broker runs File RBAC (username = device id)")
    p.add_argument("--prefix", default="devices", help="topic root (change it on a shared public broker)")
    p.add_argument("--id-prefix", default="device-")
    p.add_argument("--count", type=int, default=0, help="stop after this many rounds (0 = run forever)")
    args = p.parse_args()
    args.port = args.port or (1883 if args.no_tls else 8883)

    devices = [make_device(args, i + 1) for i in range(args.devices)]
    rounds = 0
    try:
        while not args.count or rounds < args.count:
            time.sleep(args.interval)
            for device_id, base, c in devices:
                payload = {
                    "device_id": device_id,
                    "uptime_s": int(time.monotonic()),
                    "temp_c": round(21 + random.uniform(-1, 1), 1),
                    "humidity_pct": round(45 + random.uniform(-5, 5), 1),
                    "rssi_dbm": random.randint(-80, -50),
                }
                c.publish(f"{base}/telemetry", json.dumps(payload), qos=0)
            rounds += 1
    except KeyboardInterrupt:
        pass
    finally:
        for device_id, base, c in devices:
            # A clean shutdown does not fire the LWT, so publish "offline" ourselves.
            c.publish(f"{base}/status", json.dumps({"online": False, "device_id": device_id}), qos=1, retain=True).wait_for_publish(5)
            c.disconnect()
            c.loop_stop()


if __name__ == "__main__":
    main()
