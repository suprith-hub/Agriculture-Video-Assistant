"""Gradio web app: upload a leaf video/photo, get a diagnosis, then chat about it.

Run:  python app.py        (then open http://127.0.0.1:7860)
"""

from __future__ import annotations

import gradio as gr

from agri_assistant.assistant import AgriAssistant, Diagnosis
from agri_assistant.config import get_settings

assistant = AgriAssistant(get_settings())


def analyze(video_path, image_path):
    path = video_path or image_path
    if not path:
        return "Upload a video or a photo first.", None, []
    try:
        diag = assistant.diagnose(path)
    except Exception as e:  # show the problem (missing model, bad file) in the UI
        return f"**Error:** {e}", None, []
    greeting = f"I detected **{diag.label}**. Ask me what it means, how to treat it, or how to prevent it."
    return diag.markdown(), diag, [{"role": "assistant", "content": greeting}]


def read_soil():
    soil = assistant.latest_soil()
    return soil.describe() if soil else "No recent soil reading (sensors not configured, offline or stale)."


def respond(message, history, diag: Diagnosis | None, use_sensors: bool):
    if not message.strip():
        return "", history
    history = history + [{"role": "user", "content": message}]
    if diag is None:
        history.append({"role": "assistant", "content": "Please analyze a video or photo first so I know which crop problem we are discussing."})
        return "", history
    try:
        soil = assistant.latest_soil() if use_sensors else None
        answer = assistant.ask(message, diag, soil)
    except Exception as e:
        answer = f"Sorry, I could not get an answer: {e}"
    history.append({"role": "assistant", "content": answer})
    return "", history


def make_chatbot():
    """Chatbot using the `messages` format ({"role","content"} dicts). Gradio 6 made
    that the only format and dropped the `type` argument, so fall back without it."""
    try:
        return gr.Chatbot(type="messages", height=480, label="Assistant")
    except TypeError:
        return gr.Chatbot(height=480, label="Assistant")


with gr.Blocks(title="Agricultural Video Assistant") as demo:
    gr.Markdown("# Agricultural Video Assistant\nDiagnose crop problems from a video or photo, then ask follow-up questions.")
    diag_state = gr.State(None)
    with gr.Row():
        with gr.Column(scale=1):
            vid = gr.Video(label="Crop video")
            img = gr.Image(type="filepath", label="...or a leaf photo")
            analyze_btn = gr.Button("Analyze", variant="primary")
            result = gr.Markdown()
            with gr.Accordion("Soil sensors (IoT)", open=False):
                soil_box = gr.Markdown("Click refresh to read the latest ThingSpeak data.")
                soil_btn = gr.Button("Refresh sensor reading")
                use_sensors = gr.Checkbox(value=True, label="Include soil readings in answers")
        with gr.Column(scale=1):
            chat = make_chatbot()
            box = gr.Textbox(placeholder="e.g. How do I treat this?", show_label=False)
            gr.ClearButton([box, chat])

    analyze_btn.click(analyze, [vid, img], [result, diag_state, chat])
    soil_btn.click(read_soil, None, soil_box)
    box.submit(respond, [box, chat, diag_state, use_sensors], [box, chat])

if __name__ == "__main__":
    demo.launch()
