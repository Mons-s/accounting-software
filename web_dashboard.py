"""
Owner dashboard — a lightweight HTTP server the shop owner opens on their
phone or tablet to see live sales, stock and alerts without installing anything.

Usage
-----
    import web_dashboard
    port = web_dashboard.start()          # starts once; safe to call again
    ip   = web_dashboard.get_local_ip()
    # owner visits  http://<ip>:<port>  on their phone
"""

import hmac
import html as _html_mod
import json
import secrets as _secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import database as db
import db_connection

PORT = 8765
_server: "HTTPServer | None" = None
_thread: "threading.Thread | None" = None
_token: str = ""
_ca_token: str = ""

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def _summary() -> dict:
    from datetime import date, timedelta

    today_str = date.today().isoformat()
    all_inv   = [dict(r) for r in db.get_all_invoices()]
    products  = [dict(p) for p in db.get_all_products()]

    # Today's paid bills
    today_inv = [i for i in all_inv
                 if (i.get("invoice_date") or "")[:10] == today_str
                 and i.get("status") == "Paid"]
    today_rev = round(sum(float(i.get("grand_total") or 0) for i in today_inv), 2)

    # Last 7 days revenue
    week = []
    for d in range(6, -1, -1):
        ds  = (date.today() - timedelta(days=d)).isoformat()
        rev = round(sum(float(i.get("grand_total") or 0)
                        for i in all_inv
                        if (i.get("invoice_date") or "")[:10] == ds
                        and i.get("status") == "Paid"), 2)
        week.append({"date": ds, "revenue": rev})

    # This month
    month_prefix = today_str[:7]
    month_inv = [i for i in all_inv
                 if (i.get("invoice_date") or "").startswith(month_prefix)
                 and i.get("status") == "Paid"]
    month_rev = round(sum(float(i.get("grand_total") or 0) for i in month_inv), 2)

    # Low stock
    low_stock = []
    for p in products:
        qty       = float(p.get("stock_quantity") or 0)
        threshold = float(p.get("low_stock_threshold") or 0)
        if threshold > 0 and qty <= threshold:
            low_stock.append({
                "name":      p["name"],
                "stock":     qty,
                "threshold": threshold,
                "unit":      p.get("unit", "pcs"),
            })
    low_stock.sort(key=lambda x: x["stock"] / max(x["threshold"], 1))

    # Recent 10 paid bills
    paid = sorted(
        [i for i in all_inv if i.get("status") == "Paid"],
        key=lambda x: str(x.get("created_at") or x.get("invoice_date") or ""),
        reverse=True,
    )[:10]
    recent = [{
        "invoice_number": i["invoice_number"],
        "grand_total":    round(float(i.get("grand_total") or 0), 2),
        "invoice_date":   (i.get("invoice_date") or "")[:10],
    } for i in paid]

    # Outstanding receivables
    unpaid     = [i for i in all_inv if i.get("status") not in ("Paid", "Cancelled")]
    outstanding = round(sum(float(i.get("grand_total") or 0) for i in unpaid), 2)
    overdue     = [i for i in unpaid if (i.get("due_date") or "") < today_str and i.get("due_date")]
    overdue_amt = round(sum(float(i.get("grand_total") or 0) for i in overdue), 2)

    # Today's & month's expenses (from journal entries)
    try:
        with db.get_connection() as _c:
            month_prefix = today_str[:7]
            today_exp_row = _c.execute(
                """SELECT COALESCE(SUM(jl.debit),0) AS amt
                   FROM journal_entry_lines jl
                   JOIN journal_entries je ON je.id = jl.journal_id
                   JOIN ledger_accounts la ON la.id = jl.account_id
                   WHERE la.account_type='Expense' AND je.entry_date=?""",
                (today_str,)
            ).fetchone()
            month_exp_row = _c.execute(
                """SELECT COALESCE(SUM(jl.debit),0) AS amt
                   FROM journal_entry_lines jl
                   JOIN journal_entries je ON je.id = jl.journal_id
                   JOIN ledger_accounts la ON la.id = jl.account_id
                   WHERE la.account_type='Expense' AND je.entry_date LIKE ?""",
                (month_prefix + "%",)
            ).fetchone()
        today_exp = round(float(today_exp_row["amt"] if today_exp_row else 0), 2)
        month_exp = round(float(month_exp_row["amt"] if month_exp_row else 0), 2)
    except Exception:
        today_exp = month_exp = 0.0

    # Offline queue
    queue_count = db.get_offline_queue_count()

    return {
        "today":        {"revenue": today_rev, "bills": len(today_inv),
                         "expenses": today_exp, "date": today_str},
        "month":        {"revenue": month_rev, "bills": len(month_inv),
                         "expenses": month_exp},
        "week":         week,
        "low_stock":    low_stock,
        "recent_bills": recent,
        "outstanding":  {"amount": outstanding, "count": len(unpaid),
                         "overdue_amt": overdue_amt, "overdue_count": len(overdue)},
        "cloud":        db_connection.is_cloud(),
        "queue_count":  queue_count,
    }


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Owner Dashboard</title>
<style>
:root{
  --bg:#0a0f1e;--card:#0d1424;--border:#1e2a3a;
  --accent:#2dd4bf;--green:#2ecc71;--red:#e74c3c;--yellow:#f59e0b;
  --text:#ecf0f1;--muted:#94a3b8;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,sans-serif;font-size:14px}
header{
  background:var(--card);border-bottom:1px solid var(--border);
  padding:14px 18px;display:flex;align-items:center;justify-content:space-between;
  position:sticky;top:0;z-index:10;
}
header h1{font-size:1rem;color:var(--accent);font-weight:700}
#dot{font-size:0.8rem}
main{padding:14px;max-width:540px;margin:0 auto}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:14px}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px}
.lbl{font-size:0.68rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin-bottom:5px}
.val{font-size:1.5rem;font-weight:700}
.sub{font-size:0.72rem;color:var(--muted);margin-top:3px}
.sec{font-size:0.75rem;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin:18px 0 8px}
.bars{display:flex;align-items:flex-end;gap:5px;height:56px;margin-bottom:4px}
.bw{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;height:100%;justify-content:flex-end}
.b{background:var(--accent);border-radius:3px 3px 0 0;width:100%;min-height:2px;opacity:.8}
.b.today{background:var(--green);opacity:1}
.blbls{display:flex;gap:5px}
.blbl{flex:1;text-align:center;font-size:0.6rem;color:var(--muted)}
.row{display:flex;justify-content:space-between;align-items:center;padding:9px 0;border-bottom:1px solid var(--border)}
.row:last-child{border-bottom:none}
.rn{font-size:.85rem}
.rs{font-size:.7rem;color:var(--muted);margin-top:2px}
.badge{font-size:.7rem;padding:2px 8px;border-radius:999px;font-weight:600;white-space:nowrap}
.red{background:rgba(231,76,60,.15);color:var(--red)}
.ylw{background:rgba(245,158,11,.15);color:var(--yellow)}
.grn{color:var(--green);font-weight:600}
.empty{color:var(--muted);font-size:.82rem;text-align:center;padding:14px 0}
#ts{font-size:.68rem;color:var(--muted);text-align:center;margin-top:18px;padding-bottom:28px}
.exp{color:var(--red)}
.warn{color:var(--yellow)}
</style>
</head>
<body>
<header>
  <h1>🏪 Owner Dashboard</h1>
  <span id="dot">…</span>
