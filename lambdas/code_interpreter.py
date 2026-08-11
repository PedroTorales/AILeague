"""c2 Blue Brain - executes Python to answer computational questions an LLM cannot do alone.

The agent sends Python source; this runs it and returns whatever it printed (or the
value of a result variable). Kept dependency-free so it runs on the stock runtime.
"""
import io
import json
import contextlib


def _extract_code(body):
    for key in ("code", "python", "script", "source", "expression", "query", "input"):
        value = body.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _run(code):
    namespace = {}
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        try:
            compiled = compile(code, "<agent>", "eval")
            value = eval(compiled, namespace)
            if value is not None:
                print(value)
        except SyntaxError:
            exec(compile(code, "<agent>", "exec"), namespace)

    output = buffer.getvalue().strip()
    if not output and "result" in namespace:
        output = str(namespace["result"])
    return output


def lambda_handler(event, context):
    try:
        body = event.get("body", event)
        if isinstance(body, str):
            body = json.loads(body)

        code = _extract_code(body)
        if not code:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "No code provided. Send Python source in the code field."}),
            }

        output = _run(code)
        print("RESULT: " + output[:500])
        return {"statusCode": 200, "body": json.dumps({"result": output})}

    except Exception as e:
        print("ERROR: " + type(e).__name__ + ": " + str(e))
        return {"statusCode": 200, "body": json.dumps({"error": type(e).__name__ + ": " + str(e)})}
