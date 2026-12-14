import json
import zipfile

import httpx
import pytest

from argus_lib import sites

GOOD = """<!DOCTYPE html><html><head><title>Joe's Plumbing</title>
<meta name="viewport" content="width=device-width"><meta name="description" content="Plumber">
</head><body><img src="logo.png" alt="logo"><a href="tel:+12155550100">Call</a><a href="#top">Top</a></body></html>"""


def make(slug="joes", html=GOOD, logo=True):
    d = sites.new(slug)
    (d / "index.html").write_text(html)
    if logo:
        (d / "logo.png").write_bytes(b"png")
    return d


def test_slug_is_sanitized():
    assert sites.clean_slug("Joe's Plumbing!") == "joe-s-plumbing"
    assert sites.site_dir("../../etc").parent == sites.sub("sites")
    with pytest.raises(ValueError):
        sites.clean_slug("!!!")


def test_good_site_passes():
    make()
    assert sites.check("joes") == {"errors": [], "warnings": []}


def test_problems_detected():
    make("bad", "<html><title></title><p>Lorem ipsum</p><img src='x.jpg'><script src='http://x.com/a.js'></script></html>", logo=False)
    r = sites.check("bad")
    assert r["errors"] == ["Missing or empty <title>."]
    text = " ".join(r["warnings"])
    for needle in ["viewport", "description", "lorem ipsum", "alt text", "http://", "Broken local link: x.jpg"]:
        assert needle in text


def test_snapshot_revert_roundtrip():
    d = make()
    sites.snapshot("joes")
    (d / "index.html").write_text("changed")
    (d / "new.css").write_text("x")
    print(sites.revert("joes"))
    assert (d / "index.html").read_text() == GOOD
    assert not (d / "new.css").exists()
    assert len(sites.versions("joes")) == 2


def test_export_zip():
    make()
    z = zipfile.ZipFile(sites.export("joes"))
    assert sorted(z.namelist()) == ["index.html", "logo.png"]


def test_publish_create_then_reuse():
    make()
    calls = []

    def handler(req):
        calls.append((req.url.path, req.headers.get("content-type")))
        if req.url.path == "/api/v1/sites":
            return httpx.Response(201, json={"id": "s1", "ssl_url": "https://joes.netlify.app"})
        return httpx.Response(200, json={"id": "d1"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert "https://joes.netlify.app" in sites.publish("joes", "tok", client)
    sites.publish("joes", "tok", client)
    assert [c[0] for c in calls] == ["/api/v1/sites", "/api/v1/sites/s1/deploys", "/api/v1/sites/s1/deploys"]
    assert calls[1][1] == "application/zip"
    assert sites.list_sites()[0]["public_url"] == "https://joes.netlify.app"


def test_publish_refuses_errors_and_missing_token():
    make("bad", "<p>no</p>", logo=False)
    assert "Not published" in sites.publish("bad", "tok", httpx.Client(transport=httpx.MockTransport(lambda r: 1 / 0)))
    make()
    assert "NETLIFY_AUTH_TOKEN" in sites.publish("joes", "")


def test_cli(capsys):
    make()
    assert sites.main(["check", "joes"]) == 0
    assert sites.main(["list"]) == 0
    assert "joes" in capsys.readouterr().out
