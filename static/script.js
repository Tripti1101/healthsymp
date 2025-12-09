// static/script.js
const symptomsEl = document.getElementById("symptoms");
const checkBtn = document.getElementById("checkBtn");
const loader = document.getElementById("loader");
const resultCard = document.getElementById("resultCard");
const conditionsEl = document.getElementById("conditions");
const stepsEl = document.getElementById("steps");
const disclaimerEl = document.getElementById("disclaimer");
const historyList = document.getElementById("historyList");
const clearHistoryBtn = document.getElementById("clearHistory");

const openLogin = document.getElementById("openLogin");
const openRegister = document.getElementById("openRegister");
const logoutBtn = document.getElementById("logoutBtn");
const userLabel = document.getElementById("userLabel");

const modalBackdrop = document.getElementById("modalBackdrop");
const authModal = document.getElementById("authModal");
const modalTitle = document.getElementById("modalTitle");
const authUsername = document.getElementById("authUsername");
const authPassword = document.getElementById("authPassword");
const authName = document.getElementById("authName");
const extraFields = document.getElementById("extraFields");
const authSubmit = document.getElementById("authSubmit");
const closeModal = document.getElementById("closeModal");

const API_PATH = "/api/check";
const HISTORY_KEY = "symptom_checker_history_v1";

