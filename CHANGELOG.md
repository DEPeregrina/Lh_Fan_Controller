# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.0.0/).
Este proyecto usa [versionado semántico](https://semver.org/lang/es/).

## [3.6.1] - Primer lanzamiento

Primera versión pública de LH Fan Controller, dentro del ecosistema
[Lukihay Electronics](https://lukihay.com).

### Añadido

- Control de ventilador vía NBFC-Linux (socket con fallback a CLI), sin
  procesos de sondeo continuos y sin `sudo NOPASSWD` en la aplicación.
- Detección y control independiente de múltiples ventiladores.
- Perfiles progresivos Eco, Normal y Rendimiento, con protección térmica y
  notificaciones configurables.
- Detección del equipo por huella DMI y selección asistida de perfiles NBFC,
  con prueba obligatoria en modo de solo lectura antes de habilitar escritura.
- Generación y validación conservadora de perfiles (`lh-fan-profile`), sin
  descubrimiento automático de direcciones EC.
- Gestión de perfiles propios desde la interfaz, sin necesidad de terminal.
- Asistente de primer arranque: diagnóstico, arranque automático, preferencias.
- Panel lateral de monitor del sistema (CPU, RAM, GPU) con historial en vivo.
- Menú de configuración completo (General, Arranque y sistema, Interfaz,
  Hardware).
- Pantalla de inicio animada con estado de carga.
- Interfaz HUD propia, con feedback en vivo del slider manual.
- Suite de pruebas automatizada (42 tests) e integración continua en GitHub
  Actions, que compila y publica el paquete `.deb` con su `SHA256SUMS`.
- Plantillas de Issues, `SECURITY.md` y correo de soporte dedicado.
