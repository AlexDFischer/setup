import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'setup.sh'
PANEL = SCRIPT.with_name('kde-panel.sh')


class ScriptTests(unittest.TestCase):
    def run_setup(self, *args):
        return subprocess.run(['bash', str(SCRIPT), *args], text=True, capture_output=True)

    def test_profile_only_pins_keep_their_component_installed(self):
        # Spotify and KLayout stay installed in both profiles but are each pinned
        # in one only: the component governs installation, the panel pin is
        # separate. Spotify is a personal pin, KLayout a work one.
        for profile in ('--personal', '--work'):
            result = self.run_setup(profile, '--dry-run')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('  spotify\n', result.stdout)
            self.assertIn('  klayout\n', result.stdout)
            self.assertEqual('  -> Spotify\n' in result.stdout, profile == '--personal')
            self.assertEqual('  -> KLayout\n' in result.stdout, profile == '--work')
        # Disabling a component suppresses both installation and its pin.
        result = self.run_setup('--personal', '--without-spotify', '--without-klayout', '--dry-run')
        self.assertNotIn('  spotify\n', result.stdout)
        self.assertNotIn('  klayout\n', result.stdout)
        self.assertNotIn('  -> Spotify', result.stdout)
        self.assertNotIn('  -> KLayout', result.stdout)
        # Overriding the profile does not add the other profile's pin back.
        result = self.run_setup('--work', '--with-spotify', '--dry-run')
        self.assertIn('  spotify\n', result.stdout)
        self.assertNotIn('  -> Spotify', result.stdout)

    def test_profiles_and_optional_pins(self):
        for profile in ('--personal', '--work'):
            result = self.run_setup(profile, '--dry-run')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('  spotify\n', result.stdout)
            self.assertEqual('  -> QGIS\n' in result.stdout, profile == '--personal')
            result = self.run_setup(profile, '--without-qgis', '--without-vscode', '--without-spotify', '--dry-run')
            self.assertNotIn('  -> QGIS', result.stdout)
            self.assertNotIn('  -> VSCode', result.stdout)
            self.assertNotIn('  -> Spotify', result.stdout)
        result = self.run_setup('--work', '--only=folders,shell-path', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  folders\n  shell-path\n')
        result = self.run_setup('--work', '--only=vscode-tabs', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  vscode-tabs\n')
        result = self.run_setup('--personal', '--without-vscode-tabs', '--dry-run')
        self.assertNotIn('  vscode-tabs\n', result.stdout)
        result = self.run_setup('--work', '--only=zed,zed-tabs,typst,agy', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  agy\n  typst\n  zed\n  zed-tabs\n')
        result = self.run_setup('--personal', '--without-zed', '--without-zed-tabs', '--without-typst', '--without-agy', '--dry-run')
        self.assertNotIn('  zed\n', result.stdout)
        self.assertNotIn('  zed-tabs\n', result.stdout)
        self.assertNotIn('  typst\n', result.stdout)
        self.assertNotIn('  agy\n', result.stdout)
        result = self.run_setup('--work', '--only=konsole-tabs', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  konsole-tabs\n')
        result = self.run_setup('--personal', '--without-konsole-tabs', '--dry-run')
        self.assertNotIn('  konsole-tabs\n', result.stdout)
        result = self.run_setup('--work', '--only=animations', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  animations\n')
        result = self.run_setup('--personal', '--without-animations', '--dry-run')
        self.assertNotIn('  animations\n', result.stdout)
        for profile in ('--personal', '--work'):
            result = self.run_setup(profile, '--dry-run')
            self.assertIn('  artcraft\n', result.stdout)
        result = self.run_setup('--work', '--only=artcraft', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  artcraft\n')
        result = self.run_setup('--personal', '--without-artcraft', '--dry-run')
        self.assertNotIn('  artcraft\n', result.stdout)
        for profile in ('--personal', '--work'):
            result = self.run_setup(profile, '--dry-run')
            self.assertIn('  gh\n', result.stdout)
        result = self.run_setup('--work', '--only=gh', '--dry-run')
        self.assertEqual(result.stdout, 'Profile: work\n  gh\n')
        result = self.run_setup('--personal', '--without-gh', '--dry-run')
        self.assertNotIn('  gh\n', result.stdout)

    def test_invalid_flags_and_forbidden_work_apps(self):
        for args in [(), ('--personal', '--work'), ('--work', '--with-qgis'), ('--work', '--only=signal'), ('--work', '--with-unknown')]:
            self.assertNotEqual(self.run_setup(*args, '--dry-run').returncode, 0)

    def test_failed_download_does_not_run_installer_or_later_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'executed'
            # Real shell failure semantics; no network or install commands run.
            code = '''source "$1"
curl() { printf 'touch "%s"\\n' "$2"; return 22; }
download example "$2/installer"
bash "$2/installer"
touch "$2/executed"
'''
            result = subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], capture_output=True)
            self.assertEqual(result.returncode, 22)
            self.assertFalse(marker.exists())

    def test_failed_key_does_not_write_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'target'
            code = '''source "$1"
work_directory=$2
download() { echo invalid > "$2"; }
gpg() { return 2; }
install_key example "$2/target"
touch "$2/later"
'''
            result = subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())
            self.assertFalse((Path(tmp) / 'later').exists())

    def test_anaconda_installer_filename_and_cleanup(self):
        # Exercise the actual user script without downloading/installing Anaconda.
        block = SCRIPT.read_text().split('    if has anaconda; then', 1)[1]
        block = block.split("<<'USER_SCRIPT'\n", 1)[1].split('\nUSER_SCRIPT', 1)[0]
        with tempfile.TemporaryDirectory(prefix='anaconda user ') as tmp:
            root = Path(tmp)
            fake = root / 'installer.sh'
            fake.write_text('''#!/bin/bash
case "$0" in *.sh) ;; *) exit 42 ;; esac
[[ $1 == -b && $2 == -p && $3 == "$HOME/anaconda3" ]] || exit 43
mkdir -p "$3/bin"
printf '#!/bin/bash\\nprintf "%%s\\n" "$*" > "$HOME/conda-args"\\n' > "$3/bin/conda"
chmod +x "$3/bin/conda"
''')
            prelude = r'''
curl() {
    cp "$HOME/installer.sh" "${@: -1}"
    printf '%s' "${@: -1}" > "$HOME/download-path"
}
sha256sum() { cat >/dev/null; return "${CHECKSUM_STATUS:-0}"; }
'''
            env = dict(os.environ, HOME=tmp)
            result = subprocess.run(['bash', '-seu'], input=prelude + block,
                                    env=dict(env, CHECKSUM_STATUS='1'), text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / 'anaconda3').exists())
            self.assertFalse(Path((root / 'download-path').read_text()).exists())
            subprocess.run(['bash', '-seu'], input=prelude + block,
                           env=env, text=True, capture_output=True, check=True)
            self.assertEqual((root / 'conda-args').read_text(), 'init bash\n')
            self.assertFalse(Path((root / 'download-path').read_text()).exists())

    def test_panel_receives_selected_apps_and_retries_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / 'qdbus6'
            fake.write_text('#!/bin/bash\nprintf "%s" "$4" > "$CAPTURE"\necho "${MOCK_RESULT:-setup-panel-ok}"\n')
            fake.chmod(0o755)
            startup = root / '.config/autostart/setup-kde-panel.desktop'
            startup.parent.mkdir(parents=True)
            data = root / '.local/share/applications'
            data.mkdir(parents=True)
            # Every optional launcher is present, so the flag decides the pin and
            # the assertions do not depend on what the test host has installed.
            for name in ('firefox-esr.desktop', 'com.microsoft.VSCode.desktop', 'dev.zed.Zed.desktop',
                         'klayout.desktop', 'org.qgis.qgis.desktop', 'spotify.desktop'):
                (data / name).write_text('[Desktop Entry]\n')
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(root/'.config'), XDG_DATA_HOME=str(root/'.local/share'), PATH=f'{root}:/usr/bin:/bin', CAPTURE=str(root/'script'))
            for profile, selected in [('personal', True), ('work', False)]:
                startup.write_text('queued')
                subprocess.run(['bash', str(PANEL), profile, '1', '0', '1'], env=env, capture_output=True, check=True)
                js = (root / 'script').read_text()
                self.assertEqual('applications:org.qgis.qgis.desktop' in js, selected)
                self.assertNotIn('applications:code.desktop', js)
                self.assertIn('applications:spotify.desktop', js)
                self.assertFalse(startup.exists())
            startup.write_text('queued')
            result = subprocess.run(['bash', str(PANEL), 'work'], env=dict(env, MOCK_RESULT='setup-panel-no-task-manager'), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(startup.exists())

    def test_panel_resolves_vscode_and_firefox_launcher_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / 'qdbus6'
            fake.write_text('#!/bin/bash\nprintf "%s" "$4" > "$CAPTURE"\necho setup-panel-ok\n')
            fake.chmod(0o755)
            data = root / '.local/share/applications'
            data.mkdir(parents=True)
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(root/'.config'), XDG_DATA_HOME=str(root/'.local/share'), PATH=f'{root}:/usr/bin:/bin', CAPTURE=str(root/'script'))
            # Microsoft's package ships the reverse-DNS name, not code.desktop.
            (data / 'com.microsoft.VSCode.desktop').write_text('[Desktop Entry]\n')
            (data / 'firefox.desktop').write_text('[Desktop Entry]\n')
            subprocess.run(['bash', str(PANEL), 'personal', '0', '1', '0'], env=env, capture_output=True, check=True)
            js = (root / 'script').read_text()
            self.assertIn('applications:com.microsoft.VSCode.desktop', js)
            self.assertNotIn('applications:code.desktop', js)
            # firefox.desktop takes precedence over firefox-esr.desktop when present.
            self.assertIn('applications:firefox.desktop', js)
            self.assertNotIn('firefox-esr.desktop', js)
            # A missing launcher is a hard error, never a silently blank pin. An
            # empty search path cannot satisfy the lookup, and the helper must
            # fail instead of writing a dangling launcher ID.
            (data / 'com.microsoft.VSCode.desktop').unlink()
            empty = root / 'empty-applications'
            empty.mkdir()
            result = subprocess.run(
                ['bash', str(PANEL), 'personal', '0', '1', '0'],
                env=dict(env, KDE_APPLICATION_DIRS=str(empty)), capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('launcher not found', result.stderr)

    def test_panel_pin_order_is_fixed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / 'qdbus6'
            fake.write_text('#!/bin/bash\nprintf "%s" "$4" > "$CAPTURE"\necho setup-panel-ok\n')
            fake.chmod(0o755)
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(root/'.config'), XDG_DATA_HOME=str(root/'.local/share'), PATH=f'{root}:/usr/bin:/bin', CAPTURE=str(root/'script'))
            # Provide every launcher so the pinned IDs are deterministic here and
            # do not depend on which packages the test host happens to have.
            data = root / '.local/share/applications'
            data.mkdir(parents=True)
            for name in ('firefox-esr.desktop', 'code.desktop', 'dev.zed.Zed.desktop',
                         'klayout.desktop', 'org.qgis.qgis.desktop', 'spotify.desktop'):
                (data / name).write_text('[Desktop Entry]\n')
            # Personal with every optional pin enabled, so the full order is visible.
            subprocess.run(['bash', str(PANEL), 'personal', '1', '1', '1'], env=env, capture_output=True, check=True)
            js = (root / 'script').read_text()
            order = js.split("writeConfig('launchers', '")[1].split("'")[0].split(',')
            self.assertEqual(order, [
                'preferred://filemanager',
                'applications:org.kde.konsole.desktop',
                'applications:firefox-esr.desktop',
                'applications:code.desktop',
                'applications:dev.zed.Zed.desktop',
                'applications:klayout.desktop',
                'applications:org.qgis.qgis.desktop',
                'applications:spotify.desktop',
            ])
            # The file manager is pinned exactly once, via preferred://.
            self.assertEqual(order.count('preferred://filemanager'), 1)
            self.assertNotIn('applications:org.kde.dolphin.desktop', order)

    def test_panel_restarts_shell_to_apply_pins(self):
        # The task manager only reads its launcher list at construction, so the
        # running shell must be restarted for pins to appear without a logout.
        # A failing restart must not fail the run: the pins are already saved.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / 'qdbus6'
            fake.write_text('#!/bin/bash\nprintf "%s" "$4" > "$CAPTURE"\necho setup-panel-ok\n')
            fake.chmod(0o755)
            systemctl = root / 'systemctl'
            systemctl.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "$CAPTURE_SYSTEMCTL"\nexit "${MOCK_SYSTEMCTL:-0}"\n')
            systemctl.chmod(0o755)
            data = root / '.local/share/applications'
            data.mkdir(parents=True)
            for name in ('firefox-esr.desktop', 'dev.zed.Zed.desktop', 'klayout.desktop',
                         'spotify.desktop'):
                (data / name).write_text('[Desktop Entry]\n')
            env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(root/'.config'),
                       XDG_DATA_HOME=str(root/'.local/share'),
                       PATH=f'{root}:/usr/bin:/bin', CAPTURE=str(root/'script'),
                       CAPTURE_SYSTEMCTL=str(root/'systemctl.log'))
            result = subprocess.run(['bash', str(PANEL), 'personal', '0', '0', '1'],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('--user restart plasma-plasmashell',
                          (root / 'systemctl.log').read_text())
            self.assertIn('Plasma shell restarted', result.stdout)
            # An unavailable user manager leaves the pins saved for the next login.
            (root / 'systemctl.log').unlink()
            result = subprocess.run(['bash', str(PANEL), 'personal', '0', '0', '1'],
                                    env=dict(env, MOCK_SYSTEMCTL='1'), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('next login', result.stderr)

    def test_configs_keep_first_backup_and_replace_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'source').write_text('updated')
            (root / 'target').write_text('original')
            code = '\n'.join(['source "$1"', 'install_config "$2/source" "$2/target"', 'install_config "$2/source" "$2/target"'])
            subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], check=True)
            self.assertEqual((root / 'target').read_text(), 'updated')
            self.assertEqual((root / 'target.before-system-setup').read_text(), 'original')

    def test_queued_desktop_entry_with_spaced_home(self):
        with tempfile.TemporaryDirectory(prefix='setup user ') as tmp:
            code = r'''source "$1"
script_directory=$(dirname "$1")
setup_home=$2; setup_uid=999999
as_user() { env HOME="$setup_home" XDG_CONFIG_HOME="$setup_home/.config" "$@"; }
queue_desktop_task panel kde-panel.sh work 0 1 1
'''
            subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], check=True, capture_output=True)
            entry = Path(tmp) / '.config/autostart/setup-kde-panel.desktop'
            self.assertIn('"work" "0" "1" "1"', entry.read_text())
            subprocess.run(['desktop-file-validate', str(entry)], check=True)

    def test_apt_install_runs_apt_update_only_when_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''source "$1"
