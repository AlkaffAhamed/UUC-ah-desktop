# U...UC-ah!

**U...UC-ah! — Universal Unit Converter** is an offline Windows desktop app styled after a vintage instrument. Convert a value across a category, distribute a quantity between units such as feet and inches, or build your own unit library.

## Run the Windows Executable

Open [`bin`](bin/) and double-click **UUC-ah.exe**. You can also launch it from the repository root in PowerShell.

```powershell
.\bin\UUC-ah.exe
```

The executable bundles Python, Tcl/Tk, the artwork, and the full unit library. If you use a portable library, place its `config/config.json` next to the EXE in a writable folder so **Save** can update it. If you move just the executable to a folder without a `config` directory, it uses `%LOCALAPPDATA%\UUC-ah\config\config.json`. The EXE seeds a new profile with the full library and preserves existing configuration files. [Library locations and recovery](USER_GUIDE.md#manage-library-files)

## Clone and Run with Python

Install Git and Python 3.11 or later with Tcl/Tk on Windows. Launch the app from PowerShell.

```powershell
git clone https://github.com/AlkaffAhamed/UUC-ah-desktop.git
Set-Location .\UUC-ah-desktop
py -3 main.py
```

To open the standalone **Widget Lab**, run this from the same folder.

```powershell
py -3 widget_lab.py
```

Both entry points use the Python standard library. The main app opens [`config/config.json`](config/config.json) beside the source. To switch libraries, close the app, move the current `config.json` aside, and rename either `config.full.json` or `config.sample.json` to `config.json` in the source `config` folder. [Switch Python Libraries](USER_GUIDE.md#switch-python-libraries)

The Widget Lab opens its own in-memory sample so you can try the controls and editing workflow in isolation.

## Documentation

- **User guide** covers the three workspaces, all four transfer modes, matrix editing, switching libraries, and recovery. [Read the user guide](USER_GUIDE.md)
- **Architecture** covers the configuration format, conversion and distribution maths, validation and persistence, UI, packaging, and tests. [Read the architecture guide](ARCHITECTURE.md)

## Licence

MIT. [Read the licence](LICENSE)
