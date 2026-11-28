"""
skills_loader.py — progressive-disclosure skill library for an LLM agent.

Pure stdlib; works in Pythonista 3.4 (Python 3.10) and on desktop.

Layout it expects (next to this file by default):

    skills/
      pythonista-core/SKILL.md          <- level 1: frontmatter (name, description)
      pythonista-ui/SKILL.md            <- level 2: body, loaded on demand
      pythonista-ui/reference/tables.md <- level 3: deeper files, loaded on demand
      ...

Typical wiring:

    from skills_loader import SkillLibrary
    lib = SkillLibrary()                       # finds ./skills
    system_prompt = BASE_PROMPT + "\n\n" + lib.system_prompt()
    tools = your_tools + lib.tool_schemas()    # Anthropic-style tool dicts
    ...
    if block.name in lib.tool_names:
        result_text = lib.handle_tool(block.name, block.input)
"""

import os
import re

__all__ = ['SkillLibrary', 'Skill']

_FRONTMATTER = re.compile(r'\A---\s*\n(.*?)\n---\s*\n?', re.S)


class Skill:
    def __init__(self, name, description, folder, always=False):
        self.name = name
        self.description = description
        self.folder = folder
        self.always = always

    def __repr__(self):
        return 'Skill(%r)' % self.name


def _parse_frontmatter(text):
    """Minimal 'key: value' frontmatter parser (no PyYAML needed)."""
    m = _FRONTMATTER.match(text)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ':' in line and not line.startswith((' ', '\t', '#')):
            key, _, value = line.partition(':')
            meta[key.strip()] = value.strip().strip('"\'')
    return meta, text[m.end():]


class SkillLibrary:
    READ_TOOL = 'read_skill'
    LIST_TOOL = 'list_skill_files'

    def __init__(self, root=None, always_load=('pythonista-core',), max_chars=60000):
        if root is None:
            here = os.path.dirname(os.path.abspath(__file__))
            root = os.path.join(here, 'skills')
        self.root = os.path.realpath(root)
        self.always_load = set(always_load)
        self.max_chars = max_chars
        self.skills = {}
        self.reload()

    # ---------- discovery ----------
    def reload(self):
        self.skills = {}
        if not os.path.isdir(self.root):
            raise FileNotFoundError('Skill folder not found: %s' % self.root)
        for entry in sorted(os.listdir(self.root)):
            folder = os.path.join(self.root, entry)
            skill_md = os.path.join(folder, 'SKILL.md')
            if not os.path.isfile(skill_md):
                continue
            with open(skill_md, encoding='utf-8') as f:
                meta, _ = _parse_frontmatter(f.read())
            name = meta.get('name', entry)
            self.skills[name] = Skill(name, meta.get('description', ''), folder,
                                      always=name in self.always_load)
        return self.skills

    # ---------- reading ----------
    def _resolve(self, path):
        """Accepts 'skill-name', 'skill-name/SKILL.md', or 'skill-name/reference/x.md'."""
        path = (path or '').strip().lstrip('/')
        if path.startswith('skills/'):
            path = path[len('skills/'):]
        first, _, rest = path.partition('/')
        if first in self.skills:
            folder = self.skills[first].folder
            target = os.path.join(folder, rest or 'SKILL.md')
        else:
            target = os.path.join(self.root, path)
        target = os.path.realpath(target)
        if os.path.isdir(target):
            target = os.path.join(target, 'SKILL.md')
        if not (target == self.root or target.startswith(self.root + os.sep)):
            raise ValueError('Path escapes the skills folder: %s' % path)
        return target

    def read(self, path, strip_frontmatter=False):
        target = self._resolve(path)
        if not os.path.isfile(target):
            raise FileNotFoundError(
                'No such skill file: %s. Known skills: %s' % (path, ', '.join(sorted(self.skills))))
        with open(target, encoding='utf-8') as f:
            text = f.read()
        if strip_frontmatter:
            _, text = _parse_frontmatter(text)
        if len(text) > self.max_chars:
            text = text[:self.max_chars] + '\n\n[truncated]'
        return text

    def list_files(self, skill_name=None):
        names = [skill_name] if skill_name else sorted(self.skills)
        out = []
        for name in names:
            if name not in self.skills:
                raise KeyError('Unknown skill: %s' % name)
            folder = self.skills[name].folder
            for dirpath, _, files in os.walk(folder):
                for fn in sorted(files):
                    if fn.endswith(('.md', '.txt', '.py')):
                        rel = os.path.relpath(os.path.join(dirpath, fn), folder)
                        out.append('%s/%s' % (name, rel.replace(os.sep, '/')))
        return out

    # ---------- prompt + tools ----------
    def catalog(self):
        lines = []
        for s in sorted(self.skills.values(), key=lambda s: (not s.always, s.name)):
            lines.append('- %s: %s' % (s.name, s.description))
        return '\n'.join(lines)

    def system_prompt(self, inline_always=True):
        parts = [
            '# Skills',
            'You have a library of skills: reference notes for the environment your code runs in. '
            'Each skill has a short description (below). Before writing code that uses a topic a skill covers, '
            'call `%s` with the skill name to load its SKILL.md, then load any reference files it points to '
            '(e.g. `%s("pythonista-ui/reference/tables.md")`) only if you need that detail. '
            'Load the minimum needed; do not guess APIs a skill documents.' % (self.READ_TOOL, self.READ_TOOL),
            '',
            '## Available skills',
            self.catalog(),
        ]
        if inline_always:
            for s in self.skills.values():
                if s.always:
                    parts += ['', '## %s (always loaded)' % s.name,
                              self.read(s.name, strip_frontmatter=True).strip()]
        return '\n'.join(parts)

    @property
    def tool_names(self):
        return {self.READ_TOOL, self.LIST_TOOL}

    def tool_schemas(self, style='anthropic'):
        read_desc = ('Load a skill file. Pass a skill name (loads its SKILL.md) or a path like '
                     '"pythonista-ui/reference/tables.md". Known skills: %s' % ', '.join(sorted(self.skills)))
        list_desc = 'List every file inside a skill (or all skills if omitted).'
        read_params = {'type': 'object',
                       'properties': {'path': {'type': 'string', 'description': 'Skill name or skill-relative path'}},
                       'required': ['path']}
        list_params = {'type': 'object',
                       'properties': {'skill': {'type': 'string', 'description': 'Skill name (optional)'}}}
        if style == 'openai':
            return [{'type': 'function', 'function': {'name': self.READ_TOOL, 'description': read_desc, 'parameters': read_params}},
                    {'type': 'function', 'function': {'name': self.LIST_TOOL, 'description': list_desc, 'parameters': list_params}}]
        return [{'name': self.READ_TOOL, 'description': read_desc, 'input_schema': read_params},
                {'name': self.LIST_TOOL, 'description': list_desc, 'input_schema': list_params}]

    def handle_tool(self, name, args):
        """Returns a string for the tool result; errors are returned as text so the model can recover."""
        args = args or {}
        try:
            if name == self.READ_TOOL:
                return self.read(args.get('path', ''))
            if name == self.LIST_TOOL:
                return '\n'.join(self.list_files(args.get('skill') or None))
            return 'Unknown skill tool: %s' % name
        except Exception as e:
            return 'Error: %s' % e


if __name__ == '__main__':
    lib = SkillLibrary()
    print(lib.catalog())
    print()
    print('\n'.join(lib.list_files()))
