# Bio Card

The **bio** feature renders a profile card from ordered JSON rows and can output
either:
- dual-theme SVG files (`bio-card-light.svg`, `bio-card-dark.svg`), or
- a text/HTML snippet inserted between README markers.

Shared-kernel dependencies used by bio:
- `repo/core/shared/svg.py` for XML escaping
- `repo/core/shared/snippets.py` for `<picture>` block generation
- `repo/core/shared/markup.py` for monospace HTML wrapping
- `repo/core/shared/extrusion/` for box border styles

## Inputs

| Input | Description | Default |
| --- | --- | --- |
| `card` | Must be `bio` | – |
| `token` | GitHub token (global requirement) | – |
| `actor` | Repository owner / fallback username | empty |
| `username` | Override username/title fallback | `actor` |
| `readme_path` | README path for marker updates | `README.md` |
| `bio_output_mode` | `vector` or `text` | `vector` |
| `bio_rows` | JSON array of row objects | required for useful output |
| `bio_title` | Title at top of card | `username` |
| `bio_update_readme` | Patch README markers after render | `true` |
| `bio_start_marker` | Start marker for bio section | `<!--START_SECTION:bio-->` |
| `bio_end_marker` | End marker for bio section | `<!--END_SECTION:bio-->` |
| `bio_svg_light_file` | Light theme SVG output file | `bio-card-light.svg` |
| `bio_svg_dark_file` | Dark theme SVG output file | `bio-card-dark.svg` |

## `bio_rows` Schema

JSON array preserving order:

```json
[
  {"label":"age","value":"22"},
  {"label":"location","value":"toronto, ca","align":"right","pad":2},
  {"label":"learning","value":"infra", "prefix":"// "}
]
```

Row object fields:
- `label` (required string)
- `value` (required string)
- `align` (`left` or `right`, default `left`). Right-aligned values line up with each other at the right edge of the widest right-aligned value
- `pad` (0 to 8, default `1`). Minimum gap in cells between the label and value columns. Columns are shared by all rows, so the largest `pad` (at least 3) applies to every row
- `prefix` (string, default `"// "`)

Values longer than 40 cells wrap onto continuation lines that stay in the value column. Text mode renders the same layout as a box-drawing card with a back box

## Workflow Example

```yaml
- name: Bio card
  uses: akuwuh/re-po@v1
  with:
    card: bio
    token: ${{ secrets.GITHUB_TOKEN }}
    actor: ${{ github.repository_owner }}
    bio_rows: >
      [{"label":"age","value":"22"},{"label":"location","value":"toronto, ca"}]
    bio_output_mode: vector
    bio_update_readme: true
```
