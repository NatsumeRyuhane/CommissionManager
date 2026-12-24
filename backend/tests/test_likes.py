from uuid import uuid4

from fastapi.testclient import TestClient

BASE = "/api/v1/commissions"


def _create(client: TestClient, title: str, *, public=True, upload=True) -> int:
    response = client.post(
        BASE,
        json={
            "title": title,
            "node_names": ["Delivered"],
            "visibility_override": "public" if public else "private",
        },
    )
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["like_count"] == 0
    assert not item["can_like"]
    if upload:
        node = next(n for n in item["nodes"] if n["name"] == "Delivered")
        response = client.post(
            f"/api/v1/nodes/{node['id']}/files",
            files={"upload": ("art.psd", title.encode(), "application/octet-stream")},
        )
        assert response.status_code == 201, response.text
    return item["id"]


def test_anonymous_likes_are_reversible_and_retries_are_safe(admin_client: TestClient):
    client = admin_client
    cid = _create(client, "One")
    client.cookies.clear()
    url = f"{BASE}/{cid}/like"
    first, second = str(uuid4()), str(uuid4())
    for token, liked, count in [
        (first, True, 1),
        (first, True, 1),
        (second, True, 2),
        (first, False, 1),
        (first, False, 1),
    ]:
        result = client.put(url, json={"token": token, "liked": liked})
        assert result.status_code == 200, result.text
        assert result.json() == {"like_count": count}

    for item in [client.get(BASE).json()[0], client.get(f"{BASE}/{cid}").json()]:
        assert item["like_count"] == 1
        assert item["can_like"]
        assert second not in str(item)
    assert client.put(url, json={"token": second, "liked": False}).json() == {"like_count": 0}


def test_hidden_commissions_cannot_receive_likes(admin_client: TestClient):
    private = _create(admin_client, "Private", public=False)
    empty = _create(admin_client, "Empty", upload=False)
    for item in admin_client.get(BASE).json():
        assert not item["can_like"]
    admin_client.cookies.clear()
    for cid in [private, empty, 999]:
        for liked in [True, False]:
            body = {"token": str(uuid4()), "liked": liked}
            assert admin_client.put(f"{BASE}/{cid}/like", json=body).status_code == 404


def test_popular_orders_filtered_results_before_pagination(admin_client: TestClient):
    client = admin_client
    a, b, c, d = [_create(client, title) for title in ("Art A", "Art B", "Art C", "Other")]
    client.cookies.clear()
    for cid in [b, c, d, d]:
        result = client.put(f"{BASE}/{cid}/like", json={"token": str(uuid4()), "liked": True})
        assert result.status_code == 200, result.text

    def ids(**params):
        response = client.get(BASE, params={"sort": "popular", **params})
        return [item["id"] for item in response.json()]

    assert ids() == [d, b, c, a]
    assert ids(q="Art", limit=1) == [b]
    assert ids(q="Art", limit=1, offset=1) == [c]
    assert ids(order="asc") == [a, b, c, d]