</header>
<main>
  <div class="grid2">
    <div class="card">
      <div class="lbl">Today's Revenue</div>
      <div class="val" id="rev">—</div>
      <div class="sub" id="rev-sub"></div>
    </div>
    <div class="card">
      <div class="lbl">Today's Expenses</div>
      <div class="val exp" id="todayexp">—</div>
      <div class="sub" id="today-net"></div>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <div class="lbl">This Month Net</div>
      <div class="val" id="mnet">—</div>
      <div class="sub" id="mnet-sub"></div>
    </div>
    <div class="card">
      <div class="lbl">Bills Today</div>
      <div class="val" id="bills">—</div>
      <div class="sub">paid invoices</div>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <div class="lbl">Outstanding</div>
      <div class="val warn" id="outstanding">—</div>
      <div class="sub" id="outstanding-sub"></div>
    </div>
    <div class="card">
      <div class="lbl">Overdue</div>
      <div class="val" id="overdue">—</div>
      <div class="sub" id="overdue-sub"></div>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <div class="lbl">Low Stock Items</div>
      <div class="val" id="lscount">—</div>
      <div class="sub">need attention</div>
    </div>
    <div class="card">
      <div class="lbl">Month Revenue</div>
      <div class="val" id="mrev">—</div>
      <div class="sub" id="mrev-sub"></div>
    </div>
  </div>

  <div class="sec">7-Day Revenue</div>
  <div class="card" style="padding:14px 10px 8px">
    <div class="bars" id="bars"></div>
    <div class="blbls" id="blbls"></div>
  </div>

  <div class="sec">⚠ Low Stock</div>
  <div class="card" id="ls-card"></div>

  <div class="sec">Recent Bills</div>
  <div class="card" id="rb-card"></div>

  <div id="ts"></div>
