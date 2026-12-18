"""Read-only local checks for a Ukrainian submission. No network. Python 3.9+."""
import argparse
from collections import Counter
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
DOI = re.compile(r'\b10\.\d{4,9}/[-._;()/:a-z0-9+]+', re.I)
UA = ['Мета','Методи дослідження','Отримані результати дослідження',
      'Елементи наукової новизни','Теоретичне та практичне значення викладеного у статті','Ключові слова']
EN = ['Problem and purpose','Research methods','Literature review','Results','Research novelty',
      'Theoretical and practical significance','Conclusions and future work','Keywords']
DECL = ['Конфлікт інтересів','Фінансування','Доступність даних',
        'Використання засобів штучного інтелекту','Внесок авторів']
MAIN = ['Вступ','Постановка проблеми','Аналіз останніх досліджень і публікацій','Мета статті',
        'Виклад основного матеріалу дослідження','Висновки']
BIB = 'Список бібліографічних посилань'
def norm(s):
    return ' '.join(s.replace('\u00ad','').replace('\u200b','').split())
def ids(s):
    return [x.rstrip('.,;:').lower() for x in DOI.findall(s)]
def visible(node):
    if node.tag in (W+'del',W+'moveFrom'):
        return ''
    if node.tag in (W+'t',M+'t'):
        return node.text or ''
    if node.tag in (W+'tab', W+'br',W+'cr'):
        return ' '
    return ''.join(visible(i) for i in node)
def numbers(s):
    result=set()
    for a,b in re.findall(r'(\d+)(?:\s*[-–—]\s*(\d+))?',s):
        a,b=int(a),int(b or a)
        if 0<a<=b<1000:
            result.update(range(a,b+1))
    return result
def sequence(ns):
    s=set(ns)
    return {'numbers':ns, 'duplicates':[n for n,c in Counter(ns).items() if c>1],
            'missing':sorted(set(range(1,min(999,max(s,default=0))+1))-s),
            'out_of_order':ns!=sorted(ns)}
def read(path):
    info={}
    if path.suffix.lower() in ('.txt','.md'):
        lines=path.read_text(encoding='utf-8-sig').splitlines()
        return [(n,norm(re.sub(r'^(?:#+\s*|[-*] )','',t.replace('**','').replace('__',''))),False) for n,t in enumerate(lines,1)],info
    if path.suffix.lower()!='.docx':
        raise ValueError('Use .docx, .txt or .md')
    with ZipFile(path) as z:
        def xml(name):
            return ET.fromstring(z.read(name)) if name in z.namelist() else ET.Element('empty')
        root=xml('word/document.xml')
        rel={x.get('Id'):x.get('Target','') for x in xml('word/_rels/document.xml.rels')}
        ps=list(root.iter(W+'p'))
        if not ps:
            raise ValueError('No Word paragraphs in supported namespace')
        doc=[(i,norm(visible(p)),p.find('.//'+M+'oMath') is not None) for i,p in enumerate(ps,1)]
        info['counts']={k:sum(1 for _ in root.iter(tag)) for k,tag in
            [('OMML',M+'oMath'),('tables',W+'tbl'),('drawings',W+'drawing'),('objects',W+'object'),
             ('insertions',W+'ins'),('deletions',W+'del'),('hidden_runs',W+'vanish')]}
        info['other_parts']=[n for n in z.namelist() if re.match(r'word/(?:header|footer|comments|people|embeddings/)|customXml/|docProps/custom',n)]
        info['personal_property_keys']=[x.tag.split('}')[-1] for part in ['docProps/core.xml','docProps/app.xml'] for x in xml(part)
            if x.tag.split('}')[-1] in ('creator','lastModifiedBy','Company','Manager','description','keywords') and (x.text or '').strip()]
        info['columns']=[int(col.get(W+'num',len(col.findall(W+'col')) or 1)) for col in root.iter(W+'cols')] or [1]
        comments=xml('word/comments.xml')
        info['comments']=len(comments.findall(W+'comment'))
        info['comment_starts']={x.get(W+'id'):i for i,p in enumerate(ps,1) for x in p.iter(W+'commentRangeStart')}
        info['marked_paragraphs']=[i for i,p in enumerate(ps,1) if any(x.tag==W+'highlight' or
           (x.tag==W+'color' and x.get(W+'val','').lower() not in ('auto','000000')) for x in p.iter())]
        # Only explicit Word hyperlink relationships can be confirmed automatically.
        issues=[];good=0
        for (i,t,_),p in zip(doc,ps):
            shown=Counter(ids(t))
            actual=Counter()
            for h in p.iter(W+'hyperlink'):
                dest=rel.get(h.get(R+'id'),'')
                if re.match(r'^https?://(?:dx\.)?doi\.org/',dest,re.I) and ids(dest)==ids(visible(h)) and not dest.endswith(('.',',',';')):
                    actual.update(ids(dest))
            good+=sum((shown & actual).values())
            if shown-actual:
                issues.append(i)
        info['doi_hyperlinks_confirmed']=good
        info['doi_link_review_paragraphs']=issues
    return doc,info

