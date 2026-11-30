# -*- mode: python ; coding: utf-8 -*-
# bivault.spec — PyInstaller build spec
# Run:  pyinstaller bivault.spec --clean

from PyInstaller.utils.hooks import collect_data_files, collect_all

ctk_datas, ctk_binaries, ctk_hiddenimports = collect_all("customtkinter")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=ctk_binaries,
    datas=[
        ("assets", "assets"),          # Bivault logo + any future assets
        *ctk_datas,                    # customtkinter themes, fonts, icons
    ],
    hiddenimports=[
        *ctk_hiddenimports,
        # GUI
        "PIL._tkinter_finder",
        "PIL.Image",
        "PIL.ImageTk",
        "tkinter",
        "tkinter.ttk",
        "tkinter.messagebox",
        "tkinter.filedialog",
        # Database
        "psycopg2",
        "psycopg2.extensions",
        "psycopg2.extras",
        # Crypto (pycryptodome)
        "Crypto",
        "Crypto.PublicKey",
        "Crypto.PublicKey.ECC",
        "Crypto.Signature",
        "Crypto.Signature.eddsa",
        # Networking / licensing
        "requests",
        "urllib3",
        "charset_normalizer",
        # Reports
        "reportlab",
        "reportlab.pdfgen",
        "reportlab.lib",
        "reportlab.lib.pagesizes",
        "reportlab.platypus",
        # Excel
        "openpyxl",
        # QR code
        "qrcode",
        "qrcode.image.pil",
        # Notifications
        "plyer",
        "plyer.platforms.win.notification",
        # AI Insights (optional — won't crash if missing at runtime)
        "anthropic",
        "httpx",
        "anyio",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["_bootlocale"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Bivault",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # no terminal window
    icon="app_icon.ico",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="Bivault",
)
