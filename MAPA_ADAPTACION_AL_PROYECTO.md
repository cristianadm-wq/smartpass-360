# Mapa de adaptación al proyecto del equipo

Esta plantilla no debe reemplazar el proyecto existente. Sirve para reconocer qué piezas deberán agregar.

## 1. Cambia el recurso

| Ejemplo SmartPass | Proyecto del equipo |
|---|---|
| Experiencia | Producto, asiento, cita, mesa, habitación, equipo, préstamo |
| Cupo total | Existencias, asientos, horarios o disponibilidad |
| Reservación | Pedido, cita, apartado o inscripción |
| Pase | Ticket, comprobante, turno o ficha |
| Validación | Entrega, acceso, atención, préstamo o check-in |

## 2. Conserva cuatro operaciones

1. Crear la operación.
2. Consultar por token o folio.
3. Validar y cambiar el estado una sola vez.
4. Resumir datos para el tablero.

Los nombres de ruta pueden cambiar. Lo importante es la función.

## 3. Ajusta los campos

Campos que normalmente pueden conservarse:

- `folio`
- `token`
- `estado`
- `creado_en`
- `vence_en`
- `utilizado_en`
- `actualizado_en`

Campos que deben adaptarse:

- `servicio_id`
- `servicio_nombre`
- `cantidad`
- Datos visibles del usuario.
- Regla de disponibilidad.

## 4. Adapta la regla atómica

En el ejemplo, el servicio solo se actualiza si `disponibles` es suficiente. Cada proyecto deberá decidir su condición:

- Tienda: existencias mayores o iguales a la cantidad.
- Cine: asiento todavía disponible.
- Clínica: horario sin otra cita.
- Hotel: fechas sin cruce.
- Restaurante: mesa disponible en fecha y hora.
- Curso: cupo restante mayor que cero.

## 5. Cambia el tablero

Conserva totales por estado y agrega un indicador propio:

- Producto más vendido.
- Horario más solicitado.
- Servicio más reservado.
- Asistencia por día.
- Porcentaje de reservaciones concluidas.

## 6. No copies estas partes sin comprenderlas

- Nombre SmartPass.
- Servicios de IA, web, VR y QR.
- Colores y textos.
- Tiempo de cinco minutos.
- Cantidad máxima de seis.

Cada equipo debe justificar sus propios valores.

