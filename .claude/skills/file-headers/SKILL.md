---
name: file-headers
description: Copyright and license header to put at the top of every Python file of gtimelog2odoo. Use when creating or moving a Python file, package or test.
---

# File headers

Every `.py` file (package and tests) starts with:

```python
# Copyright <year> Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).
```

`<year>` is the year the code was **originally** created, not the year of a move, split or rename:

- brand new file: current year
- file moved or renamed with `git mv`: `git log --follow --diff-filter=A --format=%ad --date=format:%Y -- <file> | tail -1`
- file split out of another one: the year of the file the code came from (`git log` on the original)

Keep the header on top, followed by a blank line, then the imports. The license text is in `LICENSE` (MIT).