// ---- small helpers
function setLoading(on){
  if(on){ loader.classList.remove("hidden"); checkBtn.disabled = true; }
  else { loader.classList.add("hidden"); checkBtn.disabled = false; }
}
function setResultState(state){
  resultCard.dataset.state = state || "idle";
  resultCard.classList.remove("error","safe");
  if(state === "error") resultCard.classList.add("error");
  if(state === "safe") resultCard.classList.add("safe");
}
function escapeHtml(str){
  return String(str).replace(/[&<>"'`=\/]/g, s => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','`':'&#96;','=':'&#61;','/':'&#47;'})[s]);
}

// ---- history local (fallback) and render
function saveLocalHistory(text, output){
  try{
    let h = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
    h.unshift({q:text, o: output, t: Date.now()});
    if(h.length > 5) h = h.slice(0,5);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(h));
    renderHistory();
  }catch(e){}
}
function renderHistory(){
  const raw = localStorage.getItem(HISTORY_KEY);
  if(!raw){ historyList.innerHTML = "<li>No queries yet</li>"; return; }
  const arr = JSON.parse(raw);
  if(!Array.isArray(arr) || arr.length === 0){ historyList.innerHTML = "<li>No queries yet</li>"; return; }
  historyList.innerHTML = arr.map(entry=>{
    const time = new Date(entry.t).toLocaleString();
    const summary = entry.o && entry.o.conditions ? (Array.isArray(entry.o.conditions) ? entry.o.conditions.slice(0,3).join(", ") : entry.o.conditions) : "";
    return `<li style="padding:8px;border-radius:6px;background:#fff;margin-bottom:6px">
      <strong>${escapeHtml(entry.q)}</strong>
      <div style="color:#6b7280;font-size:0.85rem">${escapeHtml(time)}${summary ? " — " + escapeHtml(summary) : ""}</div>
    </li>`;
  }).join("");
}

// ---- fetch helper that returns parsed JSON if possible
async function fetchJSON(path, opts){
  const res = await fetch(path, opts);
  const txt = await res.text();
  try{ return {ok: res.ok, status: res.status, data: JSON.parse(txt)}; } catch(e){ return {ok: res.ok, status: res.status, data: txt}; }
}

// ---- API call
async function callApi(symptoms){
  setLoading(true);
  try{
    const r = await fetch(API_PATH, {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({symptoms})
    });
    const text = await r.text();
    setLoading(false);
    try{
      const data = JSON.parse(text);
      return data;
    }catch(e){
      return {error: `Server returned non-JSON response: ${text}`};
    }
  }catch(err){
    setLoading(false);
    return {error: "Network error: " + (err.message || err)};
  }
}

// ---- show result / error
function isEmergencyResponse(obj){
  const conds = Array.isArray(obj.conditions) ? obj.conditions : (obj.conditions ? [obj.conditions] : []);
  return conds.some(c => /emerg/i.test(String(c)));
}

function showResult(data){
  resultCard.classList.remove("hidden");
  conditionsEl.innerHTML = ""; stepsEl.innerHTML = "";

  let conditions = data.conditions || [];
  let next_steps = data.next_steps || [];
  let disclaimer = data.disclaimer || "This is not a medical diagnosis. For educational purposes only.";

  if(typeof conditions === "string") conditions = [conditions];
  if(typeof next_steps === "string") next_steps = [next_steps];

  // build conditions list
  if(conditions.length === 0){
    conditionsEl.innerHTML = "<div class='muted'>No conditions suggested</div>";
  }else{
    let html = "<ul style='margin:6px 0;padding-left:18px'>";
    for(const c of conditions){
      html += `<li>${escapeHtml(String(typeof c === "object" ? (c.name||c) : c))}</li>`;
    }
    html += "</ul>";
    conditionsEl.innerHTML = `<strong>Probable conditions:</strong>${html}`;
  }

  // next steps
  if(next_steps.length === 0){
    stepsEl.innerHTML = "<div class='muted'>No next steps provided</div>";
  } else {
    let html = "<ul>";
    for(const s of next_steps) html += `<li>${escapeHtml(s)}</li>`;
    html += "</ul>";
    stepsEl.innerHTML = `<strong>Recommended next steps:</strong>${html}`;
  }

  disclaimerEl.textContent = disclaimer;

  // visual state
  if(isEmergencyResponse(data)){
    setResultState("error");
    disclaimerEl.style.color = "var(--danger)";
  } else {
    setResultState("safe");
    disclaimerEl.style.color = "var(--muted)";
  }
}

function showError(errObj){
  resultCard.classList.remove("hidden");
  conditionsEl.innerHTML = ""; stepsEl.innerHTML = "";

  const msg = errObj.error || "Server error";
  let details = errObj.details || "";

  if(typeof details === "object"){
    try { details = JSON.stringify(details, null, 2); } catch(e){ details = String(details); }
  }
  try {
    const parsed = JSON.parse(details);
    details = JSON.stringify(parsed, null, 2);
  } catch(e){ /* ok keep as string */ }

  disclaimerEl.textContent = `${msg}${details ? "\n\nDetails: " + details : ""}`;
  disclaimerEl.style.color = "var(--danger)";
  setResultState("error");
}

// ---- click handler
checkBtn.addEventListener("click", async ()=>{
  const text = symptomsEl.value.trim();
  if(!text){ alert("Please enter symptoms."); return; }

  // clear previous UI
  setResultState("idle");
  resultCard.classList.add("hidden");

  const resp = await callApi(text);
  if(resp.error){
    showError(resp);
    // save local fallback
    saveLocalHistory(text, resp);
    return;
  }
  showResult(resp);
  // save local and attempt server-side saved history (server will save if logged in)
  saveLocalHistory(text, resp);
});

// ---- history clear
clearHistoryBtn.addEventListener("click", ()=>{
  localStorage.removeItem(HISTORY_KEY);
  renderHistory();
});

// ---- Auth modal logic
let currentMode = "login"; // or "register"
function openModal(mode){
  currentMode = mode;
  modalTitle.textContent = mode === "login" ? "Login" : "Register";
  extraFields.style.display = mode === "register" ? "block" : "none";
  authUsername.value = ""; authPassword.value = ""; authName.value = "";
  modalBackdrop.style.display = "flex";
}
function closeAuthModal(){ modalBackdrop.style.display = "none"; }

openLogin.addEventListener("click", ()=>openModal("login"));
openRegister.addEventListener("click", ()=>openModal("register"));
closeModal.addEventListener("click", closeAuthModal);

authSubmit.addEventListener("click", async ()=>{
  const username = authUsername.value.trim();
  const password = authPassword.value.trim();
  const name = authName.value.trim();
  if(!username || !password){ alert("enter username and password"); return; }

  if(currentMode === "register"){
    const r = await fetchJSON("/auth/register", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({username, password, name})
    });
    if(r.ok){ alert("Registered and logged in"); closeAuthModal(); showUser(); }
    else alert("Register failed: " + JSON.stringify(r.data));
  } else {
    const r = await fetchJSON("/auth/login", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({username, password})
    });
    if(r.ok){ alert("Logged in"); closeAuthModal(); showUser(); }
    else alert("Login failed: " + JSON.stringify(r.data));
  }
});

// ---- logout
logoutBtn.addEventListener("click", async ()=>{
  await fetch("/auth/logout", {method:"POST"});
  showUser();
});

// ---- show current user
async function showUser(){
  const r = await fetchJSON("/auth/me");
  if(r.ok){
    const u = r.data.user;
    userLabel.textContent = u.name ? `${u.name} (${u.username})` : u.username;
    openLogin.classList.add("hidden");
    openRegister.classList.add("hidden");
    logoutBtn.classList.remove("hidden");
  } else {
    userLabel.textContent = "";
    openLogin.classList.remove("hidden");
    openRegister.classList.remove("hidden");
    logoutBtn.classList.add("hidden");
  }
}

// ---- on load
window.addEventListener("load", ()=>{
  renderHistory();
  showUser();
  setResultState("idle");
});
