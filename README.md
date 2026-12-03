# sunsets
A collection of sunsets in one picture.

[View the collection](https://tcrouzet.github.io/sunsets/).

Run `python3 scripts/server.py` on the Mac that holds the photo archive to curate the selection at `http://127.0.0.1:8765/`. Removing a photo updates the selection and preserves the original file.

Run the tests with `python3 -m unittest discover -s scripts`.

Run `./git.sh` after curating to rebuild the public pages, commit changes and push to `main`. GitHub Pages serves the read-only site from `docs/`. The catalogue includes the verified public image URLs. Files and directories whose names start with an underscore stay local.
