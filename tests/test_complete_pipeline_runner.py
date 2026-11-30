import argparse
import subprocess

import pytest

from scripts import run_complete_pipeline


def _args(**overrides):
    values = {
        "no_scrape": True,
        "scrape_only": False,
        "max_pages": 2,
        "nlp_batch_size": 100,
        "embedder": "tfidf",
        "dry_run": False,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_full_data_run_processes_then_builds_index_and_cleans_stage_marker(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(run_complete_pipeline, "PROCESSED_DATA_DIR", tmp_path)
    commands = []

    def fake_run(command, cwd, check):
        commands.append(command)
        assert cwd == run_complete_pipeline.PROJECT_ROOT
        assert check is True

    assert run_complete_pipeline.run_pipeline(_args(), fake_run) == 0

    assert commands[0][1].endswith("scripts/run_pipeline.py")
    assert "--no-scrape" in commands[0]
    assert commands[1][1].endswith("scripts/build_rag_index.py")
    assert commands[1][-1] == "tfidf"
    assert not (tmp_path / ".last_stage1_output").exists()


def test_stage_marker_is_restored_when_a_pipeline_stage_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(run_complete_pipeline, "PROCESSED_DATA_DIR", tmp_path)
    marker = tmp_path / ".last_stage1_output"
    marker.write_bytes(b"previous run")
    call_count = 0

    def fake_run(command, cwd, check):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            marker.write_bytes(b"current run")
            return
        raise subprocess.CalledProcessError(1, command)

    with pytest.raises(subprocess.CalledProcessError):
        run_complete_pipeline.run_pipeline(_args(), fake_run)

    assert marker.read_bytes() == b"previous run"


def test_scrape_only_skips_processing_and_rag_index():
    commands = []

    def fake_run(command, cwd, check):
        commands.append(command)

    assert run_complete_pipeline.run_pipeline(
        _args(no_scrape=False, scrape_only=True),
        fake_run,
    ) == 0

    assert len(commands) == 1
    assert "--scrape-only" in commands[0]
