# Workstation setup

For a running **Debian 13 (trixie), amd64 KDE system**. Review the selected
components before installing. Run from your own desktop account through sudo;
the script resolves your home from the account database, not root's environment.

```bash
bash setup.sh --personal --dry-run
sudo bash setup.sh --personal
sudo bash setup.sh --work
sudo bash setup.sh --personal --only=folders,date-locale,panel,shortcuts
sudo bash setup.sh --work --without-latex --yes
```

Work defaults exclude Signal, QGIS, Wine, Therion/Survex, and personal Git identity.
Spotify stays installed but is not pinned to the panel. Signal and QGIS cannot be
enabled in work mode. Other
`--with-NAME` and `--without-NAME` flags override defaults, regardless of their
position. `--only=NAME,NAME` starts with just those components; overrides still
apply. Disabling a component skips its setup;
it does not uninstall software, undo configuration, or delete existing Git settings.

## Options

```
--personal / --work            Choose one profile (required)
--with-NAME / --without-NAME   Override a component's profile default
--only=NAME,NAME               Start with only these components enabled
--yes                          Answer yes to apt prompts
--dry-run                      Preview components and panel pins; make no changes
-h, --help                     Show help
```

Every component takes the form `--with-NAME` and `--without-NAME`; the names are
listed in the table below. Overrides apply after `--only`, so
`--only=panel --with-vscode` enables both. `--with-NAME` cannot re-enable Signal
or QGIS in the work profile.

## Components

`personal` enables every component. `work` enables the same set except the five
marked "off". `--only=NAME,NAME` enables nothing else.

| Component | Personal | Work | What it does |
| --- | --- | --- | --- |
| `base` | on | on | Build/Python tooling: git, pip, venv, virtualenv, build-essential, headers (ssl, ffi, bz2, ncurses, readline, sqlite, lzma), tk, libgdal, cmake, trash-cli, Chromium, Cheese, GParted |
| `gimp` | on | on | Installs GIMP (raster image editor) |
| `artcraft` | on | on | Installs the latest amd64 ArtCraft Launcher and PhotoCraft `.deb` packages from GitHub releases (SHA256-verified) |
| `freecad` | on | on | Installs FreeCAD (3D parametric CAD) |
| `klayout` | on | on | Installs KLayout (IC/mask layout viewer and editor); pinned to the panel in work only |
| `latex` | on | on | Installs `latexmk` and `texlive-full` |
| `cave` | on | **off** | Installs Therion and Survex (cave survey) |
| `uv` | on | on | Installs uv to `~/.local/bin/uv` via its official installer |
| `oomd` | on | on | Installs and starts `systemd-oomd`, keeping Debian's vendor policy |
| `zram` | on | on | Installs `zram-tools`; lz4, 50% of RAM, priority 100 |
| `inotify` | on | on | Sets `fs.inotify.max_user_instances=1024` and persists it |
| `folders` | on | on | Lowercase XDG folders, merge/remove rules, and the KDE Places sidebar |
| `wine` | on | **off** | Adds i386 multiarch, installs `wine` and `wine32:i386` |
| `keyd` | on | on | Installs keyd and writes `/etc/keyd/default.conf` |
| `shell-path` | on | on | Adds `~/.local/bin` to PATH in the managed `.bashrc` block |
| `claude` | on | on | Installs Claude Code via `https://claude.ai/install.sh` |
| `codex` | on | on | Installs Node/npm, then `@openai/codex` globally to `/usr/local` |
| `agy` | on | on | Installs the Antigravity CLI via `https://antigravity.google/cli/install.sh` |
| `signal` | on | **off** | Adds Signal's apt repo and key, installs `signal-desktop` |
| `qgis` | on | **off** | Adds the QGIS repo/key, installs `qgis` and `qgis-plugin-grass` |
| `git` | on | on | Sets `init.defaultBranch=master` and `pull.rebase=false` |
| `git-identity` | on | **off** | Sets the personal `user.name` and `user.email` |
| `gh` | on | on | Adds GitHub CLI's repo/key and installs `gh` |
| `spotify` | on | on | Adds Spotify's repo/key, installs `spotify-client`; pinned to the panel in personal only |
| `anaconda` | on | on | Pinned Anaconda3 2025.12-2 (SHA256-verified) into `~/anaconda3` |
| `python-packages` | on | on | NumPy, SciPy, Matplotlib, pandas, ipympl, gdsfactory in `~/.venvs/base` |
| `prince` | on | on | Installs the pinned Debian 13 Prince 16.2 package |
| `typst` | on | on | Installs the latest amd64 Typst binary to `~/.local/bin/typst` |
| `vscode` | on | on | Adds Microsoft's repo/key and installs `code` |
| `vscode-tabs` | on | on | `Ctrl+Tab` / `Ctrl+Shift+Tab` switch editor tabs in VSCode |
| `zed` | on | on | Installs Zed via `https://zed.dev/install.sh` |
| `zed-tabs` | on | on | `Ctrl+Tab` / `Ctrl+Shift+Tab` switch panes in Zed |
| `konsole-tabs` | on | on | `Ctrl+Tab` / `Ctrl+Shift+Tab` switch Konsole tabs |
| `date-locale` | on | on | Sets the KDE LC_TIME format to `en_CA.UTF-8` (`yyyy-mm-dd`) |
| `animations` | on | on | Sets `AnimationDurationFactor=0.25` so animations run 4x faster |
| `panel` | on | on | Replaces the bottom panel's pins (see below) |
| `shortcuts` | on | on | Nine virtual desktops plus window/launcher shortcuts |