def audit(path):
    doc,word=read(path)
    doc=[row for row in doc if row[1]]
    N=len(doc)
    def label(text,k):
        return bool(re.match(re.escape(k)+r'(?:[.:]\s*|$)',text,re.I))
    def first(k,start=0):
        return next((j for j in range(start,N) if label(doc[j][1],k)),N)
    def section(k,end):
        j=first(k)
        if j>=end: return ''
        return norm(doc[j][1][len(k):].lstrip('.: ' )+' '+' '.join(t for _,t,_ in doc[j+1:end]))
    outline=UA+MAIN+DECL+[BIB]+EN+['References']
    loc={k:first(k) for k in outline}
    present=[k for k in outline if loc[k]<N]
    result={'word':word,'profiles_to_review':[k for k in outline if loc[k]==N],
            'label_order_issues':[b for a,b in zip(present,present[1:]) if loc[a]>=loc[b]]}
    a=section(UA[0],loc[UA[1]])
    b=section('Мета статті',loc[MAIN[4]])
    result['purpose_equal']=a==b if a and b and loc[UA[1]]<N and loc[MAIN[4]]<N else None
    for k in [UA[-1],EN[-1]]:
        j=loc[k]
        if j<N:
            v=doc[j][1][len(k):].strip(' .:')
            result[k]={'semicolon':';' in v,'count':len([x for x in re.split('[,;]',v) if x.strip()])}
    stop=min(loc[BIB],loc['References'])
    body=doc[:stop]
    result['author_queries_or_gaps']=[i for i,t,_ in doc if re.search(
        r'\[(?:автор|уточн|погод|перевір|додат|to be|TBD)|\b(?:TODO|TBD)\b|\.{4,}|…{2,}|(?:яко[їг]|які|чого|кому|кого|що)\w*\)?\s*\?|Нехай Припустимо|До У виразі|формалізаціїована|процедуриа|(?:^|[. ])ШІ\s*$',t,re.I)]
    result['question_marks_before_bibliography']=sum(t.count('?') for _,t,_ in body)
    result['possible_identifiers']=[i for i,t,_ in doc if re.search(r'orcid\.org|[\w.+-]+@[\w-]+\.[a-z]{2,}|github\.com/|gitlab\.com/|(?:\+380)\d{9}',t,re.I)]
    eq=[];er=[];capt=[];tabrefs=[];cites=set()
    for i,t,has_math in body:
        match=re.search(r'\((\d{1,3})\)\s*[,.;]?\s*$',t)
        if match and (has_math or re.search(r'[=≤≥⇒≔]',t)) and not re.search(r'[\wА-Яа-яіїєґ]{3,}\s+\(\d+\)[.,;]?$',t):
            eq.append((i,int(match[1])))
            t=t[:match.start()]
        er.extend((i,int(n)) for n in re.findall(r'\((\d{1,3})\)',t))
        m=re.match(r'Таблиця\s+(\d+)',t,re.I)
        if m: capt.append(int(m[1]))
        tabrefs.extend(int(n) for n in re.findall(r'\bтабл\.\s*(\d+)',t,re.I))
        for group in re.findall(r'\[([0-9,;\s–—-]+)\]',t):
            cites.update(numbers(group))
    result['equations']=sequence([n for _,n in eq])
    result['equations'].update({'paragraph_number_pairs':eq,'possible_mentions':er,'unmatched_mentions':[(i,n) for i,n in er if n not in dict(eq).values()]})
    result['tables']={**sequence(capt),'mentions':tabrefs,'no_caption':sorted(set(tabrefs)-set(capt)),'no_short_mention':sorted(set(capt)-set(tabrefs))}
    def entries(rows):
        return [(int(m[1]),ids(t)) for _,t,_ in rows if (m:=re.match(r'^(\d{1,3})[.)]\s*',t))]
    split=next((j for j in range(loc[BIB]+1,N) if any(label(doc[j][1],k) for k in EN+['References'])),N)
    ua=entries(doc[loc[BIB]+1:split])
    en=entries(doc[loc['References']+1:])
    src,dst=dict(ua),dict(en)
    result['bibliography']={'primary':sequence([n for n,_ in ua]),'references':sequence([n for n,_ in en]),
       'cited':sorted(cites),'no_source':sorted(cites-set(src)),'not_cited':sorted(set(src)-cites),
       'unpaired_or_different_doi':[n for n in sorted(set(src)|set(dst)) if src.get(n)!=dst.get(n)],
       'pairs_without_doi':[n for n in sorted(set(src)&set(dst)) if not src[n] and not dst[n]],
       'duplicate_doi':[k for k,c in Counter(v for _,vals in ua for v in vals).items() if c>1]}
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    try:
        print(json.dumps(audit(p.parse_args().file),ensure_ascii=False,indent=2))
    except (OSError,ValueError,ET.ParseError,BadZipFile) as e:
        sys.exit(str(e))
