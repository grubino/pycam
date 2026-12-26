"""Regression test for thread-safety of the STL importer (shared kdtree state)."""

import threading

import cam.engine.importers.STLImporter as stl_importer


def test_concurrent_stl_imports_use_independent_kdtrees(tmp_path, monkeypatch):
    stl_path = tmp_path / "tri.stl"
    stl_path.write_text(
        "solid tri\n"
        "facet normal 0 0 1\n"
        "outer loop\n"
        "vertex 0 0 0\n"
        "vertex 1 0 0\n"
        "vertex 0 1 0\n"
        "endloop\n"
        "endfacet\n"
        "endsolid tri\n"
    )

    barrier = threading.Barrier(2, timeout=10)
    used_instances = {}
    original_kdtree = stl_importer.PointKdtree

    class RecordingKdtree(original_kdtree):
        def point(self, x, y, z):
            thread_name = threading.current_thread().name
            used_instances.setdefault(thread_name, set()).add(id(self))
            barrier.wait()
            return super().point(x, y, z)

    monkeypatch.setattr(stl_importer, "PointKdtree", RecordingKdtree)

    results = {}
    errors = []

    def worker():
        thread_name = threading.current_thread().name
        try:
            model = stl_importer.import_model(str(stl_path))
            results[thread_name] = len(model)
        except Exception as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, name="stl-{}".format(index))
        for index in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert not errors
    assert results == {"stl-0": 1, "stl-1": 1}
    first = used_instances["stl-0"]
    second = used_instances["stl-1"]
    assert len(first) == 1
    assert len(second) == 1
    assert first != second
