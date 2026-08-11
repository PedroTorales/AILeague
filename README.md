# AI League — paquete de handoff

Esto es todo el conocimiento acumulado sobre **AWS AI League, track Dungeon Crawler /
Amazon Bedrock AgentCore**, preparado para arrancar en una **cuenta AWS nueva** con un
agente nuevo. No tiene nada específico de la cuenta anterior (IDs, ARNs, credenciales,
nombres de recursos) — todo lo de acá es conocimiento del juego en sí, reusable en
cualquier cuenta.

**No incluye** instrucciones de automatización de browser/scraping ni scripts para que
un agente ejecute cosas solo contra la UI del juego — eso depende de cada login/cuenta y
no vale la pena traspasarlo. Lo que sí incluye es todo lo necesario para que una persona
(o un agente con acceso a la UI del juego) configure un agente competitivo desde cero,
rápido, sin repetir el descubrimiento que ya se hizo acá.

## Cómo leer esto

Orden sugerido:

1. **`01-game-mechanics.md`** — qué es el juego, cómo se juega, reglas de movimiento que
   no están documentadas en ningún lado oficial.
2. **`02-scoring-formula.md`** — la fórmula de puntaje exacta, verificada contra partidas
   reales.
3. **`03-challenge-catalog.md`** — cada tipo de challenge (c1-c18, puertas, llaves): qué
   pide, cuánto vale, cómo se gradea, qué necesita el agente para resolverlo.
4. **`04-agent-components.md`** — inventario de cada pieza del agente (prompt, memory,
   guardrail, sub-agentes, Lambda tools): qué es, dónde se configura en la UI, cómo se
   cambia.
5. **`05-strategy-and-pitfalls.md`** — qué mueve más el puntaje, errores ya cometidos y
   evitados, bugs del propio agente que costaron caro y cómo se detectaron.
6. **`06-simulator-guide.md`** — cómo usar el simulador offline (`sim/`) para probar
   estrategias de navegación sin gastar partidas reales.

## Qué más hay en esta carpeta

- **`prompt-template/supervisor_prompt.txt`** — el system prompt del agente supervisor,
  ya con las reglas para cada tipo de challenge (puertas/llaves, output largo, JSON
  exacto, cuándo usar cada tool). Punto de partida, no copiar a ciegas — depende de qué
  tools tenga el agente nuevo.
- **`lambdas/`** — código de las Lambda tools (pathfinding, web scraping, ejecución de
  código), testeadas contra mapas reales. Reusables tal cual en una cuenta nueva; ver
  `lambdas/README.md`.
- **`sim/`** — el simulador offline completo (motor del juego + mapas reales de
  competencias pasadas). Corre con Python puro, sin AWS. Ver `06-simulator-guide.md`.

## La conclusión más importante de todo esto

**El cuello de botella del puntaje es la navegación, no los challenges ni el prompt.**
La estrategia por defecto del juego (`swift`, ir derecho al tesoro) ignora todo lo que no
esté en el camino más corto. Medido en 6 mapas reales, una estrategia que se desvía por
lo rentable saca entre 33% y 213% más puntos que la default. Antes de invertir tiempo
afinando prompts o agregando challenges, resolver la navegación — ver
`05-strategy-and-pitfalls.md` y `lambdas/pathfinding_v2.py`.
