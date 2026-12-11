import os
import sqlite3

from flask import Flask, g, jsonify, request


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", "/data/herramientas.db")

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def cerrar_db(exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        get_db().execute(
            "CREATE TABLE IF NOT EXISTS herramientas ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "nombre TEXT NOT NULL, "
            "categoria TEXT NOT NULL, "
            "descripcion TEXT DEFAULT '')"
        )
        get_db().commit()

    def validar(datos):
        if not datos:
            return "Se esperaba un JSON"
        for campo in ("nombre", "categoria"):
            if not str(datos.get(campo, "")).strip():
                return f"El campo '{campo}' es obligatorio"
        return None

    @app.get("/health")
    def health():
        get_db().execute("SELECT 1")
        return jsonify(status="ok"), 200

    @app.get("/api/herramientas")
    def listar():
        filas = get_db().execute("SELECT * FROM herramientas ORDER BY id").fetchall()
        return jsonify([dict(f) for f in filas]), 200

    @app.get("/api/herramientas/<int:id_>")
    def ver(id_):
        fila = get_db().execute("SELECT * FROM herramientas WHERE id = ?", (id_,)).fetchone()
        if fila is None:
            return jsonify(error="No encontrada"), 404
        return jsonify(dict(fila)), 200

    @app.post("/api/herramientas")
    def crear():
        datos = request.get_json(silent=True)
        error = validar(datos)
        if error:
            return jsonify(error=error), 400
        db = get_db()
        cur = db.execute(
            "INSERT INTO herramientas (nombre, categoria, descripcion) VALUES (?, ?, ?)",
            (datos["nombre"], datos["categoria"], datos.get("descripcion", "")),
        )
        db.commit()
        return ver(cur.lastrowid)[0], 201

    @app.put("/api/herramientas/<int:id_>")
    def actualizar(id_):
        datos = request.get_json(silent=True)
        error = validar(datos)
        if error:
            return jsonify(error=error), 400
        db = get_db()
        cur = db.execute(
            "UPDATE herramientas SET nombre = ?, categoria = ?, descripcion = ? WHERE id = ?",
            (datos["nombre"], datos["categoria"], datos.get("descripcion", ""), id_),
        )
        db.commit()
        if cur.rowcount == 0:
            return jsonify(error="No encontrada"), 404
        return ver(id_)

    @app.delete("/api/herramientas/<int:id_>")
    def borrar(id_):
        db = get_db()
        cur = db.execute("DELETE FROM herramientas WHERE id = ?", (id_,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify(error="No encontrada"), 404
        return "", 204

    return app

