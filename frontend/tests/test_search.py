from urllib.error import URLError
from unittest.mock import patch

def test_search_page_loads(client):
    with patch("frontend.app.browse_via_backend", return_value=[]):
        r = client.get("/search")
    assert r.status_code == 200
    assert b"Browse Dorm Essentials" in r.data

def test_search_passes_query_and_category(client):
    with patch("frontend.app.browse_via_backend", return_value=[]) as m:
        client.get("/search?q=lamp&category=desk-tech")
    m.assert_called_once_with("lamp", "desk-tech")

def test_category_page_valid(client):
    assert client.get("/search?category=bogus").status_code == 404

def test_cagetory_page_valid(client):
    with patch("frontend.app.browse_via_backend", return_value=[]) as m:
        r = client.get("/category/furniture")
    assert r.status_code == 200
    m.assert_called_once_with(category="furniture")

def test_category_page_invalid_404(client):
    assert client.get("category/nonsense").status_code == 404

def test_browse_via_backend_handles_network_error(client):
    with patch("frontend.app.urlopen", side_effect=URLError("down")):
        r = client.get("/search")
    assert r.status_code == 502