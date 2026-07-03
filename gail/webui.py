"""The embedded single-page war-room UI.

Kept as one Python string so PyInstaller one-file builds need no data files.
Vanilla HTML/CSS/JS — talks to the local API in web.py, streams chat as NDJSON.
"""

HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GAiL — War Room</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>&#9876;&#65039;</text></svg>">
<style>
:root{
  --bg:#12151b; --panel:#1a1f27; --panel2:#212834; --line:#2c3543;
  --text:#dce3ec; --dim:#8b98a9; --accent:#e0a458; --accent2:#7fb069;
  --danger:#d1605e; --user:#2a3a52;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
  font:15px/1.5 "Segoe UI",system-ui,-apple-system,sans-serif;height:100vh;
  display:flex;flex-direction:column}
header{display:flex;align-items:center;gap:14px;padding:10px 18px;
  background:var(--panel);border-bottom:1px solid var(--line)}
header h1{font-size:18px;margin:0;letter-spacing:.5px}
header h1 span{color:var(--accent)}
.badge{background:var(--panel2);border:1px solid var(--line);border-radius:6px;
  padding:2px 10px;font-size:12.5px;color:var(--dim)}
.badge b{color:var(--text)}
#syncBtn{margin-left:auto}
nav{display:flex;gap:2px;background:var(--panel);padding:0 12px;
  border-bottom:1px solid var(--line)}
nav button{background:none;border:none;color:var(--dim);padding:10px 16px;
  cursor:pointer;font-size:14px;border-bottom:2px solid transparent}
nav button.active{color:var(--accent);border-bottom-color:var(--accent)}
nav button:hover{color:var(--text)}
main{flex:1;overflow:hidden;display:flex}
.tab{display:none;flex:1;overflow:auto;padding:18px}
.tab.active{display:flex;flex-direction:column}
button.btn{background:var(--accent);color:#1a1408;border:none;border-radius:6px;
  padding:8px 16px;font-weight:600;cursor:pointer;font-size:14px}
button.btn:disabled{opacity:.5;cursor:default}
button.btn.ghost{background:var(--panel2);color:var(--text);border:1px solid var(--line)}
button.btn.mini{padding:3px 10px;font-size:12.5px;font-weight:500}
button.btn.danger{background:var(--danger);color:#fff}
input,select,textarea{background:var(--panel2);border:1px solid var(--line);
  color:var(--text);border-radius:6px;padding:8px 10px;font-size:14px;font-family:inherit}
input:focus,textarea:focus{outline:1px solid var(--accent)}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;
  padding:16px;margin-bottom:14px}
