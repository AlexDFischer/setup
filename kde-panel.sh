#!/usr/bin/env bash
# PORTABILITY: Plasma 6 scripting API and Debian/KDE launcher IDs, not GNOME.
# Run as the desktop user, either directly or once at login.
set -euo pipefail
case "${1:-}" in
    personal|work) profile=$1 ;;
    *) echo 'Usage: bash kde-panel.sh personal|work [qgis:0|1] [vscode:0|1] [spotify:0|1]' >&2; exit 2 ;;
esac
# These are opt-outs, not opt-ins: an app is pinned when it is installed on this
# system, and a 0 here suppresses it. Defaulting to 1 means a partial setup run
# such as --only=panel still pins apps that are already present.
qgis=${2:-1}
vscode=${3:-1}
spotify=${4:-1}
for selected in "$qgis" "$vscode" "$spotify"; do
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
pin_optional 1 KLayout klayout.desktop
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
# The helper runs as the desktop user, so the notification reaches the same bus
# the running plasmashell listens on. A missing kwriteconfig6 is not fatal: the
# pins are already saved and apply at the next shell start.
if command -v kwriteconfig6 >/dev/null 2>&1 && [[ -f $config_file ]]; then
    # Find the containment and applet numbers of the icons-only task manager, so
    # the notification targets the same widget the scripting API just wrote.
    # The lookup is best-effort: the pins are already saved, so a failure here
    # only means the running shell keeps its previous view until the next start.
    task_manager_containment=''
    task_manager_applet=''
    if task_manager_location=$(awk '
        /^\[Containments\]\[[0-9]+\]\[Applets\]\[[0-9]+\]$/ { applet = $0; next }
        applet != "" && /^plugin=org\.kde\.plasma\.icontasks$/ {
            split(applet, parts, /\]\[/)
            sub(/\]$/, "", parts[4])
            print parts[2], parts[4]
            applet = ""
        }
    ' "$config_file" 2>/dev/null | tail -n 1); then
        read -r task_manager_containment task_manager_applet <<< "$task_manager_location" || true
    fi
    if [[ -n $task_manager_containment && -n $task_manager_applet ]]; then
        # --file must be a basename so KConfigWatcher matches the running app.
        kwriteconfig6 --notify --file plasma-org.kde.plasma.desktop-appletsrc \
            --group Containments --group "$task_manager_containment" \
            --group Applets --group "$task_manager_applet" \
            --group Configuration --group General --key launchers "$launchers" || true
    fi
fi
# Remove only our own one-time startup entry after successful configuration.
startup_file="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/setup-kde-panel.desktop"
if [[ -f "$startup_file" ]]; then
    rm -- "$startup_file"
fi
echo 'KDE panel pins configured.'
