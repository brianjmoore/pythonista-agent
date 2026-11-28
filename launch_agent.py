import importlib.util
import os
import sys

import console
import dialogs

AGENT_DIR = (
    '/private/var/mobile/Containers/Shared/AppGroup/'
    '5656539C-A7DC-4950-8BF7-F416DB84DA33/File Provider Storage/'
    'Repositories/pythonista-agent'
)
PROJECTS_ROOT = os.path.expanduser('~/Documents/Projects')


def pick_or_create_project(name=None):
    os.makedirs(PROJECTS_ROOT, exist_ok=True)

    if not name:
        existing = sorted(
            d for d in os.listdir(PROJECTS_ROOT)
            if os.path.isdir(os.path.join(PROJECTS_ROOT, d)) and not d.startswith('.')
        )
        choice = dialogs.list_dialog('Standalone Project', ['+ New Project...'] + existing)
        if not choice:
            return None
        if choice == '+ New Project...':
            try:
                name = console.input_alert('New Project', 'Enter project folder name:', '', 'Create').strip()
            except KeyboardInterrupt:
                return None
            if not name:
                return None
        else:
            return os.path.join(PROJECTS_ROOT, choice)

    project_dir = os.path.join(PROJECTS_ROOT, name)
    os.makedirs(project_dir, exist_ok=True)
    return project_dir


def resolve_launch_target():
    """Returns a (target_dir, resume_target) tuple, or (None, None) if cancelled."""
    mode = sys.argv[1].lower() if len(sys.argv) > 1 else ''

    if not mode:
        choice = dialogs.list_dialog(
            'Launch Agent',
            ['Resume Last Session', 'Resume Session...', 'Edit Agent', 'Standalone Project'],
        )
        if choice == 'Resume Last Session':
            return None, 'last'
        elif choice == 'Resume Session...':
            return None, '--pick'
        elif choice == 'Edit Agent':
            mode = 'self'
        elif choice == 'Standalone Project':
            mode = 'project'
        else:
            return None, None

    if mode in ('resume', 'continue', 'last'):
        if mode == 'last':
            return None, 'last'
        target = sys.argv[2] if len(sys.argv) > 2 else '--pick'
        return None, target

    if mode in ('self', 'agent', 'edit'):
        return AGENT_DIR, None

    if mode in ('project', 'new', 'standalone'):
        name = sys.argv[2] if len(sys.argv) > 2 else None
        return pick_or_create_project(name), None

    # Fallback: treat first argument as a direct directory path
    path = os.path.expanduser(sys.argv[1])
    os.makedirs(path, exist_ok=True)
    return path, None


def main():
    use_console = '--console' in sys.argv
    if use_console:
        sys.argv = [a for a in sys.argv if a != '--console']

    target_dir, resume_target = resolve_launch_target()
    if not target_dir and not resume_target:
        return

    if AGENT_DIR not in sys.path:
        sys.path.insert(0, AGENT_DIR)

    if use_console:
        spec = importlib.util.spec_from_file_location(
            'pythonista_agent_main',
            os.path.join(AGENT_DIR, 'main.py'),
        )
        agent_main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent_main)
        agent_main.run_agent(initial_dir=target_dir, resume=resume_target)
    else:
        for mod_name in ('skills_loader', 'images', 'tools', 'sessions', 'api', 'engine'):
            if mod_name in sys.modules:
                importlib.reload(sys.modules[mod_name])
        spec = importlib.util.spec_from_file_location(
            'pythonista_agent_ui',
            os.path.join(AGENT_DIR, 'ui_app.py'),
        )
        agent_ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent_ui)
        agent_ui.launch_ui(initial_dir=target_dir, resume=resume_target)


if __name__ == '__main__':
    main()