.card h3{margin:0 0 10px;font-size:15px;color:var(--accent)}
.hint{color:var(--dim);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.stat{background:var(--panel2);border:1px solid var(--line);border-radius:8px;
  padding:10px 14px;text-align:center}
.stat .n{font-size:22px;font-weight:700;color:var(--accent)}
.stat .l{font-size:12px;color:var(--dim)}
#banner{display:none;background:#3a2f1a;border-bottom:1px solid #5a4a26;
  color:#e8d5a8;padding:8px 18px;font-size:13.5px}
/* war room */
#chatlog{flex:1;overflow-y:auto;padding:6px 4px;display:flex;flex-direction:column;gap:12px}
.msg{max-width:860px;border-radius:10px;padding:10px 14px;white-space:normal}
.msg.user{background:var(--user);align-self:flex-end}
.msg.ai{background:var(--panel);border:1px solid var(--line);align-self:flex-start}
.msg.err{background:#3a2020;border:1px solid var(--danger);align-self:flex-start}
.toolchip{display:inline-block;background:var(--panel2);border:1px solid var(--line);
  color:var(--dim);border-radius:20px;padding:1px 10px;font-size:12px;margin:2px 4px 2px 0;
  font-family:ui-monospace,Consolas,monospace}
#chatform{display:flex;gap:10px;padding-top:12px}
#chatinput{flex:1;resize:none;height:64px}
.msg pre{background:#10141a;border:1px solid var(--line);border-radius:6px;
  padding:10px;overflow-x:auto;font-size:13px}
.msg code{background:#10141a;border-radius:4px;padding:1px 5px;
  font-family:ui-monospace,Consolas,monospace;font-size:13px}
.msg pre code{background:none;border:none;padding:0}
.msg table{border-collapse:collapse;margin:8px 0;display:block;overflow-x:auto}
.msg th,.msg td{border:1px solid var(--line);padding:4px 10px;font-size:13.5px}
.msg th{background:var(--panel2)}
.msg h1,.msg h2,.msg h3{margin:10px 0 4px;font-size:16px;color:var(--accent)}
.msg ul,.msg ol{margin:4px 0;padding-left:22px}
.msg p{margin:6px 0}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:6px 0}
.row label{min-width:170px;color:var(--dim);font-size:13.5px}
.dipl-item{display:flex;gap:10px;align-items:center;padding:6px 8px;
  border-bottom:1px solid var(--line)}
.dipl-item:last-child{border-bottom:none}
.rel-ally{color:var(--accent2);font-weight:600}
.rel-enemy{color:var(--danger);font-weight:600}
.rel-nap{color:var(--accent);font-weight:600}
.spin{display:inline-block;width:14px;height:14px;border:2px solid var(--dim);
  border-top-color:var(--accent);border-radius:50%;animation:sp 1s linear infinite;
  vertical-align:-2px;margin-right:6px}
@keyframes sp{to{transform:rotate(360deg)}}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
#tribeResults .dipl-item{cursor:default}
@media (prefers-color-scheme: light){ /* war rooms are dark; stay dark */ }
</style>
</head>
<body>
<header>
  <h1>&#9876;&#65039; GA<span>i</span>L</h1>
  <span class="badge">world <b id="hWorld">—</b></span>
  <span class="badge">tribe <b id="hTribe">—</b></span>
  <span class="badge" id="hSync">last sync: —</span>
  <span class="badge" id="hUser" style="display:none"></span>
  <button class="btn ghost" id="syncBtn" onclick="doSync()">&#8635; Sync world data</button>
  <button class="btn ghost" id="logoutBtn" style="display:none" onclick="doLogout()">Log out</button>
</header>
<div id="banner"></div>
<nav>
  <button data-tab="war" class="active" onclick="showTab('war')">War Room</button>
  <button data-tab="dash" onclick="showTab('dash')">Dashboard</button>
  <button data-tab="intel" onclick="showTab('intel')">Intel</button>
  <button data-tab="dipl" onclick="showTab('dipl')">Diplomacy</button>
  <button data-tab="set" onclick="showTab('set')">Settings</button>
</nav>
<main>

<section class="tab active" id="tab-war">
  <div id="chatlog"><div class="msg ai">Commander on deck. Ask me anything about the map,
    our members, the enemy — or tell me to plan an operation.<br><br>
    <span class="hint">Examples: &ldquo;Who are the strongest enemy players within 20 fields of our cluster?&rdquo; &middot;
    &ldquo;Plan a noble op on [target] landing Saturday 07:00&rdquo; &middot;
    &ldquo;We have incomings — who can defend in time?&rdquo;</span></div></div>
  <form id="chatform" onsubmit="sendChat(event)">
    <textarea id="chatinput" placeholder="Give me an objective, or ask about the map... (Enter to send, Shift+Enter for newline)"></textarea>
    <div style="display:flex;flex-direction:column;gap:8px">
      <button class="btn" id="sendBtn" type="submit">Send</button>
      <button class="btn ghost" type="button" onclick="resetChat()">New chat</button>
    </div>
  </form>
</section>

<section class="tab" id="tab-dash">
  <div class="card"><h3>Data on hand</h3><div class="grid" id="stats"></div>
    <p class="hint" style="margin-bottom:0">World data (tribes / players / villages / conquers) comes from
    the game's public feeds via <b>Sync</b>. Troops, incomings and buildings are intel your members share —
    import them in the <b>Intel</b> tab.</p></div>
  <div class="card"><h3>Our tribe</h3><div id="myTribeCard" class="hint">Set your tribe in Settings, then sync.</div></div>
  <div class="card"><h3>Diplomacy</h3><div id="diplSummary" class="hint">Nothing declared yet.</div></div>
</section>

<section class="tab" id="tab-intel">
  <div class="card"><h3>Member packages (GAiL Scout)</h3>
    <p class="hint">Members run <b>GAiL-Scout.exe</b>, copy their overview pages, and hit Send —
    packages land in your Discord intel channel and are ingested automatically on every sync.
    You can also ingest now, or drop a package file a member sent you directly.</p>
    <div class="row">
      <button class="btn" onclick="ingestDiscord()">&#128229; Ingest from Discord now</button>
      <input type="file" id="pkgFile" accept=".json,.gailintel">
      <button class="btn ghost" onclick="importPackage()">Import package file</button>
      <span class="hint" id="res-pkg"></span>
    </div>
    <div id="pkgList" class="hint" style="margin-top:10px">No packages yet.</div>
  </div>
  <p class="hint">Manual CSV imports (the old way — still works). Column headers required.</p>
  <div class="cols">
    <div class="card"><h3>Troop counts</h3>
      <p class="hint">x,y,spear,sword,axe,archer,spy,light,marcher,heavy,ram,catapult,knight,snob<br>
      (any subset of unit columns is fine)</p>
      <input type="file" id="file-troops" accept=".csv,.txt"><br><br>
      <textarea id="paste-troops" rows="5" style="width:100%" placeholder="...or paste CSV here"></textarea><br><br>
      <button class="btn" onclick="doImport('troops')">Import troops</button>
      <span class="hint" id="res-troops"></span></div>
    <div class="card"><h3>Incoming attacks</h3>
      <p class="hint">target_x,target_y,origin_x,origin_y,arrival,type,note<br>
      arrival = server time, YYYY-MM-DD HH:MM:SS</p>
      <input type="file" id="file-incomings" accept=".csv,.txt"><br><br>
      <textarea id="paste-incomings" rows="5" style="width:100%" placeholder="...or paste CSV here"></textarea><br><br>
      <label class="hint"><input type="checkbox" id="inc-replace" checked> replace current incoming list</label><br><br>
      <button class="btn" onclick="doImport('incomings')">Import incomings</button>
      <span class="hint" id="res-incomings"></span></div>
    <div class="card"><h3>Building levels</h3>
      <p class="hint">x,y,building,level &nbsp;(one row per building)</p>
      <input type="file" id="file-buildings" accept=".csv,.txt"><br><br>
      <textarea id="paste-buildings" rows="5" style="width:100%" placeholder="...or paste CSV here"></textarea><br><br>
      <button class="btn" onclick="doImport('buildings')">Import buildings</button>
      <span class="hint" id="res-buildings"></span></div>
  </div>
</section>

<section class="tab" id="tab-dipl">
  <div class="cols">
    <div class="card"><h3>Find a tribe</h3>
      <input id="tribeSearch" placeholder="search tag or name..." style="width:100%"
             oninput="searchTribes(this.value)">
      <div id="tribeResults"></div>
      <p class="hint">Sync world data first if the search finds nothing.</p></div>
    <div class="card"><h3>Declared relations</h3>
      <div id="diplList" class="hint">Nothing declared yet.</div>
      <p class="hint">These are what GAiL treats as friend and foe. The AI can also flag
      <i>suspected</i> hostiles from conquers and incomings, but your declarations rule.</p></div>
  </div>
</section>

<section class="tab" id="tab-set">
  <div class="card" style="max-width:640px"><h3>Settings</h3>
    <div class="row"><label>World</label>
      <input id="set-world" placeholder="en154"> <span class="hint">e.g. en154, us154, de154</span></div>
    <div class="row"><label>My tribe tag</label>
      <input id="set-tribe" placeholder="TAG" list="tribeTags"><datalist id="tribeTags"></datalist></div>
    <div class="row"><label>Server UTC offset (hours)</label>
      <input id="set-offset" type="number" step="0.5" style="width:100px">
      <span class="hint">e.g. 1 for CET worlds, -5 for US East</span></div>
    <div class="row"><label>Anthropic API key</label>
      <input id="set-key" type="password" placeholder="sk-ant-... (stored in gail.json)" style="flex:1"></div>
    <p class="hint">The API key powers the AI leader — get one at console.anthropic.com.
    It stays on this machine; co-leaders log in with accounts, never with the key.</p>
    <button class="btn" onclick="saveSettings()">Save settings</button>
    <span class="hint" id="set-res"></span></div>

  <div class="card" style="max-width:640px"><h3>Discord intel pipeline</h3>
    <div class="row"><label>Webhook URL (for members)</label>
      <input id="set-webhook" placeholder="https://discord.com/api/webhooks/..." style="flex:1"></div>
    <div class="row"><label>Bot token</label>
      <input id="set-bottoken" type="password" placeholder="kept in gail.json" style="flex:1"></div>
    <div class="row"><label>Intel channel ID</label>
      <input id="set-channel" placeholder="right-click channel &rarr; Copy ID"></div>
    <div class="row"><label>Auto sync (minutes)</label>
      <input id="set-autosync" type="number" min="0" step="5" style="width:100px">
      <span class="hint">0 = only when you click Sync (server: 60 is good)</span></div>
    <p class="hint">Setup guide: <b>docs/DISCORD.md</b>. Members paste the webhook URL into
    their Scout; the bot token lets GAiL read the channel.</p>
    <button class="btn" onclick="saveSettings()">Save settings</button></div>

  <div class="card" style="max-width:640px" id="usersCard" hidden><h3>War-room accounts</h3>
    <div id="userList"></div>
    <div class="row" style="margin-top:8px">
      <input id="u-name" placeholder="username" style="width:130px">
      <input id="u-pass" type="password" placeholder="password (8+ chars)" style="width:170px">
      <input id="u-budget" type="number" value="3" step="1" min="0" style="width:70px" title="daily AI budget USD">
      <label class="hint"><input type="checkbox" id="u-admin"> admin</label>
      <button class="btn mini" onclick="addUser()">Add</button>
    </div>
    <p class="hint">Each account gets a daily AI budget (USD). Once any account exists,
    the war room requires login — create your own admin account first!</p></div>
</section>

</main>
<script>
let STATE=null;

function esc(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}

/* minimal markdown: headers, bold/italic/code, fences, lists, tables */
function md(src){
  const lines=src.split("\n");let out=[],i=0;
  const inline=t=>esc(t)
    .replace(/`([^`]+)`/g,"<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g,"<b>$1</b>")
    .replace(/(^|\W)\*([^*\n]+)\*(?=\W|$)/g,"$1<i>$2</i>");
  while(i<lines.length){
    let l=lines[i];
    if(l.startsWith("```")){let buf=[];i++;
      while(i<lines.length&&!lines[i].startsWith("```")){buf.push(lines[i]);i++}
      i++;out.push("<pre><code>"+esc(buf.join("\n"))+"</code></pre>");continue}
    if(/^#{1,4}\s/.test(l)){out.push("<h3>"+inline(l.replace(/^#+\s*/,""))+"</h3>");i++;continue}
    if(/^\s*\|.*\|\s*$/.test(l)&&i+1<lines.length&&/^\s*\|[\s:|-]+\|\s*$/.test(lines[i+1])){
      const cells=r=>r.trim().replace(/^\||\|$/g,"").split("|").map(c=>inline(c.trim()));
      let t="<table><tr>"+cells(l).map(c=>"<th>"+c+"</th>").join("")+"</tr>";i+=2;
      while(i<lines.length&&/^\s*\|.*\|\s*$/.test(lines[i])){
        t+="<tr>"+cells(lines[i]).map(c=>"<td>"+c+"</td>").join("")+"</tr>";i++}
      out.push(t+"</table>");continue}
    if(/^\s*[-*]\s+/.test(l)){let t="<ul>";
      while(i<lines.length&&/^\s*[-*]\s+/.test(lines[i])){
        t+="<li>"+inline(lines[i].replace(/^\s*[-*]\s+/,""))+"</li>";i++}
      out.push(t+"</ul>");continue}
    if(/^\s*\d+[.)]\s+/.test(l)){let t="<ol>";
      while(i<lines.length&&/^\s*\d+[.)]\s+/.test(lines[i])){
        t+="<li>"+inline(lines[i].replace(/^\s*\d+[.)]\s+/,""))+"</li>";i++}
      out.push(t+"</ol>");continue}
    if(l.trim()===""){i++;continue}
    let buf=[l];i++;
    while(i<lines.length&&lines[i].trim()!==""&&!/^(#{1,4}\s|```|\s*[-*]\s|\s*\d+[.)]\s|\s*\|.*\|\s*$)/.test(lines[i])){buf.push(lines[i]);i++}
    out.push("<p>"+buf.map(inline).join("<br>")+"</p>");
  }
  return out.join("");
}

