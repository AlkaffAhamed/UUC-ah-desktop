# U...UC-ah! Architecture

[Installation and launch](README.md) · [User guide](USER_GUIDE.md)

- [Workspace and Module Map](#workspace-and-module-map)
- [Configuration Model](#configuration-model)
- [Conversion and Numerical Precision](#conversion-and-numerical-precision)
- [Quantity Distribution](#quantity-distribution)
- [Validation, Persistence, and Recovery](#validation-persistence-and-recovery)
- [Interface and Artwork](#interface-and-artwork)
- [Windows Package](#windows-package)
- [Catalog Generation and Tests](#catalog-generation-and-tests)

## Workspace and Module Map

The UI and calculation engines run in one Tkinter application process. The Tk event loop dispatches input to the workspace views. Calculation, model editing, validation, and storage are plain Python modules that can be exercised without a window.

```mermaid
flowchart LR
    Entry["main.py"] --> App["App shell and session state"]
    Lab["widget_lab.py"] --> App
    App --> Operate["Convert and Distribute views"]
    App --> Configure["Configure view and matrix editor"]
    App --> Store["ConfigStore"]
    Operate --> Engine["Conversion and distribution engines"]
    Configure --> Model["Configuration model"]
    App --> Integrity["Validation and recovery planning"]
    Store --> Integrity
    Integrity --> Engine
    Configure --> Theme["Shared widgets, dialogs, and materials"]
    Operate --> Theme
```

| Module | Responsibility |
| --- | --- |
| [`main.py`](main.py) | Starts Tk, installs the menu and banner, switches workspaces, tracks selections and modifier keys, and coordinates the working library and Save. |
| [`ui/operate.py`](ui/operate.py) | Builds the category or association sidebar, quantity fields, transfer arrows, and mode indicators. |
| [`ui/configure.py`](ui/configure.py) and [`ui/matrix_editor.py`](ui/matrix_editor.py) | Edit categories, units, colours, ordered associations, and individual matrix cells. |
| [`configuration.py`](configuration.py) | Applies model changes, keeps IDs and matrix indices aligned, and tests candidate association members. |
| [`conversion.py`](conversion.py), [`distribution.py`](distribution.py), and [`numeric.py`](numeric.py) | Evaluate directed conversions, compute exact signed transfers, and parse and format quantities. |
| [`integrity.py`](integrity.py) and [`storage.py`](storage.py) | Validate the JSON model, construct recovery previews, and manage the active file and backups. |
| [`widget_lab.py`](widget_lab.py) | Adds the Controls bench and uses the same workspace views with in-memory sample data. |

## Configuration Model

The root JSON object maps category IDs to category records. Category order controls the sidebar. Each category has a display `label`, a `color` from the accent palette, an ordered `units` array, a square `matrix`, and a `groups` array for compound associations. A unit has an `id` and a `label`. An association has its own `id`, `label`, and ordered list of unit IDs from the same category.

```json
{
  "example_length": {
    "label": "Example Length",
    "color": "green",
    "units": [
      {"id": "ft", "label": "Foot (ft)"},
      {"id": "in", "label": "Inch (in)"}
    ],
    "matrix": [
      [1, 12],
      ["x / 12", 1]
    ],
    "groups": [
      {"id": "feet_inches", "label": "Feet and Inches", "units": ["ft", "in"]}
    ]
  }
}
```

Matrix row and column order both follow `units`. Reordering a unit applies the same permutation to the rows and columns. Deletion removes both and clears the unit's association references. Renaming a unit rewrites member IDs. Associations keep their own order, so reordering a category's units leaves its Distribute neighbours intact.

Adding a new unit fills its off-diagonal relations with `null` in the working copy until the user enters them. Validation requires a complete square matrix and the numeric value $1$ on the diagonal. The loader preserves object order and decimal tokens, rejects duplicate JSON keys, nonfinite numbers, and invalid Unicode, and maps the retired `lime` accent in older files to `pink` on load.

## Conversion and Numerical Precision

For source index $i$, target index $j$, and input $x$, the app evaluates the single matrix cell $m_{ij}$.

$$
C_{ij}(x) =
\begin{cases}
m_{ij}x, & \text{if the cell is numeric} \\
f_{ij}(x), & \text{if the cell contains a formula}
\end{cases}
$$

The reverse relation is the separate cell $m_{ji}$. Convert evaluates the whole source row before updating the outputs, so an invalid domain such as division by zero leaves the existing results together. Temperature uses offset formulas. Fuel economy can use reciprocal formulas, such as `100 / x` from km/L to L/100 km.

`conversion.py` parses each formula into an allowlisted expression tree. The evaluator accepts the variable `x`, decimal literals, unary signs, parentheses, and the arithmetic operators `+`, `-`, `*`, `/`, and `**`. It reads literal text into `Decimal` and evaluates the accepted nodes recursively. Formula length, tree depth, power exponents, and rational coefficient size have explicit limits.

The working decimal context uses 50 significant digits. Results are formatted with half-even rounding and up to eight fractional digits, with scientific notation below $10^{-8}$ or from $10^{12}$, subject to rounding at those boundaries. A quantity field keeps its underlying number alongside its display string. Reusing an unchanged field reuses that stored value. Transfer quantities and proven proportional factors use `Fraction`, so moving one foot back and forth retains the exact inch total even if the display rounds a recurring value.

## Quantity Distribution

A compound association needs at least two distinct units and positive proportional conversions for every directed pair of members. The engine proves proportionality from the allowed expression tree by deriving exact coefficients for $ax+b$. It accepts a proportional factor for distribution when $a>0$ and $b=0$. This admits ratios such as `x / 12` and keeps affine or reciprocal conversions available in Convert.

The engine selects the largest reference unit $r$ and computes each member's size $s_i$ in that reference as $s_i=1/a_{ri}$, where $a_{ri}$ is the factor from the reference to unit $i$. A common scale keeps transfers consistent even when separately stored relations differ slightly within the validation tolerance.

For a transfer from source unit $i$ to destination unit $j$, let $q$ and $d$ be their quantities and $f=s_i/s_j$ the conversion factor. Let $L$ be one larger unit expressed in source units and $W$ be the whole part of the source magnitude measured in steps of $L$.

$$
L=\max(1,1/f),\qquad W=L\left\lfloor\frac{\lvert q\rvert}{L}\right\rfloor
$$

| Mode | Modifier | Amount $T$ deducted from the source |
| --- | --- | --- |
| All | Default | $q$ |
| Fractional | Ctrl | $\operatorname{sgn}(q)\,(\lvert q\rvert-W)$ |
| Whole | Shift | $\operatorname{sgn}(q)\,W$ |
| Incremental | Shift + Ctrl | $L$ |

The transfer mode definitions in [`ui/panel.py`](ui/panel.py) drive the keyboard mapping, panel order, keycaps, and arrow colours in Distribute and the Widget Lab.

The engine computes both new values before committing either.

$$
q'=q-T,\qquad d'=d+fT,\qquad s_iq'+s_jd'=s_iq+s_jd
$$

The last equality explains why a negative transfer subtracts from a destination balance and why Incremental can cross zero while preserving the common total. Each click uses the arrow's source and destination. In Distribute, the app remembers quantities in memory by category ID, association ID, and unit ID. Saving an altered category clears its stored distribution quantities.

## Validation, Persistence, and Recovery

### Validation

Structural checks cover IDs and labels, matrix shape and identity cells, relation syntax, and association membership. Consistency checks pair each relation with its reverse and compare direct conversions with conversions through an intermediate unit.

For proportional factors, these checks compare $a_{ij}a_{ji}\approx1$ and $a_{ik}a_{kj}\approx a_{ij}$ using exact fractions and a relative tolerance of $10^{-10}$. A complete linear matrix can use one common reference for the intermediate checks. For other formulas, a fixed sample set tests the valid shared domain. Sampled outputs are compared using an absolute floor of $10^{-20}$ and the same relative tolerance. The validator caps sampled paths and transitive candidates per category and reports warnings for insufficient samples or limited coverage.

A diagnostic carries severity and a location. Where available, its category ID, unit ID, group ID, or matrix coordinates let **Go to issue** return the user to the control that needs attention.

### Working Copy and Save

```mermaid
flowchart LR
    File["Active config.json"] --> Load["Read and validate"]
    Snapshots["Validated snapshots"] -->|Fallback when needed| Load
    Load --> Active["Active library used by Convert and Distribute"]
    Load --> Working["Working library used by Configure"]
    Snapshots --> Recover["Recovery preview"]
    Recover -->|Confirm| Working
    Working --> Check["Validate draft"]
    Check -->|Errors| Report["Diagnostic report"]
    Check -->|Pass or confirmed warnings| Save["Verified atomic write"]
    Save --> File
    Save -->|Publish after write| Active
    Save --> Snapshots
```

The shell keeps a working copy and a saved baseline alongside the active library. The matrix popup has another local copy so its **Cancel** action can discard window edits. Applying the popup updates the working library. The main **Save** action checks that library, serializes it to UTF-8 JSON, reparses it, verifies equality, and validates the round trip.

`ConfigStore` acquires a writer lock shared by application instances and compares the file with the bytes read or last saved by the current session. If it changed externally, the app asks before overwriting. Under the lock, storage archives the previous bytes when they differ, writes a temporary file in the same directory, flushes and syncs it, checks the content and current file again, and uses `os.replace` to commit. The shell publishes the saved library to the operating workspaces after the write succeeds.

### Backups and Recovery

Storage maintains `config.lastgood.json` and keeps up to ten previous validated snapshots. It archives readable damaged originals separately when they are replaced. Python runs write these files in `config/backups`. EXE runs write them under `%LOCALAPPDATA%\UUC-ah\backups`, with a separate location for each portable configuration directory and one for the standalone profile. The loader also checks the adjacent backup directory created by earlier EXE releases. If updating a backup fails after the active file is written, the app reports the backup failure.

On startup, a syntactically damaged file can yield complete categories from the valid prefix. The app opens Configure with that working data and a diagnostic. For the operating tabs it validates the last-good file first, then tries previous snapshots from newest to oldest. Recover can propose matching cell or metadata repairs, replacement of a damaged category, or a full snapshot restore. Targeted cell repairs match endpoint IDs and labels. A confirmed preview changes the working copy, and Save commits it.

## Interface and Artwork

The shell places the sidebar heading and workspace tabs on the same rail. Scroll panes hold the workspace content. Unit cards, category colour switches, and association members wrap according to available width. The banner keeps its logo and lettering centred while cropping its textured edges.

[`ui/panel.py`](ui/panel.py) draws the shared widget surfaces, recessed lights, and bevels with Tk canvases. [`ui/materials.py`](ui/materials.py) caches sampled texture surfaces and aligns inherited textures behind child widgets. [`ui/theme.py`](ui/theme.py) defines the accent palette and text styling. [`ui/command_icons.py`](ui/command_icons.py) renders antialiased command symbols as transparent rasters. The artwork includes brushed graphite, smoked glass, and powder-coated metal. [Source textures and prompts](assets/materials/README.md)

The matrix shares one editor implementation between inline and popup layouts. Inline display is available for up to five units when the viewport has room. The popup renders visible cells and fixed row and column headings on a scrollable grid. A selected cell lights the two headings and animates the chevrons. The formula bar tracks only the current selection and clears when a click elsewhere successfully commits any edit.

[`ui/dialogs.py`](ui/dialogs.py) supplies dark prompts sized and centred using the parent window and its monitor work area. The matrix popup can be maximized. **File → Help** reads the `HELP_URL` constant in [`main.py`](main.py), which the Widget Lab also uses through the shared menu.

## Windows Package

[`bin/UUC-ah.exe`](bin/UUC-ah.exe) is a PyInstaller one-file executable with the Python and Tcl/Tk runtime, UI assets, application icon, and the full unit library embedded as `config/config.json`. The app resolves artwork from its bundled resources and keeps writable data outside the temporary bundle.

| Launch | Configuration location |
| --- | --- |
| Python source | `config/config.json` relative to `main.py`. |
| EXE with `config` beside it | The executable's adjacent `config/config.json`. |
| EXE on its own | `%LOCALAPPDATA%\UUC-ah\config\config.json`, seeded from the bundle when needed. |

The EXE seeds a single `config.json` from the bundled full library when the selected location has neither an active file nor a usable recovery snapshot. It installs the seed atomically without replacing a file created during startup. For Python source runs, `main.py` reads only `config/config.json` as the active library. Move the current active file aside, then rename `config.full.json` or `config.sample.json` to `config.json` before starting the app. [Switch Python Libraries](USER_GUIDE.md#switch-python-libraries)

## Catalog Generation and Tests

[`scripts/generate_configs.py`](scripts/generate_configs.py) writes a three-category dry-run library and the 41-category, 326-unit full library. Choose a fresh output directory. The generator writes `config.json` for the dry-run library and `config_full.json` for the full library. The full test suite uses these generated filenames, while the source checkout names its alternate libraries `config.sample.json` and `config.full.json`.

```powershell
py -3 scripts/generate_configs.py generated
```

For a proportional category, let $u_i$ and $u_j$ be the unit sizes relative to the category's reference. The generator writes $u_i/u_j$ as a JSON number if its reduced denominator contains only powers of $2$ and $5$. It writes an exact ratio formula otherwise. Separate tables cover offset temperature and reciprocal fuel-economy relationships. Angle factors use a finite $\pi$ constant. The supplied catalog defers time conversions.

The catalog draws on these definitions.

- SI units, constants, angle conventions, and decimal and binary prefixes. [BIPM SI Brochure](https://www.bipm.org/en/publications/si-brochure) · [IEC 80000-13](https://webstore.iec.ch/en/publication/87379)
- Customary and CGS units, gravity and pressure, temperature, fuel economy, and energy. [NIST SP 811 Appendix B](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b9) · [NIST definition footnotes](https://www.nist.gov/pml/special-publication-811/nist-guide-si-footnotes) · [NIST Handbook 44 Appendix C](https://nvlpubs.nist.gov/nistpubs/hb/2026/NIST.HB.44-2026.pdf)
- Imperial gallon, US petroleum barrel, and astronomical unit. [UK Weights and Measures Act, Schedule 1](https://www.legislation.gov.uk/ukpga/1985/72/schedule/1) · [US EIA glossary](https://www.eia.gov/tools/glossary/?id=petroleum) · [IAU Resolution B2](https://www.iau.org/static/resolutions/IAU2012_English.pdf)

The [test suite](tests/) covers numeric inputs and formula evaluation, transfer conservation, model edits, library integrity, atomic storage, and Tk workspace behaviour. The Windows UI tests exercise the real widgets and use a Tk desktop. Run engine tests from the application root with the library as it is.

```powershell
py -3 -B -m unittest discover -s tests -p test_engine.py -v
```

Some application tests expect the dry-run unit and association order. Catalog tests read both generated files. To run the whole suite, use a disposable copy of the source and prepare that copy's test fixtures.

```powershell
py -3 -B scripts/generate_configs.py generated
Copy-Item -LiteralPath .\generated\config.json -Destination .\config\config.json
Copy-Item -LiteralPath .\generated\config_full.json -Destination .\config\config_full.json
py -3 -B -m unittest discover -s tests -v
```
