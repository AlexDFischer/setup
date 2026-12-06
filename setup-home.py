#!/usr/bin/python3
"""Repeatable changes to the invoking user's files; never run as root."""
import argparse
import errno
import json
import os
from pathlib import Path
import re
import shutil
import urllib.parse
import xml.etree.ElementTree as ET

RENAMED_FOLDERS = {'Desktop': 'desktop', 'Downloads': 'downloads',
                   'Documents': 'documents', 'Pictures': 'pictures'}
REMOVED_FOLDERS = ('Videos', 'Templates', 'Public', 'Music')
XBEL_NAMESPACES = {
    'bookmark': 'http://www.freedesktop.org/standards/desktop-bookmarks',
    'kdepriv': 'http://www.kde.org/kdepriv',
    'mime': 'http://www.freedesktop.org/standards/shared-mime-info',
}
VSCODE_TAB_BINDINGS = (
    {'key': 'ctrl+tab', 'command': 'workbench.action.nextEditor'},
    {'key': 'ctrl+shift+tab', 'command': 'workbench.action.previousEditor'},
)
ZED_TAB_BINDINGS = {
    'ctrl-tab': 'pane::ActivateNextItem',
    'ctrl-shift-tab': 'pane::ActivatePreviousItem',
}
KONSOLE_TAB_SHORTCUTS = {
    'last-used-tab': '',
    'last-used-tab-reverse': '',
    'next-tab': 'Ctrl+Tab',
    'previous-tab': 'Ctrl+Shift+Tab',
}
_JSONC_COMMENT_RE = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')
_TRAILING_COMMA_RE = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[\]}])')


def backup(path):
    saved = path.with_name(path.name + '.before-system-setup')
    if path.exists() and not saved.exists():
        shutil.copy2(path, saved)


