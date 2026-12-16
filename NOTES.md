# Notes from a first self-managed HiveMQ CE deployment

Written by a product manager who builds, for two readers: the next developer setting up CE, and the people who build it. Observed on HiveMQ CE 2025.5 in Docker on Ubuntu 24.04 (May 2026); re-checked against the CE repository and docs in December 2026.

## Part 1: what cost time, and how to skip it

1. **Keystore permissions.** The container runs as UID 10000. Keys created by root with mode 600 are unreadable, and the broker restarts in a loop with *"Cannot find KeyStore at path …"*: the file is there, it just cannot be read. `gen-certs.sh` sets 644 on the keystore. About 20 minutes.
2. **There is no Control Center in CE.** Configuration snippets copied from Enterprise examples include a `<control-center>` block; in my run CE started normally and nothing listened on 8080, with no log line saying why. Use MQTT Explorer, `mosquitto_sub`, or `fleet_monitor.py`. About 20 minutes.
3. **Test plaintext first, then TLS.** Port 1883 separates firewall and networking problems from certificate problems. Close it afterwards.
4. **PKCS12 works directly.** No JKS conversion or `keytool` needed.
5. **ESP32:** `WiFiClientSecure::setCACert()` with the full PEM pins a self-signed certificate fine. The CN/SAN must match the host the device dials (IP or DNS).
6. **PubSubClient publishes at QoS 0 only.** Plan state messages around retain + LWT, or use a client library with QoS 1 publish.
7. **No `curl` healthcheck on 8080.** Nothing serves HTTP in CE, so a healthcheck copied from older examples marks a healthy broker as unhealthy.
8. **Access control exists for CE, but you have to know where.** The open-source File RBAC extension gives per-topic permissions with `${{clientid}}` substitution. Nothing in the CE startup output points to it.

## Part 2: feedback for the HiveMQ team

CE itself was solid: TLS 1.3 came up cleanly, QoS, retained messages, LWT and shared subscriptions behaved exactly as the spec says, and the broker listens about three seconds after start. The friction was in what surrounds it.

**The security banner warns but does not point anywhere.** Every boot prints a large allow-all warning. One added line, "to authenticate clients, install the File RBAC extension: <link>", would turn the most-read message in the log into the next step. The same line could name the Enterprise Security Extension for teams that need LDAP or OAuth.

**Silence where a sentence would do.** A `<control-center>` block in a CE config is accepted without a word. A `WARN` saying "Control Center is not part of HiveMQ CE" saves the next person the networking detour. The keystore error could say *not readable by uid 10000* instead of *cannot find*; the OS already distinguishes the two.

**The road from CE to a fleet is undocumented.** The questions arrive in a predictable order: device two (who is online?), device ten (who may publish where?), first customer (high availability, observability, audit trail, integration with the data stack). Each has an answer in the HiveMQ ecosystem, some open source, some commercial. A single "CE to production" page that maps each stage to its answer would help developers succeed with CE and show them, honestly, when the commercial platform earns its place. Today a developer who hits one of those walls is as likely to look at a hosted broker as at HiveMQ's own next step.

**Version naming.** Most search results still describe HiveMQ 4.x. A short note on what changed between 4.x and the calendar-versioned releases would save returning developers time.
