import json
import subprocess
import sys
import tempfile
from pathlib import Path

from apps.api.src.main import Design, app


def export():
    target = Path("apps/web/src/generated")
    target.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=target) as t:
        tmp = Path(t)
        for n, data in [("openapi.json", app.openapi()), ("design.json", Design.model_json_schema())]:
            (tmp / n).write_text(
                json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                encoding="utf8",
                newline="\n",
            )
        subprocess.run(
            [
                "node",
                "node_modules/openapi-typescript/bin/cli.js",
                str(tmp / "openapi.json"),
                "-o",
                str(tmp / "api.ts"),
            ],
            check=True,
        )
        for f in tmp.iterdir():
            out = target / f.name
            if "--check" in sys.argv:
                if out.read_bytes() != f.read_bytes():
                    raise SystemExit("contract drift: " + f.name)
            else:
                out.write_bytes(f.read_bytes())


if __name__ == "__main__":
    export()
