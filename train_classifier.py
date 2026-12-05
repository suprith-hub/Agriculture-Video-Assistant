"""Train the crop-problem image classifier.

Expected data layout (one sub-folder per class; folder names become the labels):

    data/
      rice_nitrogen_deficiency/*.jpg
      rice_potassium_deficiency/*.jpg
      apple_scab/*.jpg
      ...

Usage:
    python train_classifier.py --data data --epochs 20

Writes models/crop_classifier.keras and models/labels.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_model(num_classes: int, size: int):
    import tensorflow as tf
    from tensorflow.keras import layers

    return tf.keras.Sequential(
        [
            layers.Input(shape=(size, size, 3)),
            layers.Rescaling(1.0 / 255),  # inside the graph: inference needs no manual scaling
            layers.RandomFlip("horizontal"),
            layers.RandomRotation(0.1),
            layers.RandomZoom(0.2),
            layers.Conv2D(32, 3, activation="relu"),
            layers.MaxPooling2D(),
            layers.Conv2D(64, 3, activation="relu"),
            layers.MaxPooling2D(),
            layers.Conv2D(128, 3, activation="relu"),
            layers.MaxPooling2D(),
            layers.Flatten(),
            layers.Dense(128, activation="relu"),
            layers.Dropout(0.5),
            layers.Dense(num_classes, activation="softmax"),  # softmax: matches categorical crossentropy
        ]
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="folder with one sub-folder per class")
    ap.add_argument("--out", default="models", help="output folder")
    ap.add_argument("--size", type=int, default=224)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--val-split", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    import tensorflow as tf

    common = dict(
        validation_split=args.val_split,
        seed=args.seed,
        image_size=(args.size, args.size),
        batch_size=args.batch,
        label_mode="categorical",
    )
    train = tf.keras.utils.image_dataset_from_directory(args.data, subset="training", **common)
    val = tf.keras.utils.image_dataset_from_directory(args.data, subset="validation", **common)
    classes = list(train.class_names)
    print(f"{len(classes)} classes: {classes}")
    train = train.prefetch(tf.data.AUTOTUNE)
    val = val.prefetch(tf.data.AUTOTUNE)

    model = build_model(len(classes), args.size)
    model.compile(optimizer="adam", loss="categorical_crossentropy", metrics=["accuracy"])
    callbacks = [
        tf.keras.callbacks.EarlyStopping(monitor="val_accuracy", patience=5, restore_best_weights=True),
    ]
    model.fit(train, validation_data=val, epochs=args.epochs, callbacks=callbacks)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model.save(out / "crop_classifier.keras")
    (out / "labels.json").write_text(json.dumps(classes, indent=2))
    print(f"Saved {out / 'crop_classifier.keras'} and {out / 'labels.json'}")


if __name__ == "__main__":
    main()
