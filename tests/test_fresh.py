"""The laptop-only download, tested against a pretend server (the real one is not reachable from the build chat)."""
import pytest

from src.get_fresh_osm import download, query


class Reply:
    def __init__(self, data):
        self.data = data
    def raise_for_status(self):
        pass
    def json(self):
        return self.data


def test_download_joins_parts_and_uses_building_centres():
    asked = []
    def send(url, data, headers, timeout):
        asked.append(data["data"])
        return Reply({"elements": [{"type": "node", "id": 1, "lat": 28.5, "lon": 77.2, "tags": {"shop": "bakery", "phone": "1"}},
                                   {"type": "way", "id": 9, "center": {"lat": 28.6, "lon": 77.1}, "tags": {"amenity": "cafe"}},
                                   {"type": "way", "id": 10, "tags": {"amenity": "cafe"}}]})
    points = download(send=send, pause=0)
    assert len(asked) == 4 and len(points) == 2
    assert points[0]["tags"] == {"shop": "bakery"} and points[1]["lat"] == 28.6


def test_half_finished_answers_are_refused():
    with pytest.raises(RuntimeError):
        download(send=lambda *a, **k: Reply({"remark": "timed out", "elements": []}), pause=0)


def test_old_date_is_asked_for():
    assert '[date:"2023-01-01T00:00:00Z"]' in query((1, 2, 3, 4), "2023-01-01")
