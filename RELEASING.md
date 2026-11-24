# Releasing FDMS InvoiceGuard

The repository is private; publish from a machine signed in as **ekdvyb**. The XAMPP dashboard was removed in 4.2.1 — releases are desktop-only.

## One-time setup

```bash
sudo apt install git gh                 # Fedora/RHEL: sudo dnf install git gh
gh auth login --hostname github.com --git-protocol https --web --scopes "repo,workflow"
gh auth status
```

## Cut a release (4.2.2)

1. **Check the version everywhere.** The runtime version lives in `app/fdms_core.py` (`APP_VERSION`). Packaging defaults: `packaging/windows/installer.iss`, `packaging/windows/build_windows.bat`, `packaging/linux/build_deb.sh`, `packaging/linux/build_rpm.sh`, `packaging/linux/fdms-invoiceguard.spec`. Update `README.md` and `RELEASE_NOTES.md` too.

2. **Run the tests** (no SQL Server needed):

   ```bash
   python3 tests/test_core.py
   ```

3. **Commit and tag**:

   ```bash
   git add -A
   git commit -m "Release v4.2.2"
   git tag -a v4.2.2 -m "FDMS InvoiceGuard v4.2.2"
   git push origin main
   git push origin v4.2.2
   ```

4. **Let CI publish.** Pushing the `v*` tag runs `.github/workflows/build.yml`: tests, Windows installer (`FDMS_InvoiceGuard_Setup_4.2.2.exe`), Debian `.deb`, Fedora/RHEL `.rpm`, then the source zip and `SHA256SUMS` are attached to a new GitHub Release automatically. Watch it:

   ```bash
   gh run watch
   gh release view v4.2.2
   ```

   `workflow_dispatch` builds the same packages as workflow artifacts without creating a release (supply the `version` input when the tag is absent).

## Building locally (optional)

```bash
bash packaging/linux/build_deb.sh
bash packaging/linux/build_rpm.sh        # needs rpmbuild
bash packaging/build_release.sh          # source zip + SHA256SUMS
# Windows: packaging\windows\build_windows.bat
```

Then upload the assets by hand if needed:

```bash
gh release create v4.2.2 dist/release/* \
  --title "FDMS InvoiceGuard v4.2.2" --notes-file RELEASE_NOTES.md
# or, if the release already exists:
gh release upload v4.2.2 dist/release/* --clobber
```

## Notes

- `dist/` is git-ignored: binaries live on the Releases page, not in git.
- Never commit a SQL password or a local `settings.json`.
- `app/branches.json` contains internal `10.10.x.x` addresses and real database names — keep the repository private.
- The Inno Setup `AppId` is deliberately stable across patch releases so Windows upgrades replace the existing installation.
