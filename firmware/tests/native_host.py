from pathlib import Path
import subprocess
import tempfile

fw = Path(__file__).resolve().parents[1]
protocol = fw / "src/protocol"


def run(source, *modules, headers=()):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"host.c"
        path.write_text(source, encoding="utf-8")
        for header in headers:
            stub = Path(tmp)/header
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.touch()
        exe = path.with_suffix(".exe")
        subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", tmp, "-I", str(protocol), str(path), *[str(protocol/(m+".c")) for m in modules],
                        "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True, timeout=15)

