"""Сравнение названий селений со старых листов и с современной карты: приставки (Нов., Ст., Врх.), окончания, варианты в скобках."""
import re
from difflib import SequenceMatcher

MOD = {'нов': 'нов', 'ново': 'нов', 'новая': 'нов', 'новый': 'нов', 'новое': 'нов', 'нв': 'нов', 'ст': 'стар', 'старо': 'стар', 'старая': 'стар', 'старый': 'стар', 'старое': 'стар',
       'в': 'верх', 'вер': 'верх', 'верх': 'верх', 'врх': 'верх', 'верхне': 'верх', 'верхняя': 'верх', 'верхний': 'верх', 'верхние': 'верх', 'верхнее': 'верх',
       'нж': 'ниж', 'ниж': 'ниж', 'нижн': 'ниж', 'нижне': 'ниж', 'нижняя': 'ниж', 'нижний': 'ниж', 'нижние': 'ниж', 'нижнее': 'ниж',
       'б': 'бол', 'бол': 'бол', 'больш': 'бол', 'большая': 'бол', 'большой': 'бол', 'большое': 'бол', 'большие': 'бол', 'м': 'мал', 'мал': 'мал', 'малая': 'мал', 'малый': 'мал', 'малое': 'мал', 'малые': 'мал',
       'ср': 'сред', 'сред': 'сред', 'средняя': 'сред', 'средний': 'сред', 'н': 'н', 'рус': 'рус', 'русская': 'рус', 'русский': 'рус', 'тат': 'тат', 'татарская': 'тат', 'татарский': 'тат'}
KIND = {'х', 'д', 'с', 'пос', 'п', 'арт', 'м-ца', 'з', 'пр', 'с-х', 'сов', 'ст-ца', 'выс', 'хут', 'дер', 'село', 'починок', 'поч', 'гор', 'г', 'зав', 'завод', 'и'}
def parts(label):
    t = label.lower().replace('ё', 'е')
    t = re.sub(r'\(.*?\)', ' ', t)
    toks = [w for w in re.split(r'[^а-яa-z0-9-]+', t.replace('.', ' ')) if w]
    mods, base = set(), []
    for w in toks:
        for piece in w.split('-') if w not in KIND else [w]:
            if piece in KIND or piece.isdigit(): continue
            if piece in MOD: mods.add(MOD[piece])
            else:
                m = re.match(r'^(ново|старо|верхне|нижне|мало|больше)(.{4,})$', piece)
                if m: mods.add(MOD[m.group(1)] if m.group(1) in MOD else m.group(1)[:3]); piece = m.group(2)
                base.append(piece)
    stem = ''.join(base)
    stem = re.sub(r'(ское|ская|ский|ские|ово|ево|ино|ова|ева|ина|овка|евка|инка|ка|а|о|ы|и|е|ь|ъ|я|й)$', '', stem)
    return stem, mods
def sim(a, b):
    sa, ma = parts(a); sb, mb = parts(b)
    if not sa or not sb: return 0.0
    r = SequenceMatcher(None, sa, sb).ratio()
    if ma and mb and not (ma & mb) and 'н' not in ma | mb: r -= 0.25   # «Верхний» против «Нижнего»
    return r
def alts(label):
    inner = re.findall(r'\((.*?)\)', label)
    return [label] + inner
def best_sim(label, names):
    return max((sim(a, n) for a in alts(label) for n in names if n), default=0.0)
