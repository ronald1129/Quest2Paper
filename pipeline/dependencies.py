"""Noninteractive, project-scoped dependency bootstrap for manuscript runs.

Python packages live in a project virtual environment. A TeX engine is found
locally or installed with the operating system package manager when the caller
explicitly chooses installation. External authentication remains Codex-owned.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
TEX_NAMES = ("pdflatex", "xelatex", "tectonic")


def venv_python(project: Path) -> Path:
    base = project / ".runtime" / "venv"
    return base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _append_path(directory: Path) -> None:
    if directory.is_dir():
        current = os.environ.get("PATH", "")
        parts = current.split(os.pathsep)
        if str(directory).casefold() not in {x.casefold() for x in parts}:
            os.environ["PATH"] = str(directory) + os.pathsep + current


def refresh_windows_path() -> None:
    if os.name != "nt":
        return
    try:
        import winreg
        for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                          (winreg.HKEY_CURRENT_USER, r"Environment")):
            with winreg.OpenKey(hive, key) as handle:
                raw, _ = winreg.QueryValueEx(handle, "Path")
                for value in os.path.expandvars(raw).split(os.pathsep):
                    if value:
                        _append_path(Path(value))
    except (OSError, ImportError):
        pass


def find_tex() -> Path | None:
    refresh_windows_path()
    for name in TEX_NAMES:
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
    if os.name == "nt":
        roots = [os.environ.get("LOCALAPPDATA"), os.environ.get("PROGRAMFILES"),
                 os.environ.get("PROGRAMFILES(X86)")]
        for root_text in roots:
            if not root_text:
                continue
            root = Path(root_text)
            for pattern in ("Programs/MiKTeX/miktex/bin/*/pdflatex.exe",
                            "MiKTeX/miktex/bin/*/pdflatex.exe",
                            "MiKTeX*/miktex/bin/*/pdflatex.exe"):
                for found in root.glob(pattern):
                    _append_path(found.parent)
                    return found.resolve()
    return None


def windows_tex_command(winget: str) -> list[str]:
    return [winget, "install", "--id", "MiKTeX.MiKTeX", "--exact",
            "--source", "winget", "--scope", "user", "--silent",
            "--disable-interactivity", "--accept-source-agreements",
            "--accept-package-agreements", "--no-upgrade"]


def system_tex_command() -> list[str] | None:
    if os.name == "nt":
        winget = shutil.which("winget")
        if winget:
            return windows_tex_command(winget)
        return None
    if sys.platform == "darwin":
        brew = shutil.which("brew")
        return [brew, "install", "tectonic"] if brew else None
    if sys.platform.startswith("linux"):
        apt = shutil.which("apt-get")
        if apt:
            prefix = [] if hasattr(os, "geteuid") and os.geteuid() == 0 else [shutil.which("sudo") or "sudo", "-n"]
            return prefix + [apt, "install", "-y", "texlive-latex-base",
                             "texlive-latex-extra", "texlive-fonts-recommended"]
    return None


def _run(command: list[str], *, timeout: int, retries: int = 1,
         cwd: Path | None = None) -> dict[str, Any]:
    attempts: list[dict[str, Any]] = []
    for _ in range(retries + 1):
        try:
            result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=timeout,
                                    check=False, env=os.environ.copy())
            item = {"returncode": result.returncode, "stdout_tail": result.stdout[-4000:],
                    "stderr_tail": result.stderr[-4000:]}
        except subprocess.TimeoutExpired as exc:
            item = {"returncode": None, "timeout": True,
                    "stdout_tail": str(exc.stdout or "")[-4000:],
                    "stderr_tail": str(exc.stderr or "")[-4000:]}
        attempts.append(item)
        if item["returncode"] == 0:
            break
    return {"command": command, "attempts": attempts, "ok": attempts[-1]["returncode"] == 0}


def _tex_probe(engine: Path, work_root: Path | None = None) -> dict[str, Any]:
    sample = r"""\documentclass[10pt,twocolumn]{article}