function showTab(name){
  document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("active",b.dataset.tab===name));
  document.querySelectorAll(".tab").forEach(t=>t.classList.toggle("active",t.id==="tab-"+name));
}

async function api(path,body){
  const opt=body!==undefined?{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(body)}:{};
  const r=await fetch(path,opt);
  if(!r.ok){throw new Error((await r.json().catch(()=>({}))).error||r.statusText)}
  return r.json();
}

async function refresh(){
  STATE=await api("/api/state");
  const c=STATE.config;
  hWorld.textContent=c.world; hTribe.textContent=c.my_tribe||"not set";
  hSync.textContent="last sync: "+(STATE.last_sync||"never");
  const u=STATE.user;
  if(u&&!u.local_mode){
    const hu=document.getElementById("hUser");hu.style.display="";
    hu.innerHTML=`<b>${esc(u.username)}</b>${u.budget_left!==null?` · $${u.budget_left} left today`:""}`;
    document.getElementById("logoutBtn").style.display="";
  }
  document.getElementById("set-world").value=c.world;
  document.getElementById("set-tribe").value=c.my_tribe;
  document.getElementById("set-offset").value=c.server_utc_offset_hours;
  document.getElementById("set-webhook").value=c.discord_webhook_url||"";
  document.getElementById("set-channel").value=c.discord_channel_id||"";
  document.getElementById("set-autosync").value=c.auto_sync_minutes||0;
  loadPackages();
  if(u&&u.is_admin){document.getElementById("usersCard").hidden=false;loadUsers();}
  const st=document.getElementById("stats");st.innerHTML="";
  for(const [k,v] of Object.entries(STATE.counts)){
    st.insertAdjacentHTML("beforeend",
      `<div class="stat"><div class="n">${v.toLocaleString()}</div><div class="l">${k}</div></div>`)}
  const mt=document.getElementById("myTribeCard");
  if(STATE.my_tribe_row){const r=STATE.my_tribe_row;
    mt.innerHTML=`<b>[${esc(r.tag)}] ${esc(r.name)}</b> — rank ${r.rank}, ${r.members} members, `+
      `${r.villages} villages, ${r.points.toLocaleString()} points`;}
  else mt.textContent=c.my_tribe?"Tribe '"+c.my_tribe+"' not found in synced data — check the tag or sync.":"Set your tribe in Settings, then sync.";
  renderDipl();
  const banner=document.getElementById("banner");
  if(!STATE.counts.villages){banner.style.display="block";
    banner.innerHTML="&#9888;&#65039; No world data yet — check the world in <b>Settings</b>, then hit <b>Sync world data</b>.";}
  else if(!c.my_tribe){banner.style.display="block";
    banner.innerHTML="&#9888;&#65039; Set <b>your tribe tag</b> in Settings so GAiL knows which side it leads.";}
  else if(!STATE.has_api_key){banner.style.display="block";
    banner.innerHTML="&#9888;&#65039; Add your <b>Anthropic API key</b> in Settings to enable the AI leader.";}
  else banner.style.display="none";
}

