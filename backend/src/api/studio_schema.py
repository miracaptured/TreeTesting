"""Persist the editor's document, compile a separate executable plan."""
import json
import re
from html import escape
from html.parser import HTMLParser
from fastapi import HTTPException


def require(ok, message='Проверьте настройки задания.'):
    if not ok:
        raise HTTPException(422, message)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r'q[0-9]{1,12}', value))
    return value


def string(value, limit=20000):
    require(isinstance(value, str) and len(value) <= limit and '\x00' not in value)
    return value.strip()


def lines(value):
    result = [s.strip() for s in string(value, 200000).splitlines() if s.strip()]
    require(len(set(result)) == len(result) <= 1000, 'Проверьте повторы в списке.')
    return result


class Formatting(HTMLParser):
    tags = {'b','strong','i','em','u','strike','s','div','p','br','font'}

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.tags:
            size = dict(attrs).get('size')
            attr = f' size="{size}"' if tag == 'font' and size in ('2','3','4','5') else ''
            self.parts.append(f'<{tag}{attr}>')

    def handle_endtag(self, tag):
        if tag in self.tags and tag != 'br':
            self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        self.parts.append(escape(data))


def paths(tree):
    require(isinstance(tree, list) and len(tree) <= 5000)
    stack, result = [], []
    for depth, name in tree:
        require(type(depth) is int and 0 <= depth <= min(64, len(stack)))
        require(string(name, 250) and name == name.strip())
        stack = stack[:depth] + [name]
        result.append(stack)
    require(len(set(map(tuple, result))) == len(result), 'Повторяющийся пункт в одной ветке.')
    return result


def compile_task(block, group, index):
    i, inputs = block['i'], block['inputs']
    q = string(inputs['task' if not i else f'q{i}'])
    require(q, 'Заполните заголовок задания.')
    task = dict(uid=block['uid'], step=block['uid'], i=i, q=q, rich=block['rich'],
                sectionId=group['sid'], group=index, sectionName=group['name'], instruction=group['desc'])
    if i == 0:
        choices = paths(block['tree'])
        target = block['target']
        require(type(target) is int and 0 <= target < len(choices), 'Отметьте ожидаемый ответ.')
        task.update(tree=block['tree'], expected=choices[target])
    if i == 1:
        kind = inputs['kind']
        cards = lines(inputs['cards'])
        groups = [] if kind == 'open' else lines(inputs['groups'])
        require(kind in ('closed','open','hybrid') and inputs['layoutPick'] in ('0','1','2'))
        require(cards and (groups or kind != 'closed'), 'Заполните карточки и группы.')
        task.update(kind=kind, layout=inputs['layoutPick'], cards=cards, groups=groups)
    if i == 2:
        base = lines(inputs['options'])
        require(len(base) >= 2 and inputs['pickMode'] in ('multi','single'))
        multi = inputs['pickMode'] == 'multi'
        other, none = inputs['otherOpt'], inputs['noneOpt']
        opts = base + (['Другое'] if other else []) + (['Ничего из перечисленного'] if none else [])
        require(len(opts) == len(set(opts)))
        low = int(inputs['minPick']) if multi else 1
        high = int(inputs['maxPick'] or len(base) + int(other)) if multi else 1
        require(1 <= low <= high <= len(base) + int(other))
        carry = inputs['carry']
        require(carry in ('','yes','no') and (not carry or string(inputs['follow'])))
        require(inputs['answerStyle'] in ('list','scale'))
        require(all(p in base for p in block['pins']))
        correct = '' if multi else inputs['correct']
        require(not correct or correct in base)
        task.update(base=base, opts=opts, multi=multi, other=other, none=none, min=low, max=high,
                    carry=carry, follow=string(inputs['follow']) if carry else '', fixed=block['pins'],
                    optional=inputs['optional'], shuffle=inputs['shuffle'], style=inputs['answerStyle'],
                    correct=correct)
    return task


def check_rules(plan, rules):
    for j, task in enumerate(plan):
        p = rules.get(task['uid'])
        if not p:
            continue
        targets = {'next','end'} | {x['uid'] for x in plan[j+1:]}
        targets.update('section-'+x['sectionId'] for x in plan if x['group'] > task['group'])
        require(p['otherwise'] in targets)
        require(isinstance(p['rules'], list) and len(p['rules']) <= 100)
        for r in p['rules'] + ([p['gate']] if p.get('gate') else []):
            gate = r is p.get('gate')
            allowed = plan[:j if gate else j+1]
            src = next((b for b in allowed if b['uid'] == r['src']), None)
            require(src and (gate or r['to'] in targets), 'Проверьте порядок переходов.')
            op = r['op']
            ops = [('match','miss','back','item'),('full','partial'),('has','lacks'),('contains','absent')]
            require(op in ops[src['i']] or op == 'answered' or (op == 'skip' and src.get('optional',True)))
            if op in ('has','lacks'):
                require(r['value'] in src['opts'])
            elif op == 'item':
                require(json.loads(r['value']) in paths(src['tree']))
            elif op in ('contains','absent'):
                require(string(r['value']))


def compile_study(doc):
    try:
        require(len(json.dumps(doc, ensure_ascii=False)) <= 4000000)
        require(string(doc['name'], 300), 'Укажите название исследования.')
        string(doc['description'])
        require(doc['devices'] and set(doc['devices']) <= {'desktop','phone','tablet'})
        require(type(doc['published']) is bool and isinstance(doc['rules'], dict))
        seen, plan = set(), []
        for j, group in enumerate(doc['groups']):
            sid = identifier(group['sid'])
            require(sid not in seen)
            seen.add(sid)
            string(group['name'])
            string(group['desc'])
            for block in group['tasks']:
                uid = identifier(block['uid'])
                require(uid not in seen and len(seen) < 500)
                seen.add(uid)
                require(type(block['i']) is int and block['i'] in range(4))
                require(type(block['enabled']) is bool)
                fields = ['task example', 'q1 cards groups kind layoutPick',
                          'q2 options pickMode minPick maxPick otherOpt noneOpt optional shuffle carry follow answerStyle correct',
                          'q3']
                require(set(block['inputs']) == set(fields[block['i']].split()))
                for key, value in block['inputs'].items():
                    require(isinstance(value, bool) == (key in ('otherOpt','noneOpt','optional','shuffle')))
                require(all(isinstance(x,(str,bool)) for x in block['inputs'].values()))
                string(block['q'])
                string(block['rich']['sub'])
                fmt = Formatting()
                fmt.feed(string(block['rich']['body'],100000))
                fmt.close()
                block['rich']['body'] = ''.join(fmt.parts)
                if block['i'] == 0:
                    paths(block['tree'])
                if block['enabled'] and doc['published']:
                    plan.append(compile_task(block,group,j))
        if doc['published']:
            require(plan, 'Добавьте хотя бы одно задание.')
            check_rules(plan,doc['rules'])
        return plan
    except (TypeError, KeyError, ValueError, IndexError, AttributeError, OverflowError):
        raise HTTPException(422, 'Проверьте структуру исследования и условия переходов.')
