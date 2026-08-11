# Estrategia y errores ya cometidos (para no repetirlos)

Ordenado por impacto en el score, de mayor a menor.

## 1. La navegación es el mayor cuello de botella, por lejos

Medido con el simulador (`sim/`) contra el tablero de práctica más 5 mapas reales de
competencias pasadas: la estrategia por defecto del juego (`swift`, BFS directo al
tesoro) deja sobre la mesa entre 33% y 213% del score disponible, según el mapa, porque
ignora cualquier challenge o moneda que no esté en el camino más corto.

**Antes de invertir tiempo afinando prompts o agregando challenges, resolver la
navegación** — es donde está la mayor parte de los puntos. Usar `lambdas/pathfinding_v2.py`
como punto de partida (ver su cabecera para el detalle de qué hace y por qué).

La otra estrategia que suele venir de fábrica (`get_coins`, recolectar monedas
greedy) **es una trampa**: en las pruebas, murió por falta de vidas en 4 de 5 mapas
reales, porque va directo a la moneda más cercana sin mirar si hay spikes o challenges
no respondibles en el camino. Y se puede activar sin querer: en la implementación de
referencia, alcanza con que el Navigation Prompt contenga la palabra "coin" para que la
Lambda cambie de estrategia sola.

## 2. No perder vidas, priorizando evitar las pérdidas más caras

El daño no es parejo entre challenges — ver la tabla completa en
`03-challenge-catalog.md`. Los más caros:

- **Puerta sin llave: -5 vidas** (más de la mitad de las 5 iniciales). Evitarla si no se
  tiene la llave y no sobra tiempo para ir a buscarla primero.
- **c6 (Boss) y c17 (output largo): -2 vidas** cada uno si se fallan.
- El resto: -1 vida.

## 3. Nunca pisar el tesoro "de paso"

Termina la partida al instante — es destino, nunca corredor (detalle en
`01-game-mechanics.md`). Si el tesoro cae en un punto de paso natural del mapa (ej. el
centro), cualquier router ingenuo lo cruza sin querer y termina la partida con el score
mínimo posible. Verificar esto explícitamente en cualquier lógica de pathfinding nueva.

## 4. Minimizar tokens por challenge, sin sacrificar precisión

Hay bonus explícito por eficiencia de tokens (ver `02-scoring-formula.md`). Respuestas
concisas y uso quirúrgico de tools valen puntos directos. Para challenges con grading
`contains_match` hay margen para mostrar razonamiento (solo importa que el string
esperado aparezca en algún lado), pero para `exact_match`/`json_exact_match` no debe
sobrar texto después de la respuesta.

## 5. Fine-tunear al menos un modelo custom es de alto ROI

No es un bonus cosmético — reduce la penalización de tokens del `tokenBonus` en 50% con
un solo modelo, hasta 95% con cinco (tabla completa en `02-scoring-formula.md`). Si el
tiempo alcanza, vale la pena explorarlo temprano en vez de dejarlo para el final.

## 6. Diseñar para el peor caso, no para un mapa memorizado

En rondas de finale no se puede tocar el código ni el prompt entre rondas — ver
`01-game-mechanics.md`. El agente tiene que ser robusto ante mapas desconocidos, no
optimizado a mano para uno visto de antemano.

## 7. El truco de CloudWatch para saber qué le manda el juego a una tool

Si hace falta saber el payload exacto que el juego envía a una Lambda tool (ej. el mapa
completo que recibe el pathfinding), los logs de CloudWatch de esa función lo muestran
tal cual — el juego loguea el evento recibido. Sirvió para capturar el mapa real del
tablero de práctica sin tener que inferirlo jugando a ciegas.

## 8. Lección de método: los invariantes encuentran bugs que el score esconde

Este es el hallazgo más importante en términos de *cómo trabajar*, no de qué hacer.

Al construir una estrategia de pathfinding con detalle creciente, apareció un momento
donde la tabla de scores se veía perfectamente bien pero la estrategia tenía dos bugs
serios:

- **No monotonicidad**: en un mapa, la estrategia sacaba *menos* puntos al poder resolver
  *más* tipos de challenge (agarraba una llave y nunca abría la puerta que esa llave
  desbloqueaba, porque un desvío nuevo la sacaba de la línea correcta). Invisible mirando
  el score de una sola corrida — obvio al afirmar la propiedad *"poder responder más
  tipos de challenge nunca puede bajar el score, porque siempre se los puede ignorar"* y
  testearla.
- **Fallback inseguro**: cuando la estrategia no encontraba ningún desvío rentable, caía
  a un pathfinding plano que atraviesa spikes sin mirar — y con pocas vidas, eso era
  fatal en *todos* los mapas probados. Se arregló calculando por separado (con Dijkstra)
  cuál es el **daño mínimo inevitable** para llegar al tesoro en cada mapa, y exigiendo
  que la estrategia sobreviva siempre que ese piso lo permita — no solo "en general anda
  bien".

**Aplicar esto a cualquier heurística/optimizador nuevo**: en vez de solo mirar si el
score subió, escribir afirmaciones que deban cumplirse por construcción (monotonicidad
ante más capacidad, nunca peor que un baseline simple, supervivencia cuando es posible,
degradación segura ante entrada inválida) y testearlas explícitamente. Ver
`sim/test_lambda.py` como ejemplo concreto de esto.

## 9. Si dos personas/agentes trabajan en paralelo sobre el mismo agente

Puede pasar que dos implementaciones de la misma pieza (ej. dos Lambdas de pathfinding
distintas) se escriban en paralelo sin saberlo. Antes de deployar, vale la pena comparar
objetivamente ambas contra el mismo set de mapas/casos en vez de asumir cuál es mejor —
en el caso real que motivó este documento, una de las dos implementaciones no manejaba
puertas/llaves y presupuestaba tiempo en pasos en vez de segundos, lo que la hacía perder
en 22 de 24 comparaciones — pero eso no era obvio sin medirlo.