function relSpan(rel){return `<span class="rel-${rel}">${rel}</span>`}
function renderDipl(){
  const list=document.getElementById("diplList"),sum=document.getElementById("diplSummary");
  if(!STATE.diplomacy.length){list.textContent="Nothing declared yet.";sum.textContent="Nothing declared yet.";return}
  list.innerHTML=STATE.diplomacy.map(d=>
    `<div class="dipl-item"><b style="min-width:80px">${esc(d.tag)}</b> ${relSpan(d.relation)}
     <span style="flex:1"></span>
     <button class="btn mini ghost" onclick="setDipl('${esc(d.tag)}',null)">remove</button></div>`).join("");
  sum.innerHTML=STATE.diplomacy.map(d=>`<b>${esc(d.tag)}</b> ${relSpan(d.relation)}`).join(" &nbsp;&middot;&nbsp; ");
}

async function doSync(){
  const b=document.getElementById("syncBtn");b.disabled=true;
  b.innerHTML='<span class="spin"></span>syncing...';
  try{await api("/api/sync",{});}catch(e){alert("Sync failed: "+e.message)}
  b.disabled=false;b.innerHTML="&#8635; Sync world data";refresh();
}

async function doImport(kind){
  const fileEl=document.getElementById("file-"+kind);
  const paste=document.getElementById("paste-"+kind).value.trim();
  let csv=paste;
  if(!csv&&fileEl.files.length)csv=await fileEl.files[0].text();
  const res=document.getElementById("res-"+kind);
  if(!csv){res.textContent="pick a file or paste rows first";return}
  res.innerHTML='<span class="spin"></span>';
  try{
    const body={csv};
    if(kind==="incomings")body.replace=document.getElementById("inc-replace").checked;
    const out=await api("/api/import/"+kind,body);
    res.textContent="imported "+out.count+" ✓";refresh();
  }catch(e){res.textContent="error: "+e.message}
}

