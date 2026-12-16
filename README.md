# ESP32 → HiveMQ CE over MQTT/TLS: a fleet starter

## The problem

Getting one ESP32 to publish over MQTT takes an afternoon. Every tutorial ends there.

The trouble starts with the second device. In May 2026 I was prototyping a connected product on an ESP32-S3 against a HiveMQ CE broker on a small VPS. Getting it to talk was the easy part. Then came the questions nobody had answered for me:

- Which devices are online right now, and how does a dashboard that starts late find out?
- What stops device A from reading device B's data, or sending it commands?
- How do I test fifty devices when I own two boards?
- Why does the broker refuse to start with my certificate?

Each one took time away from the product, and none of them is specific to it. They are the same for anyone who moves from one device to a fleet. This repo is what I wish I had found that week: the second-device problems solved once, in a form you can copy.

## Why HiveMQ, and what else I looked at

In May 2026 the prototype already talked to AWS IoT Core, and I compared it with Azure IoT Hub, HiveMQ Cloud, Datacake and a self-hosted stack. Google Cloud IoT Core was off the list because Google shut it down in 2023.

Cost did not decide it. For a pilot of 100 devices AWS IoT Core came out at a couple of dollars a month in messages, cheaper than any broker I would run myself. Three things did:

- **Cloud IoT services get retired.** After Google's exit, AWS retired IoT Fleet Hub in October 2025 and IoT Events in May 2026. A device fleet lives for years in the field. I wanted the devices to speak plain MQTT to a broker I could move, so a vendor decision would change a hostname and not the firmware.
- **Errors should be visible.** On AWS IoT Core a missing policy permission for retained messages made the broker drop the connection with no CONNACK, and the ESP32 library reported it as an ordinary disconnect. Finding it took a long debugging session. On a broker you run, the log tells you.
- **One broker from bench to scale.** HiveMQ CE is open source and runs on a small VPS, and HiveMQ Cloud and Enterprise speak the same MQTT. The devices and topic contract in this repo carry over unchanged if the pilot grows.

What I did not do: benchmark Mosquitto or EMQX. Both are reasonable choices, and most of this repo, everything except the File RBAC configuration, works with any MQTT 5 broker.

## Who it is for

- **Hardware founders and makers** going from a prototype to a pilot of tens or hundreds of devices, who want to own their broker and their data.
- **Teams evaluating HiveMQ CE** who need to see a realistic fleet setup before deciding between self-managed, HiveMQ Cloud or Enterprise.
- **Product managers and consultants** who need a live demo of connected devices without buying hardware: the simulator gives you a fleet in one command.

## Where it fits

Any small fleet of Wi-Fi devices that reports readings and occasionally receives commands:

- Temperature and humidity monitoring in storage rooms, fridges or server closets
- Environmental sensors in buildings, greenhouses or workshops
- Status and alarms from machines on a shop floor
- Pilot deployments of a new connected product, before choosing a platform for scale

## When to use something else

- **Thousands of devices or a strict uptime promise.** CE is a single node. Look at HiveMQ Enterprise or HiveMQ Cloud for clustering and support.
- **Cellular devices.** The firmware here assumes Wi-Fi. The broker side still applies.
- **You want zero operations.** A managed broker costs more per device but nobody on your team gets paged.

## What you get

