import json
import os
import re
import sqlite3
import urllib.error
import urllib.request

from flask import (
    Flask,
    abort,
    g,
    jsonify,
    redirect,
    render_template_string,
    request,
    url_for,
)

REPO_VALIDO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

DDL_MARIADB = (
    "CREATE TABLE IF NOT EXISTS herramientas ("
    "id INT AUTO_INCREMENT PRIMARY KEY, "
    "nombre VARCHAR(100) NOT NULL, "
    "categoria VARCHAR(100) NOT NULL, "
    "descripcion TEXT, "
    "repo VARCHAR(200))"
)
DDL_SQLITE = (
    "CREATE TABLE IF NOT EXISTS herramientas ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "nombre TEXT NOT NULL, "
    "categoria TEXT NOT NULL, "
    "descripcion TEXT, "
    "repo TEXT)"
)


# ---------------------------------------------------------------- API externa
def consultar_github(repo):
    """Consulta la API publica de GitHub para obtener datos del repositorio de la herramienta."""
    peticion = urllib.request.Request(
        f"https://api.github.com/repos/{repo}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ciberherramientas"},
    )
    with urllib.request.urlopen(peticion, timeout=5) as respuesta:
        datos = json.load(respuesta)
    return {
        "repo": datos.get("full_name"),
        "estrellas": datos.get("stargazers_count"),
        "descripcion": datos.get("description"),
        "url": datos.get("html_url"),
        "ultimo_push": datos.get("pushed_at"),
    }


