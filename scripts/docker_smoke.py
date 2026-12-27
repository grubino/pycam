#!/usr/bin/env python3
"""Smoke-test a running PyCAM Web container through its public HTTP API."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def http(method, url, data=None, headers=None, timeout=60):
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def json_request(method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    status, _, body = http(method, url, data=data, headers=headers)
    if status >= 400:
        raise AssertionError("{} {} failed ({}): {}".format(
            method, url, status, body.decode("utf-8", "replace")[:300]))
    return json.loads(body) if body else None


def upload_file(url, path):
    boundary = "----pycam" + uuid.uuid4().hex
    content = path.read_bytes()
    body = (
        "--{boundary}\r\n"
        "Content-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
        "Content-Type: application/octet-stream\r\n\r\n"
    ).format(boundary=boundary, name=path.name).encode("utf-8")
    body += content + "\r\n--{}--\r\n".format(boundary).encode("utf-8")
    status, _, response = http(
        "POST", url, data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    if status >= 400:
        raise AssertionError("Upload failed ({}): {}".format(
            status, response.decode("utf-8", "replace")[:300]))
    return json.loads(response)


def wait_health(base_url, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status, _, _ = http("GET", base_url + "/api/health", timeout=3)
            if status == 200:
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise AssertionError("Service did not become healthy within {} seconds".format(timeout))


def wait_job(base_url, job_id, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = json_request("GET", base_url + "/api/jobs/" + job_id)
        if job["status"] in ("completed", "failed", "cancelled"):
            assert job["status"] == "completed", "Job failed: {}".format(job.get("error"))
            return job
        time.sleep(0.3)
    raise AssertionError("Job {} did not finish".format(job_id))


def wait_healthy_container(container, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = subprocess.run(
            ["docker", "inspect", "--format", "{{.State.Health.Status}}", container],
            capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip() == "healthy":
            return
        time.sleep(2)
    raise AssertionError("Container healthcheck did not become healthy")


def run(base_url, box_path, container=None, image=None, skip_workflow=False):
    wait_health(base_url)
    status, _, root_html = http("GET", base_url + "/")
    assert status == 200 and b'<div id="root"' in root_html, "Frontend not served"
    info = json_request("GET", base_url + "/api/engine/info")
    assert info["version"], "Missing engine version"
    library = json_request("GET", base_url + "/api/library")
    assert "templates" in library and "machines" in library
    summary = {"health": "ok", "frontend": "ok", "engine": info["version"]}

    if container and image:
        uid = subprocess.run(
            ["docker", "run", "--rm", "--entrypoint", "id", image, "-u"],
            capture_output=True, text=True, check=True).stdout.strip()
        assert uid and uid != "0", "Container runs as root: {}".format(uid)
        summary["container_uid"] = uid
        wait_healthy_container(container)
        summary["healthcheck"] = "healthy"

    if skip_workflow:
        return summary

    name = "Docker smoke " + uuid.uuid4().hex[:8]
    project = json_request("POST", base_url + "/api/projects", {
        "name": name, "template": "wood_profile_grbl"})
    project_id = project["id"]
    asset = upload_file(base_url + "/api/assets", Path(box_path))
    doc = project["doc"]
    doc["models"]["model1"] = {
        "source": {"type": "asset", "asset_id": asset["id"]}, "transformations": []}
    for task in doc["tasks"].values():
        task["collision_models"] = ["model1"]
    json_request("PUT", base_url + "/api/projects/" + project_id, {"doc": doc})

    job = json_request("POST", base_url + "/api/projects/{}/toolpaths/profile/generate".format(
        project_id))
    job = wait_job(base_url, job["id"])
    assert job["result"]["toolpath"] == "profile"

    sim_job = json_request(
        "POST", base_url + "/api/projects/{}/simulate?async=true".format(project_id),
        {"toolpath": "profile", "stock": "stock"})
    wait_job(base_url, sim_job["id"])
    sim_url = base_url + "/api/projects/{}/toolpaths/profile/simulation".format(project_id)
    status, _, sim_body = http("GET", sim_url)
    assert status == 200 and json.loads(sim_body)["grid"]["nx"] >= 1
    status, _, binary_body = http(
        "GET", sim_url, headers={"Accept": "application/vnd.pycam.binary"})
    assert status == 200 and binary_body[:4] == b"PCBM", "Binary simulation transport failed"

    report_job = json_request(
        "POST",
        base_url + "/api/projects/{}/reports/verification?format=html&async=true".format(
            project_id),
        {"toolpath": "profile", "stock": "stock"})
    report_job = wait_job(base_url, report_job["id"])
    report_id = report_job["result"]["report_id"]
    status, _, report_html = http(
        "GET", base_url + "/api/projects/{}/reports/{}/download".format(project_id, report_id))
    assert status == 200 and b"Verification Report" in report_html
    summary["workflow"] = "ok"

    if container:
        subprocess.run(["docker", "restart", container], check=True, capture_output=True)
        wait_health(base_url)
        restored = json_request("GET", base_url + "/api/projects/" + project_id)
        assert restored["name"] == name
        status, _, _ = http(
            "GET", base_url + "/api/projects/{}/reports/{}/download".format(project_id, report_id))
        assert status == 200, "Report file did not survive container restart"
        summary["restart_persistence"] = "ok"
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--box", default=str(ROOT / "examples" / "Box0.stl"))
    parser.add_argument("--container")
    parser.add_argument("--image")
    parser.add_argument("--skip-workflow", action="store_true")
    args = parser.parse_args(argv)
    try:
        summary = run(args.base_url.rstrip("/"), args.box, args.container, args.image,
                      args.skip_workflow)
    except Exception as exc:  # noqa: BLE001 - CLI error reporting
        print("DOCKER SMOKE FAILED: {}".format(exc), file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
