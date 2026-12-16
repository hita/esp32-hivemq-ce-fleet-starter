// ESP32 -> HiveMQ CE over MQTT/TLS: telemetry, retained status with LWT, command topic.
// All deployment-specific values (Wi-Fi, broker host, credentials, CA certificate)
// live in secrets.h, which is gitignored. Copy secrets.h.example to src/secrets.h.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "secrets.h"

// --- Topics -------------------------------------------------------------------
// devices/{device_id}/telemetry  QoS 0, not retained  (loss-tolerant, frequent)
// devices/{device_id}/status     retained; LWT publishes {"online":false}
// devices/{device_id}/command    subscribed at QoS 1
// The device id is also the MQTT client id, so the File RBAC role can use
// ${{clientid}} to lock each device to its own subtree (see rbac/).

String topic(const char* leaf) { return String("devices/") + DEVICE_ID + "/" + leaf; }

// --- Simulated sensors (replace with real drivers) ------------------------------
float readTemperatureC() { return 21.0 + random(-20, 20) * 0.05; }
float readHumidityPct()  { return 45.0 + random(-50, 50) * 0.1; }

// --- MQTT + Wi-Fi ----------------------------------------------------------------
WiFiClientSecure net;
PubSubClient mqtt(net);
unsigned long lastPublish = 0;
const unsigned long PUBLISH_INTERVAL_MS = 10000;

void onCommand(char* t, byte* payload, unsigned int length) {
    String msg;
    for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];
    Serial.println("CMD on " + String(t) + ": " + msg);
    // Parse and act on commands here.
}

void connectWifi() {
    Serial.print("Wi-Fi");
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
    Serial.println(" OK " + WiFi.localIP().toString());
}

void connectMqtt() {
    net.setCACert(CA_CERT);              // pin the broker certificate; never setInsecure() outside a bench test
    mqtt.setServer(MQTT_HOST, MQTT_PORT);
    mqtt.setCallback(onCommand);
    mqtt.setBufferSize(512);

    String statusTopic = topic("status");
    String offline = String("{\"online\":false,\"device_id\":\"") + DEVICE_ID + "\"}";
    String online  = String("{\"online\":true,\"device_id\":\"")  + DEVICE_ID + "\"}";

    while (!mqtt.connected()) {
        Serial.print("MQTT");
        // LWT: QoS 1, retained. The broker publishes it if the device drops without DISCONNECT.
        if (mqtt.connect(DEVICE_ID, MQTT_USER, MQTT_PASS, statusTopic.c_str(), 1, true, offline.c_str())) {
            Serial.println(" OK");
            // PubSubClient can only PUBLISH at QoS 0. Retain makes the latest status
            // available to late subscribers even so.
            mqtt.publish(statusTopic.c_str(), online.c_str(), true);
            mqtt.subscribe(topic("command").c_str(), 1);
        } else {
            // rc 4/5 = bad credentials / not authorized (check rbac/credentials.xml)
            Serial.println(" failed rc=" + String(mqtt.state()) + ", retry in 5 s");
            delay(5000);
        }
    }
}

void publishTelemetry() {
    JsonDocument doc;
    doc["device_id"]    = DEVICE_ID;
    doc["uptime_s"]     = millis() / 1000;
    doc["temp_c"]       = round(readTemperatureC() * 10) / 10.0;
    doc["humidity_pct"] = round(readHumidityPct() * 10) / 10.0;
    doc["rssi_dbm"]     = WiFi.RSSI();

    char buf[256];
    serializeJson(doc, buf);
    mqtt.publish(topic("telemetry").c_str(), buf, false);
    Serial.println("TX " + String(buf));
}

void setup() {
    Serial.begin(115200);
    delay(500);
    connectWifi();
    connectMqtt();
}

void loop() {
    if (WiFi.status() != WL_CONNECTED) connectWifi();
    if (!mqtt.connected()) connectMqtt();
    mqtt.loop();
    if (millis() - lastPublish > PUBLISH_INTERVAL_MS) {
        lastPublish = millis();
        publishTelemetry();
    }
}
