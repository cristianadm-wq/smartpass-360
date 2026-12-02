import unittest
from datetime import timedelta

import mongomock

from app import create_app, utc_now


class SmartPassTestCase(unittest.TestCase):
    def setUp(self):
        mongo_client = mongomock.MongoClient(tz_aware=True)
        self.app = create_app(
            {
                "TESTING": True,
                "MONGO_DB": "smartpass_test",
                "RESERVA_MINUTOS": 5,
                "DEMO_CONTROLS": True,
                "SERVER_NAME": "localhost",
            },
            mongo_client=mongo_client,
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            self.store = self.app.extensions["smartpass_store"].ensure()

    def first_service(self):
        response = self.client.get("/api/servicios")
        self.assertEqual(response.status_code, 200)
        services = response.get_json()["servicios"]
        self.assertEqual(len(services), 4)
        return services[0]

    def create_reservation(self, quantity=1):
        service = self.first_service()
        response = self.client.post(
            "/api/reservas",
            json={
                "servicio_id": service["id"],
                "nombre": "Ana Torres",
                "correo": "ana@example.com",
                "cantidad": quantity,
            },
        )
        self.assertEqual(response.status_code, 201)
        return response.get_json()["reserva"], service

    def test_health_and_pwa_files(self):
        health = self.client.get("/api/salud")
        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.get_json()["ok"])
        manifest = self.client.get("/manifest.webmanifest")
        worker = self.client.get("/sw.js")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(worker.status_code, 200)
        manifest.close()
        worker.close()

    def test_main_pages_render(self):
        for path in ("/", "/validador", "/tablero", "/configuracion", "/offline", "/pase/token-demo"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"SmartPass", response.data)

    def test_create_reservation_reduces_capacity(self):
        reservation, service_before = self.create_reservation(quantity=2)
        self.assertEqual(reservation["estado"], "ACTIVO")
        self.assertTrue(reservation["folio"].startswith("SP-"))
        services_after = self.client.get("/api/servicios").get_json()["servicios"]
        updated = next(item for item in services_after if item["id"] == service_before["id"])
        self.assertEqual(updated["disponibles"], service_before["disponibles"] - 2)

    def test_validation_accepts_once_and_rejects_second_use(self):
        reservation, _service = self.create_reservation()
        token = reservation["token"]

        first = self.client.post(f"/api/reservas/{token}/validar")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["reserva"]["estado"], "UTILIZADO")

        second = self.client.post(f"/api/reservas/{token}/validar")
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.get_json()["codigo"], "PASE_UTILIZADO")

    def test_cancel_releases_capacity(self):
        reservation, service_before = self.create_reservation(quantity=2)
        token = reservation["token"]
        cancel = self.client.post(f"/api/reservas/{token}/cancelar")
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(cancel.get_json()["reserva"]["estado"], "CANCELADO")

        services_after = self.client.get("/api/servicios").get_json()["servicios"]
        updated = next(item for item in services_after if item["id"] == service_before["id"])
        self.assertEqual(updated["disponibles"], service_before["disponibles"])

    def test_expired_reservation_is_released_and_rejected(self):
        reservation, service_before = self.create_reservation(quantity=1)
        self.store.reservas.update_one(
            {"token": reservation["token"]},
            {"$set": {"vence_en": utc_now() - timedelta(seconds=1)}},
        )

        lookup = self.client.get(f"/api/reservas/{reservation['token']}")
        self.assertEqual(lookup.status_code, 200)
        self.assertEqual(lookup.get_json()["reserva"]["estado"], "VENCIDO")
        validation = self.client.post(f"/api/reservas/{reservation['token']}/validar")
        self.assertEqual(validation.status_code, 409)

        services_after = self.client.get("/api/servicios").get_json()["servicios"]
        updated = next(item for item in services_after if item["id"] == service_before["id"])
        self.assertEqual(updated["disponibles"], service_before["disponibles"])

    def test_qr_is_generated_as_png(self):
        reservation, _service = self.create_reservation()
        response = self.client.get(f"/api/reservas/{reservation['token']}/qr.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "image/png")
        self.assertTrue(response.data.startswith(b"\x89PNG"))

    def test_statistics_samples_and_reset(self):
        samples = self.client.post("/api/demo/cargar-ejemplos")
        self.assertEqual(samples.status_code, 200)
        stats = self.client.get("/api/estadisticas").get_json()
        self.assertEqual(stats["resumen"]["total"], 6)
        self.assertEqual(stats["resumen"]["activos"], 2)
        self.assertEqual(stats["resumen"]["utilizados"], 2)

        reset = self.client.post("/api/demo/reiniciar")
        self.assertEqual(reset.status_code, 200)
        stats_after = self.client.get("/api/estadisticas").get_json()
        self.assertEqual(stats_after["resumen"]["total"], 0)

    def test_invalid_payload_returns_clear_error(self):
        response = self.client.post(
            "/api/reservas",
            json={"servicio_id": "incorrecto", "nombre": "A", "correo": "mal", "cantidad": 0},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