def create_app(db_path=None):
    app = Flask(__name__)
    # Con DB_HOST se usa MariaDB (produccion); sin el, SQLite (pruebas)
    app.config["DB_HOST"] = None if db_path else os.environ.get("DB_HOST")
    app.config["DB_PATH"] = db_path or os.environ.get("DB_PATH", "herramientas.db")

    def conectar():
        if app.config["DB_HOST"]:
            import pymysql

            return pymysql.connect(
                host=app.config["DB_HOST"],
                user=os.environ["DB_USER"],
                password=os.environ["DB_PASSWORD"],
                database=os.environ["DB_NAME"],
                cursorclass=pymysql.cursors.DictCursor,
            )
        con = sqlite3.connect(app.config["DB_PATH"])
        con.row_factory = sqlite3.Row
        return con

    def get_db():
        if "db" not in g:
            g.db = conectar()
        return g.db

    def ejecutar(sql, params=()):
        """Consultas siempre parametrizadas (%s) -> sin inyeccion SQL."""
        if not app.config["DB_HOST"]:
            sql = sql.replace("%s", "?")
        cur = get_db().cursor()
        cur.execute(sql, params)
        return cur

    def todas():
        return [dict(f) for f in ejecutar("SELECT * FROM herramientas ORDER BY id").fetchall()]

    def una(id_):
        fila = ejecutar("SELECT * FROM herramientas WHERE id = %s", (id_,)).fetchone()
        return dict(fila) if fila else None

    def validar(datos):
        if not datos:
            return "Se esperaba un JSON o un formulario"
        for campo in ("nombre", "categoria"):
            valor = str(datos.get(campo, "")).strip()
            if not valor:
                return f"El campo '{campo}' es obligatorio"
            if len(valor) > 100:
                return f"El campo '{campo}' admite como maximo 100 caracteres"
        repo = str(datos.get("repo") or "").strip()
        if repo and not REPO_VALIDO.match(repo):
            return "El repo debe tener el formato usuario/repositorio (ej. nmap/nmap)"
        return None

    def valores(datos):
        return (
            str(datos["nombre"]).strip(),
            str(datos["categoria"]).strip(),
            str(datos.get("descripcion") or "").strip(),
            str(datos.get("repo") or "").strip() or None,
        )

    def crear_registro(datos):
        cur = ejecutar(
            "INSERT INTO herramientas (nombre, categoria, descripcion, repo) VALUES (%s, %s, %s, %s)",
            valores(datos),
        )
        get_db().commit()
        return cur.lastrowid

    def actualizar_registro(id_, datos):
        cur = ejecutar(
            "UPDATE herramientas SET nombre = %s, categoria = %s, descripcion = %s, repo = %s WHERE id = %s",
            (*valores(datos), id_),
        )
        get_db().commit()
        return cur.rowcount

    def borrar_registro(id_):
        cur = ejecutar("DELETE FROM herramientas WHERE id = %s", (id_,))
        get_db().commit()
        return cur.rowcount

    @app.teardown_appcontext
    def cerrar_db(exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        ejecutar(DDL_MARIADB if app.config["DB_HOST"] else DDL_SQLITE)
        get_db().commit()

    # ------------------------------------------------------------ salud
    @app.get("/health")
    def health():
        ejecutar("SELECT 1")
        return jsonify(status="ok"), 200

    # ------------------------------------------------------------ API REST propia
    @app.get("/api/herramientas")
    def api_listar():
        return jsonify(todas()), 200

    @app.get("/api/herramientas/<int:id_>")
    def api_ver(id_):
        h = una(id_)
        if h is None:
            return jsonify(error="No encontrada"), 404
        return jsonify(h), 200

    @app.post("/api/herramientas")
    def api_crear():
        datos = request.get_json(silent=True)
        error = validar(datos)
        if error:
            return jsonify(error=error), 400
        return jsonify(una(crear_registro(datos))), 201

    @app.put("/api/herramientas/<int:id_>")
    def api_actualizar(id_):
        datos = request.get_json(silent=True)
        error = validar(datos)
        if error:
            return jsonify(error=error), 400
        if actualizar_registro(id_, datos) == 0 and una(id_) is None:
            return jsonify(error="No encontrada"), 404
        return jsonify(una(id_)), 200

    @app.delete("/api/herramientas/<int:id_>")
    def api_borrar(id_):
        if borrar_registro(id_) == 0:
            return jsonify(error="No encontrada"), 404
        return "", 204

    # ------------------------------------------------------------ API externa (GitHub)
    @app.get("/api/herramientas/<int:id_>/github")
    def api_github(id_):
        h = una(id_)
        if h is None:
            return jsonify(error="No encontrada"), 404
        if not h.get("repo"):
            return jsonify(error="Esta herramienta no tiene repo de GitHub"), 400
        try:
            return jsonify(consultar_github(h["repo"])), 200
        except (urllib.error.URLError, TimeoutError, ValueError):
            return jsonify(error="No se pudo consultar la API de GitHub"), 502

    # ------------------------------------------------------------ Web (HTML)
    @app.get("/")
    def web_listar():
        return render_template_string(PLANTILLA_LISTA, herramientas=todas(), error=None)

    @app.post("/crear")
    def web_crear():
        error = validar(request.form)
        if error:
            return render_template_string(PLANTILLA_LISTA, herramientas=todas(), error=error), 400
        crear_registro(request.form)
        return redirect(url_for("web_listar"))

    @app.get("/herramienta/<int:id_>")
    def web_ver(id_):
        h = una(id_) or abort(404)
        github = None
        if h.get("repo"):
            try:
                github = consultar_github(h["repo"])
            except (urllib.error.URLError, TimeoutError, ValueError):
                github = {"error": "No se pudo consultar la API de GitHub"}
        return render_template_string(PLANTILLA_DETALLE, h=h, github=github, error=None)

    @app.post("/herramienta/<int:id_>/editar")
    def web_editar(id_):
        h = una(id_) or abort(404)
        error = validar(request.form)
        if error:
            return render_template_string(PLANTILLA_DETALLE, h=h, github=None, error=error), 400
        actualizar_registro(id_, request.form)
        return redirect(url_for("web_ver", id_=id_))

    @app.post("/herramienta/<int:id_>/borrar")
    def web_borrar(id_):
        borrar_registro(id_)
        return redirect(url_for("web_listar"))

    return app


ESTILO = """
<style>
 body{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;background:#0f172a;color:#e2e8f0}
 h1{color:#38bdf8} a{color:#38bdf8} table{width:100%;border-collapse:collapse;margin:1rem 0}
 th,td{border-bottom:1px solid #334155;padding:.5rem;text-align:left}
 form.caja{background:#1e293b;padding:1rem;border-radius:8px;display:grid;gap:.5rem}
 input,textarea{padding:.4rem;border-radius:4px;border:1px solid #475569;background:#0f172a;color:#e2e8f0}
 button{padding:.5rem 1rem;border:0;border-radius:4px;background:#0ea5e9;color:#fff;cursor:pointer}
 .borrar{background:#dc2626} .error{background:#7f1d1d;padding:.5rem;border-radius:4px}
</style>
"""

PLANTILLA_LISTA = ESTILO + """
<title>Ciberherramientas</title>
<h1>Herramientas de ciberseguridad</h1>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<table>
 <tr><th>ID</th><th>Nombre</th><th>Categoria</th><th>Repo GitHub</th><th></th></tr>
 {% for h in herramientas %}
 <tr><td>{{ h.id }}</td><td><a href="/herramienta/{{ h.id }}">{{ h.nombre }}</a></td>
     <td>{{ h.categoria }}</td><td>{{ h.repo or '-' }}</td>
     <td><form method="post" action="/herramienta/{{ h.id }}/borrar">
         <button class="borrar">Borrar</button></form></td></tr>
 {% else %}<tr><td colspan="5">Todavia no hay herramientas.</td></tr>{% endfor %}
</table>
<h2>Nueva herramienta</h2>
<form class="caja" method="post" action="/crear">
 <input name="nombre" placeholder="Nombre (ej. Nmap)" required maxlength="100">
 <input name="categoria" placeholder="Categoria (ej. Escaneo de red)" required maxlength="100">
 <input name="repo" placeholder="Repo GitHub opcional (ej. nmap/nmap)">
 <textarea name="descripcion" placeholder="Descripcion"></textarea>
 <button>Crear</button>
</form>
"""

PLANTILLA_DETALLE = ESTILO + """
<title>{{ h.nombre }}</title>
<p><a href="/">&larr; Volver</a></p>
<h1>{{ h.nombre }}</h1>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<h2>Datos de GitHub (API externa)</h2>
{% if not github %}<p>Sin repo de GitHub.</p>
{% elif github.error %}<p class="error">{{ github.error }}</p>
{% else %}<ul>
 <li>Repo: <a href="{{ github.url }}">{{ github.repo }}</a></li>
 <li>Estrellas: {{ github.estrellas }}</li>
 <li>Descripcion: {{ github.descripcion }}</li>
 <li>Ultimo push: {{ github.ultimo_push }}</li></ul>{% endif %}
<h2>Editar</h2>
<form class="caja" method="post" action="/herramienta/{{ h.id }}/editar">
 <input name="nombre" value="{{ h.nombre }}" required maxlength="100">
 <input name="categoria" value="{{ h.categoria }}" required maxlength="100">
 <input name="repo" value="{{ h.repo or '' }}" placeholder="usuario/repositorio">
 <textarea name="descripcion">{{ h.descripcion or '' }}</textarea>
 <button>Guardar</button>
</form>
"""
