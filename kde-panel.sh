#!/usr/bin/env bash
# PORTABILITY: Plasma 6 scripting API and Debian/KDE launcher IDs, not GNOME.
# Run as the desktop user, either directly or once at login.
set -euo pipefail
case "${1:-}" in
    personal|work) profile=$1 ;;
    *) echo 'Usage: bash kde-panel.sh personal|work [qgis:0|1] [vscode:0|1] [spotify:0|1] [restart:0|1] [klayout:0|1]' >&2; exit 2 ;;
esac
# These are opt-outs, not opt-ins: an app is pinned when it is installed on this
# system, and a 0 here suppresses it. Defaulting to 1 means a partial setup run
# such as --only=panel still pins apps that are already present.
qgis=${2:-1}
vscode=${3:-1}
spotify=${4:-1}
# Restarting the shell applies the pins immediately. Pass 0 to leave the running
# shell alone, in which case the pins appear at the next login.
restart_shell=${5:-1}
klayout=${6:-1}
for selected in "$qgis" "$vscode" "$spotify" "$restart_shell" "$klayout"; do
    [[ $selected == 0 || $selected == 1 ]] || { echo 'App selections must be 0 or 1.' >&2; exit 2; }
done
if [[ $profile == work ]]; then qgis=0; fi

qdbus_command=''
for candidate in qdbus6 /usr/lib/qt6/bin/qdbus qdbus; do
    if command -v "$candidate" >/dev/null 2>&1; then
        qdbus_command=$candidate
        break
    fi
done
if [[ -z "$qdbus_command" ]]; then
    echo 'KDE panel setup requires qdbus6 (or qdbus).' >&2
    exit 1
fi

# Resolve a launcher ID against the user and system application directories.
# Debian calls Firefox's launcher firefox-esr; Microsoft's code package ships
# com.microsoft.VSCode.desktop rather than code.desktop. Pinning an ID that does
# not exist leaves a silently blank slot, so each candidate is checked in order.
# KDE_APPLICATION_DIRS overrides the search path; it exists for the tests.
resolve_launcher() {
    local directory
    for directory in ${KDE_APPLICATION_DIRS:-"${XDG_DATA_HOME:-$HOME/.local/share}/applications" /usr/local/share/applications /usr/share/applications}; do
        for candidate in "$@"; do
            if [[ -f "$directory/$candidate" ]]; then
                printf '%s' "$candidate"
                return 0
            fi
        done
    done
    return 1
}

firefox=$(resolve_launcher firefox.desktop firefox-esr.desktop) ||
    { echo 'Firefox launcher not found; install Firefox first.' >&2; exit 1; }
# Optional apps are pinned only when they are actually installed, so a pin can
# never point at a missing launcher. The flags remain as opt-outs: passing 0 for
# an app suppresses its pin even when the app is present. This keeps the pin list
# correct for partial runs such as --only=panel, which disables the components
# that would otherwise install these apps.
pin_optional() {
    local enabled=$1 name=$2
    shift 2
    if [[ $enabled == 0 ]]; then return 0; fi
    local launcher
    if ! launcher=$(resolve_launcher "$@"); then
        echo "Skipping $name pin; no launcher found." >&2
        return 0
    fi
    launchers+=",applications:$launcher"
}

# Pin order is the order of this list, left to right. Keep the order fixed:
# filemanager, Konsole, Firefox, VSCode, Zed, KLayout, then the optional QGIS
# and Spotify pins. The default file manager occupies slot one; Dolphin is not
# pinned separately so it appears exactly once.
launchers='preferred://filemanager,applications:org.kde.konsole.desktop'
launchers+=",applications:$firefox"
if [[ $vscode == 1 ]]; then pin_optional 1 VSCode code.desktop com.microsoft.VSCode.desktop; fi
# Zed's launcher comes from its own installer, which uses this reverse-DNS ID.
pin_optional 1 Zed dev.zed.Zed.desktop
pin_optional "$klayout" KLayout klayout.desktop
pin_optional "$qgis" QGIS org.qgis.qgis.desktop
pin_optional "$spotify" Spotify spotify.desktop

# Use Plasma's live scripting API so the running shell saves the change itself.
# A live config backup helps recover the previous panel layout.
config_file="${XDG_CONFIG_HOME:-$HOME/.config}/plasma-org.kde.plasma.desktop-appletsrc"
if [[ -f $config_file && ! -e $config_file.before-system-setup ]]; then
    cp -p -- "$config_file" "$config_file.before-system-setup"
fi
# writeConfig alone updates the stored value, and reloadConfig re-reads it, but
# neither makes the running task manager rebuild its task model: the widget
# updates tasksModel.launcherList only from its onLaunchersChanged handler, which
# fires on a KConfig change notification. Re-assert the value through
# kwriteconfig6 --notify, which emits that notification, so the pins appear
# without a logout or a plasmashell restart.
script=$(cat <<JS
var updated = 0;
var allPanels = panels();
for (var i = 0; i < allPanels.length; ++i) {
    var panel = allPanels[i];
    if (panel.location !== 'bottom') continue;
    var widgets = panel.widgets();
    for (var j = 0; j < widgets.length; ++j) {
        var widget = widgets[j];
        if (widget.type !== 'org.kde.plasma.icontasks' &&
            widget.type !== 'org.kde.plasma.taskmanager') continue;
        widget.currentConfigGroup = ['General'];
        widget.writeConfig('launchers', '$launchers');
        widget.reloadConfig();
        ++updated;
    }
}
print(updated > 0 ? 'setup-panel-ok' : 'setup-panel-no-task-manager');
JS
)
result=$("$qdbus_command" org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "$script")
if [[ "$result" != *setup-panel-ok* ]]; then
    echo "Could not find a task manager on a bottom KDE panel: $result" >&2
    exit 1
fi
# Neither writeConfig/reloadConfig nor kwriteconfig6 --notify makes the running
# task manager rebuild its task model: the widget reads its launcher list into
# tasksModel from Component.onCompleted and only re-reads it on an in-process
# config change, so external writes stay invisible until the shell restarts.
# Restart plasmashell to apply the pins now. The systemd user unit is the
# supported path and survives a shell crash, unlike killing plasmashell.
if [[ ${restart_shell:-1} == 1 ]]; then
    if systemctl --user restart plasma-plasmashell 2>/dev/null; then
        echo 'Plasma shell restarted to apply the pins.'
    else
        echo 'Plasma shell restart unavailable; pins apply at the next login.' >&2
    fi
fi
# Remove only our own one-time startup entry after successful configuration.
startup_file="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/setup-kde-panel.desktop"
if [[ -f "$startup_file" ]]; then
    rm -- "$startup_file"
fi
echo 'KDE panel pins configured.'
