#!/usr/bin/env python3
"""Fleet monitor: live table of devices, online state and last telemetry.

Reads the retained status topics on connect, so it knows which devices are
offline even if they dropped before the monitor started.

  python3 subscriber/fleet_monitor.py mqtt.example.com --cafile certs/ca_cert.pem
  # several instances sharing the load (MQTT 5 shared subscription):
  python3 subscriber/fleet_monitor.py mqtt.example.com --cafile certs/ca_cert.pem --share monitors
"""
import argparse
import json
import ssl
import time
import uuid

import paho.mqtt.client as mqtt

fleet = {}  # device_id -> {"online": bool, "last": dict, "seen": float}


def render():
    print("\033[2J\033[H", end="")
    print(f"{'device':<16}{'state':<9}{'temp_c':>8}{'hum_%':>8}{'rssi':>7}{'age_s':>7}")
    now = time.time()
    for dev in sorted(fleet):
        d = fleet[dev]
        last = d.get("last", {})
        state = "online" if d.get("online") else "OFFLINE"
        age = f"{now - d['seen']:.0f}" if "seen" in d else "-"
        print(f"{dev:<16}{state:<9}{last.get('temp_c', '-'):>8}{last.get('humidity_pct', '-'):>8}"
              f"{last.get('rssi_dbm', '-'):>7}{age:>7}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("host")
    p.add_argument("--port", type=int)
    p.add_argument("--no-tls", action="store_true")
    p.add_argument("--cafile")
    p.add_argument("--username")
    p.add_argument("--password")
    p.add_argument("--prefix", default="devices")
    p.add_argument("--share", metavar="GROUP", help="consume telemetry via $share/GROUP/... (MQTT 5)")
    p.add_argument("--once", type=float, metavar="SECONDS", help="print one table after N seconds and exit")
    args = p.parse_args()
    args.port = args.port or (1883 if args.no_tls else 8883)

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"fleet-monitor-{uuid.uuid4().hex[:6]}",
                    protocol=mqtt.MQTTv5)
    if args.username:
        c.username_pw_set(args.username, args.password)
    if not args.no_tls:
        ctx = ssl.create_default_context(cafile=args.cafile) if args.cafile else ssl.create_default_context()
        c.tls_set_context(ctx)

    telemetry = f"{args.prefix}/+/telemetry"
    if args.share:
        telemetry = f"$share/{args.share}/{telemetry}"

    def on_connect(client, userdata, flags, rc, props=None):
        if rc != 0:
            print(f"connect refused: {rc}")
            return
        # Status is NOT shared: every monitor instance should know the whole fleet state.
        client.subscribe([(f"{args.prefix}/+/status", 1), (telemetry, 0)])

    def on_message(client, userdata, msg):
        parts = msg.topic.split("/")
        dev, leaf = parts[-2], parts[-1]
        try:
            data = json.loads(msg.payload)
        except ValueError:
            return
        d = fleet.setdefault(dev, {})
        if leaf == "status":
            d["online"] = bool(data.get("online"))
        elif leaf == "telemetry":
            d.update(online=True, last=data, seen=time.time())
        if not args.once:
            render()

    c.on_connect, c.on_message = on_connect, on_message
    c.connect(args.host, args.port, keepalive=30)
    if args.once:
        c.loop_start()
        time.sleep(args.once)
        c.loop_stop()
        render()
    else:
        try:
            c.loop_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
