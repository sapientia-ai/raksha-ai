"""Grounded presentation of public tool results; no additional model calls."""

def obj(x): return x if isinstance(x,dict) else {}
def items(x): return x if isinstance(x,list) else []
def val(x):
    if x is None or x=='': return 'Not specified'
    if isinstance(x,bool): return 'Yes' if x else 'No'
    if isinstance(x,list): return ', '.join(val(v) for v in x) or 'Not specified'
    return str(x)

def case_fields(c):
    v=obj(c.get('vehicle')); s=obj(c.get('system'))
    return {'Vehicle': ' '.join(str(v.get(k,'')) for k in ('make','model')).strip(), 'Model year':v.get('model_year'),'Vehicle category':v.get('vehicle_category'),'System':s.get('system_name') or c.get('system'),'Component':s.get('component') or c.get('component'),'Severity':c.get('severity'),'Operating conditions':c.get('operating_conditions')}

def synthesize(public):
    """Return plain text sections; never expose blocked engineering claims."""
    d=obj(public.get('result')); status=public.get('workflow_status'); code=public.get('error_code'); sections=[]
    def add(title,text='',fields=None): sections.append({'title':title,'text':text,'fields':fields or {}})
    if status=='clarification_required':
        add('More information needed', ' '.join(items(public.get('clarification_questions'))) or 'Please provide the missing investigation details.')
    elif status in ('failed','rejected'):
        messages={'INPUT_SECURITY_REJECTED':'This request was blocked by the input security policy.','PREPARATION_NOT_AUTHORIZED':'Your role cannot prepare investigation cases.','APPROVAL_NOT_AUTHORIZED':'Only an authorized reviewer can approve or reject a draft.','TOOL_INTENT_REJECTED':'The proposed tool arguments did not match the request.','WRITE_OUTCOME_UNCERTAIN':'The write outcome is uncertain. Inspect the database before retrying.','RESUME_OUTCOME_UNCERTAIN':'The approval outcome is uncertain. Inspect the database before retrying.'}
        add('Request not completed',messages.get(code) or public.get('message') or 'The request could not be completed. Check the technical details or terminal logs.')
    elif d.get('status')=='blocked' or d.get('release_status')=='blocked':
        add('Engineering answer withheld','The generated answer did not meet release requirements. Engineering review is needed before it can be used.')
    elif d.get('status')=='created' and d.get('case_created') is True:
        add('Investigation created','The approved investigation was saved.',{'Case ID':d.get('case_id')})
    elif d.get('status')=='rejected': add('Investigation rejected','The draft was rejected; no case was created.')
    elif d.get('status')=='duplicate_detected':
        add('Possible duplicate investigation','A matching investigation was detected. No new case was created.')
        for c in items(d.get('duplicate_cases')): add(val(c.get('case_id')),val(c.get('issue_title')),{'Similarity score':c.get('similarity_score')})
    elif isinstance(d.get('response'),dict):
        r=d['response']; add('Engineering answer',r.get('summary') or 'No summary available.')
        for c in items(r.get('technical_claims')):
            add('Technical requirement',val(c.get('requirement')),{'Standard':c.get('standard_id'),'Clause':c.get('clause'),'Vehicle categories':c.get('vehicle_categories'),'Conditions':c.get('conditions'),'Evidence':c.get('evidence_ids')})
            for e in items(c.get('engineering_values')): add('Engineering value','',e)
        for c in items(r.get('applicable_standards')): add('Standard reference',val(c.get('title')),{'Standard':c.get('standard_id'),'Role':c.get('role'),'Applicability':c.get('applicability'),'Vehicle categories':c.get('vehicle_categories'),'Evidence':c.get('evidence_ids')})
        for key,title in [('limitations','Limitations'),('clarification_questions','Clarifications'),('recommended_next_steps','Recommended next steps')]:
            if r.get(key): add(title,'\n'.join(map(val,items(r[key]))))
        for c in items(d.get('citations')): add('Source '+val(c.get('evidence_id')),val(c.get('title')),{'Standard':c.get('ais_code'),'PDF page':c.get('page_number'),'Source URL':c.get('source_url')})
    elif any(isinstance(d.get(k),dict) for k in ('local','public')):
        for source in ('local','public'):
            p=obj(d.get(source))
            if not p or p.get('status')=='not_requested': continue
            records=items(p.get('results')); add('Historical investigations' if source=='local' else 'Public NHTSA complaints',f"Returned {len(records)} of {val(p.get('total_matches'))} matching records. Source status: {val(p.get('status'))}." + (' No matching records found.' if p.get('status')=='no_results' else ''))
            for c in records:
                if source=='local':
                    fields=case_fields(c); fields.update({'Investigation status':c.get('status'),'Root cause status':c.get('root_cause_status'),'Root cause':c.get('root_cause'),'Corrective action':c.get('corrective_action'),'Source type':c.get('source_type')})
                    add(val(c.get('case_id'))+' — '+val(c.get('issue_title')),c.get('issue_description') or '',fields)
                    for ref in items(c.get('standard_references')): add('Candidate standard: '+val(ref.get('standard_id')),ref.get('relevance_note') or '',{'Clause':ref.get('clause'),'Verification':ref.get('verification_status')})
                else:
                    add('Complaint '+val(c.get('complaint_id') or c.get('odi_number') or c.get('odiNumber')),'Unverified consumer report.',{k.replace('_',' ').title():v for k,v in c.items() if k in {'complaint_id','odi_number','odiNumber','date_complaint_filed','date_of_incident','date_filed','incident_date','complaint_date','crash','fire','injuries','deaths','number_of_injuries','number_of_deaths','source_url','verification_status','component','components','components_raw','make','model','model_year'}})
        if d.get('limitations'): add('Interpretation limits','\n'.join(map(val,items(d['limitations']))))
    else: add('Investigation result',public.get('message') or 'The workflow finished. See technical details for the backend status.')
    return sections