let searchTimer=null;
function searchTribes(q){
  clearTimeout(searchTimer);
  searchTimer=setTimeout(async()=>{
    const out=await api("/api/tribes?q="+encodeURIComponent(q));
    document.getElementById("tribeResults").innerHTML=out.tribes.map(t=>
      `<div class="dipl-item"><b style="min-width:80px">${esc(t.tag)}</b>
       <span class="hint" style="flex:1">${esc(t.name)} — rank ${t.rank}, ${t.members} members</span>
       <button class="btn mini" onclick="setDipl('${esc(t.tag)}','ally')">ally</button>
       <button class="btn mini ghost" onclick="setDipl('${esc(t.tag)}','nap')">nap</button>
       <button class="btn mini danger" onclick="setDipl('${esc(t.tag)}','enemy')">enemy</button></div>`).join("")
      ||'<p class="hint">no matches</p>';
  },200);
}

async function setDipl(tag,relation){
  await api("/api/diplomacy",{tag,relation});refresh();
}

async function saveSettings(){
  const res=document.getElementById("set-res");res.innerHTML='<span class="spin"></span>';
  try{
    await api("/api/settings",{
      world:document.getElementById("set-world").value.trim(),
      my_tribe:document.getElementById("set-tribe").value.trim(),
      server_utc_offset_hours:parseFloat(document.getElementById("set-offset").value||"0"),
      anthropic_api_key:document.getElementById("set-key").value.trim(),
      discord_webhook_url:document.getElementById("set-webhook").value.trim(),
      discord_bot_token:document.getElementById("set-bottoken").value.trim(),
      discord_channel_id:document.getElementById("set-channel").value.trim(),
      auto_sync_minutes:parseInt(document.getElementById("set-autosync").value||"0")});
    document.getElementById("set-key").value="";
    document.getElementById("set-bottoken").value="";
    res.textContent="saved ✓";refresh();
  }catch(e){res.textContent="error: "+e.message}
}

