# Decode the glucosamine story image

This folder is a temporary text workaround so the binary hero image can be added to `story-leisure-glucosamine-dementia`. It is not part of the published site.

## Target file

- Decode `glucosamine-dementia.jpg.b64` to repo-root `glucosamine-dementia.jpg`
- Dimensions: 1280x720
- Size: 113528 bytes
- sha256: `98168b60879c932802df451df8516975fa30b75dbdf369899a1fda85c71556ed`
- Then delete the `_glu_b64` folder

The base64 is a single file, standard 76-column wrapped ASCII.

## Decode and verify

```bash
python3 - <<'PY'
import base64, hashlib, pathlib, shutil
src = pathlib.Path('_glu_b64/glucosamine-dementia.jpg.b64')
data = base64.b64decode(src.read_text())
assert len(data) == 113528, len(data)
digest = hashlib.sha256(data).hexdigest()
assert digest == '98168b60879c932802df451df8516975fa30b75dbdf369899a1fda85c71556ed', digest
pathlib.Path('glucosamine-dementia.jpg').write_bytes(data)
shutil.rmtree('_glu_b64')
print('wrote glucosamine-dementia.jpg', len(data), digest)
PY
```

Do not merge this branch or open a PR until `glucosamine-dementia.jpg` is in the repo root and `_glu_b64` has been removed.