apt_options=(-y)
log=$2/apt.log
dpkg-query() {
    case "${@: -1}" in
        installed-pkg) printf 'ii ' ;;
        *) return 1 ;;
    esac
}
apt-get() { printf '%s\n' "$*" >> "$log"; }
apt_install installed-pkg
apt_install missing-one
apt_install missing-two
apt_updated=false
apt_install "$2/local.deb"
'''
            subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], check=True)
            self.assertEqual((Path(tmp) / 'apt.log').read_text().splitlines(), [
                'update',
                'install -y -- missing-one',
                'install -y -- missing-two',
                'update',
                f'install -y -- {tmp}/local.deb',
            ])

    def test_write_kde_config_backs_up_and_writes_animation_factor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_dir = root / '.config'
            config_dir.mkdir()
            (config_dir / 'kdeglobals').write_text('[General]\nName=Test\n')
            code = r'''source "$1"
setup_home=$2
as_user() { env HOME="$setup_home" XDG_CONFIG_HOME="$setup_home/.config" "$@"; }
write_kde_config kdeglobals KDE AnimationDurationFactor 0.25
write_kde_config kdeglobals KDE AnimationDurationFactor 0.25
'''
            subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], check=True)
            self.assertEqual((config_dir / 'kdeglobals.before-system-setup').read_text(), '[General]\nName=Test\n')
            content = (config_dir / 'kdeglobals').read_text()
            self.assertIn('[KDE]', content)
            self.assertIn('AnimationDurationFactor=0.25', content)

    def test_install_github_deb_verifies_checksum_and_installs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b'fake-deb-content'
            import hashlib
            digest = hashlib.sha256(payload).hexdigest()
            (root / 'fixture.deb').write_bytes(payload)
            (root / 'SHA256SUMS.txt').write_text(
                f'{"0" * 64}  photocraft-0.24.6-linux-x86_64.deb.asc\n'
                f'{digest}  photocraft-0.24.6-linux-x86_64.deb\n'
            )
            code = r'''source "$1"