async function doLogout(){await api("/api/logout",{});location.reload()}

async function ingestDiscord(){
  const res=document.getElementById("res-pkg");res.innerHTML='<span class="spin"></span>';
  try{const out=await api("/api/ingest/discord",{});
    res.textContent=out.error?("error: "+out.error):`imported ${out.imported}, skipped ${out.skipped} ✓`;
    refresh();
  }catch(e){res.textContent="error: "+e.message}
}

async function importPackage(){
  const fileEl=document.getElementById("pkgFile"),res=document.getElementById("res-pkg");
  if(!fileEl.files.length){res.textContent="pick a .gailintel.json file first";return}
  try{
    const out=await api("/api/import/package",{package:await fileEl.files[0].text()});
    res.textContent=`imported from ${out.player} ✓`;refresh();
  }catch(e){res.textContent="error: "+e.message}
}

async function loadPackages(){
  const out=await api("/api/packages");
  const el=document.getElementById("pkgList");
  if(!out.packages.length){el.textContent="No packages yet.";return}
  el.innerHTML=out.packages.slice(0,15).map(p=>
    `<div class="dipl-item"><b style="min-width:110px">${esc(p.player)}</b>
     <span class="hint" style="flex:1">${esc(p.sections||"raw only")} · via ${esc(p.source)}
     · captured ${esc((p.captured_at||"").replace("T"," ").slice(0,16))}</span></div>`).join("");
}

async function loadUsers(){
  const out=await api("/api/users");
  document.getElementById("userList").innerHTML=out.users.map(u=>
    `<div class="dipl-item"><b style="min-width:110px">${esc(u.username)}</b>
     <span class="hint" style="flex:1">${u.is_admin?"admin · ":""}$${u.daily_budget_usd}/day
     · spent today: $${u.spent_today}</span>
     <button class="btn mini ghost" onclick="removeUser('${esc(u.username)}')">remove</button></div>`)
    .join("")||'<p class="hint">No accounts yet — local mode, no login.</p>';
}

