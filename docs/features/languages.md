# Languages Card

The **languages** feature computes a language breakdown for the target user,
applies basic filtering (exclusions, minimum percentage, max language count),
and either updates a README snippet (text mode) or renders two SVG assets
(`langs-mono-light.svg`, `langs-mono-dark.svg`).

## Sources

`languages_source` picks what the percentages measure:

- **`repos`** (default): GitHub's language bytes summed over repositories the
  user owns. If the token belongs to the user, private repos are included
  (disable with `languages_include_private: "false"`). Org repos can be added
  with `languages_include_orgs`, limited to ones the user has contributed to.
  Each repo counts in full, including code written by other people.
- **`contributions`**: lines the user *added* in their own non-merge commits
  on each repo's default branch, the same commits GitHub's contribution graph
  counts. Repos are discovered from the contribution graph (catches merged PRs to
  other people's public repos) plus, when the token belongs to the user, every
  repo the token can access (own, collaborator, org member), since the graph omits
  private repos. Languages come from file extensions; vendored/generated
  paths (`node_modules/`, `dist/`, lockfiles, `*.min.js`, ...) and data/prose
  files (JSON, YAML, Markdown) are ignored. Commits must be authored with an email
  linked to the account.

  Contributions mode makes roughly one API request per commit, so a user
  with ~2,000 commits uses ~2,000 of the token's 5,000 requests/hour. If the
  rate limit is hit, the run fails instead of publishing partial numbers.

For private repos the token needs the classic `repo` scope (or a fine-grained
token with read access to Contents and Metadata on those repos). For orgs that
enforce SAML SSO, authorize the token for the org.

## Inputs

| Input | Description | Default |
| --- | --- | --- |
| `card` | Must be `languages` | – |
| `token` | GitHub token; `repo` scope to include private repos | – |
| `actor` | Repository owner / fallback username | empty |
| `username` | Override for the analyzed account | `actor` |
| `readme_path` | README to update when in text mode | `README.md` |
| `languages_output_mode` | `vector` or `text` | `vector` |
| `languages_max_languages` | Limit of languages displayed (number or quoted string) | unset |
| `languages_excluded_languages` | Comma-separated values | `JavaScript,HTML,CSS,SCSS` |
| `languages_extra_excluded_languages` | Additional exclusions | unset |
| `languages_min_percentage` | Drop languages below this percentage | unset |
| `languages_start_marker` | README start marker | `<!--START_SECTION:languages-->` |
| `languages_end_marker` | README end marker | `<!--END_SECTION:languages-->` |
| `languages_username` | Override the analyzed username | inherits `username` input |
| `languages_source` | `repos` or `contributions` (see above) | `repos` |
| `languages_include_private` | Count private repos when the token belongs to the user | `true` |
| `languages_include_orgs` | `repos` source only: comma-separated orgs whose contributed repos count | unset |

## Outputs

- `langs-mono-light.svg` and `langs-mono-dark.svg` (vector mode).
- README section replaced between the configured markers (text mode).
- Console log summarising the files that changed.

## Internal Architecture Notes

- `domain/` and `infrastructure/` remain languages-specific bounded contexts.
- Shared rendering primitives (extrusion styles, XML escaping, snippet helpers)
  are consumed from `repo/core/shared/`.
- The feature runner path is `repo/features/languages/generate_languages.py`,
  which maps inputs into `LanguagesRequest` and executes the use case.

## Workflow Examples

### Using the GitHub Action (recommended)

```yaml
- name: Languages card
  uses: akuwuh/re-po@v1
  with:
    card: languages
    token: ${{ secrets.GITHUB_TOKEN }}
    actor: ${{ github.repository_owner }}
    languages_output_mode: vector
    languages_max_languages: 6
    languages_excluded_languages: "HTML,CSS"
```

### Using the CLI directly

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: '3.x'

- name: Install re-po
  run: |
    python -m pip install --upgrade pip
    pip install "git+https://github.com/akuwuh/re-po.git"

- name: Generate languages card
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    GITHUB_ACTOR: ${{ github.repository_owner }}
  run: |
    generate-languages \
      --option output_mode=vector \
      --option max_languages=6 \
      --option excluded_languages=HTML,CSS
```

Add the following snippet to your README when using vector mode:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="langs-mono-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="langs-mono-light.svg">
  <img alt="Language Statistics" src="langs-mono-light.svg">
</picture>
```

