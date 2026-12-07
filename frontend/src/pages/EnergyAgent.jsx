import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api';

const panel = 'rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-5 shadow-sm';
const button = 'rounded-xl bg-cyan-600 text-white px-4 py-2 font-semibold hover:bg-cyan-700 disabled:opacity-50';
const secondary = 'rounded-xl border border-slate-300 dark:border-slate-600 px-4 py-2 font-semibold disabled:opacity-50';
const fmt = n => Number(n ?? 0).toLocaleString(undefined, { maximumFractionDigits: 1 });
const label = s => String(s || '').replaceAll('_', ' ');
const localTime = value => value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'medium' }) : '—';

export default function EnergyAgent() {
  const [state, setState] = useState(null);
  const [history, setHistory] = useState([]);
  const [selected, setSelected] = useState(null);
  const [config, setConfig] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  async function refresh() {
    const [s, h] = await Promise.all([api.get('/api/agent/state'), api.get('/api/agent/decisions')]);
    setState(s.data); setHistory(h.data);
    setConfig(previous => previous ?? s.data.settings);
  }
  useEffect(() => {
    let active = true;
    const poll = () => refresh().catch(() => { if (active) setError('Unable to load agent state. Check backend connection.'); });
    poll(); const timer = setInterval(poll, 5000);
    return () => { active = false; clearInterval(timer); };
  }, []);
  function change(key, value) {
    setConfig(previous => ({ ...previous, [key]: value }));
    setDirty(true); setNotice('');
  }
  async function save(e) {
    e.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      const { data } = await api.put('/api/agent/settings', {
        ...config, target_watts: Number(config.target_watts), manual_watts: Number(config.manual_watts)
      });
      setState(data); setConfig(data.settings); setDirty(false);
      setNotice('Settings saved. ' + (data.settings.enabled ? 'Automatic optimization is enabled.' : 'Automatic optimization is paused.'));
      await refresh();
    } catch (e) { setError(typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Unable to save settings. Check the input.'); }
    finally { setBusy(false); }
  }
  async function optimize() {
    setBusy(true); setError(''); setNotice('');
    try {
      const { data } = await api.post('/api/agent/optimize');
      setSelected(null); setNotice(`Cycle completed. Result: ${fmt(data.after_watts)} W. See decision history.`);
      await refresh();
    } catch (e) { setError(typeof e.response?.data?.detail === 'string' ? e.response.data.detail : 'Optimization failed.'); }
    finally { setBusy(false); }
  }
  const decision = history.find(d => d.id === selected) || history[0];
  const plan = decision?.details?.plan;
  const observed = decision?.details?.state || [];
  const chosen = observed.filter(a => plan?.off_ids?.includes(a.id));
  return <div className="max-w-7xl mx-auto p-5 md:p-8 space-y-6">
    <header className="rounded-2xl bg-slate-900 text-white p-7 border border-cyan-800">
      <div className="text-cyan-300 text-xs font-bold uppercase tracking-widest">VoltVision / Autonomous optimization</div>
      <h1 className="text-3xl font-bold mt-2">Intelligent Energy Agent</h1>
      <p className="text-slate-300 mt-2">Observe, model, search, evaluate, act and verify. When enabled, the utility-based agent evaluates virtual appliances every five seconds.</p>
      <div className="flex flex-wrap gap-2 mt-4">{['Classical AI', 'Bounded subset search', 'SQLite memory', 'No LLM required'].map(t => <span key={t} className="bg-slate-800 rounded-full px-3 py-1 text-xs text-cyan-200">{t}</span>)}</div>
    </header>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">{[['Base load', `${fmt(state?.base_watts)} W`], ['Total active load', `${fmt(state?.total_watts)} W`], ['Operating mode', state?.fixed_load ? 'Manual load' : 'Live monitoring'], ['Agent status', state?.settings?.enabled ? 'Enabled' : 'Paused'], ['Household target', `${fmt(state?.settings?.target_watts)} W`]].map(([k,v]) => <div className={panel} key={k}><p className="text-sm text-slate-500 dark:text-slate-400">{k}</p><p className="text-2xl font-bold mt-2 text-cyan-600 dark:text-cyan-300">{state ? v : '—'}</p></div>)}</div>
    <section className={panel}><h2 className="font-bold text-lg">Energy Agent Controls</h2>
      <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">Set your household goal and operating mode. Only explicitly authorized virtual appliances may be switched off. Configure permissions in <Link className="underline text-cyan-600 dark:text-cyan-300" to="/automations">Automations</Link>.</p>
      {state?.legacy_mode && state.legacy_rules > 0 && <p className="mt-3 text-sm text-amber-600">Existing threshold rules are still active in legacy mode. Saving these settings switches to the new household goal and explicit appliance permissions; existing rules are retained but no longer control the agent.</p>}
      {config && <form onSubmit={save} className="mt-4 space-y-4">
        <div className="flex flex-wrap gap-4 items-end">
          <label className="flex items-center gap-2 text-sm font-medium pb-3"><input type="checkbox" checked={config.enabled} onChange={e=>change('enabled',e.target.checked)} disabled={busy}/> Enable intelligent agent</label>
          <label className="text-sm font-medium">Household power limit (W)<input required type="number" min="1" max="1000000" step="any" value={config.target_watts} onChange={e=>change('target_watts',e.target.value)} disabled={busy} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 dark:bg-slate-800 p-2 w-44"/></label>
          <label className="text-sm font-medium">Operating mode<select value={config.mode} onChange={e=>change('mode',e.target.value)} disabled={busy} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 dark:bg-slate-800 p-2"><option value="live">Live monitoring</option><option value="manual">Manual load</option></select></label>
          {config.mode==='manual' && <label className="text-sm font-medium">Household base load (W)<input required type="number" min="0" max="10000" step="any" value={config.manual_watts} onChange={e=>change('manual_watts',e.target.value)} disabled={busy} className="block mt-1 rounded-lg border border-slate-300 dark:border-slate-600 dark:bg-slate-800 p-2 w-44"/></label>}
        </div>
        <p className="text-xs text-slate-500">Base load excludes active appliance wattage. Live monitoring uses changing simulated readings; manual mode holds your chosen base load. Disabling the agent pauses shutdowns, not monitoring.</p>
        <div className="flex flex-wrap gap-3"><button type="submit" className={secondary} disabled={busy || (!dirty && !state?.legacy_mode)}>Save settings</button>
        <button type="button" className={button} disabled={busy || dirty || state?.legacy_mode || !state?.settings?.enabled} onClick={optimize}>Optimize Energy Now</button></div>
        {dirty && <p className="text-xs text-amber-600">Save changes before optimizing.</p>}
      </form>}
      {error && <p role="alert" className="mt-3 text-red-600 dark:text-red-300">{error}</p>}{notice && <p role="status" className="mt-3 text-emerald-600 dark:text-emerald-300">{notice}</p>}
    </section>
    <section className={panel}><div className="flex flex-wrap justify-between gap-2"><h2 className="text-lg font-bold">Latest reasoning and verification</h2>{decision && <span className="rounded-full bg-cyan-100 dark:bg-cyan-950 text-cyan-800 dark:text-cyan-200 px-3 py-1 text-sm font-semibold">{label(decision.status)}</span>}</div>
    {!decision ? <p className="mt-4 text-slate-500">No recorded decisions. Configure permissions, enable the agent and optimize.</p> : <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mt-4">{[['Before', `${fmt(decision.before_watts)} W`], ['After', `${fmt(decision.after_watts)} W`], ['Target', `${fmt(decision.target_watts)} W`], ['Alternatives', plan?.alternatives ?? '—']].map(([k,v])=><div key={k} className="rounded-xl bg-slate-100 dark:bg-slate-800 p-3"><div className="text-xs text-slate-500 dark:text-slate-400">{k}</div><div className="text-xl font-bold mt-1">{v}</div></div>)}</div>
      <div className="space-y-3 mt-5">{[['Before',decision.before_watts,'bg-amber-500'],['After',decision.after_watts,'bg-cyan-500']].map(([k,v,c])=><div key={k} className="flex gap-3 items-center"><span className="w-14 text-sm">{k}</span><div className="h-3 bg-slate-200 dark:bg-slate-700 rounded-full flex-1 overflow-hidden"><div className={`h-full ${c}`} style={{width:`${100*v/Math.max(1,decision.before_watts,decision.after_watts,decision.target_watts)}%`}} /></div><span className="text-sm w-24 text-right">{fmt(v)} W</span></div>)}</div>
      <p className="mt-5 font-semibold">Selected action: {chosen.length ? `Turn off ${chosen.map(a=>a.name).join(', ')}` : 'No shutdown'}</p><p className="text-sm mt-2">Verified simulated state: {decision.details?.verified === true ? 'Yes' : 'Not verified'}. Goal achieved: {decision.after_watts <= decision.target_watts ? 'Yes' : 'No'}.</p>
      <p className="text-sm mt-2 text-slate-500 dark:text-slate-400">Utility minimizes remaining overload, interruption cost, unnecessary reduction, then device count. {plan && `Selected score: (${plan.score.join(', ')}).`}</p>
      {plan?.comparison?.length > 0 && <div className="overflow-x-auto mt-4"><h3 className="font-bold mb-2">Compared action alternatives</h3><table className="w-full text-sm text-left"><thead><tr><th className="p-2">Action</th><th>Expected W</th><th>Utility loss tuple</th></tr></thead><tbody>{plan.comparison.map((c,i)=><tr key={i} className={`border-t border-slate-200 dark:border-slate-700 ${JSON.stringify(c.off_ids)===JSON.stringify(plan.off_ids)?'bg-cyan-50 dark:bg-cyan-950':''}`}><td className="p-2">{c.off_ids.length?c.off_ids.map(id=>observed.find(a=>a.id===id)?.name||id).join(', '):'No action'}</td><td>{fmt(c.expected_watts)}</td><td>({c.score.join(', ')})</td></tr>)}</tbody></table></div>}
      {observed.length>0 && <div className="overflow-x-auto mt-4"><table className="w-full text-sm text-left"><thead className="text-slate-500"><tr><th className="p-2">Observed device</th><th>Watts</th><th>Initially active</th><th>Eligible</th><th>Action</th></tr></thead><tbody>{observed.map(a=><tr key={a.id} className="border-t border-slate-200 dark:border-slate-700"><td className="p-2">{a.name}</td><td>{a.watts}</td><td>{a.active?'Yes':'No'}</td><td>{a.authorized?'Yes':'No'}</td><td>{plan?.off_ids?.includes(a.id)?'Switch off':'Unchanged'}</td></tr>)}</tbody></table></div>}
    </>}
    </section>
    <section className={panel}><div className="flex justify-between flex-wrap gap-2"><h2 className="font-bold text-lg">Current appliance state</h2><Link className="text-cyan-600 dark:text-cyan-300 underline" to="/automations">Configure permissions</Link></div><div className="overflow-x-auto"><table className="w-full text-sm mt-3 text-left"><thead><tr><th className="p-2">Device</th><th>Power</th><th>State</th><th>Control permission</th><th>Priority</th></tr></thead><tbody>{state?.devices.map(a=><tr key={a.id} className="border-t border-slate-200 dark:border-slate-700"><td className="p-2">{a.name}</td><td>{a.watts} W</td><td>{a.active?'ON':'OFF'}</td><td>{state.legacy_mode ? (a.thresholds.length?'Legacy rule':'Protected') : (a.allowed?'Allowed':'Protected')}</td><td className="capitalize">{a.priority}</td></tr>)}</tbody></table></div></section>
    <section className={panel}><h2 className="text-lg font-bold">Persistent decision history</h2><p className="text-sm text-slate-500 mt-1">Select a recorded decision to inspect its state and utility.</p><div className="overflow-x-auto mt-3"><table className="w-full text-sm text-left"><thead><tr><th className="p-2">Decision</th><th>Local time</th><th>Before → After</th><th>Result</th></tr></thead><tbody>{history.map(d=><tr key={d.id} className="border-t border-slate-200 dark:border-slate-700"><td className="p-2"><button className="text-cyan-600 dark:text-cyan-300 underline" onClick={()=>setSelected(d.id)}>#{d.id}</button></td><td>{localTime(d.created_at)}</td><td>{fmt(d.before_watts)} → {fmt(d.after_watts)} W</td><td>{label(d.status)}</td></tr>)}</tbody></table></div></section>
    <p className="text-xs text-slate-500">Software simulation only. No physical appliances are controlled. This agent uses classical AI search rather than machine learning.</p>
  </div>;
}
