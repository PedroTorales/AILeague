# Mecánica del juego

## Qué es

AWS AI League es un programa de competencia gamificada de AWS (sucesor espiritual de AWS
DeepRacer, orientado a IA generativa). Hay **dos tracks distintos** bajo el mismo nombre —
no confundirlos:

| Track | Foco | Formato |
|---|---|---|
| Prompt Sage / Tune Whiz (2025) | Prompt engineering y fine-tuning de LLMs | Evaluación contra referencia |
| **Dungeon Crawler / AgentCore** (este documento) | Construir un agente que resuelve un mapa/dungeon con desafíos | Partida en vivo, leaderboard |

## Cómo se juega

Se construye un agente sobre **Amazon Bedrock AgentCore** configurando:

- **System prompt** del supervisor — cómo razona y decide.
- **Memory** — para recordar el mapa recorrido y responder preguntas de recall.
- **Guardrail** — necesario para el challenge de tipo c1.
- **Sub-agentes** (hasta 5) — ej. un sub-agente de pathfinding.
- **Lambda tools** — código propio que el agente puede invocar (pathfinding, ejecución de
  código, web scraping).
- Opcionalmente, **fine-tuning (RLVR)** de un modelo custom — reduce la penalización de
  tokens en el scoring (ver `02-scoring-formula.md`).

El agente se envía a un **mapa tipo grid** que debe recorrer, encontrando **challenges**
en distintas posiciones y respondiéndolos correctamente para avanzar, mientras junta
monedas/tesoro y preserva vidas. El objetivo es **recolectar todas las monedas y derrotar
challenges mientras se busca el tesoro**. El "campeón" deja de explorar cuando: se acaba
el tiempo, llega a 0 vidas, o llega al tesoro.

### Descalificación

- Usar modelos externos (no-Bedrock) dentro de las tools.
- Hardcodear respuestas en el prompt para "modo kiosco" (kiosk mode).
- Usar los agentes para tareas fuera del alcance de la competencia.

## Formato de mapa

Una matriz de strings. Cada celda es una de: `wall` (no transitable), `normal` /
`start` (transitable sin efecto), `treasure` (objetivo), o un `cN` — cada uno un tipo de
challenge o efecto pasivo (catálogo completo en `03-challenge-catalog.md`).

## Secuencia de eventos de una partida

- `InputPrompt` — turno inicial.
- El agente usa una tool de pathfinding y recibe una lista de movimientos
  (`["down","right",...]`).
- `MoveSpace` — movimiento a una celda `{row, col}`.
- `FoundChallenge` — se encuentra un challenge, con `challengeName`.
- `AskChallenge` — el juego formula la pregunta, con `challengeId` (ej. "c3") y `message`.
- El agente responde.
- `WinChallenge` / `LoseChallenge` (con `damage`, resta vidas si se falla).
- `WinGame` — fin de partida: `points`, `timeElapsed`, `position` final.
- `ScoreSummary` — resumen final con todos los componentes del score.

**El juego no da una segunda vuelta conversacional dentro de un challenge.** Pedir más
información (ej. "compartime el array del mapa") cuenta como respuesta incorrecta y cuesta
una vida. Hay que responder con lo que ya se tiene — estado/recorrido acumulado, memoria de
la partida, o resultado de una tool — nunca devolver una pregunta al juego.

## Reglas de movimiento no documentadas oficialmente

Estas se descubrieron reimplementando el motor del juego y probándolo contra mapas reales
(ver `06-simulator-guide.md`). No están en ninguna documentación oficial de AWS y cada una
cambia cómo se debe diseñar una estrategia de navegación:

1. **Pisar el tesoro TERMINA la partida al instante.** Es destino, nunca corredor. Si el
   tesoro está en un punto de paso natural del mapa (ej. en el centro), un pathfinding
   ingenuo tipo BFS que lo cruce de camino a otro lado termina la partida ahí mismo, con
   el score mínimo. Cualquier router tiene que tratarlo como pared salvo cuando es
   exactamente el destino final del movimiento.
2. **Las casillas se consumen.** Volver a pisar una celda ya visitada no da puntos ni
   causa daño otra vez (ni challenges, ni coins, ni spikes).
3. **Chocar una pared o salirse del grid es game over inmediato**, no un movimiento
   inválido que simplemente se ignora. Un path mal formado no cuesta un turno: cuesta la
   partida entera.
4. **Cada challenge cuesta tiempo real de reloj** (es una ida y vuelta completa al LLM),
   bastante más que un movimiento. En mapas con timer corto esto domina la estrategia: se
   pueden juntar más challenges de los que hay tiempo para responder, y quedarse sin
   reloj antes de llegar al tesoro pierde el bonus de tesoro completo (ver
   `02-scoring-formula.md`), que suele ser el componente más grande del score.

## Formato de competencia (rondas de finale)

En eventos con rondas de finale, el código de las Lambda tools, la configuración de
sub-agentes y el system prompt **no se pueden cambiar entre rondas** — el único campo
editable por ronda es el "Navigation Prompt" (texto libre asociado a la tool/sub-agente de
pathfinding). Los mapas de finale se revelan en vivo y son desconocidos de antemano.

**Implicancia directa:** el agente completo (prompt + tools + memoria + guardrail) tiene
que estar diseñado para ser robusto ante *cualquier* mapa, no optimizado para uno
específico visto de antemano. La única palanca de ajuste en el momento de juego es el
texto del Navigation Prompt.

⚠️ **Ojo con esa palanca**: en la implementación de referencia que usamos, el "Navigation
Prompt" no se interpreta como instrucción libre — la Lambda de pathfinding por defecto
solo mira si el string contiene la palabra "coin" para decidir entre dos estrategias fijas
(`swift` o `get_coins`). No asumir que escribir instrucciones elaboradas ahí cambia el
comportamiento a menos que la Lambda de pathfinding esté escrita para parsearlas de verdad.
