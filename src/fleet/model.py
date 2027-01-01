"""Make the pump data, train the model, load it safely and predict.

The pumps are invented, as in the serving lab. The model is a random forest: 200 trees
each give their own answer. The middle of those answers is the prediction, and their
spread says how sure the model is.

Run it with:  uv run python -m fleet.model
"""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

# The lowest and highest value of each sensor. Anything outside is refused, because the
# model has never seen such a pump.
RANGES = {
    "temperature_c": (40, 100),
    "vibration_mm_s": (0.5, 10),
    "pressure_bar": (2, 8),
    "age_hours": (0, 8000),
}
FEATURES = list(RANGES)
VERSION = "2.0.0"
SEED = 42
TREES = 200
FOLDER = Path("artifacts") / f"model-{VERSION}"


def make_pumps(rows: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Return the sensor readings and the hours left. The same rule as the serving lab."""
    rng = np.random.default_rng(seed)
    pumps = np.column_stack([rng.uniform(low, high, rows) for low, high in RANGES.values()])
    temperature, vibration, pressure, age = pumps.T
    hours = (
        10000
        - 0.7 * age
        - 40 * vibration**2
        - 60 * np.maximum(temperature - 75, 0)
        - 50 * np.abs(pressure - 5)
        + rng.normal(0, 200, rows)
    )
    return pumps.round(3), np.maximum(hours, 0).round(3)


def train(folder: Path = FOLDER) -> dict:
    pumps, hours = make_pumps(rows=2000, seed=SEED)
    x_train, x_test, y_train, y_test = train_test_split(
        pumps, hours, test_size=0.25, random_state=SEED
    )
    forest = RandomForestRegressor(TREES, min_samples_leaf=3, random_state=SEED, n_jobs=-1)
    forest.fit(x_train, y_train)

    every_tree = np.array([tree.predict(x_test) for tree in forest.estimators_])
    low, high = np.percentile(every_tree, [10, 90], axis=0)

    folder.mkdir(parents=True, exist_ok=True)
    model_path = folder / "model.joblib"
    joblib.dump(forest, model_path)
    record = {
        "model_version": VERSION,
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "scikit_learn": sklearn.__version__,
        "test_mae_hours": round(mean_absolute_error(y_test, every_tree.mean(axis=0)), 1),
        "baseline_mae_hours": round(
            mean_absolute_error(y_test, np.full(len(y_test), np.median(y_train))), 1
        ),
        "share_of_pumps_inside_range": round(float(((low <= y_test) & (y_test <= high)).mean()), 3),
    }
    (folder / "metadata.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


class Model:
    def __init__(self, folder: Path = FOLDER):
        record = json.loads((folder / "metadata.json").read_text())
        model_path = folder / "model.joblib"
        # Check the fingerprint first: joblib can run code from a file someone tampered with.
        if hashlib.sha256(model_path.read_bytes()).hexdigest() != record["model_sha256"]:
            raise ValueError(f"{model_path} does not match the fingerprint in metadata.json")
        if record["scikit_learn"] != sklearn.__version__:
            raise ValueError("the model was trained with a different scikit-learn")
        self.version = record["model_version"]
        self.trees = joblib.load(model_path).estimators_

    def predict(self, pump: dict[str, float]) -> dict:
        row = np.array([[pump[name] for name in FEATURES]])
        answers = [tree.predict(row)[0] for tree in self.trees]
        low, high = np.percentile(answers, [10, 90])
        return {
            "hours_left": round(float(np.mean(answers)), 3),
            "likely_low": round(float(low), 3),
            "likely_high": round(float(high), 3),
            "model_version": self.version,
        }


if __name__ == "__main__":
    for name, value in train().items():
        print(f"{name}: {value}")
