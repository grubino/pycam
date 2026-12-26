"""Tests for STLImporter warning throttling on degenerate facets."""

import logging

import cam.engine.importers.STLImporter as stl_importer


def test_invalid_triangle_warnings_are_capped(tmp_path, caplog):
    stl_path = tmp_path / "degenerate.stl"
    degenerate_facet = (
        "facet normal 0 0 0\n"
        "outer loop\n"
        "vertex 0 0 0\n"
        "vertex 0 0 0\n"
        "vertex 0 0 0\n"
        "endloop\n"
        "endfacet\n"
    )
    valid_facet = (
        "facet normal 0 0 1\n"
        "outer loop\n"
        "vertex 0 0 0\n"
        "vertex 1 0 0\n"
        "vertex 0 1 0\n"
        "endloop\n"
        "endfacet\n"
    )
    stl_path.write_text(
        "solid test\n" + degenerate_facet * 5 + valid_facet + "endsolid test\n"
    )

    with caplog.at_level(logging.WARNING, logger="cam.engine"):
        model = stl_importer.import_model(str(stl_path))

    assert len(model) == 1
    skipped = [
        record for record in caplog.records
        if "Skipping invalid triangle" in record.getMessage()
    ]
    summaries = [
        record for record in caplog.records
        if "Skipped 5 invalid" in record.getMessage()
    ]
    assert len(skipped) == stl_importer.MAX_INVALID_TRIANGLE_WARNINGS
    assert len(summaries) == 1
