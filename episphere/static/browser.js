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

// Progress while starting: which step is under way, and how much of the program has arrived.
function progress() {
  const steps = [...document.querySelectorAll(".boot-steps li")];
  const meter = document.getElementById("meter"), bytes = document.getElementById("bytes"), slow = document.getElementById("slow");
  const expected = Number(setting("bytes")) || 0;
  const slowTimer = setTimeout(() => { if (slow) slow.hidden = false; }, 15000);
  const mb = (n) => (n / 1e6).toFixed(1);
  let got = 0;
  return {
    step(name) {
      let past = true;
      for (const li of steps) {
        const now = li.dataset.step === name;
        if (now) past = false;
        li.className = now ? "now" : past ? "done" : "";
        if (now) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      }
    },
    bytes(n) {
      got += n;
      if (!meter) return;
      meter.hidden = false;
      if (expected) {
        const pct = Math.min(99, Math.round((100 * got) / expected));
        meter.firstElementChild.style.width = pct + "%";
        meter.setAttribute("aria-valuenow", String(pct));
        bytes.textContent = `${pct}% downloaded`;
      } else {
        meter.classList.add("unknown");
        meter.removeAttribute("aria-valuenow");
        bytes.textContent = `${mb(got)} MB received`;
      }
    },
    finish() {
      clearTimeout(slowTimer);
      if (meter) { meter.firstElementChild.style.width = "100%"; meter.setAttribute("aria-valuenow", "100"); }
      steps.forEach((li) => { li.className = "done"; li.removeAttribute("aria-current"); });
    },
  };
}

// Count the bytes of the program's own files as they arrive. Only those requests are watched,
// and only while EpiSphere starts; the original fetch is put back afterwards.
function watchDownloads(prefixes, onBytes) {
  const real = window.fetch;
  window.fetch = async (input, init) => {
    const res = await real(input, init);
    const url = new URL(input instanceof Request ? input.url : String(input), location.href).href;
    if (!res.ok || !res.body || !prefixes.some((p) => url.startsWith(p))) return res;
    const reader = res.body.getReader();
    const counted = new ReadableStream({
      async pull(out) {
        const { done, value } = await reader.read();
        if (done) { out.close(); return; }
        onBytes(value.byteLength);
        out.enqueue(value);
      },
      cancel(why) { return reader.cancel(why); },
    });
    const headers = new Headers(res.headers);
    headers.delete("content-encoding");
    headers.delete("content-length");
    return new Response(counted, { status: res.status, statusText: res.statusText, headers });
  };
  return () => { window.fetch = real; };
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
  const shown = progress();
  const runtime = new URL(setting("runtime"), location.href).href, pkg = new URL(setting("package"), location.href).href;
  const unwatch = watchDownloads([runtime, pkg], (n) => shown.bytes(n));
  try {
    say("Downloading the program.");
    shown.step("fetch");
    const packing = fetch(pkg, { cache: "no-cache" }).then((r) => {
      if (!r.ok) throw new Error("the program could not be fetched");
      return r.arrayBuffer();
    });
    packing.catch(() => {});   // a failure is reported where it is awaited
    const { loadPyodide } = await import(runtime + "pyodide.mjs");
    py = await loadPyodide({ indexURL: runtime });
    say("Starting it inside this browser.");
    shown.step("start");
    py.unpackArchive(await packing, "zip", { extractDir: "/episphere" });
    unwatch();
    say("Opening your reports.");
    shown.step("open");
    py.FS.mkdirTree("/data");
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
    await new Promise((done, fail) => py.FS.syncfs(true, (err) => (err ? fail(err) : done())));
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    session = py.runPython(`import sys\nsys.path.insert(0, "/episphere")\nfrom episphere.inbrowser import Session\nSession("${FILE}")`);
    shown.finish();
  } catch (err) {
    unwatch();
    console.error(err);
    note("EpiSphere could not start", "The program could not be loaded. Check your connection and reload the page. If it keeps happening, run EpiSphere on your own computer instead.", link("How to get it", setting("source")));
    return;
  }
  await go(here() + location.hash, true);
}

start();