</main>
<script>
const D=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
const fmt=n=>'₹'+Number(n).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
function esc(s){const t=document.createElement('span');t.textContent=String(s??'');return t.innerHTML;}

function tok(){const p=new URLSearchParams(location.search);return p.get('t')||'';}

async function load(){
  try{
    const r=await fetch('/api/summary?t='+encodeURIComponent(tok()));
    if(!r.ok)throw new Error(r.status);
    const d=await r.json();

    // header
    const online=d.cloud;
    const q=d.queue_count||0;
    document.getElementById('dot').innerHTML=online
      ?'<span style="color:#2ecc71">● Online</span>'+(q?` <span style="color:#f59e0b;font-size:.7rem">${q} queued</span>`:'')
      :'<span style="color:#e74c3c">● Offline</span>'+(q?` <span style="color:#f59e0b;font-size:.7rem">${q} queued</span>`:'');

    // KPIs
    document.getElementById('rev').textContent=fmt(d.today.revenue);
    document.getElementById('rev-sub').textContent=d.today.date;
    document.getElementById('bills').textContent=d.today.bills;
    document.getElementById('mrev').textContent=fmt(d.month.revenue);
    document.getElementById('mrev-sub').textContent=d.month.bills+' bills';
    document.getElementById('lscount').textContent=d.low_stock.length;

    // Today expenses & net
    const todayExp=d.today.expenses||0;
    const todayNet=d.today.revenue-todayExp;
    document.getElementById('todayexp').textContent=fmt(todayExp);
    document.getElementById('today-net').textContent='Net: '+fmt(todayNet);

    // Month net
    const mExp=d.month.expenses||0;
    const mNet=d.month.revenue-mExp;
    document.getElementById('mnet').textContent=fmt(mNet);
    document.getElementById('mnet').className='val'+(mNet<0?' exp':'');
    document.getElementById('mnet-sub').textContent='Rev '+fmt(d.month.revenue)+' · Exp '+fmt(mExp);

    // Outstanding
    const os=d.outstanding||{};
    document.getElementById('outstanding').textContent=fmt(os.amount||0);
    document.getElementById('outstanding-sub').textContent=(os.count||0)+' unpaid bills';
    const ov=document.getElementById('overdue');
    ov.textContent=fmt(os.overdue_amt||0);
    ov.className='val'+(os.overdue_amt>0?' exp':'');
    document.getElementById('overdue-sub').textContent=(os.overdue_count||0)+' overdue bills';

    // bars
    const mx=Math.max(...d.week.map(w=>w.revenue),1);
    const bEl=document.getElementById('bars');
    const lEl=document.getElementById('blbls');
    bEl.innerHTML=lEl.innerHTML='';
    d.week.forEach((w,i)=>{
      const pct=Math.max(4,Math.round(w.revenue/mx*100));
      const isToday=i===6;
      const bw=document.createElement('div');bw.className='bw';
      bw.innerHTML=`<div class="b${isToday?' today':''}" style="height:${pct}%" title="${fmt(w.revenue)}"></div>`;
      bEl.appendChild(bw);
      const ll=document.createElement('div');ll.className='blbl';
      ll.textContent=D[new Date(w.date+'T00:00:00').getDay()];
      lEl.appendChild(ll);
    });

    // low stock
    const lsEl=document.getElementById('ls-card');
    if(!d.low_stock.length){lsEl.innerHTML='<div class="empty">All stock levels OK 🎉</div>';}
    else{lsEl.innerHTML=d.low_stock.map(p=>{
      const pct=p.threshold>0?p.stock/p.threshold:0;
      const cls=pct===0?'red':'ylw';
      const lbl=pct===0?'Out of stock':`${esc(p.stock)} / ${esc(p.threshold)} ${esc(p.unit)}`;
      return`<div class="row"><div><div class="rn">${esc(p.name)}</div></div><span class="badge ${cls}">${lbl}</span></div>`;
    }).join('');}

    // recent bills
    const rbEl=document.getElementById('rb-card');
    if(!d.recent_bills.length){rbEl.innerHTML='<div class="empty">No paid bills yet.</div>';}
    else{rbEl.innerHTML=d.recent_bills.map(b=>
      `<div class="row">
        <div><div class="rn">${esc(b.invoice_number)}</div><div class="rs">${esc(b.invoice_date)}</div></div>
        <span class="grn">${fmt(b.grand_total)}</span>
      </div>`
    ).join('');}

    document.getElementById('ts').textContent='Updated '+new Date().toLocaleTimeString();
  }catch(e){
    document.getElementById('dot').innerHTML='<span style="color:#e74c3c">● Error</span>';
  }
}
load();
setInterval(load,30000);
</script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# CA Portal HTML
# ---------------------------------------------------------------------------

