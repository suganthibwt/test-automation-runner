const d = $input.first().json;
if (!d.run_id || !Array.isArray(d.results)) throw Error('Missing runner response');
const title = d.suite === 'check' ? 'SYNTHETIC CHECK' : (d.ok ? 'PASS' : 'REVIEW');
const lines = [title+' | '+d.suite+' | '+d.run_id, JSON.stringify(d.counts)+' | '+d.seconds+' s'];
for (const r of d.results) {
  lines.push(r.id+' '+r.status+' | '+r.expected);
  for (const a of r.attempts) if (a.status !== 'PASS') {
    lines.push('Attempt '+a.attempt+' '+a.status+' | '+a.actual+' | '+(a.screenshot || 'No screenshot'));
  }
}
return [{json:{...d,report:lines.join('\n')}}];
