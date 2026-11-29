"""Launch an isolated populated preview, or capture it without touching user data.

From any directory: .venv/bin/python scripts/preview_ui.py --capture --scale 1.25
Screenshots and launch logs are written to the printed temporary directory.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', action='store_true')
    parser.add_argument('--scale', type=float, choices=(1.0, 1.25), default=1.0)
    parser.add_argument('--client-width', type=int)
    parser.add_argument('--client-height', type=int)
    args = parser.parse_args()
    if any(value is not None and value <= 0 for value in (args.client_width, args.client_height)):
        parser.error('Client dimensions must be positive')
    root = Path(__file__).resolve().parents[1]
    state = Path(tempfile.mkdtemp(prefix='kanbanpms-layout-'))
    sys.path.insert(0, str(root))
    os.environ['QT_SCALE_FACTOR'] = str(args.scale)
    os.environ['XDG_CONFIG_HOME'] = str(state / 'xdg-config')
    os.environ['XDG_DATA_HOME'] = str(state / 'xdg-data')
    if args.capture:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    data = state / 'data' / 'Preview'
    data.mkdir(parents=True)
    for board_index in range(3):
        columns = []
        for column_index, name in enumerate(('Backlog', 'To Do', 'In Progress', 'Review', 'Done')):
            tasks = []
            for index in range(3):
                tasks.append({
                    'task_id': f'preview-{board_index}-{column_index}-{index}',
                    'text': f'### {name}: example {index + 1}\n\nFull Markdown remains inline. '
                            'A longer task description wraps within the column.\n\n'
                            '- Check keyboard navigation\n- Verify save and reopen',
                    'priority': ('high', 'medium', 'low')[index], 'tags': ['preview'],
                    'position': index,
                })
            columns.append({'column_id': f'col-{column_index}', 'column_name': name,
                            'column_type': ('backlog', 'todo', 'in_progress', 'review', 'done')[column_index],
                            'position': column_index, 'tasks': tasks})
        payload = {'schema_version': 7, 'board_id': f'preview-{board_index}',
                   'board_name': f'1080p layout review — Board {board_index + 1}',
                   'index': board_index, 'columns': columns}
        (data / f'preview-{board_index}.json').write_text(json.dumps(payload))
    sys.argv = [str(root / 'main.py'), '--app-dir', str(state / 'config'),
                '--data-dir', str(state / 'data'), '--backup-dir', str(state / 'backups')]
    module = runpy.run_path(str(root / 'main.py'), run_name='preview_module')
    from PyQt5.QtCore import QTimer
    qapp = module['initApplication']()
    module['GApp'].getConfig().setCategories(['Preview', 'Archived'])
    window = module['MainWindow'](parent=None, app=module['GApp'])
    window._suppress_onboarding_tour = True
    window.resize(args.client_width or int(1888 / args.scale), args.client_height or int(960 / args.scale))
    window.setWindowTitle("KanbanPMS — 1080p UI preview (ui/1080p-revamp)")
    window.show()
    window.btns_category.selectAndEmit("Preview")
    def expand_preview():
        panel = window.right_panels.get('Preview')
        if panel is not None:
            panel.expandAllBoards()
    QTimer.singleShot(2000, expand_preview)
    QTimer.singleShot(5000, expand_preview)
    print(state, flush=True)
    if args.capture:
        def capture():
            window.grab().save(str(state / 'window.png'))
            (state / 'geometry.json').write_text(json.dumps({
                'scale': args.scale, 'client': [window.width(), window.height()],
                'boards': [{'viewport': b.body_container.viewport().width(),
                            'column_widths': [c.width() for c in b.columns],
                            'expanded': b.isExpanded()} for b in window.right_panel.bui_man.boards],
                'screen': qapp.primaryScreen().availableGeometry().getRect(),
                'note': 'Offscreen client rendering; desktop decorations not captured.',
            }, indent=2))
            window.close()
            qapp.quit()
        QTimer.singleShot(7000, capture)
    return qapp.exec_()


if __name__ == '__main__':
    raise SystemExit(main())
