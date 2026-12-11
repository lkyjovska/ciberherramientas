import pytest

import app as modulo
from app import create_app


@pytest.fixture
def client(tmp_path):
    aplicacion = create_app(db_path=str(tmp_path / "test.db"))
    aplicacion.config["TESTING"] = True
    return aplicacion.test_client()


def crear(client, **extra):
    datos = {"nombre": "Nmap", "categoria": "Escaneo", **extra}
    return client.post("/api/herramientas", json=datos)


# ---------------------------------------------------------------- salud
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok"}


# ---------------------------------------------------------------- API REST
def test_lista_vacia(client):
    r = client.get("/api/herramientas")
    assert r.status_code == 200
    assert r.get_json() == []


def test_crear_y_ver(client):
    r = crear(client, repo="nmap/nmap")
    assert r.status_code == 201
    id_ = r.get_json()["id"]
    r = client.get(f"/api/herramientas/{id_}")
    assert r.status_code == 200
    assert r.get_json()["nombre"] == "Nmap"
    assert r.get_json()["repo"] == "nmap/nmap"


def test_crear_sin_nombre_da_400(client):
    r = client.post("/api/herramientas", json={"categoria": "Escaneo"})
    assert r.status_code == 400


def test_repo_con_formato_malo_da_400(client):
    r = crear(client, repo="../../evil")
    assert r.status_code == 400


def test_actualizar(client):
    id_ = crear(client).get_json()["id"]
    r = client.put(f"/api/herramientas/{id_}", json={"nombre": "Nmap 7", "categoria": "Escaneo de red"})
    assert r.status_code == 200
    assert r.get_json()["nombre"] == "Nmap 7"


def test_borrar(client):
    id_ = crear(client).get_json()["id"]
    assert client.delete(f"/api/herramientas/{id_}").status_code == 204
    assert client.get(f"/api/herramientas/{id_}").status_code == 404


def test_no_existe_da_404(client):
    assert client.get("/api/herramientas/999").status_code == 404


# ---------------------------------------------------------------- API externa (simulada)
def test_api_externa_github(client, monkeypatch):
    monkeypatch.setattr(modulo, "consultar_github", lambda repo: {"repo": repo, "estrellas": 123})
    id_ = crear(client, repo="nmap/nmap").get_json()["id"]
    r = client.get(f"/api/herramientas/{id_}/github")
    assert r.status_code == 200
    assert r.get_json()["estrellas"] == 123


def test_api_externa_sin_repo_da_400(client):
    id_ = crear(client).get_json()["id"]
    assert client.get(f"/api/herramientas/{id_}/github").status_code == 400


# ---------------------------------------------------------------- Web
def test_web_crear_y_listar(client):
    r = client.post("/crear", data={"nombre": "Wireshark", "categoria": "Sniffer"})
    assert r.status_code == 302
    r = client.get("/")
    assert r.status_code == 200
    assert b"Wireshark" in r.data


def test_web_escapa_html(client):
    client.post("/crear", data={"nombre": "<script>alert(1)</script>", "categoria": "XSS"})
    assert b"<script>alert(1)</script>" not in client.get("/").data
