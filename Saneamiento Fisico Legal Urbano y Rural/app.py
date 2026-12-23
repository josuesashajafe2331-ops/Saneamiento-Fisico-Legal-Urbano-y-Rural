import csv
import io
import json
import os
from datetime import datetime, timedelta, timezone

from functools import wraps

from flask import Flask, Response, abort, flash, g, get_flashed_messages, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

ASUNTOS = {
    "levantamiento": "Levantamiento de planos y actualizaciones",
    "expedientes": "Expedientes de habilitación urbana",
    "habilitacion": "Planos de habilitación urbana",
    "prescripcion": "Prescripción adquisitiva",
    "declaratoria": "Declaratoria de fábrica",
    "demolicion": "Licencia de demolición",
    "formalizacion": "Formalización de la propiedad informal",
    "otros": "Otros servicios",
}
LIMITES = {"nombre": 100, "apellido": 100, "email": 150, "telefono": 30, "asunto": 30, "mensaje": 2000}


def url_base_datos():
    """PostgreSQL (Neon) si existe DATABASE_URL; si no, SQLite local."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        if os.getenv("RENDER"):
            raise RuntimeError("Falta DATABASE_URL: pega la cadena de conexión de Neon en Render.")
        return "sqlite:///database.sqlite"
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url[len(prefijo):]
    return url


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "solo-para-desarrollo"),
    SQLALCHEMY_DATABASE_URI=url_base_datos(),
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.getenv("RENDER")),
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
db = SQLAlchemy(app)
CSRFProtect(app)
limiter = Limiter(get_remote_address, app=app, storage_uri="memory://")


ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "sanear.fisico.legal@gmail.com").lower()


def ahora():
    return datetime.now(timezone.utc)


class Usuario(db.Model):
    __tablename__ = "usuarios"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    clave = db.Column(db.String(255), nullable=False)
    es_admin = db.Column(db.Boolean, default=False, nullable=False)


class Chat(db.Model):
    __tablename__ = "chats"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.ForeignKey("usuarios.id"), nullable=False)
    asunto = db.Column(db.String(100), nullable=False)
    telefono = db.Column(db.String(30), nullable=False)
    cerrado = db.Column(db.Boolean, default=False, nullable=False)
    cierre_solicitado = db.Column(db.Boolean, default=False, nullable=False)
    tipo = db.Column(db.String(10), default="consulta", nullable=False)
    detalle = db.Column(db.Text, default="", nullable=False)
    usuario = db.relationship(Usuario)
    respuestas = db.relationship("Respuesta", cascade="all, delete-orphan", order_by="Respuesta.id")


class Respuesta(db.Model):
    __tablename__ = "respuestas"
    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.ForeignKey("chats.id"), nullable=False, index=True)
    del_staff = db.Column(db.Boolean, nullable=False)
    texto = db.Column(db.Text, nullable=False)
    creado = db.Column(db.DateTime(timezone=True), default=ahora)


with app.app_context():
    db.create_all()
    # create_all no agrega columnas a tablas que ya existen
    existentes = [c["name"] for c in db.inspect(db.engine).get_columns("chats")]
    si_falta = "IF NOT EXISTS " if db.engine.dialect.name == "postgresql" else ""
    for columna, definicion in (("cierre_solicitado", "BOOLEAN NOT NULL DEFAULT FALSE"),
                                ("tipo", "VARCHAR(10) NOT NULL DEFAULT 'consulta'"),
                                ("detalle", "TEXT NOT NULL DEFAULT ''")):
        if columna not in existentes:
            db.session.execute(db.text(f"ALTER TABLE chats ADD COLUMN {si_falta}{columna} {definicion}"))
    db.session.commit()
    clave_admin = os.getenv("ADMIN_PASSWORD")
    if clave_admin:
        admin = Usuario.query.filter_by(email=ADMIN_EMAIL).first() or Usuario(email=ADMIN_EMAIL, nombre="Staff")
        admin.clave, admin.es_admin = generate_password_hash(clave_admin), True
        db.session.add(admin)
        db.session.commit()


@app.before_request
def cargar_usuario():
    g.usuario = db.session.get(Usuario, session["uid"]) if "uid" in session else None


def con_login(f):
    @wraps(f)
    def interna(*args, **kwargs):
        if not g.usuario:
            return redirect(url_for("ingresar", next=request.full_path))
        return f(*args, **kwargs)
    return interna


def destino_seguro(usuario):
    ruta = request.args.get("next", "")
    if ruta.startswith("/") and not ruta.startswith("//") and "\\" not in ruta:
        return ruta
    return url_for("panel" if usuario.es_admin else "contacto")


def entrar(usuario):
    session.clear()
    session["uid"] = usuario.id
    return redirect(destino_seguro(usuario))


@app.route("/ingresar", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def ingresar():
    error = None
    if request.method == "POST":
        u = Usuario.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and check_password_hash(u.clave, request.form.get("clave", "")):
            return entrar(u)
        error = "Correo o contraseña incorrectos."
    return render_template("acceso.html", registro=False, error=error)


@app.route("/registro", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def registro():
    error = None
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()[:100]
        email = request.form.get("email", "").strip().lower()[:150]
        clave = request.form.get("clave", "")
        if not nombre or "@" not in email or len(clave) < 8:
            error = "Completa tu nombre, un correo válido y una contraseña de 8 caracteres o más."
        elif clave != request.form.get("clave2", ""):
            error = "Las contraseñas no coinciden."
        elif not request.form.get("privacidad"):
            error = "Debes aceptar la política de privacidad."
        elif email == ADMIN_EMAIL or Usuario.query.filter_by(email=email).first():
            error = "Ese correo no está disponible."
        else:
            u = Usuario(nombre=nombre, email=email, clave=generate_password_hash(clave))
            db.session.add(u)
            db.session.commit()
            return entrar(u)
    return render_template("acceso.html", registro=True, error=error)


@app.post("/salir")
def salir():
    session.clear()
    return redirect(url_for("inicio"))


def mi_chat(id):
    chat = db.get_or_404(Chat, id)
    if not g.usuario.es_admin and chat.usuario_id != g.usuario.id:
        abort(404)
    return chat


def tiene_consultas():
    u = g.get("usuario")
    return bool(u) and Chat.query.filter_by(usuario_id=u.id, cerrado=False).first() is not None


@app.get("/mensajes")
@con_login
def mis_consultas():
    if g.usuario.es_admin:
        return redirect(url_for("panel"))
    if not tiene_consultas():
        flash("Primero envía una consulta para entrar a \"Mis mensajes\".", "error")
        return redirect(url_for("contacto") + "#formulario")
    return render_template("chats.html", titulo="Mis mensajes")


@app.get("/admin")
@con_login
def panel():
    if not g.usuario.es_admin:
        abort(403)
    return render_template("chats.html", titulo="Panel del staff")


@app.get("/admin/reclamos.csv")
@con_login
def descargar_reclamos():
    if not g.usuario.es_admin:
        abort(403)
    columnas = ["N.º", "Servicio", "Teléfono", "Fecha", "Tipo", "Nombre", "Documento", "Domicilio",
                "Correo", "Apoderado", "Detalle", "Pedido", "Respuesta de SANEAR"]
    salida = io.StringIO()
    hojas = csv.DictWriter(salida, columnas, extrasaction="ignore")
    hojas.writeheader()
    for c in Chat.query.filter_by(tipo="reclamo").order_by(Chat.id):
        fila = json.loads(c.detalle) if c.detalle else {}
        if "Detalle" not in fila and c.respuestas:  # hojas antiguas
            fila["Detalle"] = c.respuestas[0].texto
        fila.update({"N.º": f"{c.id:06d}", "Servicio": c.asunto, "Teléfono": c.telefono})
        # evita que Excel ejecute como fórmula lo que escribió un cliente
        hojas.writerow({k: "'" + v if v.startswith(("=", "+", "-", "@")) else v for k, v in fila.items()})
    return Response("\ufeff" + salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=reclamos.csv"})


@app.get("/api/chats")
@con_login
def api_chats():
    q = Chat.query if g.usuario.es_admin else Chat.query.filter_by(usuario_id=g.usuario.id)
    q = q.filter_by(cerrado=False)
    return jsonify([{
        "id": c.id, "asunto": c.asunto, "nombre": c.usuario.nombre, "email": c.usuario.email,
        "telefono": c.telefono, "cerrado": c.cerrado, "solicitado": c.cierre_solicitado, "tipo": c.tipo,
        "detalle": json.loads(c.detalle) if c.detalle else {},
        "pendiente": bool(c.respuestas) and c.respuestas[-1].del_staff != g.usuario.es_admin,
    } for c in q.order_by(Chat.id.desc())])


@app.route("/api/chats/<int:id>", methods=["GET", "POST"])
@con_login
def api_chat(id):
    chat = mi_chat(id)
    if request.method == "POST":
        texto = (request.get_json(silent=True) or {}).get("texto", "").strip()[:2000]
        if chat.cerrado or not texto:
            abort(400)
        chat.respuestas.append(Respuesta(del_staff=g.usuario.es_admin, texto=texto))
        db.session.commit()
    return jsonify([{"staff": r.del_staff, "texto": r.texto, "fecha": r.creado.strftime("%Y-%m-%dT%H:%M:%SZ")} for r in chat.respuestas])


def archivar_chat(chat):
    """Borra la conversación de un reclamo, pero conserva la hoja (obligatorio por ley)."""
    detalle = json.loads(chat.detalle) if chat.detalle else {}
    if "Detalle" not in detalle and chat.respuestas:  # hojas antiguas
        detalle["Detalle"] = chat.respuestas[0].texto
    respuesta = "\n".join(r.texto for r in chat.respuestas if r.del_staff)
    if respuesta:
        detalle["Respuesta de SANEAR"] = respuesta
    chat.detalle = json.dumps(detalle, ensure_ascii=False)
    chat.respuestas.clear()


@app.post("/api/chats/<int:id>/<accion>")
@con_login
def api_accion(id, accion):
    chat = mi_chat(id)
    if accion == "solicitar" and not g.usuario.es_admin and not chat.cerrado:
        chat.cierre_solicitado = True
    elif not g.usuario.es_admin:
        abort(403)
    elif accion == "cerrar":
        if chat.tipo == "reclamo":  # la hoja se conserva, fuera de la lista
            chat.cerrado = True
            archivar_chat(chat)
        else:
            db.session.delete(chat)
    else:
        abort(400)
    db.session.commit()
    return jsonify(ok=True)


@app.context_processor
def comunes():
    return {"anio": datetime.now().year, "usuario": g.get("usuario"), "tiene_consultas": tiene_consultas(),
            "ruc": os.getenv("EMPRESA_RUC", "")}


@app.get("/")
def inicio():
    return render_template("inicio.html")


@app.get("/privacidad")
def privacidad():
    return render_template("legal.html", pagina="privacidad")


@app.get("/terminos")
def terminos():
    return render_template("legal.html", pagina="terminos")


@app.get("/cookies")
def cookies():
    return render_template("legal.html", pagina="cookies")


@app.get("/nosotros")
def nosotros():
    return render_template("nosotros.html")


@app.get("/servicios")
def servicios():
    return render_template("servicios.html")


def previo():
    """Rellena el formulario según el servicio elegido y la cuenta."""
    datos = {}
    if g.usuario:
        nombre, _, apellido = g.usuario.nombre.partition(" ")
        datos = {"nombre": nombre, "apellido": apellido, "email": g.usuario.email}
    clave = request.args.get("servicio")
    if clave in ASUNTOS:
        datos["asunto"] = clave
        datos["mensaje"] = f"Hola, quisiera solicitar el servicio de {ASUNTOS[clave]}. Mi caso es el siguiente: "
    return datos


DOCUMENTOS = ["DNI", "Carné de extranjería", "Pasaporte", "RUC"]
CAMPOS_RECLAMO = {"nombre": 100, "tipo_doc": 30, "documento": 20, "domicilio": 200, "telefono": 30,
                  "email": 150, "asunto": 30, "clase": 10, "mensaje": 2000}


@app.route("/libro-reclamaciones", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
@con_login
def libro():
    if g.usuario.es_admin:
        return redirect(url_for("panel"))
    old, error = {"nombre": g.usuario.nombre, "email": g.usuario.email}, None
    if request.method == "POST":
        old = {c: request.form.get(c, "").strip()[:m] for c, m in CAMPOS_RECLAMO.items()}
        if (not all(old.values()) or old["asunto"] not in ASUNTOS
                or old["clase"] not in ("Queja", "Reclamo") or old["tipo_doc"] not in DOCUMENTOS
                or "@" not in old["email"] or not request.form.get("privacidad")):
            error = "Completa todos los campos obligatorios."
        else:
            detalle = {"Tipo": old["clase"], "Nombre": old["nombre"], "Documento": f'{old["tipo_doc"]} {old["documento"]}',
                       "Domicilio": old["domicilio"], "Correo": old["email"], "Fecha": datetime.now(timezone(timedelta(hours=-5))).strftime("%d/%m/%Y"),
                       "Detalle": old["mensaje"]}
            chat = Chat(usuario_id=g.usuario.id, asunto=ASUNTOS[old["asunto"]], telefono=old["telefono"],
                        tipo="reclamo", detalle=json.dumps(detalle, ensure_ascii=False))
            chat.respuestas.append(Respuesta(del_staff=False, texto=old["mensaje"]))
            db.session.add(chat)
            db.session.commit()
            return redirect(url_for("mis_consultas") + f"#{chat.id}")
    return render_template("reclamaciones.html", asuntos=ASUNTOS, documentos=DOCUMENTOS, old=old, error=error)


@app.get("/contacto")
def contacto():
    avisos = dict(get_flashed_messages(with_categories=True))
    return render_template(
        "contacto.html", asuntos=ASUNTOS, exito=avisos.get("exito") or ("Tu chat fue finalizado. Si necesitas algo más, envíanos otra consulta." if request.args.get("finalizado") else None), error=avisos.get("error"),
        errors=session.pop("errores", {}), old=session.pop("old", None) or previo(),
    )


@app.post("/contacto")
@limiter.limit("5 per minute")
@con_login
def enviar_contacto():
    if g.usuario.es_admin:
        abort(403)
    datos = {campo: request.form.get(campo, "").strip() for campo in LIMITES}
    errores = {}
    for campo, maximo in LIMITES.items():
        if not datos[campo]:
            errores[campo] = "Este campo es obligatorio."
        elif len(datos[campo]) > maximo:
            errores[campo] = "Este campo es demasiado largo."
    if "email" not in errores and ("@" not in datos["email"] or " " in datos["email"]):
        errores["email"] = "Ingresa un correo válido."
    if datos["asunto"] and datos["asunto"] not in ASUNTOS:
        errores["asunto"] = "Selecciona un asunto válido."
    if datos["mensaje"] and len(datos["mensaje"]) < 10:
        errores["mensaje"] = "El mensaje debe tener al menos 10 caracteres."
    if not request.form.get("privacidad"):
        errores["privacidad"] = "Debes aceptar la política de privacidad."

    destino = url_for("contacto") + "#formulario"
    if errores:
        session["errores"] = errores
        session["old"] = {**datos, "mensaje": datos["mensaje"][:1000], "privacidad": request.form.get("privacidad")}
        return redirect(destino)

    chat = Chat(usuario_id=g.usuario.id, asunto=ASUNTOS[datos["asunto"]], telefono=datos["telefono"])
    chat.respuestas.append(Respuesta(del_staff=False, texto=datos["mensaje"]))
    db.session.add(chat)
    db.session.commit()
    return redirect(url_for("mis_consultas") + f"#{chat.id}")


if __name__ == "__main__":
    app.run(debug=True)
