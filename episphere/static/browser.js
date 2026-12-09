// EpiSphere on your own data, inside the browser.
//
// This page has no server behind it. It starts a copy of Python in the browser,
// loads EpiSphere into it, and hands every click and every form to that copy.
// The reports are kept in this browser's own storage on this computer.
// Nothing in this file sends them anywhere: the only requests it makes are for
// the program itself.

const setting = (name) => document.querySelector(`meta[name="episphere-${name}"]`).content;
const root = document.getElementById("app");
const FILE = "/data/reports.db";
let py, session, shownAt = null;

function note(title, text, more) {
  const main = document.createElement("main");
  main.id = "main";
  main.className = "wrap starting";
  const h = document.createElement("h1"), p = document.createElement("p");
  h.textContent = title;
  p.className = "lede";
  p.textContent = text;
  main.append(h, p);
  if (more) main.append(more);
  root.replaceChildren(main);
  document.title = title + " · EpiSphere";
}

function link(text, href) {
  const p = document.createElement("p"), a = document.createElement("a");
  a.className = "btn";
  a.href = href;
  a.textContent = text;
  p.append(a);
  return p;
}

// The address of a screen, as it appears in the address bar: ?at=/units?week=2026-W49
function address(url) {
  const [path, mark] = url.split("#");
  return (path === "/" ? location.pathname : "?at=" + encodeURIComponent(path)) + (mark ? "#" + mark : "");
}
const here = () => new URLSearchParams(location.search).get("at") || "/";

function ask(method, url, body, kind) {
  const answer = session.request(method, url, body || new Uint8Array(0), kind || "");
  const [status, next, type, name, out] = answer.toJs();
  answer.destroy();
  return { status, next, type, name, out };
}

// Write the reports to the browser's storage whenever something was saved.
const keep = () => (session.changed() ? new Promise((done) => py.FS.syncfs(false, done)) : Promise.resolve());

function download(bytes, type, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: type || "application/octet-stream" }));
  a.download = name || "episphere-file";
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

function render(html) {
  const page = new DOMParser().parseFromString(html, "text/html");
  page.querySelectorAll("script").forEach((s) => s.remove());
  page.querySelectorAll('a[href^="/"]').forEach((a) => {
    const to = a.getAttribute("href");
    if (to.startsWith("//")) return;
    a.dataset.to = to;              // the screen this link opens
    a.setAttribute("href", address(to));   // so that "open in a new tab" and "copy link" still work
  });
  document.title = page.title;
  root.replaceChildren(...page.body.childNodes);
  window.EpiSphere.start();
}

function land(mark) {
  const target = mark && document.getElementById(mark);
  if (target) target.scrollIntoView();
  else window.scrollTo(0, 0);
  const main = document.getElementById("main");
  if (main) {
    main.tabIndex = -1;
    main.focus({ preventScroll: true });
  }
}

// Show what the program answers. Returns "page" when a screen was drawn and "file" when a file was handed over.
async function show(method, url, body, kind) {
  document.documentElement.classList.add("working");
  try {
    const r = ask(method, url, body, kind);
    await keep();
    if (r.status === 303) return await go(r.next);
    if (r.type.startsWith("text/html")) {
      render(new TextDecoder().decode(r.out));
      shownAt = method === "GET" ? url.split("#")[0] : null;
      return "page";
    }
    download(r.out, r.type, r.name);
    return "file";
  } catch (err) {
    console.error(err);
    note("Something went wrong", "EpiSphere could not finish that step. Your saved reports have not been changed by it.", link("Go to this week", location.pathname));
    shownAt = null;
    return "error";
  } finally {
    document.documentElement.classList.remove("working");
  }
}

async function go(url, replace) {
  const [path, mark] = url.split("#");
  const what = await show("GET", path);
  if (what === "page" && shownAt === path) {
    history[replace ? "replaceState" : "pushState"]({}, "", address(url));
    land(mark);
  }
  return what;
}
window.EpiSphere.go = go;

