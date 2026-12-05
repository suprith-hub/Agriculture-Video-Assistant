/*
 * Agricultural Video Assistant - SOIL SENSOR NODE  (Arduino Nano)
 *
 * Reads soil moisture, soil temperature and N/P/K, then sends one packet over
 * an NRF24L01 radio to the ESP32 gateway (see ../gateway/gateway.ino).
 *
 * Libraries (Arduino Library Manager): RF24 (TMRh20), OneWire, DallasTemperature.
 * Wiring: see ../README.md
 */
#include <SPI.h>
#include <RF24.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <SoftwareSerial.h>

// ---------------- configuration ----------------
#define NODE_ID            1
#define SEND_INTERVAL_MS   30000UL   // ThingSpeak accepts one update per 15 s per channel

// Pins
#define PIN_NRF_CE         9
#define PIN_NRF_CSN        10        // SCK=D13, MOSI=D11, MISO=D12 (hardware SPI)
#define PIN_ONEWIRE        4         // DS18B20 data (4.7k pull-up to 5V)
#define PIN_MOISTURE       A0        // capacitive soil moisture sensor, analog out
#define PIN_RS485_RX       2         // MAX485 RO  -> Nano D2
#define PIN_RS485_TX       3         // MAX485 DI  <- Nano D3
#define PIN_RS485_DE_RE    7         // MAX485 DE and RE tied together

// Capacitive sensor calibration: note the raw analogRead() in dry air and with the
// probe in a glass of water, then put your numbers here.
#define MOISTURE_AIR_RAW   620       // 0 %
#define MOISTURE_WATER_RAW 310       // 100 %

#define NPK_BAUD           4800      // most RS485 NPK probes ship at 4800 (check the datasheet)
#define NPK_SLAVE_ADDR     0x01
#define NPK_FIRST_REG      0x001E    // N, P, K are in 3 consecutive holding registers

// Must match the gateway
const byte RADIO_ADDRESS[6] = "AGRI1";
#define RADIO_CHANNEL      108

// ---------------- radio payload (keep identical in gateway.ino) ----------------
struct __attribute__((packed)) Payload {
  uint8_t  nodeId;
  uint16_t seq;
  int16_t  tempX10;     // soil temperature in 0.1 C
  uint8_t  moisture;    // 0..100 %
  uint16_t n, p, k;     // mg/kg
  uint8_t  status;      // bit0 = temperature valid, bit1 = moisture valid, bit2 = NPK valid
};
#define ST_TEMP  0x01
#define ST_MOIST 0x02
#define ST_NPK   0x04

RF24 radio(PIN_NRF_CE, PIN_NRF_CSN);
OneWire oneWire(PIN_ONEWIRE);
DallasTemperature tempSensor(&oneWire);
SoftwareSerial rs485(PIN_RS485_RX, PIN_RS485_TX);
uint16_t seqNo = 0;

// ---------------- Modbus RTU helpers ----------------
uint16_t modbusCrc(const uint8_t *buf, uint8_t len) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < len; i++) {
    crc ^= buf[i];
    for (uint8_t b = 0; b < 8; b++) crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
  }
  return crc;
}

// Read N, P, K (mg/kg). Returns false on timeout / bad CRC.
bool readNPK(uint16_t &n, uint16_t &p, uint16_t &k) {
  uint8_t req[8] = {NPK_SLAVE_ADDR, 0x03, (uint8_t)(NPK_FIRST_REG >> 8), (uint8_t)(NPK_FIRST_REG & 0xFF), 0x00, 0x03, 0, 0};
  uint16_t crc = modbusCrc(req, 6);
  req[6] = crc & 0xFF;          // CRC is sent low byte first
  req[7] = crc >> 8;

  while (rs485.available()) rs485.read();      // drop stale bytes
  digitalWrite(PIN_RS485_DE_RE, HIGH);          // transmit
  delay(2);
  rs485.write(req, sizeof(req));
  delay(2);                                     // SoftwareSerial write() blocks; small guard
  digitalWrite(PIN_RS485_DE_RE, LOW);           // receive

  uint8_t resp[11];                             // addr, func, bytecount(6), 6 data bytes, crc lo, crc hi
  uint8_t got = 0;
  unsigned long start = millis();
  while (got < sizeof(resp) && millis() - start < 600) {
    if (rs485.available()) resp[got++] = rs485.read();
  }
  if (got != sizeof(resp)) return false;
  if (resp[0] != NPK_SLAVE_ADDR || resp[1] != 0x03 || resp[2] != 6) return false;
  uint16_t rxCrc = resp[9] | ((uint16_t)resp[10] << 8);
  if (rxCrc != modbusCrc(resp, 9)) return false;
  n = ((uint16_t)resp[3] << 8) | resp[4];
  p = ((uint16_t)resp[5] << 8) | resp[6];
  k = ((uint16_t)resp[7] << 8) | resp[8];
  return true;
}

uint8_t readMoisturePct() {
  long sum = 0;
  for (uint8_t i = 0; i < 8; i++) { sum += analogRead(PIN_MOISTURE); delay(5); }
  long raw = sum / 8;
  long pct = map(raw, MOISTURE_AIR_RAW, MOISTURE_WATER_RAW, 0, 100);
  return (uint8_t)constrain(pct, 0, 100);
}

void haltBlink(const __FlashStringHelper *msg) {
  Serial.println(msg);
  pinMode(LED_BUILTIN, OUTPUT);
  while (true) { digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN)); delay(200); }
}

void setup() {
  Serial.begin(9600);
  pinMode(PIN_RS485_DE_RE, OUTPUT);
  digitalWrite(PIN_RS485_DE_RE, LOW);
  rs485.begin(NPK_BAUD);
  tempSensor.begin();

  if (!radio.begin()) haltBlink(F("NRF24L01 not found - check wiring and 3.3V supply"));
  radio.setChannel(RADIO_CHANNEL);
  radio.setDataRate(RF24_250KBPS);       // longest range
  radio.setPALevel(RF24_PA_HIGH);        // PA+LNA modules need a solid 3.3V + 10uF cap; use RF24_PA_LOW for bench tests
  radio.setRetries(5, 15);
  radio.openWritingPipe(RADIO_ADDRESS);
  radio.stopListening();
  Serial.println(F("Sensor node ready"));
}

void loop() {
  Payload pl = {};
  pl.nodeId = NODE_ID;
  pl.seq = seqNo++;

  tempSensor.requestTemperatures();
  float t = tempSensor.getTempCByIndex(0);
  if (t != DEVICE_DISCONNECTED_C) { pl.tempX10 = (int16_t)(t * 10); pl.status |= ST_TEMP; }

  pl.moisture = readMoisturePct();
  pl.status |= ST_MOIST;

  uint16_t n = 0, p = 0, k = 0;          // locals: GCC cannot bind references to packed-struct fields
  if (readNPK(n, p, k)) { pl.n = n; pl.p = p; pl.k = k; pl.status |= ST_NPK; }

  Serial.print(F("seq ")); Serial.print(pl.seq);
  Serial.print(F(" T=")); Serial.print(pl.tempX10 / 10.0);
  Serial.print(F(" M=")); Serial.print(pl.moisture);
  Serial.print(F("% N/P/K=")); Serial.print(pl.n); Serial.print('/'); Serial.print(pl.p); Serial.print('/'); Serial.print(pl.k);
  Serial.print(F(" status=")); Serial.println(pl.status);

  bool ok = radio.write(&pl, sizeof(pl));
  Serial.println(ok ? F("sent") : F("send failed (no ack from gateway)"));

  delay(SEND_INTERVAL_MS);
}
