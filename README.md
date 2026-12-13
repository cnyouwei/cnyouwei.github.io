# [Wei You’s research website](https://cnyouwei.github.io/)

Python 3.12 and Jinja build this static site from JSON and Markdown.

## Local preview

Create a virtual environment with `python -m venv .venv`. Activate it with
`.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash.

```sh
python -m pip install --require-hashes -r requirements.txt
python build.py --serve
```

Open [localhost:8000](http://127.0.0.1:8000). Restart after edits.
For a one-time build, `python build.py` replaces `dist/` and checks content, links, PDFs and metadata.

## Where to edit

| Content | Source |
| --- | --- |
| Profile, talks, students | `data/profile.json`, `data/talks.json`, `data/team.json` |
| Papers | `data/papers.json` · Venue badges in `builder/papers.py` |
| Courses | `data/teaching.json` · Set `published` to `true` for a course page |
| Blog | `data/blog/YYYY-MM-DD-slug.md` · Include `title`, `date` and `summary` in front matter |
| CV | Compile `CV.tex` separately and commit the updated `CV.pdf` |
| Layout, styles, scripts, files | `templates/site/`, `static/`, `assets/` |

**Working papers** use `updated` for ordering. Store the status phrase and venue separately,
such as `"status": "Under review at"` and `"venue": "Operations Research"`.

**Courses** can share a `default_link_url` and `default_link_label`.
Use `"page": 42` for a chapter in that PDF or `link_url` for a separate file.

## GitHub Pages

Pushes to the default branch build and deploy. Pull requests add Python and offline browser tests.
[Manual runs](https://github.com/cnyouwei/cnyouwei.github.io/actions/workflows/pages.yml) also check live renderers and responsive layouts, then deploy if on the default branch.

<details>
<summary>Optional local tests and dependency updates</summary>

Run tests after building. Only the final test uses external renderers.

```sh
python -m unittest discover -s tests
python -m pip install --require-hashes -r requirements-dev.txt
python -m playwright install --only-shell chromium
python tests/browser_smoke.py
python tests/browser_smoke.py --live-dependencies
```

After editing `.in` files, regenerate the runtime lock first.

```sh
python -m pip install pip-tools==7.5.3
python -P -m piptools compile --generate-hashes --strip-extras -o requirements.txt requirements.in
python -P -m piptools compile --generate-hashes --strip-extras -o requirements-dev.txt requirements-dev.in
```

</details>
