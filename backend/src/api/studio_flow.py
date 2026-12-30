"""Replay a prefix against the saved plan. Never trust client scores or destinations."""
import json
from .studio_schema import require, paths, string


def matches(rule, replies):
    a = replies.get(rule['src'])
    if a is None:
        return False
    op = rule['op']
    if a['skip'] or op == 'skip':
        return a['skip'] and op == 'skip'
    x, value = a['answer'], rule.get('value')
    if op == 'answered':
        return True
    if op in ('match','miss'):
        return a['matched'] == (op == 'match')
    if op == 'item':
        return x == json.loads(value)
    if op == 'back':
        return any(e['op'] == 'back' for e in a['events'])
    if op in ('full','partial'):
        return (None in x) == (op == 'partial')
    if op in ('has','lacks'):
        return (value in (x if isinstance(x,list) else [x])) == (op == 'has')
    return (value.strip().lower() in x.lower()) == (op == 'contains')


def validate(t, raw):
    require(raw.get('uid') == t['uid'] and raw.get('step') == t['step'])
    seconds, skip = raw['seconds'], raw['skip']
    require(type(seconds) is int and 0 <= seconds <= 1000000)
    require(type(skip) is bool and (not skip or t.get('optional', True)))
    result = dict(uid=t['uid'], step=t['step'], seconds=seconds, skip=skip, events=[])
    x = raw.get('answer')
    if t['i'] == 0:
        choices = set(map(tuple, paths(t['tree'])))
        current, confirmed = [], False
        events = raw['events']
        require(isinstance(events, list) and len(events) <= 10000)
        for e in events:
            path, op = e['path'], e['op']
            require(not confirmed and isinstance(path,list))
            if op == 'confirm':
                require(path and current == path == x)
                confirmed = True
            else:
                require(e['from'] == current)
                if op == 'open':
                    require(tuple(path) in choices and path[:-1] == current)
                else:
                    require(op == 'back' and current and path == current[:-1])
                current = path
            result['events'].append(dict(op=op, path=path, **({} if confirmed else {'from':e['from']})))
        require(confirmed != skip)
        result.update(matched=confirmed and x == t['expected'])
    if t['i'] == 2:
        order = raw['order']
        require(isinstance(order,list) and sorted(order) == sorted(t['opts']))
        for i, opt in enumerate(t['opts']):
            if not t['shuffle'] or opt in t['fixed'] or i >= len(t['base']):
                require(order[i] == opt)
        result.update(order=order)
    if skip:
        return result
    if t['i'] == 1:
        cats = raw['cats']
        require(isinstance(cats,list) and len(cats)==len(set(cats)) <= 2000 and all(string(c) for c in cats))
        require(cats == t['groups'] if t['kind']=='closed' else set(t['groups']) <= set(cats))
        require(isinstance(x,list) and len(x)==len(t['cards']) and any(x))
        require(all(c is None or c in cats for c in x))
        result.update(cats=cats)
    if t['i'] == 2:
        picks = x if t['multi'] else [x]
        require(isinstance(picks,list) and len(set(picks))==len(picks) and set(picks)<=set(t['opts']))
        if t['none'] and 'Ничего из перечисленного' in picks:
            require(len(picks)==1)
        else:
            require(t['min']<=len(picks)<=t['max'])
        comment = string(raw.get('comment',''),1500)
        require(bool(comment)==bool(t['other'] and 'Другое' in picks))
        result.update(comment=comment)
    if t['i']==3:
        require(string(x))
    return dict(result,answer=x)


def replay(study, prefix):
    answers, log, replies = [], [], {}
    plan, rules = study['plan'], study['doc']['rules']
    pos = 0
    while pos < len(plan):
        t = plan[pos]
        uid = t['uid']
        if len(answers)==len(prefix):
            return t, answers, log
        a = replies[uid] = validate(t,prefix[len(answers)])
        answers.append(a)
        if t.get('carry') and not a['skip']:
            picks = a['answer'] if t['multi'] else [a['answer']]
            opts = [s for s in t['base'] if (s in picks)==(t['carry']=='yes')]
            if opts:
                follow = dict(t, q=t['follow'], base=opts, opts=opts, follow='', carry='', min=1, max=1,
                              multi=False, other=False, none=False, correct='', rich=None, optional=True,
                              step='follow', version=t['q'], fixed=[s for s in t['fixed'] if s in opts])
                if len(answers)==len(prefix):
                    return follow, answers, log
                answers.append(dict(validate(follow,prefix[len(answers)]), followTask=follow))
        p = rules.get(uid,{})
        to = p.get('otherwise','next')
        why = 'Иначе' if p.get('rules') else 'По порядку'
        for i,r in enumerate(p.get('rules',[])):
            if matches(r,replies):
                to, why = r['to'], f'Правило {i+1}'
                break
        row = dict(uid=uid,status='Пропустили' if a['skip'] else 'Ответили',why=why)
        log.append(row)
        pos += 1
        while pos<len(plan):
            new = plan[pos]
            if to not in ('next',new['uid'],'section-'+new['sectionId']):
                reason = ('Завершение' if to=='end' else 'Переход')+' · '+why
            else:
                to = 'next'
                gate = rules.get(new['uid'],{}).get('gate')
                if not gate or matches(gate,replies)!=bool(gate.get('hide')):
                    break
                reason = 'Скрыто по условию' if gate.get('hide') else 'Не выполнено условие показа'
            log.append(dict(uid=new['uid'],status='Не показано',why=reason))
            pos += 1
        row['to'] = plan[pos]['uid'] if pos<len(plan) else 'end'
    require(len(answers)==len(prefix))
    return None, answers, log
