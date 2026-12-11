from app import create_app


def test_en_rojo_a_proposito(tmp_path):
    """Falla a proposito: /health da 200, y aqui se exige 500."""
    cliente = create_app(db_path=str(tmp_path / "t.db")).test_client()
    assert cliente.get("/health").status_code == 500
