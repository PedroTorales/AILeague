# Lambda tools

Código listo para pegar en el Code Editor de cada Lambda tool (ver
`../04-agent-components.md` para el flujo de deploy). Las tres son genéricas — sin nada
hardcodeado de una cuenta o mapa específico.

## `pathfinding_v2.py`

**El cambio de mayor impacto en el score.** Reemplaza la estrategia default de "ir
derecho al tesoro" por una que se desvía a juntar challenges/monedas rentables, esquiva
daño evitable, y respeta la mecánica de puertas/llaves. Ver la cabecera del archivo para
el detalle completo de qué hace y qué reglas del juego tiene en cuenta.

Testeado con `../sim/test_lambda.py`: nunca peor que ir directo al tesoro, nunca muere
si sobrevivir es posible, más capacidad de responder challenges nunca baja el score.

**Cómo probarlo antes de deployar**: `cd ../sim && python3 test_lambda.py`.

## `web_scraper_v2.py`

Para el challenge c4 (Dark Prophet). Fetch de una URL + extracción de texto legible, solo
con librería estándar (sin dependencias externas, porque el juego no permite instalar
nada extra en las tools). Tiene un límite generoso de caracteres devueltos — si se
recorta demasiado corto, se puede perder la respuesta porque suele estar después de todo
el header/nav de la página, no al principio.

## `code_interpreter.py`

Para el challenge c2 (Blue Brain). Ejecuta el código Python que el agente le pasa y
devuelve lo que imprime. Simple y confiable — no depende de ningún servicio externo de
sandboxing, corre el código directo en el runtime de la Lambda.

## Notas comunes

- Todas escritas en **ASCII puro a propósito** — em-dashes y comillas tipográficas
  rompieron el flujo de deploy visto en la cuenta anterior.
- El handler de cada una es `lambda_handler(event, context)`, el nombre de archivo
  esperado suele ser `lambda_function.py` (renombrar al pegar en el Code Editor).
- Ninguna asume el nombre de la función Lambda ni ningún ID de recurso — son portables
  tal cual a una cuenta nueva.