root=$2
work_directory=$root/work
mkdir -p "$work_directory"
download() {
    printf '%s\n' "$1" >> "$root/downloads.log"
    case "$1" in
        */SHA256SUMS.txt) cp "$root/SHA256SUMS.txt" "$2" ;;
        */photocraft-0.24.6-linux-x86_64.deb) cp "$root/fixture.deb" "$2" ;;
        *) return 22 ;;
    esac
}
apt_install() { printf '%s\n' "$*" >> "$root/apt.log"; }
install_github_deb storytold/photocraft
'''
            result = subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            deb_path = root / 'work/photocraft-0.24.6-linux-x86_64.deb'
            self.assertEqual((root / 'downloads.log').read_text().splitlines(), [
                'https://github.com/storytold/photocraft/releases/latest/download/SHA256SUMS.txt',
                'https://github.com/storytold/photocraft/releases/latest/download/photocraft-0.24.6-linux-x86_64.deb',
            ])
            self.assertEqual((root / 'apt.log').read_text().strip(), str(deb_path))
            self.assertEqual(deb_path.stat().st_mode & 0o777, 0o644)

            # Corrupt checksum must fail before apt_install is called.
            (root / 'apt.log').unlink()
            (root / 'SHA256SUMS.txt').write_text(
                f'{"f" * 64}  photocraft-0.24.6-linux-x86_64.deb\n'
            )
            result = subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / 'apt.log').exists())

            # Missing linux-x86_64.deb entry must fail before downloading a deb.
            (root / 'SHA256SUMS.txt').write_text(
                f'{digest}  photocraft-0.24.6-linux-aarch64.deb\n'
            )
            result = subprocess.run(['bash', '-c', code, 'test', str(SCRIPT), tmp], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('No linux-x86_64.deb entry', result.stderr)
            self.assertFalse((root / 'apt.log').exists())
