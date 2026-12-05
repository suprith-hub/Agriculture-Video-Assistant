# Agriculture Video Assistant using LLM

Image-based crop problem diagnosis (nutrient deficiency / leaf disease) combined with a PDF-grounded LLM chatbot that answers follow-up questions about the detected problem.

### [Dataset of crop images and nutrients data collected using IoT](https://drive.google.com/drive/folders/1w5yKixEZrLMmK6nFFeIJiT0eI0onUYuj)

All the data from research and project plan, research papers:
[JIRA Confluence](https://suprith7.atlassian.net/jira/software/projects/AGPT/boards/1)

## How it works

1. A user uploads a photo of a plant leaf.
2. A Keras CNN classifies it (e.g. rice nitrogen/phosphorus/potassium deficiency, apple scab / black rot / cedar rust).
3. The predicted class selects a matching reference PDF (e.g. `PDF Data/Rice.pdf` style documents).
4. The PDF is chunked, embedded (OpenAI embeddings) into Chroma, and a LangChain `RetrievalQA` chain (ChatOpenAI) answers the user's questions in a Gradio chat UI.

## Notebooks

| Notebook | Purpose |
|---|---|
| `orchestrator.ipynb` | End-to-end demo: trains/loads a small CNN (224x224, 4 classes, saved as `.h5`), `predict_image()`, PDF RAG `botmessage()`, and a Gradio UI (image upload + chatbot) |
| `Potato_Leaf_Disease.ipynb` | CNN trained on the PlantVillage dataset (256x256, 15 classes, 50 epochs) |
| `Maize_notebook.ipynb` | CNN for maize nitrogen deficiency / wheat leaf rust vs. control, with augmentation (150x150) |
| `Crop_Classification.ipynb` | Fine-tunes `google/vit-base-patch16-224-in21k` (Hugging Face Transformers, TensorFlow) on a local `Crops_Classification/` dataset |

Other files: `tomato_test.jpg` (sample image), `PDF Data/Rice.pdf` (reference document), empty `food_classifier/` and `plant_classifier/` folders.

## Tech stack

Python, TensorFlow/Keras, Hugging Face `transformers`/`datasets`/`evaluate`, LangChain, ChromaDB, OpenAI API, PyPDF, Gradio, Jupyter.

## Prerequisites

- Python 3 with Jupyter
- An OpenAI API key (the RAG chain uses `OpenAIEmbeddings` and `ChatOpenAI`; the notebook also does `import constants`, a local module expected to hold your key — not included in the repo)
- The image datasets and PDFs referenced by the notebooks (not committed; the notebooks contain `path/to/data` placeholders you must edit)

## Usage

```bash
pip install tensorflow keras transformers datasets evaluate langchain chromadb openai pypdf gradio matplotlib jupyter
jupyter notebook
```

1. Train a model in `orchestrator.ipynb` (set `train_data_dir` / `validation_data_dir`) or load an existing `.h5` file.
2. Point the `doc` paths in `botmessage()` to your reference PDFs.
3. Run the Gradio cell, upload a leaf image, then ask questions in the chat box.

## Notes / limitations

- Notebook-based prototype; paths are placeholders and the dataset is not in the repo.
- Uses legacy LangChain/Keras APIs (`langchain.llms`, `fit_generator`), so pin older versions if imports fail.
- The Gradio class-to-PDF mapping in `orchestrator.ipynb` is a prototype and covers only a handful of classes.
