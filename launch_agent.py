import importlib
import importlib.util
import os
import sys

AGENT_DIR = (
    '/private/var/mobile/Containers/Shared/AppGroup/'
    '5656539C-A7DC-4950-8BF7-F416DB84DA33/File Provider Storage/'
    'Repositories/pythonista-agent'
)


def main():
    if AGENT_DIR not in sys.path:
        sys.path.insert(0, AGENT_DIR)

    if '--console' in sys.argv:
        spec = importlib.util.spec_from_file_location(
            'pythonista_agent_main',
            os.path.join(AGENT_DIR, 'main.py'),
        )
        agent_main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(agent_main)
        agent_main.run_agent(resume='last')
        return

    for mod_name in ('skills_loader', 'images', 'tools', 'sessions', 'api', 'engine'):
        if mod_name in sys.modules:
            importlib.reload(sys.modules[mod_name])

    spec = importlib.util.spec_from_file_location(
        'pythonista_agent_ui',
        os.path.join(AGENT_DIR, 'ui_app.py'),
    )
    agent_ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agent_ui)
    agent_ui.launch_ui(resume='last')


if __name__ == '__main__':
    main()