A working path from an ESP32-S3 to a self-managed [HiveMQ Community Edition](https://github.com/hivemq/hivemq-community-edition) broker over TLS, plus the pieces a fleet needs: a per-device topic contract, online/offline state that survives restarts, per-device access control, a device simulator and a fleet monitor.

```
ESP32-S3 / device_sim.py            HiveMQ CE (Docker)                  fleet_monitor.py
  devices/{id}/telemetry  QoS 0 ──▶  TLS 1.3 on 8883      ──▶  $share/monitors/devices/+/telemetry
  devices/{id}/status     retained   File RBAC (optional)       devices/+/status (retained)
  LWT {"online":false}    QoS 1      one device = one subtree
  devices/{id}/command  ◀── QoS 1 subscribe
```

## What is in here

| Path | What it does |
|---|---|
| `gen-certs.sh` | Self-signed server certificate as PKCS12 (read natively by HiveMQ), with the right SAN and file permissions for the container user |
| `docker-compose.yml`, `config/config.xml` | HiveMQ CE with a plaintext listener for the first test and a TLS listener for everything after |
| `esp32/` | PlatformIO firmware: TLS with a pinned certificate, LWT, retained status, command subscription. Deployment values live in a gitignored `secrets.h` |
| `simulator/device_sim.py` | N simulated devices with the same topic contract, each with its own LWT |
| `subscriber/fleet_monitor.py` | Live table of the fleet. Optional MQTT 5 shared subscription to run several monitors side by side |
| `rbac/` | File RBAC configuration: each device can only touch its own topics; the monitor can read all of them |
| `NOTES.md` | What cost time on the way, and feedback on the CE experience |

## Quick start

```bash
# 1. Certificates (on the broker host). Use the name or IP your clients will connect to.
bash gen-certs.sh mqtt.example.com

# 2. Broker
docker compose up -d
docker logs hivemq-ce --tail 20      # look for "Started TCP Listener with TLS ... 8883"

# 3. Fleet without hardware
pip install "paho-mqtt>=2"
python3 simulator/device_sim.py mqtt.example.com --cafile certs/ca_cert.pem -n 5
python3 subscriber/fleet_monitor.py mqtt.example.com --cafile certs/ca_cert.pem
```

Kill the simulator with `kill -9` and the devices turn `OFFLINE` in the monitor after about 1.5 × keepalive (45 s): that is the broker publishing each device's Last Will.

To try the tools before you have a broker, point them at HiveMQ's public test broker with a unique prefix:
`--prefix demo-$RANDOM` against `broker.hivemq.com` (port 8883, publicly trusted certificate, so no `--cafile`). Never send real data there.

### Real device

```bash
cp esp32/secrets.h.example esp32/src/secrets.h   # Wi-Fi, broker host, device id, CA cert
cd esp32 && pio run -t upload && pio device monitor
```

## Design choices

- **QoS 0 for telemetry, QoS 1 for state and commands.** A lost reading is replaced by the next one; a lost command or a wrong online state has consequences. Note that PubSubClient can only *publish* at QoS 0. The device's own status publish is therefore QoS 0 but retained; the Last Will is QoS 1 and published by the broker.
- **Status is retained and backed by an LWT.** A monitor that starts late still sees which devices are offline. A clean shutdown does not trigger the LWT, so the simulator publishes `offline` itself before disconnecting.
- **Client id = device id = username.** That single convention is what lets one RBAC role cover the whole fleet with `${{clientid}}`.
- **Status is never consumed through a shared subscription.** Telemetry can be split across monitor instances; fleet state must reach all of them.
- **Certificate pinning on the device, not `setInsecure()`.** Self-signed is fine for a bench; for production use a CA you control or a public one, and consider mutual TLS (`client-authentication-mode`, also available in CE).

## Lock it down: per-device access control

CE ships with the `hivemq-allow-all-extension`: any client may connect and use any topic. The open-source [HiveMQ File RBAC Extension](https://github.com/hivemq/hivemq-file-rbac-extension) replaces it:

1. Download the release zip from its GitHub releases page and unpack it into `extensions/hivemq-file-rbac-extension/`.
2. Copy `rbac/credentials.xml` and `rbac/extension-config.xml` over the ones in that folder.
3. Uncomment the two RBAC lines in `docker-compose.yml`. The second one mounts an empty `DISABLED` file into the allow-all extension, which is how HiveMQ disables an extension.
4. `docker compose up -d`, then connect with credentials:
   `device_sim.py ... --password change-me -n 1` and `fleet_monitor.py ... --username fleet-monitor --password change-me-too`.

The example uses plain-text passwords to keep the walkthrough short; switch `password-type` to `HASHED` before it leaves your bench. Credentials are reloaded at runtime (every 60 s by default), so adding a device needs no broker restart.

> Status of this section: the configuration follows the extension's documented schema and has not yet been run end to end in this repo. Issues and corrections welcome.

## Tested

- ESP32-S3 (N16R8) → HiveMQ CE (Docker, Ubuntu 24.04) → Python subscriber over TLS, May 2026, with an earlier version of this firmware. The current one moves all deployment values into `secrets.h` and renames the topics; it has not been reflashed since.
- `device_sim.py` and `fleet_monitor.py` (telemetry, shared subscription, retained status, LWT after `kill -9`) against `broker.hivemq.com`, December 2026.
- `gen-certs.sh` with an IP and a DNS name (SAN, PKCS12, permissions), December 2026.

## Licence

MIT. Built with [Claude Code](https://claude.ai/code) as pair programmer.
