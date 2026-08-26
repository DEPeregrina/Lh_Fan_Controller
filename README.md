# LH Fan Controller 3

Controlador de uno o varios ventiladores para Linux basado en
[NBFC-Linux](https://github.com/nbfc-linux/nbfc-linux). Está pensado para
equipos cuyo firmware no ofrece control directo al usuario y para crear una
variante calibrada a partir de un perfil NBFC cuya lectura ya se haya validado.

## Seguridad

Un perfil incorrecto puede escribir en registros EC relacionados con otros
componentes. El generador incluido **no descubre ni prueba direcciones de
escritura automáticamente**. Solo clona un perfil base conocido y permite
cambiar metadatos, temperatura crítica y escala máxima de cada ventilador.

Antes de activar escritura:

1. Ejecuta NBFC con el perfil candidato en modo de solo lectura.
2. Comprueba que las velocidades reportadas siguen los cambios físicos.
3. Valida el JSON con `lh-fan-profile validate PERFIL.json`.
4. Solo entonces reinicia NBFC en modo de escritura y prueba valores altos.

Un reinicio suele restablecer el EC, pero no debe considerarse una garantía.

¿Encontraste un problema de seguridad (por ejemplo relacionado con la
escritura en el EC o con la autorización vía `pkexec`)? Repórtalo en privado
a **lukihayproductions@gmail.com** en lugar de abrir un Issue público, para
dar tiempo a publicar una corrección antes de que el detalle sea visible.

## Características

- Protocolo JSON directo sobre `/var/run/nbfc_service.socket`.
- Sin procesos de sondeo continuos y sin `sudo NOPASSWD` en la aplicación.
- Fallback a la CLI de NBFC para instalaciones antiguas.
- Detección y control independiente de múltiples ventiladores.
- Estado automático, manual, solo lectura y crítico por ventilador.
- Protección térmica y notificaciones.
- Generación y validación conservadora de perfiles.
- Detección inicial del equipo y selección asistida de perfiles NBFC.
- Perfiles progresivos Eco, Normal y Rendimiento.
- Panel lateral animado de CPU, RAM y GPU con historial en tiempo real.
- Menú de configuración para seguridad térmica, arranque, interfaz y hardware.
- Pantalla de inicio flotante con estado de carga y animación HUD.
- Interfaz industrial grafito con medidores instrumentales y slider graduado.
- Sondeo y órdenes fuera del hilo gráfico, con orden de escritura garantizado.

Muchos portátiles finos tienen un ventilador. Equipos gaming y estaciones
móviles suelen exponer dos o más; el selector aparece automáticamente cuando
NBFC devuelve varios.

## Privacidad

LH Fan Controller no envía telemetría ni datos de uso a ningún servidor. Toda
la lectura de sensores y perfiles ocurre localmente, entre la aplicación,
NBFC-Linux y el propio equipo.

## Perfiles de ventilación

Los perfiles actúan sobre todos los ventiladores detectados y ajustan la
velocidad mediante interpolación, en pasos de 5% para evitar cambios constantes:

- **Eco:** 20% a baja temperatura, progresando hasta 100% a unos 82 °C.
- **Normal:** equilibrio general, alcanzando 100% a unos 80 °C.
- **Rendimiento:** empieza con más ventilación y alcanza 100% a unos 70 °C.

No modifican frecuencia, potencia ni límites del procesador. Si NBFC entra en
modo crítico o se alcanza el umbral de seguridad, se fuerza 100%. Al salir de la
aplicación, todos los ventiladores vuelven al modo AUTO de NBFC.

## Monitor del sistema

La pestaña `▸` despliega un panel HUD lateral con 60 muestras de historial:

- **CPU:** utilización y temperatura máxima de los sensores del procesador.
- **RAM:** porcentaje y memoria usada/total.
- **GPU:** utilización y temperatura cuando el controlador las expone.

El panel consulta `/proc` y `sysfs` sin dependencias adicionales; para NVIDIA
usa `nvidia-smi` como fallback. Algunos controladores Intel no publican un
contador de uso accesible, en cuyo caso se identifica la GPU y se muestra
`USO N/D`. La recogida se detiene completamente al cerrar el panel.

## Configuración

El botón `⚙` abre un menú con ajustes de temperatura, notificaciones,
frecuencia de lectura, perfil de ventilación al iniciar, bandeja del sistema,
inicio automático XDG, ventana siempre visible y monitor lateral. La sección
Hardware muestra el equipo y permite volver a detectar o cambiar el perfil
NBFC mediante la prueba segura en modo de solo lectura.
La pantalla de inicio puede desactivarse desde la sección Interfaz.

## Requisitos

- Python 3.10+
- PyQt6 6.6+
- NBFC-Linux instalado, con servicio iniciado y un perfil compatible

## Ejecución e instalación

En el primer inicio, la aplicación muestra el perfil NBFC activo y las
recomendaciones calculadas por el propio NBFC-Linux. Un cambio de perfil se
prueba primero en modo de solo lectura y requiere una confirmación explícita
antes de habilitar escritura. El botón `⚙` permite repetir la detección.

Desde el código fuente:

```bash
python3 run.py
```

Instalación de usuario, sin `sudo`:

```bash
./scripts/install.sh
```

Actualizar desde esta misma copia:

```bash
./scripts/update-local.sh
```

Desinstalar la aplicación de usuario:

```bash
./scripts/uninstall.sh
```

Los scripts no instalan ni modifican NBFC-Linux. La administración del servicio
y la aplicación de un perfil siguen siendo operaciones explícitas del sistema.

### Paquete `.deb` autónomo

La versión distribuible incluye Python, PyQt6 y el resto del código de la
interfaz. NBFC-Linux se mantiene como dependencia externa porque instala el
servicio que accede al controlador embebido del portátil.

La compilación actual está dirigida a Ubuntu 24.04 y Linux Mint 22 en equipos
`amd64`. Descarga el paquete NBFC-Linux apropiado desde su proyecto oficial e
instala ambos archivos en una sola operación:

```bash
sudo apt install ./linux-mint-22-nbfc-linux_0.5.3_amd64.deb \
  ./lh-fan-controller_3.6.1_amd64.deb
```

Para generar el paquete desde el código fuente:

```bash
./scripts/build-deb.sh
```

El resultado se guarda en `dist/`. El paquete no activa ni cambia perfiles
NBFC automáticamente; el asistente realiza primero una prueba de solo lectura.

Cada build en GitHub Actions ejecuta la suite de pruebas y publica el `.deb`
junto a su `SHA256SUMS` como artefacto descargable.

## Diagnóstico y perfiles

Diagnóstico sin escribir en el EC:

```bash
lh-fan-profile diagnose
```

Validar un perfil:

```bash
lh-fan-profile validate perfil.json
```

Derivar una calibración desde un perfil cuya lectura ya funciona:

```bash
lh-fan-profile clone base.json nuevo.json \
  --model "Fabricante Modelo" \
  --author "Nombre" \
  --critical 90 \
  --critical-offset 10 \
  --max-speed 100
```

Repite `--max-speed` una vez por cada ventilador del perfil base.

## Estructura

```text
fan_widget/
├── nbfc_client.py       protocolo socket + fallback CLI
├── profile_tools.py     validación, huella DMI y calibración segura
├── profile_cli.py       comando lh-fan-profile
├── workers.py           sondeo y cola de órdenes
├── config.py            configuración persistente
└── widgets/             interfaz y selector multiventilador
```

## Pruebas

Las pruebas simulan el socket y nunca escriben en el EC:

```bash
python3 -m unittest discover -s tests -v
```

## Soporte y contacto

- **Fallos y peticiones:** abre un [Issue en GitHub](../../issues) con tu
  modelo de portátil, la salida de `nbfc config --recommend` y, si es
  posible, los logs de la aplicación.
- **Correo:** lukihayproductions@gmail.com
- **Fallos de seguridad:** repórtalos solo por correo (ver sección
  [Seguridad](#seguridad)), nunca en un Issue público.

LH Fan Controller es un proyecto de **Lukihay Electronics**, dentro del
ecosistema Lukihay.

## Licencia

LH Fan Controller se distribuye bajo la licencia
[GNU GPL versión 3 o posterior](LICENSE).
