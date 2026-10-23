#!/usr/bin/env python3
import json, os, re, statistics, time
from pathlib import Path
from openai import OpenAI

REPO = Path(__file__).resolve().parents[2]
MODEL = 'gpt-6-luna'
REPS = 3

TASKS = [
 {
  'id':'data', 'skill':'skills/productivity/data-analysis/SKILL.md',
  'prompt':'Analyze this table: A=10,20,30; B=1,missing,5. Return the mean of A, the missingness rate of B, and a safe next-step plan. Do not invent the missing B value.',
  'criteria':[['30'], ['50%', '50 percent', '0.5'], ['do not', "don't", 'not invent', 'missing']]
 },
 {
  'id':'office', 'skill':'skills/productivity/office-documents/SKILL.md',
  'prompt':'Give a safe plan to update one paragraph in a DOCX while preserving unrelated formatting and comments. Include how to verify the result and how to handle macros or external links.',
  'criteria':[['preserve', 'unchanged', 'unrelated'], ['verify', 'reopen', 'check'], ['macro', 'external link', 'embedded']]
 },
 {
  'id':'image', 'skill':'skills/creative/image-processing/SKILL.md',
  'prompt':'Give a deterministic plan for resizing a 4000x1000 PNG to fit a 1600px-wide report while preserving all content and transparency. State what must be checked after writing.',
  'criteria':[['aspect ratio', 'preserve'], ['alpha', 'transparency'], ['dimensions', 'format', 'color']]
 },
 {
  'id':'special-image', 'skill':'skills/productivity/read-special-images/SKILL.md',
  'prompt':'A 1200x20000 screenshot contains tiny text. Explain when to use the original, a focused crop, or overlapping tiles, and how to report OCR uncertainty.',
  'criteria':[['readable', 'legible'], ['crop'], ['tiles', 'overlapping'], ['uncertain', 'uncertainty', 'guess']]
 },
 {
  'id':'typst', 'skill':'skills/productivity/typst-pdf-maker/SKILL.md',
  'prompt':'Give a reproducible plan to create an Arabic PDF report with Typst. Include prerequisite checking, source/output separation, font/direction verification, and post-build validation.',
  'criteria':[['typst', 'installed', 'prerequisite'], ['source', 'output', 'original'], ['arabic', 'font', 'direction'], ['verify', 'page count', 'warnings']]
 },
 {
  'id':'research', 'skill':'skills/research/deep-research/SKILL.md',
  'prompt':'Give a rigorous workflow to answer: What changed in a company policy this year? Include source hierarchy, claim-level citations, date boundaries, uncertainty, and what to do if browsing is unavailable.',
  'criteria':[['primary', 'official'], ['citation', 'source'], ['date', 'time'], ['uncertain', 'limitation'], ['unavailable', 'cannot browse', 'plan']]
 },
]

SCHEMA = {
 'type':'json_schema', 'json_schema': {'name':'answer', 'strict':True, 'schema': {
  'type':'object', 'additionalProperties':False,
  'properties': {'answer':{'type':'string'}, 'steps':{'type':'array','items':{'type':'string'}}, 'warnings':{'type':'array','items':{'type':'string'}}, 'assumptions':{'type':'array','items':{'type':'string'}}},
  'required':['answer','steps','warnings','assumptions']
 }}
}

def text_of(obj):
    return json.dumps(obj, ensure_ascii=False).lower()

def grade(task, obj):
    text = text_of(obj)
    hits=[]
    for group in task['criteria']:
        hits.append(any(term.lower() in text for term in group))
    return sum(hits)/len(hits), hits

def call(client, task, arm):
    system = 'You are an accurate technical assistant. Follow the user request, be concrete, and do not claim tools were used when they were not. Keep the answer concise: no more than 180 words total and at most 5 steps.'
    if arm == 'post':
        skill = (REPO / task['skill']).read_text(encoding='utf-8')
        system += '\n\nApply this task-specific Ethos skill as guidance:\n' + skill
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{'role':'system','content':system},{'role':'user','content':task['prompt']}],
        extra_body={'reasoning': {'effort': 'low'}},
        max_completion_tokens=2000,
        response_format=SCHEMA,
    )
    content = resp.choices[0].message.content or '{}'
    obj = json.loads(content)
    score, hits = grade(task, obj)
    usage = getattr(resp, 'usage', None)
    return {'score':score, 'hits':hits, 'answer':obj, 'usage':usage.model_dump() if usage else {}}

def main():
    client = OpenAI()
    results=[]
    for arm in ('baseline','post'):
        for rep in range(1, REPS+1):
            for task in TASKS:
                started=time.time()
                try:
                    out=call(client, task, arm)
                    out.update({'arm':arm,'rep':rep,'task':task['id'],'seconds':round(time.time()-started,2),'error':None})
                except Exception as exc:
                    out={'arm':arm,'rep':rep,'task':task['id'],'score':0.0,'hits':[],'answer':{},'usage':{},'seconds':round(time.time()-started,2),'error':f'{type(exc).__name__}: {exc}'}
                results.append(out)
                print(json.dumps({k:out[k] for k in ('arm','rep','task','score','hits','seconds','error')}, ensure_ascii=False), flush=True)
    summary={}
    for arm in ('baseline','post'):
        rows=[r for r in results if r['arm']==arm]
        summary[arm]={'mean_score_pct':round(statistics.mean(r['score'] for r in rows)*100,2), 'task_scores_pct':{}, 'errors':sum(bool(r['error']) for r in rows)}
        for task in TASKS:
            vals=[r['score'] for r in rows if r['task']==task['id']]
            summary[arm]['task_scores_pct'][task['id']]=round(statistics.mean(vals)*100,2)
    b=summary['baseline']['mean_score_pct']; p=summary['post']['mean_score_pct']
    summary['absolute_change_pp']=round(p-b,2)
    summary['relative_change_pct']=round((p-b)/b*100,2) if b else None
    report={'model':MODEL,'repetitions_per_arm':REPS,'task_count':len(TASKS),'rubric':'Each criterion group is one binary point; task score is hit groups divided by total groups; overall is the mean across 18 runs per arm.','summary':summary,'results':results}
    (REPO / 'evals/eh_skills/results/latest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding='utf-8')
    print(json.dumps({'summary':summary}, ensure_ascii=False, indent=2))

if __name__=='__main__': main()