`git`, `panel`, and `shortcuts` are the only components that change a running
desktop session. Everything else is either a package installation or a config
file write.

System packages, repositories, keyd, zram, and systemd services run as root.
Personal installers, Git settings, folders, Python, and KDE settings run as the
sudo caller. Each component installs its runtime prerequisites even if `base`
is disabled. Common bootstrap tools are always installed. Package installation
is interactive unless `--yes` is supplied; uv/pip installation and the Anaconda
batch installer run without package confirmation prompts.

The script stops on failure. Rerun the same command after resolving the error.
System config files and edited user files receive a `.before-system-setup`
backup on their first change. Repeated package installation may update packages;
versions are not universally locked. Existing Anaconda is reused. Anaconda and
Prince download versions are pinned in `setup.sh`; update them deliberately.
Existing unsupported or broken third-party apt repositories can prevent the
initial `apt-get update` and must be repaired first.

## Python and terminals

Scientific packages (NumPy, SciPy, Matplotlib, pandas, ipympl, gdsfactory) use
**uv's `~/.venvs/base`**, with Python 3.12 when creating a new environment.
The system Python and conda base are not modified by pip. The `python-packages`
component requires `uv` to be enabled, or already installed at `~/.local/bin/uv`.
The managed `.bashrc` block activates the environment in new interactive Bash
terminals unless another virtualenv or conda environment is active. Existing
unrelated `.bashrc` content is preserved. No interactive startup file is sourced
by the root installer.

```bash
source ~/.venvs/base/bin/activate  # use immediately in the current terminal
uv pip list --python ~/.venvs/base/bin/python
deactivate
```

uv-created environments need not contain pip. Anaconda remains a separate optional component at `~/anaconda3`.
When scientific Python is configured, automatic activation of conda base is
disabled so it does not compete with uv. Explicit `conda activate NAME` remains
available after opening a new terminal.

## Desktop and folders

