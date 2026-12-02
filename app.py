"""SmartPass 360 - demostracion integradora de Aplicaciones Web.

La aplicacion sirve las pantallas y la API desde Flask, guarda todo en MongoDB,
genera pases QR localmente y muestra la validacion de un solo uso.
"""

from __future__ import annotations

import io
import os
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Any

import qrcode
import certifi
from bson import ObjectId
from dotenv import load_dotenv
from flask import (
    Flask,
    current_app,
    jsonify,
    make_response,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError, ServerSelectionTimeoutError


load_dotenv()


class ConfiguracionMongoError(RuntimeError):
    """Error legible cuando MongoDB todavia no esta configurado."""


SERVICIOS_DEMO = [
    {
        "codigo": "IA-LAB",
        "nombre": "Laboratorio de IA",
        "descripcion": "Explora un asistente inteligente y una experiencia de generacion creativa.",
        "categoria": "Innovacion",
        "duracion": "25 min",
        "cupo_total": 20,
        "sigla": "IA",
        "color": "violet",
        "orden": 1,
    },
    {
        "codigo": "WEB-X",
        "nombre": "Taller de aplicaciones",
        "descripcion": "Convierte una idea en una mini experiencia web instalable.",
        "categoria": "Desarrollo web",
        "duracion": "35 min",
        "cupo_total": 24,
        "sigla": "WEB",
        "color": "cyan",
        "orden": 2,
    },
    {
        "codigo": "VR-360",
        "nombre": "Experiencia inmersiva",
        "descripcion": "Recorrido interactivo con retos visuales y estaciones digitales.",
        "categoria": "Realidad virtual",
        "duracion": "20 min",
        "cupo_total": 16,
        "sigla": "VR",
        "color": "coral",
        "orden": 3,
    },
    {
        "codigo": "QR-ROOM",
        "nombre": "Escape Room QR",
        "descripcion": "Resuelve pistas, valida codigos y completa una mision contra reloj.",
        "categoria": "Reto colaborativo",
        "duracion": "30 min",
        "cupo_total": 12,
        "sigla": "QR",
        "color": "gold",
        "orden": 4,
    },
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_date(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "si", "yes", "on"}


class MongoStore:
    """Mantiene una sola conexion y las colecciones usadas por la demostracion."""

    def __init__(self, uri: str, db_name: str, client: MongoClient | None = None):
        self.uri = uri.strip()
        self.db_name = db_name.strip() or "smartpass_demo"
        self.client = client
        self.db = None
        self._ready = False
        self._lock = threading.Lock()

    def ensure(self) -> "MongoStore":
        if self._ready:
            return self

        with self._lock:
            if self._ready:
                return self
            if self.client is None:
                if not self.uri:
                    raise ConfiguracionMongoError(
                        "Falta MONGO_URI. Copia .env.example como .env y pega tu cadena de MongoDB Atlas."
                    )
                self.client = MongoClient(
                    self.uri,
                    tlsCAFile=certifi.where(),
                    tz_aware=True,
                    serverSelectionTimeoutMS=5000,
                    connectTimeoutMS=5000,
                    socketTimeoutMS=8000,
                )

            try:
                self.client.admin.command("ping")
                self.db = self.client[self.db_name]
                self._prepare_collections()
                self._seed_services()
                self._ready = True
            except (ServerSelectionTimeoutError, PyMongoError) as exc:
                raise ConfiguracionMongoError(
                    "No fue posible conectar con MongoDB. Revisa MONGO_URI, el usuario, la contrasena y Network Access."
                ) from exc
        return self

    @property
    def servicios(self):
        return self.db["smartpass_servicios"]

    @property
    def reservas(self):
        return self.db["smartpass_reservas"]

    def _prepare_collections(self) -> None:
        servicios = self.db["smartpass_servicios"]
        reservas = self.db["smartpass_reservas"]
        servicios.create_index([("codigo", ASCENDING)], unique=True)
        servicios.create_index([("orden", ASCENDING)])
        reservas.create_index([("folio", ASCENDING)], unique=True)
        reservas.create_index([("token", ASCENDING)], unique=True)
        reservas.create_index([("estado", ASCENDING), ("vence_en", ASCENDING)])
        reservas.create_index([("creado_en", DESCENDING)])

    def _seed_services(self) -> None:
        if self.servicios.count_documents({}) > 0:
            return
        now = utc_now()
        docs = []
        for item in SERVICIOS_DEMO:
            doc = dict(item)
            doc.update(
                {
                    "reservados": 0,
                    "disponibles": item["cupo_total"],
                    "activo": True,
                    "creado_en": now,
                    "actualizado_en": now,
                }
            )
            docs.append(doc)
        try:
            self.servicios.insert_many(docs, ordered=False)
        except DuplicateKeyError:
            pass


def get_store() -> MongoStore:
    return current_app.extensions["smartpass_store"].ensure()


def api_error(message: str, status: int = 400, code: str = "ERROR"):
    return jsonify(ok=False, codigo=code, mensaje=message), status


def api_guard(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            get_store()
            return view(*args, **kwargs)
        except ConfiguracionMongoError as exc:
            return api_error(str(exc), 503, "MONGO_NO_DISPONIBLE")
        except PyMongoError:
            current_app.logger.exception("Error de MongoDB")
            return api_error("MongoDB no respondio. Intenta de nuevo.", 503, "MONGO_ERROR")

    return wrapped


def serialize_service(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "codigo": doc["codigo"],
        "nombre": doc["nombre"],
        "descripcion": doc["descripcion"],
        "categoria": doc["categoria"],
        "duracion": doc["duracion"],
        "cupo_total": doc["cupo_total"],
        "reservados": doc.get("reservados", 0),
        "disponibles": doc.get("disponibles", doc["cupo_total"]),
        "sigla": doc.get("sigla", "SP"),
        "color": doc.get("color", "cyan"),
    }


def pass_url(token: str) -> str:
    base = current_app.config.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if base:
        return f"{base}/pase/{token}"
    return url_for("pase", token=token, _external=True)


def serialize_reservation(doc: dict[str, Any]) -> dict[str, Any]:
    token = doc["token"]
    return {
        "id": str(doc["_id"]),
        "folio": doc["folio"],
        "token": token,
        "estado": doc["estado"],
        "nombre": doc["nombre"],
        "correo": doc["correo"],
        "cantidad": doc["cantidad"],
        "servicio_id": str(doc["servicio_id"]),
        "servicio_codigo": doc["servicio_codigo"],
        "servicio_nombre": doc["servicio_nombre"],
        "servicio_categoria": doc.get("servicio_categoria", "Experiencia"),
        "creado_en": iso_date(doc.get("creado_en")),
        "vence_en": iso_date(doc.get("vence_en")),
        "utilizado_en": iso_date(doc.get("utilizado_en")),
        "cancelado_en": iso_date(doc.get("cancelado_en")),
        "actualizado_en": iso_date(doc.get("actualizado_en")),
        "pase_url": pass_url(token),
        "qr_url": url_for("reservation_qr", token=token),
    }


def generate_folio() -> str:
    return f"SP-{utc_now():%y%m%d}-{secrets.token_hex(2).upper()}"


def expire_reservations(store: MongoStore, limit: int = 100) -> int:
    """Vence reservas activas y devuelve sus lugares al servicio."""

    now = utc_now()
    candidates = list(
        store.reservas.find(
            {"estado": "ACTIVO", "vence_en": {"$lte": now}},
            {"_id": 1, "servicio_id": 1, "cantidad": 1},
        ).limit(limit)
    )
    changed = 0
    for candidate in candidates:
        updated = store.reservas.find_one_and_update(
            {
                "_id": candidate["_id"],
                "estado": "ACTIVO",
                "vence_en": {"$lte": now},
            },
            {
                "$set": {
                    "estado": "VENCIDO",
                    "actualizado_en": now,
                    "vencido_en": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated:
            quantity = int(updated.get("cantidad", 1))
            store.servicios.update_one(
                {"_id": updated["servicio_id"]},
                {
                    "$inc": {"reservados": -quantity, "disponibles": quantity},
                    "$set": {"actualizado_en": now},
                },
            )
            changed += 1
    return changed


def create_app(test_config: dict[str, Any] | None = None, mongo_client=None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "smartpass-demo-cambiar-en-produccion"),
        MONGO_URI=os.getenv("MONGO_URI", ""),
        MONGO_DB=os.getenv("MONGO_DB", "smartpass_demo"),
        RESERVA_MINUTOS=max(1, int(os.getenv("RESERVA_MINUTOS", "5"))),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", ""),
        DEMO_CONTROLS=env_bool("DEMO_CONTROLS", True),
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    app.extensions["smartpass_store"] = MongoStore(
        app.config["MONGO_URI"], app.config["MONGO_DB"], client=mongo_client
    )

    public_endpoints = {
        "static",
        "manifest",
        "service_worker",
        "offline",
        "configuracion",
        "health",
    }

    @app.before_request
    def verify_database_for_pages():
        if request.endpoint in public_endpoints or request.path.startswith("/static/"):
            return None
        if request.path.startswith("/api/"):
            return None
        try:
            get_store()
        except ConfiguracionMongoError as exc:
            return render_template("configuracion.html", error=str(exc)), 503
        return None

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            reserva_minutos=app.config["RESERVA_MINUTOS"],
            page_name="inicio",
        )

    @app.get("/pase/<token>")
    def pase(token: str):
        return render_template("pase.html", token=token, page_name="pase")

    @app.get("/validador")
    def validador():
        return render_template("validador.html", page_name="validador")

    @app.get("/tablero")
    def tablero():
        return render_template(
            "tablero.html",
            page_name="tablero",
            demo_controls=app.config["DEMO_CONTROLS"],
        )

    @app.get("/configuracion")
    def configuracion():
        error = None
        try:
            get_store()
        except ConfiguracionMongoError as exc:
            error = str(exc)
        return render_template("configuracion.html", error=error)

    @app.get("/offline")
    def offline():
        return render_template("offline.html"), 200

    @app.get("/manifest.webmanifest")
    def manifest():
        response = send_from_directory(app.static_folder, "manifest.webmanifest")
        response.headers["Content-Type"] = "application/manifest+json"
        return response

    @app.get("/sw.js")
    def service_worker():
        response = send_from_directory(app.static_folder, "sw.js")
        response.headers["Content-Type"] = "application/javascript"
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/api/salud")
    def health():
        try:
            store = get_store()
            return jsonify(
                ok=True,
                estado="conectado",
                base=store.db_name,
                servicios=store.servicios.count_documents({}),
                hora=iso_date(utc_now()),
            )
        except ConfiguracionMongoError as exc:
            return api_error(str(exc), 503, "MONGO_NO_DISPONIBLE")

    @app.get("/api/servicios")
    @api_guard
    def list_services():
        store = get_store()
        expire_reservations(store)
        docs = store.servicios.find({"activo": True}).sort("orden", ASCENDING)
        return jsonify(ok=True, servicios=[serialize_service(doc) for doc in docs])

    @app.post("/api/reservas")
    @api_guard
    def create_reservation():
        store = get_store()
        expire_reservations(store)
        data = request.get_json(silent=True) or {}
        name = str(data.get("nombre", "")).strip()
        email = str(data.get("correo", "")).strip().lower()
        service_id = str(data.get("servicio_id", "")).strip()

        try:
            quantity = int(data.get("cantidad", 1))
        except (TypeError, ValueError):
            quantity = 0

        if len(name) < 3 or len(name) > 80:
            return api_error("Escribe un nombre de 3 a 80 caracteres.", 400, "NOMBRE_INVALIDO")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 120:
            return api_error("Escribe un correo valido.", 400, "CORREO_INVALIDO")
        if quantity < 1 or quantity > 6:
            return api_error("La cantidad debe estar entre 1 y 6.", 400, "CANTIDAD_INVALIDA")
        if not ObjectId.is_valid(service_id):
            return api_error("El servicio seleccionado no es valido.", 400, "SERVICIO_INVALIDO")

        now = utc_now()
        service_oid = ObjectId(service_id)
        service = store.servicios.find_one_and_update(
            {
                "_id": service_oid,
                "activo": True,
                "disponibles": {"$gte": quantity},
            },
            {
                "$inc": {"reservados": quantity, "disponibles": -quantity},
                "$set": {"actualizado_en": now},
            },
            return_document=ReturnDocument.AFTER,
        )
        if not service:
            return api_error(
                "Ya no hay lugares suficientes para esa experiencia.",
                409,
                "SIN_CUPO",
            )

        reservation = {
            "folio": generate_folio(),
            "token": secrets.token_urlsafe(18),
            "estado": "ACTIVO",
            "nombre": name,
            "correo": email,
            "cantidad": quantity,
            "servicio_id": service_oid,
            "servicio_codigo": service["codigo"],
            "servicio_nombre": service["nombre"],
            "servicio_categoria": service["categoria"],
            "creado_en": now,
            "vence_en": now + timedelta(minutes=app.config["RESERVA_MINUTOS"]),
            "utilizado_en": None,
            "cancelado_en": None,
            "actualizado_en": now,
            "origen": "usuario",
        }
        try:
            result = store.reservas.insert_one(reservation)
            reservation["_id"] = result.inserted_id
        except PyMongoError:
            store.servicios.update_one(
                {"_id": service_oid},
                {
                    "$inc": {"reservados": -quantity, "disponibles": quantity},
                    "$set": {"actualizado_en": utc_now()},
                },
            )
            raise

        return (
            jsonify(
                ok=True,
                mensaje="Reservacion creada. Tu pase ya esta listo.",
                reserva=serialize_reservation(reservation),
            ),
            201,
        )

    @app.get("/api/reservas/<token>")
    @api_guard
    def get_reservation(token: str):
        store = get_store()
        expire_reservations(store)
        reservation = store.reservas.find_one({"token": token})
        if not reservation:
            return api_error("No encontramos ese pase.", 404, "PASE_NO_ENCONTRADO")
        return jsonify(ok=True, reserva=serialize_reservation(reservation))

    @app.get("/api/reservas/buscar/<folio>")
    @api_guard
    def find_reservation_by_folio(folio: str):
        store = get_store()
        expire_reservations(store)
        reservation = store.reservas.find_one({"folio": folio.strip().upper()})
        if not reservation:
            return api_error("No encontramos ese folio.", 404, "PASE_NO_ENCONTRADO")
        return jsonify(ok=True, reserva=serialize_reservation(reservation))

    @app.get("/api/reservas/<token>/qr.png")
    @api_guard
    def reservation_qr(token: str):
        store = get_store()
        reservation = store.reservas.find_one({"token": token}, {"_id": 1})
        if not reservation:
            return api_error("No encontramos ese pase.", 404, "PASE_NO_ENCONTRADO")

        qr = qrcode.QRCode(version=None, box_size=9, border=3)
        qr.add_data(pass_url(token))
        qr.make(fit=True)
        image = qr.make_image(fill_color="#132238", back_color="white")
        output = io.BytesIO()
        image.save(output, format="PNG")
        output.seek(0)
        response = make_response(output.getvalue())
        response.headers["Content-Type"] = "image/png"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Disposition"] = f'inline; filename="{token[:10]}-qr.png"'
        return response

    @app.post("/api/reservas/<token>/validar")
    @api_guard
    def validate_reservation(token: str):
        store = get_store()
        expire_reservations(store)
        now = utc_now()
        reservation = store.reservas.find_one_and_update(
            {
                "token": token,
                "estado": "ACTIVO",
                "vence_en": {"$gt": now},
            },
            {
                "$set": {
                    "estado": "UTILIZADO",
                    "utilizado_en": now,
                    "actualizado_en": now,
                    "validado_por": "Estacion de demostracion",
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if reservation:
            return jsonify(
                ok=True,
                resultado="ACEPTADO",
                mensaje="Acceso autorizado. El pase quedo marcado como utilizado.",
                reserva=serialize_reservation(reservation),
            )

        existing = store.reservas.find_one({"token": token})
        if not existing:
            return api_error("El codigo no pertenece a ningun pase.", 404, "PASE_NO_ENCONTRADO")

        state = existing.get("estado", "DESCONOCIDO")
        messages = {
            "UTILIZADO": "Este pase ya fue utilizado. No puede ingresar dos veces.",
            "VENCIDO": "El tiempo de esta reservacion termino.",
            "CANCELADO": "La reservacion fue cancelada.",
        }
        return (
            jsonify(
                ok=False,
                resultado="RECHAZADO",
                codigo=f"PASE_{state}",
                mensaje=messages.get(state, "El pase no puede utilizarse en su estado actual."),
                reserva=serialize_reservation(existing),
            ),
            409,
        )

    @app.post("/api/reservas/<token>/cancelar")
    @api_guard
    def cancel_reservation(token: str):
        store = get_store()
        expire_reservations(store)
        now = utc_now()
        reservation = store.reservas.find_one_and_update(
            {"token": token, "estado": "ACTIVO"},
            {
                "$set": {
                    "estado": "CANCELADO",
                    "cancelado_en": now,
                    "actualizado_en": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if not reservation:
            existing = store.reservas.find_one({"token": token})
            if not existing:
                return api_error("No encontramos ese pase.", 404, "PASE_NO_ENCONTRADO")
            return api_error(
                f"No puede cancelarse porque su estado es {existing.get('estado')}.",
                409,
                "CANCELACION_NO_PERMITIDA",
            )

        quantity = int(reservation.get("cantidad", 1))
        store.servicios.update_one(
            {"_id": reservation["servicio_id"]},
            {
                "$inc": {"reservados": -quantity, "disponibles": quantity},
                "$set": {"actualizado_en": now},
            },
        )
        return jsonify(
            ok=True,
            mensaje="La reservacion fue cancelada y los lugares quedaron disponibles.",
            reserva=serialize_reservation(reservation),
        )

    @app.get("/api/estadisticas")
    @api_guard
    def statistics():
        store = get_store()
        expire_reservations(store)

        counts = {state: 0 for state in ("ACTIVO", "UTILIZADO", "VENCIDO", "CANCELADO")}
        for item in store.reservas.aggregate(
            [{"$group": {"_id": "$estado", "total": {"$sum": 1}}}]
        ):
            counts[item["_id"]] = item["total"]

        top = list(
            store.reservas.aggregate(
                [
                    {"$match": {"estado": {"$in": ["ACTIVO", "UTILIZADO"]}}},
                    {
                        "$group": {
                            "_id": "$servicio_nombre",
                            "personas": {"$sum": "$cantidad"},
                            "reservas": {"$sum": 1},
                        }
                    },
                    {"$sort": {"personas": -1, "_id": 1}},
                    {"$limit": 4},
                ]
            )
        )
        recent = list(store.reservas.find({}).sort("actualizado_en", DESCENDING).limit(8))
        services = list(store.servicios.find({"activo": True}).sort("orden", ASCENDING))

        return jsonify(
            ok=True,
            resumen={
                "total": sum(counts.values()),
                "activos": counts["ACTIVO"],
                "utilizados": counts["UTILIZADO"],
                "vencidos": counts["VENCIDO"],
                "cancelados": counts["CANCELADO"],
            },
            populares=[
                {"nombre": item["_id"], "personas": item["personas"], "reservas": item["reservas"]}
                for item in top
            ],
            servicios=[serialize_service(item) for item in services],
            recientes=[serialize_reservation(item) for item in recent],
            actualizado_en=iso_date(utc_now()),
        )

    @app.post("/api/demo/reiniciar")
    @api_guard
    def reset_demo():
        if not app.config["DEMO_CONTROLS"]:
            return api_error("Los controles de demostracion estan desactivados.", 403, "NO_PERMITIDO")
        store = get_store()
        deleted = store.reservas.delete_many({}).deleted_count
        now = utc_now()
        for service in store.servicios.find({}):
            store.servicios.update_one(
                {"_id": service["_id"]},
                {
                    "$set": {
                        "reservados": 0,
                        "disponibles": service["cupo_total"],
                        "actualizado_en": now,
                    }
                },
            )
        return jsonify(ok=True, mensaje=f"Demostracion reiniciada. Se eliminaron {deleted} reservas.")

    @app.post("/api/demo/cargar-ejemplos")
    @api_guard
    def load_samples():
        if not app.config["DEMO_CONTROLS"]:
            return api_error("Los controles de demostracion estan desactivados.", 403, "NO_PERMITIDO")
        store = get_store()
        if store.reservas.count_documents({}) > 0:
            return api_error(
                "Para evitar mezclar datos, reinicia la demostracion antes de cargar ejemplos.",
                409,
                "DEMO_NO_VACIA",
            )
        services = list(store.servicios.find({}).sort("orden", ASCENDING))
        if len(services) < 4:
            return api_error("Faltan servicios de demostracion.", 409, "SERVICIOS_INCOMPLETOS")

        now = utc_now()
        states = ["ACTIVO", "ACTIVO", "UTILIZADO", "UTILIZADO", "VENCIDO", "CANCELADO"]
        names = ["Ana Torres", "Luis Gomez", "Sofia Perez", "Mario Ruiz", "Elena Cruz", "Diego Leon"]
        docs = []
        for index, state in enumerate(states):
            service = services[index % len(services)]
            created = now - timedelta(minutes=18 - index * 2)
            quantity = 1 if index != 1 else 2
            document = {
                "folio": f"SP-DEMO-{index + 1:03d}",
                "token": f"demo-smartpass-{index + 1:03d}",
                "estado": state,
                "nombre": names[index],
                "correo": f"demo{index + 1}@smartpass.local",
                "cantidad": quantity,
                "servicio_id": service["_id"],
                "servicio_codigo": service["codigo"],
                "servicio_nombre": service["nombre"],
                "servicio_categoria": service["categoria"],
                "creado_en": created,
                "vence_en": now + timedelta(minutes=30) if state == "ACTIVO" else now - timedelta(minutes=3),
                "utilizado_en": now - timedelta(minutes=2) if state == "UTILIZADO" else None,
                "cancelado_en": now - timedelta(minutes=4) if state == "CANCELADO" else None,
                "actualizado_en": now - timedelta(minutes=index),
                "origen": "muestra",
            }
            docs.append(document)
        store.reservas.insert_many(docs)

        for document in docs:
            if document["estado"] in {"ACTIVO", "UTILIZADO"}:
                quantity = document["cantidad"]
                store.servicios.update_one(
                    {"_id": document["servicio_id"]},
                    {
                        "$inc": {"reservados": quantity, "disponibles": -quantity},
                        "$set": {"actualizado_en": now},
                    },
                )
        return jsonify(ok=True, mensaje="Se cargaron seis reservas de ejemplo.")

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return api_error("La ruta solicitada no existe.", 404, "RUTA_NO_ENCONTRADA")
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def server_error(_error):
        if request.path.startswith("/api/"):
            return api_error("Ocurrio un error interno.", 500, "ERROR_INTERNO")
        return render_template("500.html"), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=env_bool("FLASK_DEBUG", True),
    )
