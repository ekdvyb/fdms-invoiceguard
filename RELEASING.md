# Releasing FDMS InvoiceGuard

Everything here uses the GitHub CLI (`gh`) plus plain `git`. The repository is
private, so every command below assumes you are signed in as **ekdvyb**.

## One-time setup

```bash
# Install git + GitHub CLI (Debian/Ubuntu)
sudo apt install git
# Fedora/RHEL: sudo dnf install git gh

# Log in once. Opens a browser and stores a token for this machine.
gh auth login --hostname github.com --git-protocol https --web --scopes "repo,workflow"
gh auth status
```

If `gh` is not in your package repository, download the standalone binary:

```bash
mkdir -p ~/.local/bin
# pick the latest version from https://github.com/cli/cli/releases
curl -sL https://github.com/cli/cli/releases/latest/download/gh_*_linux_amd64.tar.gz | tar xz
cp gh_*_linux_amd64/bin/gh ~/.local/bin/
```

## First push (already done for v4.1.0)

```bash
cd "FDMS DEV"
git init
git add .
git commit -m "FDMS InvoiceGuard v4.1.0"
gh repo create fdms-invoiceguard --private --source=. --remote=origin --push
```

## Cut a new release

1. **Bump the version** in these places so the binaries agree with the tag:
   * `packaging/windows/installer.iss` → `#define AppVer "4.1.0"`
   * `packaging/windows/build_windows.bat` → filename in the final `echo`
   * `packaging/linux/build_deb.sh` / `build_rpm.sh` → `VER="${VERSION:-4.1.0}"`
   * `packaging/linux/fdms-invoiceguard.spec` → `Version:` fallback and `%changelog`
   * `README.md` → the Download table

2. **Run the tests** (no SQL Server needed):

   ```bash
   python3 tests/test_core.py
   ```

3. **Build locally** (optional — CI builds the Windows installer and Linux
   packages for you, but local builds are faster to smoke-test):

   ```bash
   bash packaging/linux/build_deb.sh
   bash packaging/linux/build_rpm.sh          # needs rpmbuild
   # Windows: packaging\windows\build_windows.bat
   ```

4. **Commit and tag**:

   ```bash
   git add -A
   git commit -m "Release v4.2.0"
   git tag -a v4.2.0 -m "FDMS InvoiceGuard v4.2.0"
   git push origin main
   git push origin v4.2.0
   ```

   Pushing the `v*` tag starts `.github/workflows/build.yml`, which builds
   `FDMS_InvoiceGuard_Setup_*.exe`, `*.deb` and `*.rpm` and attaches them as
   workflow artifacts.

5. **Create the GitHub Release** and attach the packages:

   ```bash
   gh release create v4.2.0 \
     dist/fdms-invoiceguard_4.2.0_all.deb \
     dist/fdms-invoiceguard-4.2.0-*.noarch.rpm \
     dist/FDMS_Dashboard_xampp_4.2.0.zip \
     --title "FDMS InvoiceGuard v4.2.0" \
     --notes-file RELEASE_NOTES.md
   ```

   To pull the CI-built Windows installer instead of building it yourself:

   ```bash
   gh run list --workflow build.yml --limit 1
   gh run download <run-id> --name windows --dir dist
   gh run download <run-id> --name linux   --dir dist
   gh release upload v4.2.0 dist/*
   ```

6. **Verify** the release page:

   ```bash
   gh release view v4.2.0
   ```

## Notes

* `dist/` is git-ignored on purpose. Binaries live on the Releases page, not in
  the repository, so the clone stays small.
* Never commit `dashboard/config.php` or any SQL password. `config.sample.php`
  is the template that ships.
* The repository is **private** because `app/branches.json` contains the
  internal `10.10.x.x` branch IPs and real database/table names. If you ever
  make it public, strip that file first.
