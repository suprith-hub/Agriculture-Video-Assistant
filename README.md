# Agricultural Video Assistant

Point a camera (or upload a video/photo) at a crop, and the assistant **diagnoses the problem** (nutrient deficiency or leaf disease), reads **live soil data from IoT sensors**, and lets the farmer **chat about it**. Answers are grounded in reference PDFs through retrieval-augmented generation (RAG).

Senior project (ISP) at M S Ramaiah Institute of Technology, Bengaluru (2023-24). The full write-up is the *Agricultural Video Assistant LLM Report*.

- Crop images + nutrient data collected with IoT: [Google Drive dataset](https://drive.google.com/drive/folders/1w5yKixEZrLMmK6nFFeIJiT0eI0onUYuj)
- Research notes and project plan: [JIRA board](https://suprith7.atlassian.net/jira/software/projects/AGPT/boards/1)

## How it works

```
                      ┌───────────────────────────── Field hardware ─────────────────────────────┐
                      │ Arduino Nano node ──NRF24L01──▶ ESP32 gateway ──Wi-Fi──▶ ThingSpeak      │
                      │ NPK · moisture · temperature                                              │
                      └───────────────────────────────────────────────┬──────────────────────────┘
                                                                      │ latest soil reading
 video / photo ─▶ sharpest frames ─▶ Keras CNN ─▶ diagnosis ─────────┼──▶ LLM (OpenAI) ─▶ answer
 (OpenCV)                           (per-class probs, averaged)       │      ▲
                                                                      │      │ top-k chunks
 reference PDFs ─▶ chunks ─▶ embeddings ─▶ Chroma ────────────────────┴──────┘
 (matched to the diagnosed class by file name)
```

1. **Video acquisition**: `agri_assistant/video.py` samples frames from a video file or a live camera/RTSP stream and keeps the sharpest ones.
2. **Classification**: `agri_assistant/classifier.py` runs a Keras model on the kept frames and averages the probabilities. A low-confidence result is flagged to the user.
3. **Soil data**: `agri_assistant/sensors.py` reads the latest moisture, temperature and N/P/K values that the field hardware uploaded to ThingSpeak.
4. **RAG + LLM**: `agri_assistant/rag.py` picks the PDFs in `PDF Data/` whose file name matches the diagnosed class, embeds them once into a persistent Chroma store, and retrieves the best chunks. `agri_assistant/assistant.py` sends diagnosis + soil readings + chunks to the LLM.
5. **Interface**: a Gradio web app (`app.py`) and a CLI (`python -m agri_assistant.cli`).

The report compared a Keras `Sequential` CNN (95% accuracy), a plain CNN (90%) and a Vision Transformer (85%), and chose the Sequential model for classification.

## Repository layout

| Path | What it is |
|---|---|
| `app.py` | Gradio web app: upload, analyze, chat |
| `agri_assistant/` | Python package: `video`, `classifier`, `sensors`, `rag`, `assistant`, `cli`, `config` |
| `train_classifier.py` | Trains the image classifier from a folder-per-class dataset |
| `hardware/sensor_node/` | Arduino Nano firmware: NPK (RS485/Modbus), soil moisture, DS18B20, NRF24L01 transmit |
| `hardware/gateway/` | ESP32 firmware: NRF24L01 receive, Wi-Fi upload to ThingSpeak |
| `hardware/README.md` | Parts list, wiring tables, ThingSpeak setup, flashing steps |
| `PDF Data/` | Reference PDFs for RAG (currently `Rice.pdf`) |
| `models/` | Trained model + `labels.json` go here (git-ignored) |
| `tests/` | Unit tests for the logic that needs no GPU, API key or hardware |
| `orchestrator.ipynb` | Original prototype of the whole pipeline (kept for reference) |
| `Crop_Classification.ipynb`, `Potato_Leaf_Disease.ipynb`, `Maize_notebook.ipynb` | Model experiments: ViT fine-tune, PlantVillage CNN, maize/wheat CNN |
| `tomato_test.jpg` | Sample image |

## Quick start (software only)

Requires Python 3.10+ and an [OpenAI API key](https://platform.openai.com/api-keys).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then put your OPENAI_API_KEY in .env
```

### 1. Get a trained model

The trained model is not stored in git. Download the dataset (link above), arrange it as one folder per class, and train:

```
data/
  rice_nitrogen_deficiency/*.jpg
  rice_potassium_deficiency/*.jpg
  apple_scab/*.jpg
  ...
```

```bash
python train_classifier.py --data data --epochs 20
```

This writes `models/crop_classifier.keras` and `models/labels.json` (the class names in training order). The folder names become the labels shown to the user, so name them clearly.

### 2. Add reference PDFs

Put PDFs in `PDF Data/` and **put the crop and/or disease in the file name**. The assistant picks the PDF(s) whose name overlaps the diagnosed label most, for example:

| Diagnosed class | Matched file |
|---|---|
| `rice_nitrogen_deficiency` | `Rice.pdf` |
| `Apple___Black_rot` | `Apple_Black_rot.pdf` (not `apple_scab.pdf`) |

If nothing matches, the assistant says so and gives clearly labelled general advice instead of citing a document.

### 3. Run

```bash
python app.py                                   # web UI at http://127.0.0.1:7860

python -m agri_assistant.cli diagnose tomato_test.jpg -q "How do I treat this?"
python -m agri_assistant.cli diagnose field.mp4 -q "Is the soil a problem?"
python -m agri_assistant.cli camera --source 0  # webcam, or an RTSP/HTTP URL
python -m agri_assistant.cli sensors            # print the latest soil reading
```

The embeddings for each PDF set are computed once and cached in `.vectorstore/`.

## Hardware (optional but part of the full system)

The field unit measures **soil moisture, soil temperature and N/P/K** and uploads them to ThingSpeak, so the assistant can combine what it *sees* with what the soil *measures*.

- `hardware/sensor_node/sensor_node.ino`: Arduino Nano reads a capacitive moisture sensor, a DS18B20 and an RS485 NPK probe (Modbus RTU, CRC-checked) and transmits over NRF24L01 every 30 s.
- `hardware/gateway/gateway.ino`: ESP32 receives the packets and uploads them to ThingSpeak (rate-limited to the free tier).

Wiring tables, bill of materials, calibration and flashing steps are in [hardware/README.md](hardware/README.md). Then set `THINGSPEAK_CHANNEL_ID` (and `THINGSPEAK_READ_API_KEY` for a private channel) in `.env`. Without them the app runs fine; the soil panel just reports that no reading is available.

## Configuration

Set in `.env` or the environment (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | - | required for answers |
| `OPENAI_MODEL` | `gpt-4o-mini` | chat model |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | PDF embeddings |
| `MODEL_PATH` / `LABELS_PATH` | `models/crop_classifier.keras` / `models/labels.json` | classifier files |
| `MIN_CONFIDENCE` | `0.5` | below this the diagnosis is flagged as uncertain |
| `KNOWLEDGE_DIR` | `PDF Data` | folder of reference PDFs |
| `FRAMES_SAMPLED` / `FRAMES_KEPT` | `16` / `5` | frames sampled from a video / sharpest kept |
| `THINGSPEAK_CHANNEL_ID`, `THINGSPEAK_READ_API_KEY` | empty | soil sensor data |

## Tests

```bash
python -m unittest discover -s tests -v
```

Covers the Modbus CRC used by the firmware, sensor parsing and thresholds, PDF-to-class matching, and frame selection.

## Limitations and honesty notes

- **No model or full dataset is committed.** You train your own (the script is included) or download the dataset linked above.
- The classifier is a **single general model**. The report also describes **separate specialised models per crop** (VGG16 for banana; autoencoder, ANN, SVM, KNN, Random Forest on soil nutrients for maize). Only experiments for these exist in the notebooks; they are not wired into `app.py`.
- The report's **web search tool, pest detection and video-based water-level assessment** are described as scope/future work and are **not implemented** here.
- NPK sensors are only indicative, and the soil thresholds in `agri_assistant/sensors.py` are generic placeholders: calibrate them for your crop and soil.
- The assistant gives guidance, not prescriptions. It is instructed not to invent pesticide or fertiliser doses; confirm those with a local agricultural extension officer.
- The firmware (`.ino`) was written to the report's hardware description but **has not been compiled or run on real boards** in this repository's history. Test on the bench (see `hardware/README.md`) before field use.
- `food_classifier/` and `plant_classifier/` are empty placeholders from the original project.

## Team

Abhinav S, Shreyas S, Suprith K G, Varun Karthik. Guide: Dr. Anitha P, Department of Information Science & Engineering, M S Ramaiah Institute of Technology.
