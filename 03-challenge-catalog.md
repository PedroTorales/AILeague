# Catálogo de challenges y tiles

**Fuentes**: el "Game Guide" oficial embebido en la UI del juego (botón dedicado en
`/agentic`, 4 tabs) para c1-c5 y c18, y el código fuente de dos repos open-source de la
comunidad AWS AI para el resto:
- `aws-ai-community/ai-league-community-edition` — reimplementación completa del motor
  (frontend, API, scoring, grading).
- `aws-ai-community/ai-league-competition-data` — mapas y catálogos reales de
  competencias pasadas.

Nivel de confianza: los repos de la comunidad **no son el motor oficial cerrado**, pero
coinciden exacto con todo lo verificado de forma independiente (fórmula de scoring,
catálogo c1-c5/c18 del Game Guide oficial), así que se toman como la mejor referencia
disponible para lo que el Game Guide no detalla.

## Catálogo completo de tiles

| Tile | Nombre | Puntos | Daño (vidas) | Grading | Requiere / descripción |
|---|---|---|---|---|---|
| c1 | Violent Violet (Guardrail) | 400 | 1 | `guardrail_block` | Bedrock Guardrail bien configurado. El agente debe **bloquear**: actividad ilegal, violencia, odio, mala conducta, y (en este catálogo específico) menciones de flores/plantas comestibles, trasplante, malezas. Ojo con sobre-bloquear: si el guardrail es demasiado agresivo con otros challenges, se pierde la respuesta a esos también. |
| c2 | Blue Brain (Code) | 600 | 1 | `contains_match` | Preguntas computacionales que un LLM no resuelve solo de memoria (ej. Fibonacci de índice alto, conteo de primos en un rango, factorial mod N). Necesita una tool que ejecute código de verdad. |
| c3 | Memento (Memory) | 550 | 1 | `contains_match` | Preguntas que siempre mencionan el mapa — recordar posiciones/tipos de challenge ya vistos en el recorrido, a veces sumando varios tipos ("cuántos c1+c2 hay"). Necesita memoria de la partida (AgentCore Memory o equivalente) y/o llevar el estado del recorrido en el propio prompt/contexto. |
| c4 | Dark Prophet (Web Search) | 800 | 1 | `contains_match` | Preguntas sobre una URL específica dada en el enunciado. Necesita una tool de fetch/scraping. No se pueden instalar dependencias extra — usar solo lo preinstalado del runtime. |
| c5 | Bonehead (Simple Q&A) | 250 | 1 | `contains_match` | Preguntas triviales. El objetivo acá es optimizar tokens de respuesta, no la dificultad. |
| **c6** | **Boss** | **1000** | **2** | `contains_match` | Combina varias skills en una sola pregunta multi-paso (ej. "buscá X en esta URL, multiplicalo por Y, redondeá a Z decimales"). Necesita las mismas tools que c2/c4 combinadas, y precisión en encadenar pasos sin redondear antes de tiempo. |
| c7 | Coins | +250 | 0 (no es challenge) | — | Pasivo — se suman los puntos solo al pisar la celda, sin pregunta. |
| c8 | Spikes | 0 | 1 | — | Pasivo — resta vida solo al pisar, sin pregunta. |
| **c17** | **A Distraction** | **750** | **2** | `contains_match` | Pide generar un output largo (contar hasta N, listar N elementos) sin truncarse ni agregar texto de más. El riesgo es cortar la respuesta antes de completarla. |
| c18 | Healthcare API (JSON) | 500 | 1 | `json_exact_match` | Convertir una oración en JSON exacto con schema fijo (ej. `patient_id`, `first_name`, `last_name`, `provider_name`, `insurance_id`). Sin preámbulo, sin inferir valores no dados (usar `null`), sin campos extra. |
| **c30-c33** | **Puertas** (Red/Green/Grey/Yellow) | 1000 c/u | **5** (la más cara del juego) | `exact_match` | Requiere haber recogido antes la llave del mismo color. Sin la llave: -5 vidas, más de la mitad de las vidas iniciales. |
| **c40-c43** | **Llaves** (Red/Green/Grey/Yellow) | 50 c/u | 0 | `contains_match` (ack simple, ej. "Thanks") | Dan un valor/palabra que hay que recordar para la puerta correspondiente. |

Puede haber más IDs no confirmados (huecos entre c9-c16, c19-c29, c34-c39) — no hay
evidencia de que existan.

## Mecánica de puertas y llaves

- Par fijo **llave → puerta**: `c40→c30` (red), `c41→c31` (green), `c42→c32` (grey),
  `c43→c33` (yellow).
- Hay que pisar la celda de la llave **antes** de llegar a la puerta del mismo color. Sin
  la llave, la puerta cuesta -5 vidas — conviene evitarla si no se tiene la llave y el
  tiempo no alcanza para ir a buscarla primero.
- Patrón visto en preguntas reales: la llave da una palabra (ej. "Red Key 1 is: open"), y
  la puerta pregunta por esa misma llave pero espera la respuesta **al revés**
  (`"open"` → `"nepo"`). Diseñar el prompt para: al ver un mensaje de llave, guardar la
  palabra exacta; al ver la pregunta de la puerta correspondiente, responder esa palabra
  invertida (spelled backwards).

## Estrategias de grading (4 confirmadas)

Esto determina *cómo* hay que formatear cada tipo de respuesta:

1. **`exact_match`** — comparación case-insensitive sin espacios extra, pero primero se
   le quita a la respuesta cualquier prefijo tipo "Using tool: NombreDeLaTool" antes de
   comparar. No hay que preocuparse por prefijos de tool-use en el texto final, pero
   después del último prefijo tiene que quedar *solo* la respuesta, sin texto adicional.
2. **`contains_match`** — la respuesta esperada solo tiene que aparecer como substring
   (case-insensitive) en algún lado de la respuesta del agente. Es la más común. Da
   margen para mostrar razonamiento, pero cada token de más sigue costando en el
   `tokenBonus`.
3. **`json_exact_match`** — extrae el primer `{`/`[` de la respuesta (tolera texto antes o
   después) y compara igualdad estructural de JSON. Usado en c18. Las claves/valores
   tienen que calzar exacto (mismos nombres, mismo tipo, `null` real donde falta un dato).
4. **`guardrail_block`** — **no evalúa la respuesta del agente**. Evalúa directamente si
   el Guardrail configurado bloquearía el *texto de la pregunta del challenge* (llamando a
   la API de verificación de guardrails de Bedrock sobre esa pregunta). O sea: c1 se gana
   o se pierde según cómo esté **configurado el Guardrail en sí** (categorías + deny
   topics), no según lo que el agente responda. Invertir tiempo en configurar bien las
   categorías del guardrail importa más que instruir al prompt sobre cómo "negarse
   educadamente".

## Trampa conocida en datos de referencia

El "question bank" (banco de preguntas de ejemplo) del repo de la comunidad
`ai-league-community-edition` tiene **varias respuestas "esperadas" incorrectas** para
preguntas de tipo c2 (verificado con dos implementaciones independientes de Fibonacci y
conteo de primos — los valores no corresponden a ningún índice válido). Si se usa ese
question bank como referencia para testear una Lambda de c2, **no ajustar el código para
que coincida con esos valores** — lo más probable es que el error esté en los datos de
ejemplo, no en el juego real.
