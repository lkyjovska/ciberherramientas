import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"))
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok"}


def test_lista_vacia(client):
    r = client.get("/api/herramientas")
    assert r.status_code == 200
    assert r.get_json() == []


def test_crear_y_ver(client):
    r = client.post("/api/herramientas", json={"nombre": "Nmap", "categoria": "Escaneo"})
    assert r.status_code == 201
    id_ = r.get_json()["id"]
    r = client.get(f"/api/herramientas/{id_}")
    assert r.status_code == 200
    assert r.get_json()["nombre"] == "Nmap"


def test_crear_sin_nombre_da_400(client):
    r = client.post("/api/herramientas", json={"categoria": "Escaneo"})
    assert r.status_code == 400


def test_actualizar(client):
    id_ = client.post("/api/herramientas", json={"nombre": "Nmap", "categoria": "Escaneo"}).get_json()["id"]
    r = client.put(f"/api/herramientas/{id_}", json={"nombre": "Nmap 7", "categoria": "Escaneo de red"})
    assert r.status_code == 200
    assert r.get_json()["nombre"] == "Nmap 7"


def test_borrar(client):
    id_ = client.post("/api/herramientas", json={"nombre": "Wireshark", "categoria": "Sniffer"}).get_json()["id"]
    assert client.delete(f"/api/herramientas/{id_}").status_code == 204
    assert client.get(f"/api/herramientas/{id_}").status_code == 404


def test_no_existe_da_404(client):
    assert client.get("/api/herramientas/999").status_code == 404
