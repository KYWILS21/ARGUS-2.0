import subprocess

import httpx

from argus_lib import approve, outbox, sites
from tests.test_sites import GOOD, make


class FakeRun:
    def __init__(self, rc=0):
        self.rc, self.calls = rc, []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw["env"]["HERMES_HOME"]))
        return subprocess.CompletedProcess(cmd, self.rc, stdout='{"status":"sent"}', stderr="boom")


def google_script():
    p = approve.google_api_script()
    p.parent.mkdir(parents=True)
    p.write_text("# fake")


def test_queue_email_and_approve():
    google_script()
    assert outbox.main(["email", "--to", "a@b.com", "--subject", "Hi", "--body", "Hello"]) == 0
    item = outbox.list_items()[0]
    run = FakeRun()
    assert approve.approve(item["id"], runner=run) == "Sent."
    cmd, home = run.calls[0]
    assert cmd[2:4] == ["gmail", "send"] and "a@b.com" in cmd and home == str(approve.hermes_home())
    assert outbox.get(item["id"])["status"] == "done"
    assert "already done" in approve.approve(item["id"], runner=run)


def test_reply_uses_gmail_reply():
    google_script()
    outbox.main(["email", "--reply-to", "MSG123", "--body", "Thanks"])
    run = FakeRun()
    approve.approve(outbox.list_items()[0]["id"], runner=run)
    assert run.calls[0][0][2:5] == ["gmail", "reply", "MSG123"]


def test_failed_send_stays_pending():
    google_script()
    outbox.main(["email", "--to", "a@b.com", "--body", "x"])
    iid = outbox.list_items()[0]["id"]
    out = approve.approve(iid, runner=FakeRun(rc=1))
    assert "FAILED" in out and outbox.get(iid)["status"] == "pending"


def test_missing_google_skill_reported():
    outbox.main(["email", "--to", "a@b.com", "--body", "x"])
    assert "google-workspace" in approve.approve(outbox.list_items()[0]["id"], runner=FakeRun())


def test_publish_queue_and_approve(argus_home):
    make()
    assert outbox.main(["publish", "joes"]) == 0
    iid = outbox.list_items()[0]["id"]
    (argus_home / "secrets.env").write_text("# c\nNETLIFY_AUTH_TOKEN='tok'\n")
    client = httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"id": "s1", "ssl_url": "https://j.netlify.app"})))
    assert approve.approve(iid, http_client=client).startswith("Published")


def test_publish_refused_when_site_has_errors():
    make("bad", "<p>x</p>", logo=False)
    assert outbox.main(["publish", "bad"]) == 1
    assert outbox.list_items() == []


def test_reject_and_bad_ids():
    outbox.main(["email", "--to", "a@b.com", "--body", "x"])
    iid = outbox.list_items()[0]["id"]
    assert approve.reject(iid) == f"Rejected {iid}."
    assert outbox.list_items() == []
    assert "No outbox item" in approve.approve("nope")
    import pytest
    with pytest.raises(ValueError):
        outbox.get("../../secrets")


def test_doctor_runs():
    assert "MISSING" in approve.doctor()
