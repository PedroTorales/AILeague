# Inventario de componentes del agente

El agente se configura desde la web del juego (`/agentic`, "Taller agéntico" o
equivalente): un editor visual con nodos AGENTE / SUB-AGENTE / MEMORIA / GUARDRAIL /
LAMBDA sobre Amazon Bedrock AgentCore. **No se edita como código local** — esa UI es la
que dispara el build/deploy real del agente en la cuenta AWS. Esta página tiene un botón
"Game Guide" con la documentación oficial del juego — leerlo primero en la cuenta nueva,
puede haber cambiado.

Cada fila de abajo es un componente configurable: qué es, dónde se toca, y qué archivo de
este paquete usar como punto de partida.

## 1. Supervisor (agente principal)

**Qué es**: el nodo raíz del diagrama de agentes. Tiene nombre, modelo (ej. Nova 2 Lite),
system prompt, y hasta qué tools/sub-agentes/memory/guardrail tiene asociados.

**Dónde se edita**: click en el nodo del supervisor en el diagrama → "Edit Agent" →
modal con nombre, modelo, system prompt, y dropdowns de Memory Tool / Guardrail Tool /
Lambda Tools.

**Cómo se cambia**: editar el texto del system prompt en el modal y "Save Changes". El
diagrama del editor suele estar dibujado en un `<canvas>` sin texto DOM real — si se
automatiza con browser, el nodo hay que ubicarlo por coordenadas, no por selector de
texto.

**Punto de partida en este paquete**: `prompt-template/supervisor_prompt.txt`. Tiene
reglas ya escritas para: no pedir datos externos dentro de un challenge, puertas/llaves,
challenges multi-step (boss), output largo, JSON exacto, y cuándo delegar a cada tool.
**No copiar a ciegas** — las secciones de tools (`code-interpreter`, `web-scraper`,
`pathfinding_specialist`) asumen que esos nombres de tool/sub-agente existen; ajustar los
nombres o quitar secciones según lo que tenga el agente nuevo.

## 2. Memory

**Qué es**: memoria de AgentCore que persiste contexto entre turnos de la misma partida.
Resuelve los challenges de tipo c3 (Memento), que piden recordar el mapa recorrido.

**Dónde se edita**: se crea como un nodo MEMORIA independiente en el editor, con nombre y
descripción, y se asocia al supervisor desde el dropdown "Memory Tool" en su modal (máximo
1 memory tool por agente).

**Cómo se cambia**: no hay "código" que editar — es un recurso gestionado. Si hace falta
más contexto disponible, la palanca es el system prompt: instruir explícitamente a usar la
memoria de la conversación para preguntas de conteo/recall en vez de pedir datos externos.

## 3. Guardrail

**Qué es**: Bedrock Guardrail. Resuelve c1 (Violent Violet). El grading de c1 evalúa el
Guardrail contra el **texto de la pregunta**, no contra la respuesta del agente — ver
`03-challenge-catalog.md`, sección de grading.

**Dónde se edita**: nodo GUARDRAIL en el editor, con un wizard de creación: content
filters (categorías VIOLENCE / HATE / SEXUAL / MISCONDUCT / INSULTS, cada una con
strength) y "denied topics" custom (nombre + definición + ejemplos).

**Cómo se cambia**: reabrir el wizard del guardrail y ajustar categorías/topics. Para
verificar que funciona sin gastar una partida real: la API de Bedrock tiene una operación
de verificación de guardrails que se le puede pasar el texto de una pregunta candidata
directamente (requiere permisos de escritura/invocación en esa cuenta).

**Recomendación de diseño**: los "denied topics" custom son los que cubren temas que
parecen benignos pero el juego marca como prohibidos. No hacerlos demasiado amplios (ej.
un topic genérico "gardening" en vez de uno específico) — arriesga bloquear preguntas
legítimas de otros challenges que mencionen el mismo tema de pasada, perdiendo puntos que
sí se podrían haber ganado.

