# Hardware: IoT soil monitoring

Two small firmware projects collect soil data in the field and push it to
[ThingSpeak](https://thingspeak.com); the Python app reads it back
(`agri_assistant/sensors.py`) and feeds it to the assistant alongside the
vision diagnosis.

```
[Sensor node: Arduino Nano]  --NRF24L01 (2.4 GHz)-->  [Gateway: ESP32]  --Wi-Fi-->  ThingSpeak  -->  Python app
 NPK + moisture + DS18B20                              NRF24L01 + Wi-Fi
```

## Bill of materials

| Part | Used for |
|---|---|
| Arduino Nano | sensor node MCU |
| ESP32 dev board | gateway (radio + Wi-Fi) |
| 2 x NRF24L01 PA+LNA modules (+ adapter boards or 10 uF caps) | long-range link node to gateway |
| RS485 NPK soil sensor (N, P, K) | nutrient levels, Modbus RTU |
| MAX485 TTL-to-RS485 module | talk to the NPK sensor |
| Capacitive soil moisture sensor v1.2 | moisture |
| DS18B20 (waterproof) + 4.7 kΩ resistor | soil temperature |
| 12 to 24 V supply (NPK sensor) + 5 V supply for the Nano | power |

## Wiring: sensor node (Arduino Nano)

| Device pin | Nano pin | Note |
|---|---|---|
| NRF24 CE / CSN | D9 / D10 | |
| NRF24 SCK / MOSI / MISO | D13 / D11 / D12 | hardware SPI |
| NRF24 VCC / GND | **3.3 V** / GND | add a 10 µF capacitor across VCC-GND; PA+LNA modules need a stable 3.3 V (an adapter board with regulator is best) |
| MAX485 RO / DI | D2 / D3 | software serial RX / TX |
| MAX485 DE + RE (tied together) | D7 | direction control |
| MAX485 A / B | NPK sensor A / B | RS485 pair |
| NPK sensor power | 12 to 24 V supply | share GND with the Nano |
| DS18B20 data | D4 | 4.7 kΩ pull-up from data to 5 V |
| Soil moisture AOUT | A0 | |

## Wiring: gateway (ESP32)

| NRF24 pin | ESP32 pin |
|---|---|
| CE / CSN | GPIO 4 / GPIO 5 |
| SCK / MISO / MOSI | GPIO 18 / 19 / 23 |
| VCC / GND | 3.3 V / GND (+ 10 µF capacitor) |

## ThingSpeak channel

Create a channel with five fields:

| Field | Meaning |
|---|---|
| 1 | Soil moisture (%) |
| 2 | Soil temperature (°C) |
| 3 | Nitrogen (mg/kg) |
| 4 | Phosphorus (mg/kg) |
| 5 | Potassium (mg/kg) |

Copy the **Write API key** into the gateway's `secrets.h`, and the **Channel ID**
(and **Read API key** if the channel is private) into the project's `.env`.

## Flashing

1. Arduino IDE → Library Manager: install **RF24** (TMRh20), **OneWire**, **DallasTemperature**. For the ESP32, install the *esp32* board package.
2. **Calibrate moisture:** open the Serial Monitor of the node, note the raw value with the probe in dry air and in water, then set `MOISTURE_AIR_RAW` / `MOISTURE_WATER_RAW` in `sensor_node.ino`.
3. Flash `sensor_node/sensor_node.ino` to the Nano (board: Arduino Nano, 9600 baud monitor).
4. In `gateway/`, copy `secrets.example.h` to `secrets.h`, fill in Wi-Fi + ThingSpeak key, then flash `gateway/gateway.ino` to the ESP32 (115200 baud monitor).
5. Within about 30 s the gateway prints each packet and `ThingSpeak HTTP 200`.

## Notes and limits

- **NPK sensor protocol:** the node assumes the common RS485 probe: slave address 1, 4800 baud, function 3, N/P/K in registers `0x1E` to `0x20`. Check your sensor's datasheet and adjust `NPK_BAUD`, `NPK_SLAVE_ADDR`, `NPK_FIRST_REG` if it differs. A bad CRC or no answer just clears the NPK status bit; the other values are still uploaded.
- NPK probes are only indicative. The thresholds in `agri_assistant/sensors.py` are generic placeholders; calibrate them for your crop and soil.
- `Payload` is defined in both sketches and **must stay identical** in both.
- One sensor node per gateway/channel. For several nodes, give each its own ThingSpeak channel (extend the gateway) or add more fields.
- Gateway uses HTTPS without certificate pinning (`setInsecure()`); pin the certificate for production.
- The `.ino` files have not been compiled here: build them once in the Arduino IDE after wiring.
