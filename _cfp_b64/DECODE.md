# Decode the CFP bracket image

This folder is a temporary text workaround so the binary hero image can be added to `story-sports-cfp-bracket`. It is not part of the published site.

## Target file

- Decode `cfp-bracket.jpg.b64` to repo-root `cfp-bracket.jpg`
- Dimensions: 1280x720
- Size: 109,432 bytes
- sha256: `595f833215fec339097f0da51e8de68936b35f8464babbe1c465c924a27caff0`
- Then delete the `_cfp_b64` folder

The base64 is a single file, standard 76-column wrapped ASCII.

## Decode and verify

```bash
python3 - <<'PY'
import base64, hashlib, pathlib, shutil
src = pathlib.Path('_cfp_b64/cfp-bracket.jpg.b64')
data = base64.b64decode(src.read_text())
assert len(data) == 109432, len(data)
digest = hashlib.sha256(data).hexdigest()
assert digest == '595f833215fec339097f0da51e8de68936b35f8464babbe1c465c924a27caff0', digest
pathlib.Path('cfp-bracket.jpg').write_bytes(data)
shutil.rmtree('_cfp_b64')
print('wrote cfp-bracket.jpg', len(data), digest)
PY
```

Do not merge this branch or open a PR until `cfp-bracket.jpg` is in the repo root and `_cfp_b64` has been removed.