Folder setup renames Desktop, Documents, Downloads, and Pictures to lowercase.
If both spellings exist, the capitalized folder is merged into the lowercase one;
it refuses (before moving anything) if any file name would be overwritten.
Videos, Templates, Public, and Music are removed only when empty; populated
folders remain intact. Their XDG entries point at the home directory to prevent
recreation. Unknown user-directory entries and comments are preserved.
The Dolphin/KDE Places sidebar shows the lowercase names, points at the lowercase folders, adds ~/src, and hides Music
and Videos (KDE's user-places.xbel; a backup is kept). It is skipped until KDE
has created that file on the first login.

Panel setup replaces the bottom task manager's pins with the default file
manager, Konsole, Firefox, VSCode (enabled), and Zed, in that order, followed by
KLayout (work and enabled), QGIS (personal and enabled), and Spotify (personal
and enabled). KLayout and Spotify are each installed in both profiles but pinned
in one only, so the other profile keeps the app available without adding it to
the panel. The file manager is pinned once, through KDE's
`preferred://filemanager` entry, so it follows whichever file manager is set as
default; Dolphin is not pinned separately.
Firefox is assumed to come with the KDE installation; Firefox ESR and Firefox
launcher names are supported. VSCode uses Microsoft's `com.microsoft.VSCode.desktop`
when `code.desktop` is absent, since the `code` package ships only the former.
Zed is pinned as `dev.zed.Zed.desktop`, the launcher ID its own installer writes
to `~/.local/share/applications`. Optional pins (VSCode, Zed, KLayout, QGIS,
Spotify) are added only when the launcher is actually present, so a partial run
such as `--only=panel` still pins apps that are already installed rather than
dropping them; a pin never points at a missing launcher. A panel config backup is saved.
If no suitable bottom panel exists, the helper reports that and retains its
startup entry; it does not create a panel or change its layout.

The `shortcuts` component configures nine KDE virtual desktops in one row.
Win+1 through Win+9 switch to the corresponding desktop when it exists, and
Win+Shift with the same number keys moves the active window there on a US
keyboard layout. These desktop shortcuts take over the matching Plasma
task-manager bindings.

The `animations` component sets `AnimationDurationFactor=0.25` in
`~/.config/kdeglobals` (`[KDE]`) so KDE/KWin animations run 4x faster, and
reloads KWin if a session is running.

KDE window shortcuts are Win+Up to maximize, Win+Down to minimize,
Win+Shift+arrows to move to a monitor in that direction, and Win+Left/Right to
tile. Ctrl+Alt+F opens Dolphin. Competing default window bindings are cleared.
Calculator and activity-switching bindings are not migrated; other shortcuts
remain unchanged.
A failed assignment attempts to restore the previous bindings.

Panel and shortcut helpers apply to a running KDE session when available;
otherwise a one-time autostart entry applies them at login and removes itself
only after success. Panel pins are applied to the running desktop by restarting
plasmashell through its systemd user unit (`systemctl --user restart
plasma-plasmashell`), so the pins appear immediately with no logout. The
restart is skipped when no session bus is present, since the queued autostart
entry applies the pins at login instead. Writing the launcher list through
Plasma's scripting API is not enough on its own: the task manager reads its
launcher list once at construction and does not re-read it for an external
config write, so the pins stay invisible until the shell starts again.
The date locale is English (Canada), which this system's Qt
and glibc both format as `yyyy-mm-dd`. Other regional formats are preserved;
log out and back in for the date locale to apply.

The keyd config intentionally swaps Caps Lock/left Control and maps global
Shift+Space to underscore. zram uses lz4, 50% of RAM on demand, and swap priority
100. Debian's supplied systemd-oomd policy is retained. New zram settings take
effect on reboot if the service is already active; setup does not swap off a
busy device.

The inotify component sets `fs.inotify.max_user_instances` to 1024 immediately
and persists it in `/etc/sysctl.d/99-inotify.conf` for subsequent boots. It is
enabled in both profiles; use `--without-inotify` to skip it. The watch limit
is unchanged.

The `vscode-tabs` component configures VSCode's `~/.config/Code/User/keybindings.json`
so `Ctrl+Tab` and `Ctrl+Shift+Tab` switch to the next (right) and previous (left)
editor tab like browser tabs. The `zed` component installs Zed using its official
installer (`https://zed.dev/install.sh`), and `zed-tabs` configures `~/.config/zed/keymap.json`
(`Pane` bindings for `ctrl-tab` / `ctrl-shift-tab`) the same way. The `konsole-tabs`
component configures Konsole's `~/.local/share/kxmlgui5/konsole/konsoleui.rc` the same way
(clearing `last-used-tab` and `last-used-tab-reverse` and binding `next-tab`/`previous-tab`
to `Ctrl+Tab` and `Ctrl+Shift+Tab`). The `typst` component installs the latest official Linux amd64 Typst binary into
`~/.local/bin/typst` (and can be updated later with `typst update`). All of these are enabled in both
profiles; use `--without-typst`, `--without-vscode-tabs`, `--without-zed`,
`--without-zed-tabs`, or `--without-konsole-tabs` to skip them.

## Checks

These checks do not install software or alter live desktop settings:

```bash
bash -n setup.sh setup-user.sh kde-panel.sh
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests
```

Shortcut tests require Debian's `python3-dbus` and `python3-pyqt6`. Tests use
temporary homes and mocked desktop/installer services; a full fresh-system
installation is not exercised by them.

## Porting to another distribution or release

Search the scripts and `qgis.sources` for `PORTABILITY` comments before adapting
this to Ubuntu or a later Debian release. The OS/architecture guard deliberately
rejects those hosts. The comments identify repository suite and vendor URL pins,
Debian-specific package names, amd64-only downloads, the Debian 13 Prince build,
systemd/zram implementation choices, Bash startup configuration, and Plasma 6
APIs/tools. Changing the OS guard alone is insufficient.
