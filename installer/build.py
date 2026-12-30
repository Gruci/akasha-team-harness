"""Build the single-file Windows launcher with the .NET Framework compiler."""

import os
import subprocess
from pathlib import Path


def build():
    here = Path(__file__).resolve().parent
    output = here.parent / "dist" / "revision-2.5.1" / "Akasha-Join.exe"
    output.parent.mkdir(parents=True, exist_ok=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET"
    compiler = next(framework / arch / "v4.0.30319/csc.exe" for arch in ("Framework64", "Framework")
                    if (framework / arch / "v4.0.30319/csc.exe").is_file())
    subprocess.run([compiler, "/nologo", "/target:winexe", "/optimize+", "/codepage:65001",
                    "/reference:System.Windows.Forms.dll", "/resource:akasha_join.py,join.py",
                    f"/out:{output}", "Launcher.cs"], check=True, cwd=here)
    subprocess.run([output, "--self-test"], check=True, timeout=60)
    print(output)


if __name__ == "__main__":
    build()
