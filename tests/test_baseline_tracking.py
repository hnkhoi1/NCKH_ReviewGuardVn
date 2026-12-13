"""Check the sample baseline end to end without adding runs to the team's MLflow DB."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

from mlflow.tracking import MlflowClient
import pytest
import yaml

from reviewguard.data import load_reviews, split_data
from reviewguard.tracking import git_commit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "baseline_tfidf_lr.yaml"


@pytest.fixture(scope="module")
def baseline():
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    data = config["data"]
    path = ROOT / data["path"]
    df = load_reviews(path, data["text_col"], data["label_col"], data["group_col"])
    train, test = split_data(
        df, data["label_col"], data["group_col"], data["test_size"], data["seed"]
    )
    return config, path, train, test


def test_sample_split(baseline):
    config, _, train, test = baseline
    group = config["data"]["group_col"]
    label = config["data"]["label_col"]
    assert group == "product_id"
    assert set(train[group]).isdisjoint(test[group])
    assert set(train[label]) == set(test[label]) == {0, 1}


def test_training_logs_complete_run(tmp_path, baseline, monkeypatch):
    config, path, train, test = baseline
    # Give this test its own SQLite database AND artifact folder, even on Windows.
    uri = "sqlite:///" + (tmp_path / "tracking.db").as_posix()
    client = MlflowClient(tracking_uri=uri)
    experiment_id = client.create_experiment(
        config["experiment"], artifact_location=(tmp_path / "artifacts").as_uri()
    )
    env = os.environ.copy()
    for key in ("MLFLOW_RUN_ID", "MLFLOW_EXPERIMENT_ID", "MLFLOW_EXPERIMENT_NAME"):
        env.pop(key, None)
    env["MLFLOW_TRACKING_URI"] = uri
    subprocess.run(
        [sys.executable, "scripts/train_baseline.py", "--config", str(CONFIG)],
        cwd=ROOT, env=env, check=True, timeout=180,
    )

    (run,) = client.search_runs([experiment_id])
    assert run.info.status == "FINISHED"
    assert run.info.run_name == config["run_name"]
    params, tags = run.data.params, run.data.tags
    assert int(params["n_train"]) == len(train)
    assert int(params["n_test"]) == len(test)
    assert params["model.type"] == config["model"]["type"]
    assert params["data.seed"] == str(config["data"]["seed"])
    monkeypatch.chdir(ROOT)
    assert tags["git_commit"] == git_commit()
    assert tags["data_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ("precision", "recall", "f1", "f1_macro", "pr_auc", "roc_auc"):
        assert 0 <= run.data.metrics[name] <= 1

    artifact = client.download_artifacts(run.info.run_id, CONFIG.name, str(tmp_path))
    assert Path(artifact).read_bytes() == CONFIG.read_bytes()
