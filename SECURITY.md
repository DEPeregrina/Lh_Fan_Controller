# Política de seguridad

## Alcance

LH Fan Controller se comunica con hardware de bajo nivel a través de
NBFC-Linux (registros EC) y solicita privilegios elevados mediante `pkexec`
para probar y activar perfiles. Un fallo aquí puede tener consecuencias reales
sobre el hardware del usuario, no solo sobre datos o disponibilidad.

Se consideran problemas de seguridad, entre otros:

- Cualquier forma de escribir en el EC sin pasar por la confirmación de modo
  de solo lectura y la confirmación humana descritas en el README.
- Escalada de privilegios más allá de lo que `pkexec` autoriza explícitamente.
- Un perfil que se active o modifique sin que el usuario lo haya seleccionado.
- Filtrado o registro accidental de credenciales.

## Cómo reportarlo

**No abras un Issue público.** Escribe directamente a:

**lukihayproductions@gmail.com**

Incluye, si es posible:

- Versión de LH Fan Controller y de NBFC-Linux.
- Modelo de portátil y salida de `nbfc config --recommend`.
- Pasos para reproducir el problema.
- Impacto que crees que tiene (qué se podría llegar a escribir o ejecutar).

## Qué esperar

Este es un proyecto pequeño de [Lukihay Electronics](https://lukihay.com)
mantenido por una persona, así que los tiempos de respuesta no son los de una
empresa con equipo de seguridad dedicado. Aun así, los reportes de seguridad
se priorizan sobre cualquier otro trabajo en curso, y se te avisará cuando el
problema esté solucionado antes de hacer pública ninguna referencia a él.

## Fuera de alcance

Preguntas generales de uso, perfiles NBFC de modelos concretos, o fallos que
no impliquen un riesgo de seguridad van en
[Issues normales](../../issues) o en el correo de soporte habitual, no aquí.