\usepackage[T1]{fontenc}
\usepackage{lmodern,geometry,multicol,graphicx,amsmath,amssymb,mathtools,amsthm,xcolor,titlesec,caption,hyperref}
\begin{document}Scientific text.\begin{equation}a+b=c\end{equation}\end{document}
"""
    with tempfile.TemporaryDirectory(prefix="rpp-tex-probe-", dir=work_root) as folder:
        work = Path(folder)
        source = work / "probe.tex"
        source.write_text(sample, encoding="utf-8")
        if engine.stem.lower() == "tectonic":
            command = [str(engine), "--outdir", str(work), str(source)]
        else:
            command = [str(engine), "-interaction=nonstopmode", "-halt-on-error",
                       f"-output-directory={work}", str(source)]
        result = _run(command, cwd=work, timeout=600)
        result["pdf_created"] = (work / "probe.pdf").is_file()
        result["ok"] = result["ok"] and result["pdf_created"]
        return result


def bootstrap(project: str | Path, run: str | Path, *, install_system: bool) -> dict[str, Any]:
    project_path = Path(project).resolve()
    run_path = Path(run).resolve()
    if not project_path.is_dir() or not run_path.is_relative_to(project_path):
        raise ValueError("Project must exist and run directory must be inside it")
    from .isolation import validate_roots, runtime_env
    validate_roots(project_path, run_path)
    os.environ.update(runtime_env(project_path))
    run_path.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema_version": 1, "at": datetime.now(timezone.utc).isoformat(),
        "project": str(project_path), "actions": [], "errors": [], "status": "RUNNING",
        "system_install_authorized": install_system,
    }
    python_path = venv_python(project_path)
    if sys.version_info < (3, 11):
        report["errors"].append("Python 3.11 or newer is required")
    if not report["errors"] and not python_path.is_file():
        report["actions"].append(_run([sys.executable, "-m", "venv", str(python_path.parent.parent)], timeout=300))
        if not python_path.is_file():
            report["errors"].append("Could not create project Python virtual environment")
    if python_path.is_file():
        _append_path(python_path.parent)
        requirements = [ROOT / "requirements.txt"]
        for candidate in (project_path / "requirements.txt", project_path / "code" / "requirements.txt"):
            if candidate.is_file():
                requirements.append(candidate)
        for requirement in requirements:
            action = _run([str(python_path), "-m", "pip", "install", "--no-input",
                           "--disable-pip-version-check", "--prefer-binary", "-r", str(requirement)],
                          timeout=900, retries=1)
            report["actions"].append(action)
            if not action["ok"]:
                report["errors"].append(f"Python dependencies could not be installed from {requirement}")
                break
        if not report["errors"]:
            action = _run([str(python_path), "-c", "import yaml,numpy,scipy,pandas,matplotlib,sklearn,sympy,PIL,pypdf,docx,reportlab,svglib,pypdfium2"],
                          timeout=30)
            report["actions"].append(action)
            if not action["ok"]:
                report["errors"].append("Installed Python packages failed import verification")
    report["python_executable"] = str(python_path) if python_path.is_file() else None

    engine = find_tex()
    if engine is None and install_system:
        command = system_tex_command()
        if command is None:
            report["errors"].append("No supported noninteractive TeX installer found for this operating system")
        else:
            action = _run(command, timeout=1800, retries=1)
            report["actions"].append(action)
            engine = find_tex()
            if engine is None:
                report["errors"].append("TeX installer finished without a discoverable engine; inspect bootstrap action log")
    if engine is None and not install_system:
        report["errors"].append("TeX engine missing; rerun with --install-deps to authorize installation")
    if engine is not None:
        report["tex_engine"] = str(engine)
        _append_path(engine.parent)
        initexmf = shutil.which("initexmf")
        if initexmf:
            action = _run([initexmf, "--set-config-value=[MPM]AutoInstall=yes"], timeout=60)
            report["actions"].append(action)
            if not action["ok"]:
                report["errors"].append("MiKTeX automatic package installation could not be enabled")
        probe = _tex_probe(engine, project_path / ".runtime" / "tmp")
        report["tex_probe"] = probe
        if not probe["ok"]:
            report["errors"].append("TeX could not compile the paper-style package probe")
    codex = shutil.which("codex")
    report["codex_executable"] = codex
    if not codex:
        report["errors"].append("Codex CLI missing; install and authenticate Codex before launching")
    else:
        action = _run([codex, "login", "status"], timeout=30)
        report["actions"].append(action)
        if not action["ok"]:
            report["errors"].append("Codex CLI is not authenticated")
    report["runtime_paths"] = [str(p) for p in (python_path.parent, engine.parent if engine else None,
        Path(codex).parent if codex else None) if p]
    report["status"] = "READY" if not report["errors"] else "BLOCKED"
    (run_path / "bootstrap.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def apply_runtime_paths(run: str | Path) -> dict[str, Any] | None:
    report_path = Path(run).resolve() / "bootstrap.json"
    if not report_path.is_file():
        return None
    report = json.loads(report_path.read_text(encoding="utf-8"))
    for value in report.get("runtime_paths", []):
        _append_path(Path(value))
    # Older bootstrap records omitted the Codex bin from scheduled-task PATH.
    codex = report.get("codex_executable")
    if codex and Path(codex).is_file():
        _append_path(Path(codex).parent)
    return report