def write_file(path, text):
    # Preserve dotfile-manager symlinks instead of replacing them with plain files.
    if path.is_symlink():
        path = path.resolve(strict=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    backup(path)
    temporary = path.with_name(path.name + '.system-setup.tmp')
    temporary.write_text(text)
    if path.exists():
        shutil.copymode(path, temporary)
    temporary.replace(path)


def folders(home, config_home):
    names = RENAMED_FOLDERS
    # Check every destination before moving anything. When both spellings exist,
    # merge the capitalized one into the lowercase one, but never overwrite a file.
    for old, new in names.items():
        source, target = home / old, home / new
        if (source.exists() and not source.is_dir()) or (target.exists() and not target.is_dir()):
            raise RuntimeError(f'Expected directories for {source} and {target}')
        if source.exists() and target.exists():
            clashes = [child.name for child in source.iterdir() if (target / child.name).exists()]
            if clashes:
                raise RuntimeError(f'Cannot merge {source} into {target}; resolve these names first: {", ".join(clashes)}')
    for old, new in names.items():
        source, target = home / old, home / new
        if source.exists() and target.exists():
            for child in source.iterdir():
                child.rename(target / child.name)
            source.rmdir()
        elif source.exists():
            source.rename(target)
        else:
            target.mkdir(exist_ok=True)
    for name in REMOVED_FOLDERS:
        path = home / name
        if path.is_dir() and not path.is_symlink():
            try:
                path.rmdir()
            except OSError as error:
                if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    raise
                print(f'Keeping nonempty directory: {path}')
    values = {'DESKTOP': 'desktop', 'DOWNLOAD': 'downloads',
              'DOCUMENTS': 'documents', 'PICTURES': 'pictures',
              'VIDEOS': '', 'TEMPLATES': '', 'PUBLICSHARE': '', 'MUSIC': ''}
    path = config_home / 'user-dirs.dirs'
    lines = path.read_text().splitlines() if path.exists() else []
    keys = {f'XDG_{name}_DIR' for name in values}
    lines = [line for line in lines if line.partition('=')[0].strip() not in keys]
    lines += [f'XDG_{name}_DIR="$HOME/{directory}"' for name, directory in values.items()]
    write_file(path, '\n'.join(lines) + '\n')


def places(home, data_home):
    """Point KDE's Places sidebar at the lowercase folders and hide removed ones.

    KDE keeps these in user-places.xbel; system entries such as Home and Trash
    are left as they are. Removed folders are hidden rather than deleted because
    KDE recreates missing system entries.
    """
    path = data_home / 'user-places.xbel'
    if not path.exists():
        print(f'Skipping KDE Places: {path} does not exist yet; rerun after the first KDE login')
        return
    for prefix, uri in XBEL_NAMESPACES.items():
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(path.read_bytes())
    for bookmark in root.iter('bookmark'):
        parsed = urllib.parse.urlsplit(bookmark.get('href', ''))
        if parsed.scheme != 'file':
            continue
        target = Path(urllib.parse.unquote(parsed.path))
        if target.parent != home:
            continue
        lowered = RENAMED_FOLDERS.get(target.name, target.name)
        if lowered in RENAMED_FOLDERS.values():
            bookmark.set('href', (home / lowered).as_uri())
            bookmark.find('title').text = lowered
        elif target.name in REMOVED_FOLDERS:
            info = bookmark.find('info')
            if info is None:
                info = ET.SubElement(bookmark, 'info')
            metadata = next((m for m in info.findall('metadata') if m.get('owner') == 'http://www.kde.org'), None)
            if metadata is None:
                metadata = ET.SubElement(info, 'metadata', owner='http://www.kde.org')
            hidden = metadata.find('IsHidden')
            if hidden is None:
                hidden = ET.SubElement(metadata, 'IsHidden')
            hidden.text = 'true'
    src_href = (home / 'src').as_uri()
    if not any(b.get('href') == src_href for b in root.iter('bookmark')):
        bookmark = ET.Element('bookmark', href=src_href)
        ET.SubElement(bookmark, 'title').text = 'src'
        info = ET.SubElement(bookmark, 'info')
        freedesktop = ET.SubElement(info, 'metadata', owner='http://freedesktop.org')
        ET.SubElement(freedesktop, '{%s}icon' % XBEL_NAMESPACES['bookmark'], name='folder-development')
        kde = ET.SubElement(info, 'metadata', owner='http://www.kde.org')
        ET.SubElement(kde, 'ID').text = 'system-setup/src'
        children = list(root)
        after = [i for i, b in enumerate(children) if b.get('href') == (home / 'pictures').as_uri()]
        root.insert(after[0] + 1 if after else len(children), bookmark)
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xbel>\n'
            + ET.tostring(root, encoding='unicode') + '\n')
    if text != path.read_text():
        write_file(path, text)


def managed_bash_block(home, name, block):
    path = home / '.bashrc'
    text = path.read_text() if path.exists() else ''
    start, end = f'# >>> system-setup {name} >>>', f'# <<< system-setup {name} <<<'
    if start in text or end in text:
        if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
            raise RuntimeError(f'Malformed system-setup {name} block in .bashrc')
        a, b = text.index(start), text.index(end) + len(end)
        text = text[:a] + text[b:].lstrip('\n')
    write_file(path, text.rstrip('\n') + '\n\n' + start + '\n' + block + end + '\n')


def shell_path(home):
    managed_bash_block(home, 'PATH', """case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) export PATH="$HOME/.local/bin:$PATH" ;;
esac
""")


def base_env(home):
    managed_bash_block(home, 'uv base', """# Activate only in interactive shells that do not already have an environment.
if [[ $- == *i* && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} && -f "$HOME/.venvs/base/bin/activate" ]]; then
    source "$HOME/.venvs/base/bin/activate"
fi
""")


def _parse_jsonc_list(text, label='VSCode keybindings.json'):
    stripped = _JSONC_COMMENT_RE.sub(lambda m: m.group(0) if m.group(0).startswith('"') else '', text)
    stripped = _TRAILING_COMMA_RE.sub(lambda m: m.group(0) if m.group(0).startswith('"') else '', stripped)
    if not stripped.strip():
        return []
    data = json.loads(stripped)
    if not isinstance(data, list):
        raise RuntimeError(f'Expected a JSON array in {label}')
    return data