document.addEventListener("click", (e) => {
  if (!session) return;
  const own = e.target.closest("[data-own]");
  if (own) {
    if (own.dataset.own === "save") {
      session.changed();
      download(py.FS.readFile(FILE), "application/vnd.sqlite3", "episphere-reports-" + new Date().toISOString().slice(0, 10) + ".db");
    } else if (confirm("Remove every report you added from this browser?\n\nThis cannot be undone. If you may need them again, save a copy first.")) {
      forget();
    }
    return;
  }
  const a = e.target.closest("a[data-to]");
  if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  go(a.dataset.to);
});

document.addEventListener("submit", async (e) => {
  const form = e.target, action = form.getAttribute("action") || "";
  if (!session || !action.startsWith("/")) return;
  e.preventDefault();
  let data;
  try {
    data = new FormData(form, e.submitter);
  } catch (old) {
    data = new FormData(form);
    if (e.submitter && e.submitter.name) data.append(e.submitter.name, e.submitter.value);
  }
  if ((form.getAttribute("method") || "get").toLowerCase() === "get") {
    go(action + "?" + new URLSearchParams(data));
    return;
  }
  const packed = new Response(data);
  const what = await show("POST", action, new Uint8Array(await packed.arrayBuffer()), packed.headers.get("content-type"));
  if (what === "page" && shownAt === null) land("");
});

window.addEventListener("popstate", () => {
  if (session && here() !== shownAt) show("GET", here()).then(() => land(location.hash.slice(1)));
});

async function forget() {
  session.app.store.db.close();
  for (const name of py.FS.readdir("/data")) if (name !== "." && name !== "..") py.FS.unlink("/data/" + name);
  await new Promise((done) => py.FS.syncfs(false, done));
  location.href = location.pathname;
}

async function start() {
  if (typeof WebAssembly !== "object" || !window.indexedDB) {
    note("This browser cannot run EpiSphere", "It is too old, or it is in a private mode that blocks storage. Try a current version of Chrome, Edge, Firefox or Safari, or run EpiSphere on your own computer.", link("How to get it", setting("source")));
    return;
  }
  // One tab at a time: two tabs would each keep their own copy and overwrite one another.
  if (navigator.locks) {
    const free = await new Promise((answer) => {
      navigator.locks.request("episphere-reports", { ifAvailable: true }, (lock) => {
        answer(Boolean(lock));
        return lock ? new Promise(() => {}) : undefined;
      });
    });
    if (!free) {
      note("EpiSphere is already open", "It is open in another tab or window of this browser. Use that one, or close it and reload this page.");
      return;
    }
  }
  const step = document.getElementById("starting");
  const say = (text) => { if (step) step.textContent = text; };
  try {
    say("Fetching the program. The first time this is about 13 MB; after that your browser keeps it.");
    const { loadPyodide } = await import(new URL(setting("runtime") + "pyodide.mjs", location.href).href);
    py = await loadPyodide({ indexURL: new URL(setting("runtime"), location.href).href });
    const pack = await fetch(setting("package"), { cache: "no-cache" });
    if (!pack.ok) throw new Error("the program could not be fetched");
    py.unpackArchive(await pack.arrayBuffer(), "zip", { extractDir: "/episphere" });
    say("Opening your reports.");
    py.FS.mkdirTree("/data");
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
    await new Promise((done, fail) => py.FS.syncfs(true, (err) => (err ? fail(err) : done())));
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    session = py.runPython(`import sys\nsys.path.insert(0, "/episphere")\nfrom episphere.inbrowser import Session\nSession("${FILE}")`);
  } catch (err) {
    console.error(err);
    note("EpiSphere could not start", "The program could not be loaded. Check your connection and reload the page. If it keeps happening, run EpiSphere on your own computer instead.", link("How to get it", setting("source")));
    return;
  }
  await go(here() + location.hash, true);
}

start();
