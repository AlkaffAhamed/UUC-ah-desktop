# U...UC-ah! User Guide

[Installation and launch](README.md) · [Architecture](ARCHITECTURE.md)

- [Convert a Quantity](#convert-a-quantity)
- [Distribute a Quantity](#distribute-a-quantity)
- [Configure a Library](#configure-a-library)
- [Manage Library Files](#manage-library-files)
- [Try the Widget Lab](#try-the-widget-lab)

Choose a workspace using the tabs below the banner. The list on the left shows categories in **CONVERT** and **CONFIGURE**, and compound associations grouped by category in **DISTRIBUTE**. The status bar at the bottom shows the result of the last action or explains why it could not complete. **File → Help** opens the project on GitHub. **File → Exit** closes the app and offers to save or discard any pending library changes.

## Convert a Quantity

1. Open **CONVERT** and choose a category, such as **Length**.
2. Click the source unit's number field or its recessed light. The lit bar identifies the source unit.
3. Enter the quantity. Press **Enter** or click **CONVERT** to update every unit in the category.
4. To convert back from a result, select that result's field or light, edit the number if needed, and convert again.

![The Convert workspace with Metre selected and results in the other Length units](md_assets/convert-workspace.jpg)

In this example, $1~\mathrm{m}$ displays as $100~\mathrm{cm}$, $1{,}000~\mathrm{mm}$, and $0.001~\mathrm{km}$. Number fields accept signed decimals and scientific notation. For example, enter `-2.5`, `1 234.5`, or `2e-6`. Use a decimal point and, for grouping, spaces between groups of three digits. Results show up to eight decimal places and switch to scientific notation at extreme magnitudes. The app keeps the underlying precision while a displayed value stays unchanged.

## Distribute a Quantity

Use **DISTRIBUTE** to move a quantity between two adjacent members of an association. For an imperial length, this lets you express inches as a combination of feet and inches.

1. In the sidebar, select **Imperial** under **Length**.
2. Enter `72` in **Inch (in)** and press **Enter** to commit the number. Start with `0` in **Foot (ft)**.
3. Click the **upper, left-pointing arrow** beside Inch. It moves the quantity from Inch to Foot. The **lower, right-pointing arrow** for that pair sends it from Foot to Inch.
4. With **All** active, the fields read **6 ft** and **0 in**. Read the status bar to confirm the direction and mode.

![The Imperial association after an All transfer, with six feet, zero inches, and the four transfer mode panels](md_assets/distribute-workspace.jpg)

The lit bar under a number marks the field you selected. The arrow you click sets the transfer direction. If the units wrap onto more rows, the first working arrow pair on a new row still connects to the preceding unit in the association. Hover over it to see the other unit and its current value. The pair before the first unit is inactive.

### Transfer Modes

Hold the keys while clicking an arrow. Each panel keeps its accent colour and lights its vertical tube when its mode is active.

| Mode | Keys | Accent | What moves |
| --- | --- | --- | --- |
| **All** | Default | Green | The entire signed source quantity. The source becomes zero. |
| **Fractional** | **Ctrl** | Orange | The signed fractional part measured in the larger unit. The source keeps the whole part. |
| **Whole** | **Shift** | Blue | The signed whole part measured in the larger of the two units. The source keeps its fractional remainder. |
| **Incremental** | **Shift** + **Ctrl** | Pink | One larger unit per click in the arrow's direction. The source can pass through zero and become negative. |

Try each example with the listed starting values. For arrows that send inches to feet, use the upper arrow next to Inch.

| Start | Action | Result |
| --- | --- | --- |
| $0~\mathrm{ft}$ and $67~\mathrm{in}$ | **Shift** + click the upper arrow | $5~\mathrm{ft}$ and $7~\mathrm{in}$. Another **Whole** click moves zero until the source contains another whole foot. |
| $0~\mathrm{ft}$ and $67~\mathrm{in}$ | **Ctrl** + click the upper arrow | $\frac{7}{12}~\mathrm{ft}$ and $60~\mathrm{in}$. |
| $2~\mathrm{ft}$ and $-67~\mathrm{in}$ | **Shift** + click the upper arrow | $-3~\mathrm{ft}$ and $-7~\mathrm{in}$. The destination adds the signed $-5~\mathrm{ft}$ transfer to the existing $2~\mathrm{ft}$. |
| $0.7~\mathrm{ft}$ and $0~\mathrm{in}$ | **Shift** + **Ctrl** + click the lower arrow twice | Feet go $0.7\to-0.3\to-1.3$, while inches go $0\to12\to24$. |

Distribute keeps committed values for each association during the session. **Save** in Configure saves library definitions. Values entered while converting or distributing are session data.

## Configure a Library

Open **CONFIGURE** and choose a category. Edits go into a working copy. Use **Save** to make validated changes available in Convert and Distribute.

### Categories, Colours, and Units

![Configure with the Length category, colour switches, Unit Editor cards, and action buttons](md_assets/configure-workspace.jpg)

- **+ Add Category** at the bottom of the sidebar makes a category. Use its pencil to edit the **Display label** and **ID**. The label is the name you see, and the ID is the key the library uses.
- **Category Colour** uses illuminated plastic pushbuttons. The lit switch sets that category's accent for selection outlines, indicator tubes, and the matrix. The colours run red, orange, yellow, green, cyan, blue, purple, and pink from left to right and can wrap at narrow widths.
- **+ Add Unit** in **Unit Editor** adds a unit to the selected category. Its card shows the display label on the first line and the ID on the second. Long labels end in an ellipsis. Click a unit card to select it, or use the pencil to edit it. A newly added unit needs matrix entries to and from the other units.
- **Move** is the four-way arrow. Drag it to the insertion position and release. Unit reordering also moves its matrix row and column. **Remove** is the trash button. Removing a unit takes its row, column, and association memberships with it, so check the remaining associations before saving.

### Edit the Conversion Matrix

The **Matrix Editor** appears inline when it fits. Click **Open in Window** to use the maximizable editor. When the grid is too large for the inline space, click **Edit Matrix**.

![The matrix window with Metre as source, Centimetre as target, and the factor 100 in the formula bar](md_assets/matrix-editor.jpg)

1. Read the **source** down the left and the **target** across the top. Select their intersection. The header lights and chevrons mark the direction, and the formula bar shows the selected relationship. The detail line also shows the stored reverse cell. The diagonal is fixed at $1$.
2. Type a multiplier or a formula in the bar. Double-clicking a cell or pressing **Enter** on it also opens it for editing. Enter the reverse relationship in its own cell.

   | Direction | Enter | Meaning |
   | --- | --- | --- |
   | Metre → Centimetre | `100` | Multiply the source quantity by $100$. |
   | Inch → Foot | `x / 12` | Divide the source by $12$ exactly as specified by the formula. |
   | Celsius → Fahrenheit | `x * 9 / 5 + 32` | Scale the source and add the offset. |

3. Press **Enter** in the formula bar or click **Apply Cell**. Use **Revert Cell** or **Esc** in the formula bar to discard the current uncommitted edit. Arrow keys move through the grid, and **Tab** and **Shift** + **Tab** move between editable cells.
4. Click a blank part of the grid or outside the editor to clear the lights, selection, and formula bar. If the formula bar contains a valid change, the app applies it before clearing selection. For a syntax error, correct or revert the edit first.
5. In the separate window, use **Apply** to return matrix edits to the working library or **Cancel** to close that window without its edits. Use **Validate**, then **Save** in Configure.

Formulas use `x` for the input, decimal literals, parentheses, and `+`, `-`, `*`, `/`, or `**` for powers. A numeric cell is a multiplier. For a recurring value like one third, enter `x / 3` to keep the exact ratio in the definition.

### Build a Compound Association

An association is an ordered list of units from one category. The order sets which fields are neighbours in **DISTRIBUTE**.

![A Metric compound association with six ordered members and the Add Unit button](md_assets/compound-associations.jpg)

1. Scroll to **Compound Associations** and click **+ Add Association**. Use its pencil to name it.
2. Click **+ Add Unit ▾** inside the new association and select a unit. Repeat until you have at least two distinct units. The selector explains disabled choices, such as duplicates or conversions with incompatible factors.
3. Use the move handles to arrange the members. For a feet-and-inches layout, put **Foot** before **Inch**. The member's trash button removes that membership and keeps the unit available to the category.
4. Validate and save. The association appears under its category in Distribute.

Members need a positive proportional conversion in both directions for every pair. Feet and inches qualify. Celsius and Fahrenheit can be used in Convert, and their offset makes that pair ineligible for a compound association.

### Validate, Save, and Recover

| Button | What happens |
| --- | --- |
| **Validate** | Checks the working library. Select a finding and click **Go to issue** to locate its category, unit, association, or matrix cell. |
| **Save** | Checks the library and activates it after writing it to disk. Errors block Save. Warnings require confirmation. |
| **Recover** | Previews a repair from validated backups when one is available. Read the proposed changes, then confirm to apply them to the working copy. Validate and save to make the repair active. |

![The validation report for an empty association, with an error and a Go to issue button](md_assets/validation-report.jpg)

The report above shows a newly added association that has fewer than two units. **Go to issue** selects that association so you can add compatible members. At startup, a damaged library opens in Configure with a report. If a validated backup exists, Convert and Distribute can use it while you repair the working copy.

### Try a Custom Pair

You can do this exercise in [the Widget Lab](#try-the-widget-lab).

1. In **CONFIGURE**, add a category named **Demo Length** and add two units named **Base Unit** and **Double Unit**. Give each unit a distinct ID, such as `base` and `double`.
2. Set the matrix cell **Base Unit → Double Unit** to `0.5` and **Double Unit → Base Unit** to `2`. Apply each cell and apply the matrix if it opened in a separate window.
3. Add an association named **Demo Pair**. Add **Double Unit** first and **Base Unit** second. Validate and save.
4. Open **DISTRIBUTE** and select **Demo Pair**. Enter `5` in Base Unit, press **Enter**, then hold **Shift** and click the upper arrow beside it. The two fields show $2$ double units and $1$ base unit.

## Manage Library Files

The app uses a file named `config.json` in the selected configuration directory.

| How you ran the app | Active library |
| --- | --- |
| `main.py` | `config/config.json` beside the source. |
| `bin/UUC-ah.exe` with its portable `config` folder | `bin/config/config.json`. |
| Standalone EXE in a folder without a `config` folder | `%LOCALAPPDATA%\UUC-ah\config\config.json`. |

Both EXE layouts start with the full library and store the active library in one `config.json` file. Opening the EXE preserves an existing file. EXE recovery snapshots live under `%LOCALAPPDATA%\UUC-ah\backups`. If you replace an older EXE release, keep your existing `config.json` to carry over your edits.

### Switch Python Libraries

1. Close the Python app and open its source `config` folder.
2. If `config.json` exists, rename it to an unused name such as `config.saved.json` to keep your current library and edits.
3. Rename [`config.full.json`](config/config.full.json) for the full library or [`config.sample.json`](config/config.sample.json) for the sample library to `config.json`. To keep both original filenames available, make a copy of your chosen file and rename the copy.
4. Restart `main.py`. To restore a saved library, move the current file aside and rename your saved file to `config.json`.

Python source runs use the `config/backups` subfolder for Recover.

## Try the Widget Lab

Launch `py -3 widget_lab.py` as shown in the [Python instructions](README.md#clone-and-run-with-python). On **CONTROLS**, try the command buttons, move/edit/remove icons, mode lights, and transfer arrows. Switch to **CONVERT**, **DISTRIBUTE**, or **CONFIGURE** to use the same widgets with a sample library. In the lab, **Save** publishes the sample for the current session, while **Recover** restores the original sample to the working copy.

![The Widget Lab Controls tab showing command and editor buttons, transfer mode panels, and arrow pairs](md_assets/widget-lab.jpg)
