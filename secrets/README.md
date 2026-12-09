# Secrets (sops + age)

Plaintext secrets never enter git. Only files named `*.sops.yaml` are committed, and only in
encrypted form.

- Encrypt: `sops --encrypt --in-place secrets/<name>.sops.yaml` (the recipient comes from `.sops.yaml`).
- Decrypt for a run: `sops exec-env secrets/<name>.sops.yaml '<command>'`. The private key is read from
  `SOPS_AGE_KEY_FILE` on the machine that runs the command; no secret is printed.
- Keys used here: `HC_PING_KEY` (Healthchecks ping key) and `SENTRY_DSN`. Both are read from the
  environment at start (`app/shared/config/settings.py`); `.env` is for local development only.
- A new secret: add it to a `*.sops.yaml` file, encrypt, commit the encrypted file.
- Rotation: decrypt, change the value, encrypt, deploy; the old value is revoked at its provider.

Anything in this folder that is not `*.sops.yaml` or this README is ignored by git.