async function addUser(){
  try{
    await api("/api/users",{action:"add",
      username:document.getElementById("u-name").value.trim(),
      password:document.getElementById("u-pass").value,
      daily_budget_usd:parseFloat(document.getElementById("u-budget").value||"3"),
      is_admin:document.getElementById("u-admin").checked});
    document.getElementById("u-name").value="";document.getElementById("u-pass").value="";
    loadUsers();
  }catch(e){alert(e.message)}
}
async function removeUser(name){
  if(!confirm("Remove account '"+name+"'?"))return;
  await api("/api/users",{action:"remove",username:name});loadUsers();
}

/* ── war room chat ── */
function addMsg(cls,html){
  const log=document.getElementById("chatlog");
  const div=document.createElement("div");div.className="msg "+cls;div.innerHTML=html;
  log.appendChild(div);log.scrollTop=log.scrollHeight;return div;
}

async function sendChat(ev){
  ev.preventDefault();
  const input=document.getElementById("chatinput"),btn=document.getElementById("sendBtn");
  const text=input.value.trim();if(!text)return;
  input.value="";btn.disabled=true;
  addMsg("user",esc(text));
  const div=addMsg("ai",'<span class="spin"></span>');
  let raw="",tools="";
  try{
    const r=await fetch("/api/chat",{method:"POST",
      headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text})});
    const reader=r.body.getReader(),dec=new TextDecoder();let buf="";
    while(true){
      const {done,value}=await reader.read();if(done)break;
      buf+=dec.decode(value,{stream:true});
      let nl;
      while((nl=buf.indexOf("\n"))>=0){
        const line=buf.slice(0,nl).trim();buf=buf.slice(nl+1);
        if(!line)continue;
        const ev=JSON.parse(line);
        if(ev.type==="text")raw+=ev.text;
        else if(ev.type==="tool")tools+=`<span class="toolchip">&#9881; ${esc(ev.name)}</span>`;
        else if(ev.type==="error"){div.className="msg err";raw+=(raw?"\n\n":"")+ev.message}
        div.innerHTML=(tools?tools+"<br>":"")+(raw?md(raw):'<span class="spin"></span>');
        document.getElementById("chatlog").scrollTop=1e9;
      }
    }
    if(!raw&&!tools)div.innerHTML='<i class="hint">(no reply)</i>';
  }catch(e){div.className="msg err";div.textContent="Connection error: "+e.message}
  btn.disabled=false;input.focus();
}

async function resetChat(){
  await api("/api/chat/reset",{});
  document.getElementById("chatlog").innerHTML="";
  addMsg("ai","New session. What's the objective?");
}

document.getElementById("chatinput").addEventListener("keydown",e=>{
  if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();
    document.getElementById("chatform").requestSubmit();}
});

refresh();
</script>
</body>
</html>
"""

LOGIN_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GAiL — Log in</title>
<style>
body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
  background:#12151b;color:#dce3ec;font:15px/1.5 "Segoe UI",system-ui,sans-serif}
.box{background:#1a1f27;border:1px solid #2c3543;border-radius:12px;padding:34px 38px;
  width:320px;text-align:center}
h1{font-size:22px;margin:0 0 2px}h1 span{color:#e0a458}
p{color:#8b98a9;font-size:13.5px;margin:0 0 20px}
input{display:block;width:100%;box-sizing:border-box;margin:8px 0;background:#212834;
  border:1px solid #2c3543;color:#dce3ec;border-radius:6px;padding:10px 12px;font-size:14px}
input:focus{outline:1px solid #e0a458}
button{width:100%;margin-top:12px;background:#e0a458;color:#1a1408;border:none;
  border-radius:6px;padding:10px;font-weight:700;font-size:14px;cursor:pointer}
#err{color:#d1605e;font-size:13px;height:18px;margin-top:8px}
</style>
</head>
<body>
<form class="box" onsubmit="go(event)">
  <h1>&#9876;&#65039; GA<span>i</span>L</h1>
  <p>War room — members only</p>
  <input id="u" placeholder="username" autocomplete="username" autofocus>
  <input id="p" type="password" placeholder="password" autocomplete="current-password">
  <button>Enter the war room</button>
  <div id="err"></div>
</form>
<script>
async function go(ev){
  ev.preventDefault();
  const r=await fetch("/api/login",{method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({username:u.value.trim(),password:p.value})});
  if(r.ok)location.reload();
  else document.getElementById("err").textContent=(await r.json()).error||"login failed";
}
</script>
</body>
</html>
"""