def vscode_tabs(config_home):
    """Configure VSCode Ctrl+Tab / Ctrl+Shift+Tab to switch tabs left/right like a browser."""
    path = config_home / 'Code' / 'User' / 'keybindings.json'
    existing_text = path.read_text() if path.exists() else None
    entries = _parse_jsonc_list(existing_text) if existing_text is not None else []
    managed_keys = {binding['key'] for binding in VSCODE_TAB_BINDINGS}
    filtered = [
        entry for entry in entries
        if not (isinstance(entry, dict) and str(entry.get('key', '')).lower() in managed_keys)
    ]
    updated = filtered + [dict(binding) for binding in VSCODE_TAB_BINDINGS]
    text = json.dumps(updated, indent=4) + '\n'
    if existing_text != text:
        write_file(path, text)


def zed_tabs(config_home):
    """Configure Zed Ctrl+Tab / Ctrl+Shift+Tab to switch tabs left/right like a browser."""
    path = config_home / 'zed' / 'keymap.json'
    existing_text = path.read_text() if path.exists() else None
    entries = _parse_jsonc_list(existing_text, 'Zed keymap.json') if existing_text is not None else []
    pane_entry = next(
        (
            entry for entry in entries
            if isinstance(entry, dict) and entry.get('context') == 'Pane' and isinstance(entry.get('bindings'), dict)
        ),
        None,
    )
    if pane_entry is None:
        entries.append({'context': 'Pane', 'bindings': dict(ZED_TAB_BINDINGS)})
    else:
        pane_entry['bindings'].update(ZED_TAB_BINDINGS)
    text = json.dumps(entries, indent=4) + '\n'
    if existing_text != text:
        write_file(path, text)


def konsole_tabs(data_home):
    """Configure Konsole Ctrl+Tab / Ctrl+Shift+Tab to switch tabs left/right like a browser."""
    path = data_home / 'kxmlgui5' / 'konsole' / 'konsoleui.rc'
    existing_text = path.read_text() if path.exists() else None
    if existing_text is not None:
        root = ET.fromstring(existing_text)
    else:
        root = ET.Element('gui', name='konsole')
    action_props = root.find('ActionProperties')
    if action_props is None:
        action_props = ET.SubElement(root, 'ActionProperties')
    existing_actions = {el.get('name'): el for el in action_props.findall('Action') if el.get('name')}
    for name, shortcut in KONSOLE_TAB_SHORTCUTS.items():
        action = existing_actions.get(name)
        if action is None:
            action = ET.SubElement(action_props, 'Action', name=name)
        action.set('shortcut', shortcut)
    ET.indent(root, space=' ')
    text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding='unicode') + '\n'
    if existing_text != text:
        write_file(path, text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'action',
        choices=['folders', 'places', 'shell-path', 'base-env', 'vscode-tabs', 'zed-tabs', 'konsole-tabs'],
    )
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run as the desktop user, without sudo')
    home = Path.home()
    if args.action == 'folders':
        folders(home, Path(os.environ.get('XDG_CONFIG_HOME', str(home / '.config'))))
    elif args.action == 'places':
        places(home, Path(os.environ.get('XDG_DATA_HOME', str(home / '.local/share'))))
    elif args.action == 'shell-path':
        shell_path(home)
    elif args.action == 'vscode-tabs':
        vscode_tabs(Path(os.environ.get('XDG_CONFIG_HOME', str(home / '.config'))))
    elif args.action == 'zed-tabs':
        zed_tabs(Path(os.environ.get('XDG_CONFIG_HOME', str(home / '.config'))))
    elif args.action == 'konsole-tabs':
        konsole_tabs(Path(os.environ.get('XDG_DATA_HOME', str(home / '.local/share'))))
    else:
        base_env(home)


if __name__ == '__main__':
    main()
