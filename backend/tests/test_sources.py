from fastapi.testclient import TestClient

SOURCES = "/api/v1/sources"
WORKS = "/api/v1/commissions"


def test_source_taxonomy(admin_client: TestClient):
    client = admin_client
    source = client.post(SOURCES, json={"name": " Bluesky "}).json()
    url = f"{SOURCES}/{source['id']}"
    alias = client.post(f"{url}/aliases", json={"alias": "Bsky"}).json()["aliases"][0]
    assert client.get(SOURCES, params={"q": "SKY"}).json()[0]["name"] == "Bluesky"
    assert client.get(SOURCES, params={"q": "bsK"}).json()[0]["id"] == source["id"]
    assert client.post(SOURCES, json={"name": "bsky"}).status_code == 409
    assert client.patch(url, json={"name": "BSKY"}).status_code == 409
    assert client.post(f"{url}/aliases", json={"alias": "bluesky"}).status_code == 409

    work = client.post(WORKS, json={
        "source_names": [" bsky ", "QQ", "BlueSky", "qq"], "tag_names": ["QQ"]
    }).json()
    detail = f"{WORKS}/{work['id']}"
    assert set(work["sources"]) == {"Bluesky", "QQ"}
    assert work["source"] is None
    assert client.patch(detail, json={"source": None}).json()["sources"] == work["sources"]
    assert client.patch(detail, json={"source": "QQ"}).status_code == 409
    assert client.patch(url, json={"name": "Sky"}).status_code == 200
    assert set(client.get(f"{detail}/copy-json").json()["sources"]) == {"Sky", "QQ"}
    assert client.get(WORKS, params={"sources": "sky"}).json()[0]["id"] == work["id"]
    exported = client.get("/api/v1/exports/database.json").json()
    assert exported["sources"][0]["aliases"] == ["Bsky"]
    assert {s["name"] for s in exported["commissions"][0]["sources"]} == {"Sky", "QQ"}

    assert client.delete(f"/api/v1/source-aliases/{alias['id']}").status_code == 204
    assert client.get(SOURCES, params={"q": "bsky"}).json() == []
    assert client.delete(url).status_code == 204
    assert client.get(detail).json()["sources"] == ["QQ"]
    cleared = client.patch(detail, json={"source_names": []}).json()
    assert cleared["sources"] == []
    assert cleared["tags"] == ["QQ"]


def test_source_validation(admin_client: TestClient):
    for name in ["  ", " __NONE__ "]:
        assert admin_client.post(SOURCES, json={"name": name}).status_code == 422
        assert admin_client.post(WORKS, json={"source_names": [name]}).status_code == 422
    body = {"source_names": ["QQ"], "source": "Bluesky"}
    assert admin_client.post(WORKS, json=body).status_code == 422
