# AIESP · Waveshare materials

Source assets and reproducible material indexes for [AIESP/web](https://github.com/AIESP/web).

- [Controllers](runtime/controllers/): 407 primary product indexes, with exact mechanical variants recorded under their parent.
- [Accessories](runtime/accessories/): 0 indexes; this directory remains reserved when empty.
- [Shared model owners](runtime/shared/model-owners.json): one model can serve multiple catalog identities.
- [Runtime materials](runtime/): geometry, textures, reference photographs, knowledge and provenance.
- [Rebuild sources](sources/): manufacturer CAD, source archives, model plans and additional references.

Both material layers are versioned in this repository. The parent pins this repository at `materials/waveshare` and verifies each manifest/object hash before assembling ordinary files into the static site and build tools. Root product/accessory catalogs remain canonical in AIESP/web.

```sh
git clone --recurse-submodules https://github.com/AIESP/web.git
cd web
python3 tools/material-workspace.py assemble --profile runtime
# For complete source/evidence reconstruction:
python3 tools/material-workspace.py assemble --profile full
```

The imported material bytes derive from legacy source snapshot `cecd0261cfd5f05d47d45057b28a7e3cb8215149` of `zhuzhe1983/esp-online-tester`; this is a local integrated snapshot identifier, not a claim that the old remote contains that commit. No old Git history is imported. Model coordinates, original source URLs, timestamps, hashes and per-file rights are retained. Catalog/index presence is separate from firmware or physical acceptance.

The root MIT license preserves upstream project attribution for its indexing/tooling. Manufacturer CAD, photographs, documentation, fonts and other third-party materials retain the rights identified in their source receipts and license files.
