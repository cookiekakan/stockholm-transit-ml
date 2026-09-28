import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(PROJECT_ROOT),
)


from models.model_card import generate_model_card_md
from models.train_model import train
from models.upload_to_hub import upload_model_if_better


def main():
    print("Starting model training + publish pipeline.")

    train()
    generate_model_card_md()
    upload_model_if_better()

    print("Model training + publish pipeline finished.")


if __name__ == "__main__":
    main()
