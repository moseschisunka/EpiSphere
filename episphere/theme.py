"""Light or dark. Pages open in light; a reader who picks dark keeps it on every page.

HEAD goes in <head> before the stylesheet so the chosen theme applies before the page paints.
BUTTON goes in the top bar.
"""

HEAD = ("<script>(function () { var t = 'light'; try { if (localStorage.getItem('episphere-theme') === 'dark') t = 'dark'; } catch (e) {} "
        "document.documentElement.setAttribute('data-theme', t); })();</script>")

BUTTON = ("""<button type="button" class="theme-btn" data-theme-toggle aria-pressed="false" aria-label="Dark theme" title="Switch to dark theme">"""
          """<svg class="i-moon" viewBox="0 0 20 20" aria-hidden="true" width="19" height="19"><path d="M16.5 12.4A7 7 0 0 1 7.6 3.5a7 7 0 1 0 8.9 8.9z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>"""
          """<svg class="i-sun" viewBox="0 0 20 20" aria-hidden="true" width="19" height="19"><circle cx="10" cy="10" r="3.6" fill="none" stroke="currentColor" stroke-width="1.6"/>"""
          """<path d="M10 1.8v2.1M10 16.1v2.1M1.8 10h2.1M16.1 10h2.1M4.2 4.2l1.5 1.5M14.3 14.3l1.5 1.5M4.2 15.8l1.5-1.5M14.3 5.7l1.5-1.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg></button>"""
          "<script>(function () { var b = document.currentScript.previousElementSibling, r = document.documentElement;"
          " function show() { var d = r.getAttribute('data-theme') === 'dark'; b.setAttribute('aria-pressed', String(d)); b.setAttribute('title', d ? 'Switch to light theme' : 'Switch to dark theme'); }"
          " show(); b.addEventListener('click', function () { var t = r.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';"
          " r.setAttribute('data-theme', t); try { localStorage.setItem('episphere-theme', t); } catch (e) {} show(); }); })();</script>")
