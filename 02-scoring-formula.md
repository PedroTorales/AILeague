# Fórmula de scoring

Confirmada exacta contra el `ScoreSummary` de partidas reales y contra el código fuente de
un motor de referencia open-source (ver `03-challenge-catalog.md` para las fuentes).

```
finalScore = qaScore + lifeBonusScore + givenTokenBonus + treasureBonus

qaScore          = challengePoints + coinPoints
lifeBonusScore   = livesRemaining × 250            # arrancás con 5 vidas
treasureBonus    = 1000 si llegaste al tesoro, si no 0
givenTokenBonus  = clamp(1000 - (totalTokens / challengesVisited) × (1 - customModelReduction), 0, 1000)
```

## Detalle de cada componente

- **`treasureBonus`**: +1000 flat por llegar al tesoro. **Todo o nada** — no hay puntos
  parciales por acercarse. Algunos mapas de competencia lo suben a valores mucho más
  altos (se vio 5000 en un mapa con timer muy corto), como forma de premiar la velocidad.
- **`lifeBonusScore`**: 250 por cada vida restante al terminar la partida (se arranca con
  5). Perder una vida no solo cuesta 250 puntos directos — también reduce el margen para
  seguir arriesgando en el resto de la partida.
- **`givenTokenBonus`**: premia eficiencia. Empieza en 1000 y se le resta el promedio de
  tokens usados por challenge respondido (`totalTokens / challengesVisited`), con piso 0.
  Ser conciso en las respuestas importa — cada token de más en la salida del agente cuesta
  puntos, incluso si la respuesta es correcta.
- **`qaScore`**: la suma de los puntos fijos de cada challenge acertado (ver catálogo) más
  los puntos de monedas (`c7`) recolectadas.

  ⚠️ **Ojo con el nombre en la UI**: el campo que la interfaz muestra como "Coins earned"
  en el resumen de partida **no son monedas físicas** — es literalmente `qaScore`
  (challenge points + coin points combinados). Se confirmó con dos partidas reales donde,
  sin ninguna moneda física recolectada, "Coins earned" fue exactamente igual a los puntos
  del único challenge ganado. No confundir con `c7` (coins) del mapa.

## Reducción por modelo custom (fine-tuning)

Fine-tunear un modelo (RLVR) y usarlo en el agente **no da un bonus flat** — reduce la
penalización de tokens dentro de `givenTokenBonus`:

| Modelos custom en uso | Reducción de la penalización de tokens |
|---|---|
| 0 | 0% |
| 1 | 50% |
| 2 | 70% |
| 3 | 85% |
| 4 | 92% |
| 5+ | 95% |

Ejemplo: con 304 tokens promedio por challenge y 0 modelos custom, `tokenBonus = 1000 -
304 = 696`. Con 1 modelo custom, la penalización se reduce a la mitad: `tokenBonus = 1000
- 152 = 848`. **Fine-tunear aunque sea un solo modelo es de alto ROI** — no es un extra
cosmético.

## Verificación real

Ejemplo de un `ScoreSummary` real, con la reconstrucción exacta:

```json
{
  "livesRemaining": 4,
  "lifeBonus": 1000,
  "tokensUsed": 607,
  "challengesAttempted": 2,
  "avgTokensPerChallenge": 304,
  "tokenBonus": 696,
  "treasureBonus": 1000,
  "totalScore": 2696
}
```

`lifeBonus (4×250=1000) + tokenBonus (696) + treasureBonus (1000) = 2696 = totalScore` ✅

## Cosas confirmadas pero con matices a chequear en la cuenta nueva

- **Los puntos/daño por tipo de tile son *default*, no fijos.** Los datos reales de
  competencias pasadas muestran mapas que pisan estos valores (ej. un tile que
  normalmente vale 750 puntos apareció valiendo 50 en un mapa de finale con timer muy
  corto). No memorizar los valores del catálogo como si fueran universales — confirmar
  contra cada mapa nuevo si es posible.
- El grading interno exacto (ver `03-challenge-catalog.md`) viene de un motor de
  referencia **no oficial**, reimplementado por la comunidad. Coincide con todo lo
  verificable de forma independiente, pero la plataforma cerrada real podría ser distinta
  en detalles finos.
