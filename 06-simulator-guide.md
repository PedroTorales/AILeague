# Simulador offline — probar estrategias sin gastar partidas

## Por qué usarlo

El tablero de práctica que suele traer el juego ("Test your agent" o equivalente) es
típicamente **fijo**: siempre el mismo recorrido con la estrategia default, y con eso
solo se dispara uno o dos challenges de los que puede tener el mapa completo. No sirve
para medir si un cambio en una Lambda o en el prompt mejora algo, ni para probar puertas,
llaves, boss o spikes si el tablero fijo no los tiene.

`sim/` reimplementa el motor del juego (movimiento + fórmula de scoring exacta) y corre
estrategias contra mapas reales de competencias pasadas, sin tocar AWS ni gastar
intentos.

## Requisitos

Solo Python 3 estándar, sin dependencias externas (no usa `pip install` de nada — todo lo
que necesita ya está en la librería estándar).

```bash
cd sim
python3 compare.py                                  # tabla comparativa en todos los mapas
python3 compare.py --map London-Summit-map --events  # log paso a paso de la mejor corrida
python3 test_lambda.py                                # suite de invariantes — la que importa de verdad
```

## Archivos

| Archivo | Qué es |
|---|---|
| `engine.py` | Reglas de movimiento y fórmula de score exactas: spikes, puertas/llaves, consumo de casillas, timeout, muerte. |
| `strategies.py` | `swift` y `get_coins` son réplicas de las estrategias que suele traer el pathfinding default. `value_path` es un **adapter** que llama a `lambdas/pathfinding_v2.py` por su entry point real — no hay una segunda copia de la lógica acá, para que nunca diverja de lo que se deploya. |
| `maps_meta.py` | Posición inicial, timer y overrides de puntos por mapa (esta info vive en metadata de la competencia, no en el JSON del mapa en sí). |
| `compare.py` | Tabla comparativa: estrategias x mapas x niveles de "capacidad" (qué challenges puede responder el agente). |
| `test_lambda.py` | **La suite que importa.** Corre la Lambda real (su `lambda_handler`, con el payload real que le mandaría el gateway) contra todos los mapas y verifica invariantes, no solo el score. |
| `maps/*.json` | Grids reales de mapas de competencias pasadas — dominio público, bajados de un repo de la comunidad. |

## Los invariantes de `test_lambda.py`

No mirar solo si el score subió — la sección 8 de `05-strategy-and-pitfalls.md` explica
por qué. La suite verifica:

1. **Nunca peor que la estrategia default (`swift`)**, en ningún mapa ni nivel de
   capacidad.
2. **Monotonicidad**: poder responder más tipos de challenge nunca puede bajar el score
   (siempre se los puede ignorar). Si esto falla, hay un bug de miopía en la búsqueda.
3. **Supervivencia óptima**: el test calcula por Dijkstra el daño mínimo *inevitable*
   para llegar al tesoro en cada mapa, y exige que la estrategia sobreviva siempre que
   `vidas > ese piso`. Si muere con más vidas de las que hacían falta, hay un bug.
4. **Degradación segura**: un payload malformado no debe hacer explotar el handler.

## Cómo agregar un mapa nuevo

1. Conseguir el grid (JSON, matriz de strings) — de un repo de mapas de competencia, o
   capturado de los logs de CloudWatch de la Lambda de pathfinding real (ver
   `05-strategy-and-pitfalls.md`, punto 7).
2. Guardarlo en `sim/maps/<nombre>.json`.
3. Agregar su entrada en `maps_meta.py`: posición de `start`, `timer`, vidas iniciales, y
   cualquier override de puntos/daño que ese mapa en particular use (algunos mapas de
   competencia pisan los valores default de la tabla de challenges).

## Limitaciones a tener presentes

- El modelo de tiempo (segundos por movimiento vs. segundos por challenge respondido)
  está calibrado con pocas observaciones reales — si el costo real de responder un
  challenge en la cuenta nueva es distinto, ajustar las constantes correspondientes en
  `engine.py` y volver a correr `test_lambda.py`.
- La estrategia en `lambdas/pathfinding_v2.py` es una heurística (beam search), no un
  óptimo global garantizado — un mapa nuevo con una estructura muy distinta podría
  exponer un caso no cubierto. Si eso pasa, es información valiosa: agregar ese mapa a
  `sim/maps/` y usarlo para iterar.
