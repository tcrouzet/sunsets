# sunsets
A collection of sunsets in one picture.

[View the collection](https://tcrouzet.github.io/sunsets/).

Run `python3 scripts/server.py` on the Mac that holds the photo archive to curate the selection at `http://127.0.0.1:8765/`. Removing a photo updates the selection and preserves the original file.

Run the tests with `python3 -m unittest discover -s scripts`.

Run `./git.sh` after curating to commit and push to `main`. GitHub Actions builds the public site from `web/`, the catalogue and the saved selection. The build runs on Linux and reads thumbnails, colour measurements, image fingerprints, English captions and public URLs from `couchers-de-soleil.csv`. The original photos are only needed when curating or adding images. Run `python3 scripts/spirale.py` to prepare catalogue entries after adding or replacing originals. Files and directories whose names start with an underscore stay local.
