# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

"""Check the configuration file paths stored in the geometry file.

Runs with -g read the straw tube YAML again from the stored path, so that path
must work from another directory and in another installation.
"""

import os
from pathlib import Path

import geometry_config
import pytest


@pytest.fixture
def fairship(tmp_path, monkeypatch):
    root = tmp_path / "FairShip"
    (root / "geometry").mkdir(parents=True)
    monkeypatch.setenv("FAIRSHIP", str(root))
    return root


def test_default_stays_relative_to_fairship(fairship):
    assert geometry_config.portable_config_path("$FAIRSHIP/geometry/strawtubes_config.yaml") == os.path.join(
        "$FAIRSHIP", "geometry", "strawtubes_config.yaml"
    )


def test_expanded_fairship_path_is_stored_relative_to_fairship(fairship):
    path = str(fairship / "geometry" / "strawtubes_config_cfplate.yaml")
    assert geometry_config.portable_config_path(path) == os.path.join(
        "$FAIRSHIP", "geometry", "strawtubes_config_cfplate.yaml"
    )


def test_relative_path_is_anchored_at_the_current_directory(fairship, tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    assert geometry_config.portable_config_path("my_sst.yaml") == str(work / "my_sst.yaml")


def test_variables_are_expanded_before_normalising(fairship, tmp_path, monkeypatch):
    # abspath of the unexpanded "$CFG/../x" would drop "$CFG/.." and point at the
    # current directory.
    (tmp_path / "configs" / "subdir").mkdir(parents=True)
    monkeypatch.setenv("CFG", "configs/subdir")
    monkeypatch.chdir(tmp_path)
    assert geometry_config.portable_config_path("$CFG/../my_sst.yaml") == str(tmp_path / "configs" / "my_sst.yaml")


def test_create_config_stores_the_portable_default(monkeypatch):
    # create_config reads the other YAML files from $FAIRSHIP, so use the source tree.
    monkeypatch.setenv("FAIRSHIP", str(Path(__file__).resolve().parent.parent))
    config = geometry_config.create_config()
    assert config.strawtubes_yaml == os.path.join("$FAIRSHIP", "geometry", "strawtubes_config.yaml")