_CA_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CA Portal — __FIRM__</title>
<style>
:root{--bg:#0a0f1e;--card:#0d1424;--border:#1e2a3a;--accent:#3b82f6;--green:#10b981;--red:#ef4444;--yellow:#f59e0b;--text:#e2e8f0;--muted:#94a3b8;--dim:#64748b;}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,sans-serif;font-size:14px}
header{background:var(--card);border-bottom:1px solid var(--border);padding:12px 20px;display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:20}
.hfirm{font-size:1rem;font-weight:700;color:var(--accent)}
.hmeta{font-size:.78rem;color:var(--muted)}
.controls{background:var(--card);border-bottom:1px solid var(--border);padding:10px 20px;position:sticky;top:53px;z-index:19}
.drow{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;margin-bottom:10px}
.drow label{font-size:.78rem;color:var(--muted);display:flex;flex-direction:column;gap:3px}
.drow input[type=date]{background:#1e2a3a;border:1px solid var(--border);color:var(--text);border-radius:5px;padding:5px 8px;font-size:.8rem}
.drow input[type=date]::-webkit-calendar-picker-indicator{filter:invert(.7)}
.btn{background:var(--accent);color:#fff;border:none;border-radius:5px;padding:6px 14px;font-size:.8rem;cursor:pointer;font-weight:600}
.btn:hover{opacity:.85}
.btn-sec{background:#1e2a3a;color:var(--text);border:1px solid var(--border)}
.tabs{display:flex;gap:5px;flex-wrap:wrap}
.tab{background:transparent;color:var(--muted);border:1px solid transparent;border-radius:6px;padding:5px 11px;font-size:.8rem;cursor:pointer;transition:all .15s}
.tab:hover{color:var(--text);background:#1e2a3a}
.tab.active{background:var(--accent);color:#fff}
#report{max-width:960px;margin:0 auto;padding:18px 16px}
.section{background:var(--card);border:1px solid var(--border);border-radius:10px;overflow:hidden;margin-bottom:16px}
.sec-title{font-size:.8rem;font-weight:700;padding:10px 16px;background:#0f1a2e;border-bottom:1px solid var(--border);text-transform:uppercase;letter-spacing:.05em;color:var(--accent)}
table{width:100%;border-collapse:collapse}
th{text-align:left;padding:7px 14px;font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);font-weight:600;border-bottom:1px solid var(--border)}
td{padding:7px 14px;font-size:.8rem;border-bottom:1px solid var(--border);vertical-align:middle}
tr:last-child td{border-bottom:none}
.tr-total td{background:#0f1a2e;font-weight:700}
.amt{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pos{color:var(--green);font-weight:600}
.neg{color:var(--red);font-weight:600}
.kgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;padding:14px}
.kpi{background:#0f1a2e;border-radius:8px;padding:12px;border:1px solid var(--border)}
.klbl{font-size:.68rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin-bottom:5px}
.kval{font-size:1.25rem;font-weight:700}
.loading{color:var(--muted);text-align:center;padding:40px}
footer{text-align:center;font-size:.7rem;color:var(--dim);padding:24px;margin-top:4px}
@media print{
  .controls,.btn,.tab{display:none!important}
  body{background:#fff;color:#000}
  .section,.kpi{background:#fff;border-color:#ccc}
  .sec-title{background:#f0f4f8;color:#333}
  td,th{color:#000;border-color:#ddd}
  header{background:#fff;border-color:#ccc;position:static}
  .hfirm{color:#1d4ed8}.hmeta{color:#666}
}
</style>
</head>
<body>
<header>
  <div>
    <div class="hfirm">&#128202; CA / Accountant Portal &mdash; __FIRM__</div>
    <div class="hmeta">GSTIN: __GSTIN__</div>
  </div>
  <div class="hmeta" id="hdate"></div>
</header>
<div class="controls">
  <div class="drow">
    <label>From<input type="date" id="fd"></label>
    <label>To / As&nbsp;of<input type="date" id="td"></label>
    <button class="btn" onclick="loadReport()">Load Report</button>
    <button class="btn btn-sec" onclick="window.print()">&#128424; Print</button>
  </div>
  <div class="tabs">
    <button class="tab active" onclick="switchTab('pl',this)">P&amp;L Statement</button>
    <button class="tab" onclick="switchTab('bs',this)">Balance Sheet</button>
    <button class="tab" onclick="switchTab('tb',this)">Trial Balance</button>
    <button class="tab" onclick="switchTab('gst',this)">GST Summary</button>
    <button class="tab" onclick="switchTab('aging',this)">Debtors Aging</button>
  </div>
</div>
<div id="report"><div class="loading">Select a date range and click Load Report.</div></div>
<footer>Generated by Bivault &nbsp;&middot;&nbsp; Confidential &nbsp;&middot;&nbsp; For CA / Accountant use only</footer>
<script>
const fmt=n=>'\\u20b9'+Number(n).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
function esc(s){const t=document.createElement('span');t.textContent=String(s??'');return t.innerHTML;}
function tok(){return new URLSearchParams(location.search).get('t')||'';}
let _tab='pl';
(function(){
  const now=new Date(),m=now.getMonth();
  const yr=m>=3?now.getFullYear():now.getFullYear()-1;
  document.getElementById('fd').value=yr+'-04-01';
  document.getElementById('td').value=(yr+1)+'-03-31';
  document.getElementById('hdate').textContent='FY '+yr+'-'+(yr+1).toString().slice(2);
})();
function switchTab(tab,el){
  _tab=tab;
  document.querySelectorAll('.tab').forEach(b=>b.classList.remove('active'));
  el.classList.add('active');
  loadReport();
}
async function loadReport(){
  const fd=document.getElementById('fd').value;
  const td=document.getElementById('td').value;
  if(!fd||!td){document.getElementById('report').innerHTML='<div class="loading">Please select dates.</div>';return;}
  document.getElementById('report').innerHTML='<div class="loading">Loading\\u2026</div>';
  try{
    const t=encodeURIComponent(tok());
    const urls={pl:'/ca/api/pl?from='+fd+'&to='+td+'&t='+t,
                bs:'/ca/api/bs?as_of='+td+'&t='+t,
                tb:'/ca/api/tb?as_of='+td+'&t='+t,
                gst:'/ca/api/gst?from='+fd+'&to='+td+'&t='+t,
                aging:'/ca/api/aging?as_of='+td+'&t='+t};
    const r=await fetch(urls[_tab]);
    if(!r.ok)throw new Error('HTTP '+r.status);
    const d=await r.json();
    if(d.error)throw new Error(d.error);
    const renders={pl:renderPL,bs:renderBS,tb:renderTB,gst:renderGST,aging:renderAging};
    document.getElementById('report').innerHTML=renders[_tab](d,fd,td);
  }catch(e){
    document.getElementById('report').innerHTML='<div class="loading" style="color:var(--red)">Error: '+esc(e.message)+'</div>';
  }
}
function tbl(heads,rows,totRow){
  const AMT_WORDS=['amount','debit','credit','total','balance','cgst','sgst','igst','tax','value'];
  const isAmt=i=>AMT_WORDS.some(w=>heads[i]&&heads[i].toLowerCase().includes(w));
  let h='<table><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>';
  h+=rows.map(r=>'<tr class="'+(r._cls||'')+'">'+r._cells.map((c,i)=>'<td class="'+(isAmt(i)?'amt':'')+'">'+c+'</td>').join('')+'</tr>').join('');
  if(totRow)h+='<tr class="tr-total">'+totRow.map((c,i)=>'<td class="'+(isAmt(i)?'amt':'')+'">'+esc(c)+'</td>').join('')+'</tr>';
  return h+'</tbody></table>';
}
function kpi(label,val,cls){return '<div class="kpi"><div class="klbl">'+esc(label)+'</div><div class="kval '+(cls||'')+'">'+val+'</div></div>';}
function renderPL(d,fd,td){
  const kpis='<div class="kgrid">'+
    kpi('Net Sales (Invoices)',fmt(d.net_sales||0))+
    kpi('Purchase Cost (COGS)',fmt(d.purchase_cost||0),'neg')+
    kpi('Gross Profit',fmt(d.gross_profit||0),(d.gross_profit||0)>=0?'pos':'neg')+
    kpi('Net Profit / Loss',fmt(d.net_profit||0),(d.net_profit||0)>=0?'pos':'neg')+
  '</div>';
  const incRows=[{_cells:[esc('Sales Revenue'),fmt(d.net_sales||0)],_cls:''}];
  (d.other_income||[]).filter(r=>r.amount).forEach(r=>incRows.push({_cells:[esc(r.name),fmt(r.amount)],_cls:''}));
  const expRows=[{_cells:[esc('Purchase Cost (COGS)'),fmt(d.purchase_cost||0)],_cls:''}];
  (d.operating_expenses||[]).filter(r=>r.amount).forEach(r=>expRows.push({_cells:[esc(r.name),fmt(r.amount)],_cls:''}));
  const incSec='<div class="section"><div class="sec-title">Income ('+esc(fd)+' – '+esc(td)+')</div>'+tbl(['Account','Amount'],incRows,['Total Income',fmt((d.net_sales||0)+(d.total_other_income||0))])+'</div>';
  const expSec='<div class="section"><div class="sec-title">Expenses &amp; Cost of Goods</div>'+tbl(['Account','Amount'],expRows,['Total Expenses',fmt((d.purchase_cost||0)+(d.total_operating_expenses||0))])+'</div>';
  const margin=d.gross_margin?'<div style="padding:8px 14px;font-size:.78rem;color:var(--muted)">Gross Margin: '+(d.gross_margin.toFixed(1))+'% &nbsp;|&nbsp; Invoices: '+(d.invoice_count||0)+'</div>':'';
  return kpis+incSec+expSec+'<div class="section">'+margin+'</div>';
}
function renderBS(d,asOf){
  function sec(title,rows,total){
    const r=(rows||[]).filter(r=>r.balance||r.raw_balance).map(r=>({_cells:[esc(r.code||''),esc(r.name||''),fmt(r.balance||r.raw_balance||0)],_cls:''}));
    return'<div class="section"><div class="sec-title">'+esc(title)+'</div>'+tbl(['Code','Account','Balance'],r,['','Total '+title,fmt(total||0)])+'</div>';
  }
  const niSec='<div class="section"><div class="sec-title">Net Income (retained)</div><div style="padding:12px 16px;font-size:.85rem">P&amp;L Net Income as of '+esc(asOf)+': <span class="'+(d.net_income>=0?'pos':'neg')+'">'+fmt(d.net_income||0)+'</span></div></div>';
  return sec('Assets',d.assets,d.total_assets)+sec('Liabilities',d.liabilities,d.total_liab)+sec('Equity',d.equity,d.total_equity)+niSec;
}
function renderTB(d,asOf){
  const rows=(d.rows||[]).map(r=>({_cells:[esc(r.code),esc(r.name),esc(r.account_type),r.debit>0?fmt(r.debit):'—',r.credit>0?fmt(r.credit):'—'],_cls:''}));
  return'<div class="section"><div class="sec-title">Trial Balance as of '+esc(asOf)+'</div>'+tbl(['Code','Account','Type','Debit','Credit'],rows,['','Total','',fmt(d.total_dr||0),fmt(d.total_cr||0)])+'</div>';
}
function renderGST(d,fd,td){
  const kpis='<div class="kgrid">'+
    kpi('Taxable Sales',fmt(d.taxable_value||0))+
    kpi('GST Collected',fmt(d.total_tax||0),'neg')+
    kpi('ITC Available',fmt(d.itc_available||0),'pos')+
    kpi('Net GST Payable',fmt(d.net_gst_payable||0),(d.net_gst_payable||0)>0?'neg':'pos')+
  '</div>';
  const rateRows=(d.rate_rows||[]).map(r=>({_cells:[fmt(r.gst_rate||0)+'%',fmt(r.taxable_value||0),fmt(r.cgst||0),fmt(r.sgst||0),fmt(r.igst||0),fmt(r.total_tax||0)],_cls:''}));
  const rateSec=rateRows.length?'<div class="section"><div class="sec-title">Rate-wise Breakup ('+esc(fd)+' – '+esc(td)+')</div>'+tbl(['GST %','Taxable Value','CGST','SGST','IGST','Total Tax'],rateRows)+'</div>':'';
  const monRows=(d.monthly||[]).map(r=>({_cells:[esc(r.month||''),fmt(r.cgst||0),fmt(r.sgst||0),fmt(r.igst||0),fmt((r.cgst||0)+(r.sgst||0)+(r.igst||0))],_cls:''}));
  const monSec=monRows.length?'<div class="section"><div class="sec-title">Month-wise GST</div>'+tbl(['Month','CGST','SGST','IGST','Total'],monRows)+'</div>':'';
  return kpis+rateSec+monSec;
}
function renderAging(d,asOf){
  const BKT=['0–30 days','31–60 days','61–90 days','91–120 days','120+ days'];
  const rows=(d.clients||[]).map(r=>({_cells:[esc(r.name),...(r.buckets||[]).map(fmt),fmt(r.total)],_cls:''}));
  const grand=(d.clients||[]).reduce((a,c)=>{(c.buckets||[]).forEach((v,i)=>a[i]=(a[i]||0)+v);a[5]=(a[5]||0)+(c.total||0);return a;},[]);
  return'<div class="section"><div class="sec-title">Debtors Aging as of '+esc(asOf)+'</div>'+tbl(['Client',...BKT,'Total'],rows,['Total',...grand.map(fmt)])+'</div>';
}
loadReport();
</script>
</body>
</html>"""


# ---------------------------------------------------------------------------
# CA Portal data helpers
# ---------------------------------------------------------------------------

def _ca_pl_data(from_date: str, to_date: str) -> dict:
    data = db.get_pl_report(from_date, to_date)
    result = dict(data)
    result["other_income"]        = [{"name": n, "amount": a} for n, a in (data.get("other_income") or [])]
    result["operating_expenses"]  = [{"name": n, "amount": a} for n, a in (data.get("operating_expenses") or [])]
    result["income"]   = result["other_income"]
    result["expenses"] = result["operating_expenses"]
    return result


def _ca_bs_data(as_of_date: str) -> dict:
    data = db.get_balance_sheet(as_of_date)
    return {
        "assets":       [dict(r) for r in (data.get("assets")      or [])],
        "liabilities":  [dict(r) for r in (data.get("liabilities")  or [])],
        "equity":       [dict(r) for r in (data.get("equity")       or [])],
        "net_income":   float(data.get("net_income",   0)),
        "total_assets": float(data.get("total_assets", 0)),
        "total_liab":   float(data.get("total_liab",   0)),
        "total_equity": float(data.get("total_equity", 0)),
    }


def _ca_tb_data(as_of_date: str) -> dict:
    data = db.get_trial_balance(as_of_date)
    rows = [dict(r) for r in (data.get("rows") or [])]
    return {
        "rows":      rows,
        "total_dr":  float(data.get("total_dr", 0)),
        "total_cr":  float(data.get("total_cr", 0)),
    }


def _ca_gst_data(from_date: str, to_date: str) -> dict:
    data = db.get_gst_summary(from_date, to_date)
    # Add ITC from purchases
    itc = 0.0
    try:
        with db.get_connection() as _c:
            pr = _c.execute(
                """SELECT COALESCE(SUM(cgst_total + sgst_total + igst_total), 0) AS itc
                   FROM purchases WHERE bill_date BETWEEN ? AND ?""",
                (from_date, to_date),
            ).fetchone()
            itc = float(pr["itc"] or 0) if pr else 0.0
    except Exception:
        itc = 0.0
    total_tax = float(data.get("total_tax") or (data.get("cgst", 0) + data.get("sgst", 0) + data.get("igst", 0)))
    result = dict(data)
    result["itc_available"]  = itc
    result["net_gst_payable"] = round(total_tax - itc, 2)
    result["total_tax"]      = total_tax
    return result


def _ca_aging_data(as_of_date: str) -> dict:
    data = db.get_debtors_aging(as_of_date)
    clients = []
    for c in (data.get("clients") or []):
        clients.append({
            "name":    c["name"],
            "buckets": [float(x) for x in (c.get("buckets") or [])],
            "total":   float(c.get("total") or 0),
        })
    return {"clients": clients, "grand_total": float(data.get("grand_total", 0))}


class _Handler(BaseHTTPRequestHandler):
    def _check_token(self) -> bool:
        params = parse_qs(urlparse(self.path).query)
        tok = params.get("t", [""])[0]
        return bool(tok and _token and hmac.compare_digest(tok, _token))

    def _check_ca_token(self) -> bool:
        params = parse_qs(urlparse(self.path).query)
        tok = params.get("t", [""])[0]
        return bool(tok and _ca_token and hmac.compare_digest(tok, _ca_token))

    def _send_json(self, data: dict, status: int = 200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed_path = urlparse(self.path).path

        # ── CA portal routes ──────────────────────────────────────────────
        if parsed_path in ("/ca", "/ca/"):
            if not self._check_ca_token():
                self.send_response(403); self.end_headers(); return
            try:
                firm = db.get_firm_settings()
                firm_d = dict(firm) if firm else {}
                firm_name = _html_mod.escape(firm_d.get("firm_name") or "Your Business")
                gstin     = _html_mod.escape(firm_d.get("gstin") or "—")
            except Exception:
                firm_name, gstin = "Your Business", "—"
            body = (_CA_HTML
                    .replace("__FIRM__", firm_name)
                    .replace("__GSTIN__", gstin)
                    ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed_path.startswith("/ca/api/"):
            if not self._check_ca_token():
                self.send_response(403); self.end_headers(); return
            params = parse_qs(urlparse(self.path).query)
            fd  = params.get("from",  [""])[0]
            td  = params.get("to",    [""])[0]
            asof = params.get("as_of", [td or ""])[0]
            endpoint = parsed_path[len("/ca/api/"):]
            try:
                if endpoint == "pl":
                    self._send_json(_ca_pl_data(fd, td))
                elif endpoint == "bs":
                    self._send_json(_ca_bs_data(asof))
                elif endpoint == "tb":
                    self._send_json(_ca_tb_data(asof))
                elif endpoint == "gst":
                    self._send_json(_ca_gst_data(fd, td))
                elif endpoint == "aging":
                    self._send_json(_ca_aging_data(asof))
                else:
                    self.send_response(404); self.end_headers()
            except Exception as exc:
                self._send_json({"error": str(exc)}, 500)
            return

        # ── Owner dashboard routes ────────────────────────────────────────
        if not self._check_token():
            self.send_response(403)
            self.end_headers()
            return

        if parsed_path in ("/", "/index.html"):
            body = _HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(body)
        elif parsed_path == "/api/summary":
            try:
                self._send_json(_summary())
            except Exception:
                self._send_json({"error": "Internal server error"}, 500)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):  # silence access log
        pass


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_local_ip() -> str:
    """Best-guess LAN IP address (not 127.0.0.1)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def get_ca_token() -> str:
    """Return the current CA portal token (empty string if not yet initialised)."""
    return _ca_token


def regenerate_ca_token() -> str:
    """Generate a new CA portal token, persist it to DB, and return it."""
    global _ca_token
    _ca_token = _secrets.token_urlsafe(32)
    try:
        db.set_ca_token(_ca_token)
    except Exception:
        pass
    return _ca_token


def start(port: int = PORT, bind_host: str = "127.0.0.1") -> tuple:
    """Start the dashboard server (idempotent). Returns (port, owner_token).

    bind_host defaults to localhost.  Pass "0.0.0.0" only when LAN access is
    intentionally required (e.g. the Owner Dashboard QR-code flow).
    """
    global _server, _thread, _token, _ca_token
    if _thread and _thread.is_alive():
        return port, _token
    _token = _secrets.token_urlsafe(32)
    # Load or create the persistent CA token
    try:
        stored = db.get_ca_token()
        if stored:
            _ca_token = stored
        else:
            _ca_token = _secrets.token_urlsafe(32)
            db.set_ca_token(_ca_token)
    except Exception:
        _ca_token = _secrets.token_urlsafe(32)
    _server = HTTPServer((bind_host, port), _Handler)
    _thread = threading.Thread(target=_server.serve_forever, daemon=True, name="dashboard-http")
    _thread.start()
    return port, _token


def stop() -> None:
    global _server
    if _server:
        _server.shutdown()
        _server = None
