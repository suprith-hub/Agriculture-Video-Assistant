/*
 * Agricultural Video Assistant - GATEWAY  (ESP32)
 *
 * Receives sensor packets from the Arduino Nano node over NRF24L01 and uploads
 * them to ThingSpeak, where the Python app (agri_assistant/sensors.py) reads them.
 *
 * ThingSpeak channel fields (must match agri_assistant/config.py):
 *   field1 = soil moisture (%)      field2 = soil temperature (C)
 *   field3 = nitrogen (mg/kg)       field4 = phosphorus (mg/kg)   field5 = potassium (mg/kg)
 *
 * Setup: copy secrets.example.h to secrets.h and fill it in.
 * Libraries: RF24 (TMRh20); WiFi/HTTPClient come with the ESP32 Arduino core.
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <RF24.h>
#include "secrets.h"   // WIFI_SSID, WIFI_PASSWORD, THINGSPEAK_WRITE_KEY

// ---------------- configuration ----------------
#define PIN_NRF_CE         4
#define PIN_NRF_CSN        5          // SCK=18, MISO=19, MOSI=23 (default VSPI)
#define MIN_UPLOAD_GAP_MS  20000UL    // ThingSpeak free tier: 1 update / 15 s
#define RADIO_CHANNEL      108
const byte RADIO_ADDRESS[6] = "AGRI1";

// ---------------- radio payload (keep identical in sensor_node.ino) ----------------
struct __attribute__((packed)) Payload {
  uint8_t  nodeId;
  uint16_t seq;
  int16_t  tempX10;
  uint8_t  moisture;
  uint16_t n, p, k;
  uint8_t  status;      // bit0 temp valid, bit1 moisture valid, bit2 NPK valid
};
#define ST_TEMP  0x01
#define ST_MOIST 0x02
#define ST_NPK   0x04

RF24 radio(PIN_NRF_CE, PIN_NRF_CSN);
Payload latest;
bool havePending = false;
unsigned long lastUpload = 0;

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Connecting to %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print('.'); }
  Serial.println(WiFi.status() == WL_CONNECTED ? " connected" : " FAILED (will retry)");
}

bool uploadToThingSpeak(const Payload &p) {
  if (WiFi.status() != WL_CONNECTED) return false;
  String url = String("https://api.thingspeak.com/update?api_key=") + THINGSPEAK_WRITE_KEY;
  if (p.status & ST_MOIST) url += "&field1=" + String(p.moisture);
  if (p.status & ST_TEMP)  url += "&field2=" + String(p.tempX10 / 10.0, 1);
  if (p.status & ST_NPK)   url += "&field3=" + String(p.n) + "&field4=" + String(p.p) + "&field5=" + String(p.k);

  WiFiClientSecure client;
  client.setInsecure();                 // encrypted but certificate not pinned; pin api.thingspeak.com for production
  HTTPClient http;
  if (!http.begin(client, url)) return false;
  int code = http.GET();
  String body = http.getString();       // ThingSpeak returns the entry id, or "0" if rejected
  http.end();
  Serial.printf("ThingSpeak HTTP %d, entry %s\n", code, body.c_str());
  return code == 200 && body != "0";
}

void setup() {
  Serial.begin(115200);
  if (!radio.begin()) {
    Serial.println("NRF24L01 not found - check wiring and 3.3V supply");
    while (true) delay(1000);
  }
  radio.setChannel(RADIO_CHANNEL);
  radio.setDataRate(RF24_250KBPS);
  radio.setPALevel(RF24_PA_HIGH);
  radio.openReadingPipe(1, RADIO_ADDRESS);
  radio.startListening();
  connectWifi();
  Serial.println("Gateway ready");
}

void loop() {
  if (radio.available()) {
    Payload p;
    radio.read(&p, sizeof(p));
    Serial.printf("node %u seq %u: moisture=%u%% T=%.1fC N/P/K=%u/%u/%u status=%u\n",
                  p.nodeId, p.seq, p.moisture, p.tempX10 / 10.0, p.n, p.p, p.k, p.status);
    latest = p;
    havePending = true;
  }

  if (havePending && (lastUpload == 0 || millis() - lastUpload >= MIN_UPLOAD_GAP_MS)) {
    connectWifi();
    if (uploadToThingSpeak(latest)) {
      havePending = false;
      lastUpload = millis();
    } else {
      lastUpload = millis() - MIN_UPLOAD_GAP_MS + 5000;   // retry in ~5 s
    }
  }
  delay(10);
}
