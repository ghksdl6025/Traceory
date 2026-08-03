from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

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

hiddenimports = [
    "webview.platforms.edgechromium",
    "webview.platforms.mshtml",
    "webview.platforms.win32",
    "webview.platforms.winforms",
]

analysis = Analysis(
    [str(source_root / "process_app" / "desktop.py")],
    pathex=[str(source_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[str(source_root / "desktop" / "hooks")],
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
        "webview.platforms.android",
    ],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Traceory",
    icon=str(source_root / "resources" / "traceory.ico"),
    console=False,
)
collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="Traceory",
)