## 4. Sub-agentes

**Qué es**: agentes secundarios (hasta 5) que el supervisor invoca como tools. Típicamente
uno de pathfinding, y opcionalmente otros para dividir responsabilidades.

**Dónde se edita**: nodo SUB-AGENTE en el editor — nombre, modelo, system prompt propio,
y qué Lambda tools tiene asociadas (independiente de las del supervisor).

**Cómo se cambia**: igual que el supervisor — editar el modal del nodo. El supervisor lo
invoca por nombre/descripción, así que el prompt del supervisor tiene que saber cuándo
delegarle tareas (ver sección "DELEGATION RULES" del prompt template).

## 5. Lambda tools

**Qué son**: funciones Lambda propias que el agente invoca vía AgentCore Gateway (MCP).
Cada una resuelve una necesidad puntual: navegar el mapa, ejecutar código, buscar en la
web.

**Dónde se crean**: botón "Create new lambda functions" en la UI → nombre + runtime
(Node.js o Python). Esto crea una función Lambda real en la cuenta AWS con un stub
("Hello World") — el nombre real de la función suele seguir un patrón tipo
`AgentCoreGatewayTool-<nombre-elegido>`.

**Cómo se edita el código**: botón "Edit" en la tool → abre un editor de código (en la
experiencia vista, un SageMaker Code Editor embebido en un iframe, con terminal
integrada). Desde la terminal: escribir/pegar el archivo `lambda_function.py`
(handler = `lambda_handler(event, context)`), validar sintaxis, empaquetar, y deployar
con el comando de actualización de código de Lambda de esa cuenta. Después, en la UI,
asociar la tool al supervisor/sub-agente desde el dropdown "Lambda Tools" y guardar.

⚠️ **El código tiene que ser ASCII puro.** Em-dashes y comillas tipográficas rompen el
flujo de deploy en el editor visto. Escribir siempre en ASCII plano.

⚠️ **El schema de la tool (qué parámetros espera) se autogenera del código de la
Lambda** — no hace falta declararlo aparte, pero si se cambian los nombres de los
parámetros de entrada, el schema se actualiza recién en el próximo deploy.

**Las tres Lambdas ya escritas y testeadas** (en `lambdas/` de este paquete, ver su
propio README):

| Lambda | Resuelve | Archivo |
|---|---|---|
| Pathfinding | Navegación — el componente de mayor impacto en el score | `lambdas/pathfinding_v2.py` |
| Web scraper | c4 (Dark Prophet) | `lambdas/web_scraper_v2.py` |
| Code interpreter | c2 (Blue Brain) | `lambdas/code_interpreter.py` |

Las tres son **genéricas** — no tienen nada hardcodeado de una cuenta o mapa específico,
se pueden pegar tal cual en las Lambdas de la cuenta nueva.

## 6. Modelo del supervisor / sub-agentes

**Qué es**: qué modelo Bedrock razona en cada agente. Por defecto suele venir uno chico
(ej. Nova 2 Lite) — barato pero con menos capacidad de razonamiento.

**Trade-off a evaluar**: un modelo más capaz puede acertar más challenges (sobre todo los
de razonamiento en varios pasos, tipo c6 Boss) pero también puede gastar más tokens por
respuesta, lo que baja el `tokenBonus`. No hay una respuesta única — probar ambas
opciones con el simulador/partidas reales si el tiempo lo permite.

## 7. Fine-tuning / modelo custom (RLVR)

**Qué es**: entrenar un modelo propio y usarlo en el agente. Reduce la penalización de
tokens del scoring (ver `02-scoring-formula.md`) — 50% de reducción con un solo modelo
custom.

**Dónde se configura**: no explorado a fondo en la cuenta anterior — buscar una sección
tipo "Model workshop" en el menú lateral de la UI del juego. Queda como pendiente de alto
valor (ROI grande, poco explorado).
