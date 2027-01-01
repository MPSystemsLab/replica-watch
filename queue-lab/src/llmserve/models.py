"""The exact model files this lab uses, and a download that checks them.

Download them all (8 GB):  uv run python -m llmserve.models
Only the one we serve:     uv run python -m llmserve.models 1.5b-q4
"""

import argparse
import hashlib
from dataclasses import dataclass
from pathlib import Path

import httpx

FOLDER = Path("models")


@dataclass(frozen=True)
class Model:
    name: str
    repository: str
    revision: str  # the commit on Hugging Face, so the file can never change under us
    file: str
    sha256: str
    size: int  # bytes
    bits: str  # how each weight is stored

    @property
    def path(self) -> Path:
        return FOLDER / self.file

    @property
    def version(self) -> str:
        """Names the exact weights. Goes out with every answer."""
        return f"{self.file.removesuffix('.gguf')}@{self.sha256[:12]}"


# Both are published by Qwen under Apache 2.0, which allows commercial use and changes.
# Careful when swapping sizes: Qwen2.5 3B is under a different, non-commercial licence.
_BIG = ("Qwen/Qwen2.5-1.5B-Instruct-GGUF", "91cad51170dc346986eccefdc2dd33a9da36ead9")
_SMALL = ("Qwen/Qwen2.5-0.5B-Instruct-GGUF", "9217f5db79a29953eb74d5343926648285ec7e67")

MODELS = {
    model.name: model
    for model in [
        Model(
            "1.5b-f16",
            *_BIG,
            "qwen2.5-1.5b-instruct-fp16.gguf",
            "fc89e330deb3fd8fa560f1c0f35a1e2b8da96d59e13445559ed190307a6f5649",
            3560416288,
            "16-bit",
        ),
        Model(
            "1.5b-q8",
            *_BIG,
            "qwen2.5-1.5b-instruct-q8_0.gguf",
            "d7efb072e7724d25048a4fda0a3e10b04bdef5d06b1403a1c93bd9f1240a63c8",
            1894532128,
            "8-bit",
        ),
        Model(
            "1.5b-q4",
            *_BIG,
            "qwen2.5-1.5b-instruct-q4_k_m.gguf",
            "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
            1117320736,
            "about 4-bit",
        ),
        Model(
            "1.5b-q2",
            *_BIG,
            "qwen2.5-1.5b-instruct-q2_k.gguf",
            "5ede348e91ce1e7a330926ec5b202c27b864d065149dc463257fde1f98865b3a",
            752880160,
            "about 2-bit",
        ),
        # About as big on disk as 1.5b-q2: is it better to squeeze a model or pick a smaller one?
        Model(
            "0.5b-q8",
            *_SMALL,
            "qwen2.5-0.5b-instruct-q8_0.gguf",
            "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
            675710816,
            "8-bit",
        ),
    ]
}


class WrongFile(Exception):
    """The file on disk is not the one named above."""


def check(model: Model) -> Path:
    """Refuse a missing, damaged or swapped file before anything loads it."""
    if not model.path.exists():
        raise WrongFile(
            f"{model.path} is missing. Run: uv run python -m llmserve.models {model.name}"
        )
    with model.path.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if found != model.sha256:
        raise WrongFile(f"{model.path} does not match its fingerprint. Delete it and try again.")
    return model.path


def download(model: Model) -> None:
    if model.path.exists():
        check(model)
        print(f"{model.name}: already here, fingerprint matches")
        return
    FOLDER.mkdir(exist_ok=True)
    url = f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{model.file}"
    partial = model.path.with_suffix(".partial")
    print(f"{model.name}: downloading {model.size / 1e9:.1f} GB")
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as reply:
        reply.raise_for_status()
        with partial.open("wb") as file:
            for piece in reply.iter_bytes(1 << 20):
                file.write(piece)
    partial.rename(model.path)  # only a complete download gets the real name
    check(model)
    print(f"{model.name}: done, fingerprint matches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download the model files and check them")
    parser.add_argument("names", nargs="*", metavar="model", help=f"from: {', '.join(MODELS)}")
    names = parser.parse_args().names or list(MODELS)
    for unknown in set(names) - set(MODELS):
        parser.error(f"unknown model {unknown}")
    for name in names:
        download(MODELS[name])
