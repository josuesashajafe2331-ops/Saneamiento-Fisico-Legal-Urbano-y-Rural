import os
from datetime import datetime, timezone

from flask import Flask, flash, get_flashed_messages, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

ASUNTOS = {
    "levantamiento": "Levantamiento de planos y actualizaciones",
    "habilitacion": "Planos de habilitación urbana",
    "sucesion": "Sucesión intestada",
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
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
db = SQLAlchemy(app)
CSRFProtect(app)
limiter = Limiter(get_remote_address, app=app, storage_uri="memory://")


class Mensaje(db.Model):
    __tablename__ = "mensajes_contacto"
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    telefono = db.Column(db.String(30), nullable=False)
    asunto = db.Column(db.String(100), nullable=False)
    mensaje = db.Column(db.Text, nullable=False)
    creado = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


with app.app_context():
    db.create_all()


@app.context_processor
def comunes():
    return {"anio": datetime.now().year}


@app.get("/")
def inicio():
    return render_template("inicio.html")


@app.get("/nosotros")
def nosotros():
    return render_template("nosotros.html")


@app.get("/servicios")
def servicios():
    return render_template("servicios.html")


@app.get("/contacto")
def contacto():
    avisos = dict(get_flashed_messages(with_categories=True))
    return render_template(
        "contacto.html", asuntos=ASUNTOS, exito=avisos.get("exito"), error=avisos.get("error"),
        errors=session.pop("errores", {}), old=session.pop("old", {}),
    )


@app.post("/contacto")
@limiter.limit("5 per minute")
def enviar_contacto():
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

    db.session.add(Mensaje(**{**datos, "asunto": ASUNTOS[datos["asunto"]]}))
    db.session.commit()
    flash("¡Gracias! Recibimos tu mensaje y te responderemos a la brevedad.", "exito")
    return redirect(destino)


if __name__ == "__main__":
    app.run(debug=True)
