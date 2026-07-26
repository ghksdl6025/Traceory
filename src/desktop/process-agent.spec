from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

repo_root = Path(SPECPATH).parents[1]
source_root = repo_root / "src"

datas = [
    (str(source_root / "frontend" / "dist"), "frontend/dist"),
    (str(source_root / "resources" / "process_policy.md"), "resources"),
    (str(source_root / "resources" / "traceory-icon.png"), "resources"),
    (str(repo_root / "LICENSE"), "."),
]
datas += collect_data_files("agents")
binaries = []

# pywebview needs its bundled runtime resources. The other application
# dependencies are statically discoverable; collecting all of them also pulls
# optional cloud, voice, scientific, and sandbox integrations into the bundle.
webview_datas, webview_binaries, webview_hiddenimports = collect_all("webview")
datas += webview_datas
binaries += webview_binaries
hiddenimports = webview_hiddenimports

analysis = Analysis(
    [str(source_root / "process_app" / "desktop.py")],
    pathex=[str(source_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hooksconfig={"matplotlib": {"backends": "Agg"}},
    excludes=[
        "boto3",
        "botocore",
        "cvxopt",
        "grpc",
        "matplotlib.tests",
        "numpy.testing",
        "pandas.tests",
        "pytest",
        "scipy",
        "temporalio",
        "tests",
    ],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="AgenticProcessAnalyst",
    icon=str(source_root / "resources" / "traceory.ico"),
    console=False,
)
collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="AgenticProcessAnalyst",
)
