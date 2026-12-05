"""The pages the transfer server serves: markup, style and the browser script.

Split from fileserver.py, which is a socket server with an HTTP dialect on top
and had four hundred lines of somebody else's front end in the middle of it. The
seam is state: everything here is a pure function of the facts it is handed, and
the server keeps the state, the lock and the sockets. So a wording change is
reading one file rather than scrolling past `do_PUT`, and the page can be
rendered from a test without a server.

**Each page is still one self-contained file, and that has to stay true.** No
external stylesheet, font or script: this is served over plain HTTP from a Deck
on somebody's home network, and every asset would be one more thing that has to
resolve from a device that may only have a route to this one host. That is why
the style, the script and even the favicon are constants substituted into the
markup rather than files beside it -- the split is in the Python, never in what
goes over the wire.

The pages are read on the sender's phone or laptop, not on the Deck, so they
follow that device: `color-scheme: dark light` with a light override, and one
centred column so a desktop browser does not stretch a line of text across a
27-inch monitor.
"""

import base64
import html

import hardware


# An upload arrow over a tray, drawn rather than borrowed so it needs no asset.
#
# Declared inline for the same reason as everything else on these pages: the
# sending device may have a route to this host and nothing else. It also stops
# every page load asking for /favicon.ico, which this server answers with a 404
# and a line in the plugin log.
#
# Base64 rather than a raw `data:image/svg+xml,...` URI: the SVG contains `#`,
# quotes and angle brackets, all of which need encoding in a URI, and `%23` in
# particular would then have to survive a %-formatted template. Encoding once at
# import keeps the drawing readable here and the URI inert everywhere else.
_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#4c6ef5"/>'
    '<path d="M32 15 L45 30 H37 V42 H27 V30 H19 Z" fill="#ffffff"/>'
    '<rect x="18" y="46" width="28" height="5" rx="2.5" fill="#ffffff"/>'
    "</svg>"
)
_FAVICON = "data:image/svg+xml;base64," + base64.b64encode(
    _FAVICON_SVG.encode("utf-8")
).decode("ascii")


def human_size(count):
    if count >= 1024 ** 3:
        return "%.1f GB" % (count / 1024 ** 3)
    if count >= 1024 ** 2:
        return "%d MB" % round(count / 1024 ** 2)
    return "%d KB" % max(1, round(count / 1024))


# One stylesheet for both pages.
#
# Kept in a constant and substituted in rather than written inline, because these
# pages are built with the % operator and a literal percent in CSS then has to be
# written `%%`. That escaping has bitten this file before and there is no reason
# to keep paying attention to it: a value substituted in is never parsed as a
# format string.
#
# Colours come from custom properties with a light-scheme override, because this
# page is read on someone else's phone or laptop rather than on the Deck -- the
# plugin's own dark styling is not theirs to impose. Everything is sized in a
# single centred column so a desktop browser does not stretch one line of text
# across a 27-inch monitor.
_STYLE = """
  :root {
    color-scheme: dark light;
    --bg: #14171c; --card: #1e222a; --raised: #2a303a;
    --text: #e8eaed; --muted: #9aa1ac; --line: #333a45;
    --accent: #4c6ef5; --accent-soft: rgba(76,110,245,0.16);
    --ok: #5bd15b; --bad: #e35d5d;
    --warn: #e8a33d; --warn-soft: rgba(232,163,61,0.14);
  }
  @media (prefers-color-scheme: light) {
    :root {
      --bg: #f1f3f5; --card: #ffffff; --raised: #eceef1;
      --text: #1a1d23; --muted: #5f6672; --line: #dde0e5;
      --accent-soft: rgba(76,110,245,0.10);
      --ok: #2f9e44; --bad: #c92a2a;
      --warn: #b26a00; --warn-soft: rgba(178,106,0,0.10);
    }
  }
  * { box-sizing: border-box; }
  html { -webkit-text-size-adjust: 100%; }
  body {
    margin: 0;
    padding: 22px 16px calc(28px + env(safe-area-inset-bottom, 0px));
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.45;
  }
  main { width: 100%; max-width: 620px; margin: 0 auto; }
  h1 { font-size: 22px; margin: 0 0 4px; letter-spacing: -0.01em; }
  /* The heading and whatever second action the page has, on one line. `gap`
     rather than a margin so the row collapses to just the heading when there is
     no button, and `wrap` so a narrow phone drops the button below rather than
     squeezing the title into two words. */
  .head { display: flex; align-items: baseline; justify-content: space-between;
          gap: 10px 14px; flex-wrap: wrap; }
  /* Looks like a button, is a link: it navigates, and making it a <button> that
     sets location is more moving parts for the same result -- and one that
     stops working with scripting off. */
  a.report { flex: none; font-size: 13px; font-weight: 600; text-decoration: none;
             padding: 7px 12px; border-radius: 8px; white-space: nowrap;
             color: var(--text); background: var(--card);
             border: 1px solid var(--line); }
  a.report:hover { border-color: var(--accent); background: var(--accent-soft); }
  h2 { font-size: 13px; color: var(--muted); margin: 24px 0 8px; font-weight: 600; }
  /* One ring for every control, keyboard only: a browser's own is often
     invisible on this background. */
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  p.dir { color: var(--muted); font-size: 13px; margin: 0 0 18px;
          word-break: break-all; }
  p.keep { font-size: 13px; margin: 0 0 18px; padding: 11px 13px;
           background: var(--accent-soft); border: 1px solid var(--line);
           border-radius: 10px; }
  label.pick { display: block; padding: 26px 18px; text-align: center;
               border: 2px dashed var(--line); border-radius: 12px;
               background: var(--card); cursor: pointer;
               transition: border-color .15s ease, background .15s ease; }
  label.pick:hover, label.pick.drag { border-color: var(--accent);
                                      background: var(--accent-soft); }
  label.pick b { display: block; font-size: 16px; font-weight: 600; }
  label.pick span { display: block; margin-top: 3px; font-size: 13px;
                    color: var(--muted); }
  /* Hidden but focusable: `display: none` took it out of the tab order, and the
     label around it cannot take focus, so a keyboard never reached the picker. */
  input[type=file] { position: absolute; width: 1px; height: 1px; opacity: 0;
                     overflow: hidden; }
  label.pick { position: relative; }
  label.pick:focus-within { border-color: var(--accent); background: var(--accent-soft);
                            outline: 2px solid var(--accent); outline-offset: 2px; }
  label.platform { display: block; margin: 0 0 10px; font-size: 13px;
                   color: var(--muted); }
  label.platform select { display: block; width: 100%; margin-top: 5px;
                          padding: 10px; font-size: 15px; color: var(--text);
                          background: var(--card); border: 1px solid var(--line);
                          border-radius: 10px; }
  /* The link box. Deliberately quieter than the file picker: sending files is
     what this page is for, and a definition is the occasional errand. */
  form.link { display: flex; gap: 8px; }
  form.link input { flex: 1; min-width: 0; padding: 10px 12px; font: inherit;
                    font-size: 15px; color: var(--text); background: var(--card);
                    border: 1px solid var(--line); border-radius: 10px; }
  form.link input:focus { border-color: var(--accent); }
  form.link button { padding: 10px 16px; font: inherit; font-size: 15px;
                     font-weight: 600; color: var(--text); background: var(--card);
                     border: 1px solid var(--line); border-radius: 10px;
                     cursor: pointer; }
  form.link button:disabled { opacity: .55; cursor: default; }
  p.linkNote { margin: 6px 0 0; font-size: 13px; color: var(--muted); }
  /* The occasional errand, folded below the lists: a definition by link. */
  details.link { margin-top: 28px; }
  details.link summary { cursor: pointer; font-size: 14px; color: var(--muted);
                         padding: 4px 0; }
  details.link[open] summary { margin-bottom: 8px; }
  /* Received keeps its newest few in view; the rest fold behind a link, so a
     long session does not push the drop zone's results off the page. */
  #already.folded > li:nth-child(n+4) { display: none; }
  button.more { margin-top: 2px; padding: 4px 0; font: inherit; font-size: 14px;
                color: var(--muted); background: none; border: 0; cursor: pointer; }
  /* The platform a file was sent as, beside its name. */
  .for { color: var(--muted); font-size: 12px; white-space: nowrap; }
  /* `minmax(0, 1fr)` rather than the implicit `1fr`, and `min-width: 0` on the
     row: a grid item defaults to `min-width: auto`, which means it refuses to
     shrink below the width of its own content. The name inside already clips
     with an ellipsis, but that never got the chance -- the track grew to fit
     the whole filename instead, and a ROM called
     UP4415-NPUB31749_00-GOATSIMULATORPS3_bg_1_fbd920a6....pkg pushed the card
     clean off the side of the page. Same mistake as the panel's own ROM button,
     in a different layout system. */
  ul { list-style: none; padding: 0; margin: 0; display: grid;
       grid-template-columns: minmax(0, 1fr); gap: 8px; }
  li { min-width: 0; background: var(--card); border: 1px solid var(--line);
       border-radius: 10px; padding: 10px 12px; font-size: 14px; }
  .row { display: flex; align-items: baseline; gap: 10px; }
  .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis;
          white-space: nowrap; }
  .size { color: var(--muted); font-size: 12px; white-space: nowrap; }
  .bar { height: 5px; margin-top: 8px; border-radius: 3px;
         background: var(--raised); overflow: hidden; }
  .bar i { display: block; height: 100%; width: 0;
           background: var(--accent); transition: width .2s linear; }
  li.done .name::before { content: "\\2713  "; color: var(--ok); }
  li.failed .name::before { content: "\\2717  "; color: var(--bad); }
  li.failed .size { color: var(--bad); }
  /* Small, beside the message: the page's own button style is sized for a form. */
  li button.resume { font-size: 13px; padding: 6px 12px; margin-left: 10px;
                     border-radius: 8px; flex-shrink: 0; }
  /* Between two attempts: not done, not failed, and it used to look like
     neither. "reconnecting" landed in the same muted grey as the file size it
     replaced -- the one corner of the row nobody reads for news -- so the state
     that most needs noticing was the least visible thing on the page. It gets
     the third colour, its own mark, and a dimmed bar: the file has not lost
     what it had, it is simply not moving this second. */
  li.waiting { border-color: var(--warn); background: var(--warn-soft); }
  li.waiting .name::before { content: "\\21BB  "; color: var(--warn); }
  li.waiting .size { color: var(--warn); font-weight: 600; }
  li.waiting .bar i { opacity: .55; }
  form { display: flex; flex-direction: column; gap: 12px; }
  /* The six digits, and only those. Written for the code page and left as
     `input[type=text]`, it reached every text box on every page this stylesheet
     serves -- so the cloud form's address and username came out 30px, centred
     and letter-spaced like a PIN, beside a password field that had escaped it
     for being `type=password`. A rule about one input is named after it. */
  input[name=code] { font-size: 30px; width: 100%; padding: 12px;
                     text-align: center; letter-spacing: .28em;
                     border-radius: 10px; border: 1px solid var(--line);
                     background: var(--card); color: inherit; }
  button { font-size: 16px; padding: 13px 20px; border-radius: 10px; border: 0;
           background: var(--accent); color: #fff; font-weight: 600;
           cursor: pointer; }
  .bad { color: var(--bad); }
"""

# The upload page's behaviour, kept out of the format string for the same reason
# as the stylesheet: it builds a percentage, and `'%'` inside a %-formatted
# template would have to be written `'%%'`.
_SCRIPT = hardware.say("""
const queue = document.getElementById('queue');
const zone = document.getElementById('zone');
const already = document.getElementById('already');
const arrivingHeading = document.getElementById('arrivingHeading');
const receivedHeading = document.getElementById('receivedHeading');

// A file moves between the two lists exactly as it does on the Deck: it is
// Arriving while it is in flight, and Received once the server has it. Leaving
// finished uploads in the first list would make "Arriving" a lie within
// seconds, and is what the panel does not do.
//
// A failed one stays put. It did not arrive, and moving it under Received --
// or hiding it -- would be the page claiming something the Deck does not have.
// **The one move into Received.** Both an upload finishing and a link being
// fetched end here, so "what counts as arrived" is decided once: a caller that
// has not succeeded does not call it. There used to be a single caller and the
// rule was "the move lives in `finish`"; the second caller is why it is a
// function.
function receive(row) {
  already.insertBefore(row, already.firstChild);
  reflowHeadings();
}

const moreReceived = document.getElementById('moreReceived');
const RECEIVED_SHOWN = 3;

function reflowHeadings() {
  arrivingHeading.style.display = queue.children.length ? '' : 'none';
  const count = already.children.length;
  if (count) receivedHeading.style.display = '';
  receivedHeading.textContent = count > RECEIVED_SHOWN ? 'Received (' + count + ')' : 'Received';
  moreReceived.style.display = count > RECEIVED_SHOWN ? '' : 'none';
  moreReceived.textContent = already.classList.contains('folded')
    ? 'Show all ' + count : 'Show fewer';
}

moreReceived.addEventListener('click', () => {
  already.classList.toggle('folded');
  reflowHeadings();
});
reflowHeadings();

// A definition fetched by address. The Deck does the downloading, so there is
// no progress to show and no resuming to do -- it either has the file or it
// says why not. The answer lands in the same Received list an upload lands in,
// because on the Deck it is the same file in the same folder.
const linkForm = document.getElementById('linkForm');
const linkUrl = document.getElementById('linkUrl');
const linkGo = document.getElementById('linkGo');
const linkNote = document.getElementById('linkNote');
const LINK_HELP = linkNote.textContent;

linkForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const url = linkUrl.value.trim();
  if (!url) return;
  linkGo.disabled = true;
  linkNote.textContent = 'Fetching...';
  let said;
  try {
    const answer = await fetch(FETCH_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url }),
    });
    said = await answer.json();
  } catch (e) {
    said = { ok: false, error: 'The Deck did not answer.' };
  }
  linkGo.disabled = false;
  if (!said.ok) {
    linkNote.textContent = said.error || 'That did not work.';
    return;
  }
  linkUrl.value = '';
  linkNote.textContent = LINK_HELP;
  const row = document.createElement('li');
  row.className = 'done';
  row.innerHTML = '<div class="row"><div class="name"></div><div class="size">on the Deck</div></div>';
  row.querySelector('.name').textContent = said.name;
  receive(row);
});

function humanSize(n) {
  if (n >= 1073741824) return (n / 1073741824).toFixed(1) + ' GB';
  if (n >= 1048576) return Math.round(n / 1048576) + ' MB';
  return Math.max(1, Math.round(n / 1024)) + ' KB';
}

// How many uploads are still running, so leaving the page can be questioned.
//
// Closing the tab aborts the request. The Deck keeps what arrived, and picking
// the file again on a reopened page carries on from there -- but only while the
// Deck's server is still up, and nothing resends it by itself once the page is
// gone. So this guards the user's time rather than the disk.
//
// Advisory only: the browser decides the wording, the user can still leave, and
// several mobile browsers ignore beforeunload entirely. The server therefore
// still treats a vanished connection as normal, because it is.
let active = 0;

window.addEventListener('beforeunload', (event) => {
  if (active === 0) return;
  event.preventDefault();
  // Required for the prompt to appear at all; the string itself is ignored by
  // every current browser in favour of its own wording.
  event.returnValue = '';
  return '';
});

// Keeping the screen on while files are moving.
//
// A phone that locks its screen suspends the upload, which is the commonest way
// a transfer dies: a multi-gigabyte ROM is ten or twenty minutes of holding a
// device that would rather go to sleep. The lock is only granted to a visible
// page and is dropped when the page is hidden, so it is asked for again every
// time the page comes back. Browsers without it lose nothing else.
let wakeLock = null;

function keepAwake() {
  if (wakeLock || !navigator.wakeLock || !active) return;
  navigator.wakeLock.request('screen').then((lock) => {
    wakeLock = lock;
    lock.addEventListener('release', () => { wakeLock = null; });
  }).catch(() => undefined);
}

function letSleep() {
  const lock = wakeLock;
  wakeLock = null;
  if (lock) { try { lock.release(); } catch (e) { /* already gone */ } }
}

document.getElementById('pick').addEventListener('change', (event) => {
  const files = [...event.target.files];
  event.target.value = '';
  files.forEach(enqueue);
  platformDone();
});

// Drag and drop, for the desktop half of the audience. The document-level
// handlers matter as much as the drop zone's: without them a file dropped just
// outside the target replaces the page with itself, losing the queue.
['dragenter', 'dragover', 'dragleave', 'drop'].forEach((name) => {
  document.addEventListener(name, (event) => event.preventDefault());
});
['dragenter', 'dragover'].forEach((name) => {
  zone.addEventListener(name, () => zone.classList.add('drag'));
});
['dragleave', 'drop'].forEach((name) => {
  zone.addEventListener(name, () => zone.classList.remove('drag'));
});
zone.addEventListener('drop', (event) => {
  [...(event.dataTransfer ? event.dataTransfer.files : [])].forEach(enqueue);
  platformDone();
});

// A pick is for the files it was made for. Left selected, it went on to tag
// every later file too, unseen; each row now says which platform it went as.
function platformDone() {
  const platform = document.getElementById('platform');
  if (platform) platform.value = '';
}

// One at a time, in the order they were chosen.
//
// Eight ROMs picked together used to start eight PUTs at once. They share one
// wifi link and one disk, so they finish no sooner than they would in turn --
// and one blink of the connection then set all eight back instead of one. In
// turn, the bar at the top of the list is also the file that is actually
// moving, which is what somebody watching it assumes anyway.
const pending = [];
let current = null;

function pump() {
  if (current) return;
  current = pending.shift() || null;
  if (!current) { letSleep(); return; }
  keepAwake();
  attempt(current);
}

// Enough to tell "the rest of this file" from "a different file with the same
// name". The Deck keys its half-file on this and will not splice two files
// together, which is the one way resuming could produce a broken game quietly.
function fingerprint(file) {
  return file.size + '-' + (file.lastModified || 0);
}

// How much of this file the Deck already has. Asked before every attempt, so
// the first upload and the fifth retry are the same code path -- and re-picking
// a file after reloading this page carries on rather than starting again.
function askPending(file, restart) {
  return new Promise((resolve) => {
    const probe = new XMLHttpRequest();
    probe.open('GET', PENDING_BASE + encodeURIComponent(file.name)
                      + '?fp=' + encodeURIComponent(fingerprint(file))
                      + '&restart=' + (restart ? '1' : '0'));
    probe.addEventListener('load', () => {
      let data = {};
      try { data = JSON.parse(probe.responseText) || {}; } catch (e) { data = {}; }
      const received = data.received || 0;
      resolve({
        offset: received > file.size ? 0 : received,
        // The Deck saying this file was cancelled. Learned here rather than
        // from the upload, because a PUT carries the whole file and a reply to
        // one arrives as a reset connection -- see the server's `pending`.
        cancelled: !!data.cancelled,
      });
    });
    // An answer we cannot get is not a reason to refuse to send: start over.
    probe.addEventListener('error', () => resolve({ offset: 0, cancelled: false }));
    probe.send();
  });
}

// How many attempts in a row may move nothing before this is called failed. An
// attempt that transferred bytes resets it, so a slow connection dropping every
// few minutes keeps going, while a Deck that has gone away stops asking.
const MAX_STALLS = 6;
// What a cancelled row says. The row also gets a Resume button -- see
// offerResume -- which is what says it can carry on.
const CANCELLED_NOTE = 'cancelled on the Deck';
// How long an upload may go without a single progress event before it is given
// up and retried. Browsers report progress many times a second while bytes
// move, even over a poor link, so twenty seconds of silence is a connection that
// has stopped rather than one that is slow.
const STALL_MS = 20000;
const MAX_TRIES = 30;

function attempt(job) {
  // Before `tries` moves: a first attempt is a person choosing this file, and
  // every one after it is this page retrying. Only that end can tell them
  // apart, and the Deck has to be told which it is or cancelling a file would
  // stop it ever being sent again.
  const first = job.tries === 0;
  askPending(job.file, first).then((pending) => {
    if (job !== current) return;
    if (pending.cancelled) { fail(job, CANCELLED_NOTE); return; }
    const offset = pending.offset;
    job.tries += 1;
    // Out of the waiting state and back to an ordinary row: this is a transfer
    // again rather than one that stopped.
    job.row.className = '';
    job.size.textContent = offset > 0
      ? 'resuming at ' + Math.round((offset / job.file.size) * 100) + '%'
      : humanSize(job.file.size);

    const request = new XMLHttpRequest();
    request.open('PUT', UPLOAD_BASE + encodeURIComponent(job.file.name));
    request.setRequestHeader('X-Upload-Id', fingerprint(job.file));
    request.setRequestHeader('X-Upload-Offset', String(offset));
    // Only ever on the first attempt at a job, which is the one thing this end
    // knows and the Deck cannot: a person picking the same file again looks
    // exactly like a retry from there. Without the distinction, cancelling
    // could not both stop this transfer and let the file be sent again.
    if (first) request.setRequestHeader('X-Upload-Restart', '1');
    if (job.system) request.setRequestHeader('X-Upload-System', job.system);

    // Bytes this attempt handed to the network. Not what the Deck has -- only
    // it knows that, and the next attempt asks -- but enough to tell an attempt
    // that achieved something from one that never got started.
    let moved = 0;
    // A stall watchdog. When the network stops carrying bytes without closing
    // the connection, nothing times out at either end: the request just sits,
    // measured once at a minute before the socket finally died, and the row looks
    // frozen. Giving up on the request after STALL_MS with no progress hands it
    // to the ordinary retry, which asks the Deck how much it has and carries on
    // from there -- a freeze becomes a resume nobody has to press for.
    let lastProgress = Date.now();
    const watchdog = setInterval(() => {
      if (Date.now() - lastProgress > STALL_MS) request.abort();
    }, 2000);
    const stopWatching = () => clearInterval(watchdog);
    request.upload.addEventListener('progress', (e) => {
      lastProgress = Date.now();
      if (!e.lengthComputable) return;
      moved = e.loaded;
      job.fill.style.width = (((offset + e.loaded) / job.file.size) * 100) + '%';
    });
    request.addEventListener('loadend', stopWatching);
    request.addEventListener('load', () => {
      if (request.status === 200) { finish(job, request.responseText); return; }
      // 410 is the Deck saying the user cancelled this file. Terminal, and the
      // only status here that is: everything else is worth another go, which is
      // what makes a transfer survive a phone locking itself. Retrying this one
      // is what made Cancel look broken -- the row vanished and came back at 0%
      // about a second later, because a cancelled connection is indistinguish-
      // able from a dropped one at this end.
      if (request.status === 410) { fail(job, CANCELLED_NOTE); return; }
      again(job, moved, request.responseText || ('failed (' + request.status + ')'));
    });
    request.addEventListener('error', () => again(job, moved, 'connection lost'));
    request.addEventListener('abort', () => again(job, moved, 'interrupted'));
    // Only the part the Deck does not have. An offset equal to the whole file
    // sends nothing and asks it to finish what it is holding, which is what a
    // connection that died on the last chunk leaves behind.
    request.send(job.file.slice(offset));
  });
}

function again(job, moved, message) {
  job.stalls = moved > 0 ? 0 : job.stalls + 1;
  if (job.stalls > MAX_STALLS || job.tries >= MAX_TRIES) { fail(job, message); return; }
  // "failed" on a row that is about to try again would be a lie, and this is
  // the state the page is in for most of a bad connection. Marked on the row
  // rather than said in the corner, so it is a different-looking thing and not
  // a different word in the same grey.
  //
  // The Deck calls this "Paused" and this side calls it "reconnecting" on
  // purpose: they are the same state seen from the two ends, and the sender is
  // the end that is doing something about it. Anything the two must call by the
  // same name is checked in test_transfer_wording.py.
  job.row.className = 'waiting';
  job.size.textContent = 'reconnecting';
  job.timer = setTimeout(() => {
    job.timer = 0;
    attempt(job);
  }, Math.min(1000 * Math.pow(2, job.stalls), 10000));
}

function finish(job, note) {
  job.bar.remove();
  // What the Deck did with it, when it did more than keep it.
  job.size.textContent = humanSize(job.file.size) +
    (note && note !== 'ok' ? ' \u00b7 ' + note : '');
  job.row.className = 'done';
  // Newest first, matching the order the server lists what it already had.
  receive(job.row);
  settle(job);
}

function fail(job, message) {
  job.bar.remove();
  job.row.className = 'failed';
  job.size.textContent = message;
  offerResume(job);
  settle(job);
}

// A failed row keeps the file it was sending, so it can be sent again without
// the file picker. The Deck kept what arrived -- a cancel does not delete it --
// and the next attempt asks how much that is, so this carries on rather than
// starting over. Queued as a first attempt: that is what tells the Deck this is
// a person choosing to send it, which clears a cancel the Deck is holding.
// Gone once the page reloads, because the file goes with it.
function offerResume(job) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'resume';
  button.textContent = 'Resume';
  button.addEventListener('click', () => {
    button.remove();
    job.row.className = '';
    job.size.textContent = humanSize(job.file.size);
    job.fill.style.width = '0';
    job.row.appendChild(job.bar);
    job.stalls = 0;
    job.tries = 0;
    active += 1;
    pending.push(job);
    reflowHeadings();
    pump();
  });
  job.size.parentNode.appendChild(button);
}

function settle(job) {
  active -= 1;
  if (current === job) current = null;
  reflowHeadings();
  pump();
}

// A locked phone suspends the upload *and* throttles the timer that would retry
// it, so coming back is the moment to try again rather than the end of a
// backoff that was not counting while the page was asleep.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible') return;
  keepAwake();
  if (current && current.timer) {
    clearTimeout(current.timer);
    current.timer = 0;
    attempt(current);
  }
});

function enqueue(file) {
  const row = document.createElement('li');
  const head = document.createElement('div');
  head.className = 'row';
  const name = document.createElement('div');
  name.className = 'name';
  name.textContent = file.name;
  const size = document.createElement('div');
  size.className = 'size';
  size.textContent = humanSize(file.size);
  head.appendChild(name);
  const platform = document.getElementById('platform');
  const system = platform ? platform.value : '';
  // Said either way, so an empty corner never means "nobody picked".
  const tag = document.createElement('div');
  tag.className = 'for';
  tag.textContent = system
    ? 'for ' + platform.options[platform.selectedIndex].text
    : 'detect from the file';
  head.appendChild(tag);
  head.appendChild(size);
  const bar = document.createElement('div');
  bar.className = 'bar';
  const fill = document.createElement('i');
  bar.appendChild(fill);
  row.appendChild(head);
  row.appendChild(bar);
  queue.appendChild(row);
  reflowHeadings();

  // Every attempt at this file shares one row and one count. `active` is
  // decremented exactly once, by whichever of finish and fail gets there --
  // a per-request decrement is what made this go negative and question every
  // attempt to leave the page forever after.
  active += 1;
  // Read when the file is picked, so one send can mix platforms.
  pending.push({ file: file, row: row, bar: bar, fill: fill, size: size,
                 stalls: 0, tries: 0, timer: 0, system: system });
  pump();
}
""")


def code_page(locked, remaining, bad=False, digits=6):
    """The form shown at the root, asking for the six-digit code.

    A GET form, so it works with scripting disabled and needs no CSRF thinking --
    the code itself is the only credential and submitting it is idempotent.

    `locked` and `remaining` are read off the server's own counters under its
    lock and passed in, rather than looked up here: this file may not reach for
    state, or rendering a page becomes something that can only happen inside a
    running server.
    """
    if locked:
        # Names the two buttons as they are labelled on the Deck. The sender is
        # reading this on another device and cannot see the panel, so "restart
        # the transfer" left them looking for a control with that name, which
        # does not exist.
        message = (
            hardware.say('<p class="bad">Too many wrong codes. On your Deck, press '
            "<b>Stop receiving</b> and then <b>Start receiving</b> for a new "
            "code.</p>")
        )
        form = ""
    else:
        message = (
            '<p class="bad">That code is not right. %d attempt(s) left.</p>' % remaining
            if bad
            else hardware.say("<p>Enter the code shown on your Deck.</p>")
        )
        form = """<form method="get" action="/">
  <input type="text" name="code" inputmode="numeric" pattern="[0-9]*" maxlength="%d"
         autocomplete="one-time-code" autofocus placeholder="000000">
  <button type="submit">Continue</button>
</form>""" % digits

    # Centred in the viewport rather than at the top: this page holds one control
    # and nothing else, so there is nothing below the fold to scroll toward.
    return hardware.say("""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s
  body { min-height: 100vh; display: grid; place-items: center; }
  main { max-width: 22rem; text-align: center; }
  h1 { margin-bottom: 14px; }
</style>
</head><body><main>
<h1>Transfer to Deck</h1>
%(message)s
%(form)s
</main></body></html>""") % {
        "message": message,
        "form": form,
        "style": _STYLE,
        "icon": _FAVICON,
    }


# Offered only when the link is durable, and it is a hint rather than a button
# because no browser will let a page bookmark itself. window.external.AddFavorite
# and window.sidebar.addPanel were both removed years ago and nothing replaced
# them; the install-to-home-screen route needs a secure context, which plain HTTP
# on a LAN address is not. So the most a page can honestly do is name the gesture,
# and name the right one for the device holding it.
_BOOKMARK_HINT = """  <p class="keep" id="keep"></p>
<script>
(function () {
  const ua = navigator.userAgent;
  const line = document.getElementById('keep');
  let how;
  if (/iPhone|iPad|iPod/.test(ua)) {
    how = 'tap Share, then "Add to Home Screen"';
  } else if (/Android/.test(ua)) {
    how = 'open the browser menu, then "Add to Home screen"';
  } else if (/Mac OS X/.test(ua)) {
    how = 'press Cmd-D';
  } else {
    how = 'press Ctrl-D';
  }
  line.textContent = 'Keep this page - ' + how + ' - and next time it opens straight here, with no code to type.';
})();
</script>"""


def download_page(name, size, token, emulators, heading=""):
    """The page a save backup is collected from.

    One link and the facts needed to trust it: what the file is called, how big
    it is, and which emulators went into it. The reader is on their own laptop
    and cannot see the Deck, so the page has to say what they are about to save
    -- "download" alone leaves them guessing whether it worked.

    The browser is left to do the downloading. An `<a download>` would rename the
    file to whatever this page said rather than what the server sends, and on the
    plain-HTTP LAN address some browsers ignore the attribute anyway; the
    `Content-Disposition` header the server sets is the one thing both agree on.
    """
    listed = ", ".join(emulators) if emulators else "no emulators"
    if heading:
        # A full backup: the list is what it holds, not where it came from.
        size_line = "%s: %s" % (human_size(size), ", ".join(emulators))
        keep = hardware.say("Keep it somewhere that is not the Deck. To restore, send it back with Restore an archive.")
    else:
        size_line = "%s, from %s" % (human_size(size), listed)
        keep = hardware.say("Keep it somewhere that is not the Deck. Restoring it later is the whole reason it exists.")
    return """<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s
  body { min-height: 100vh; display: grid; place-items: center; }
  main { max-width: 26rem; text-align: center; }
  h1 { margin-bottom: 14px; }
  .file { font-weight: 600; word-break: break-all; }
  .from { opacity: 0.75; }
  a.get { display: inline-block; text-decoration: none; font-weight: 600;
          padding: 13px 22px; border-radius: 10px; color: var(--text);
          background: var(--card); border: 1px solid var(--line); }
  a.get:hover { border-color: var(--accent); background: var(--accent-soft); }
</style>
</head><body><main>
<h1>%(heading)s</h1>
<p class="file">%(name)s</p>
<p class="from">%(size_line)s</p>
<p><a class="get" href="/%(token)s/download">Download</a></p>
<p class="from">%(keep)s</p>
</main></body></html>""" % {
        "name": html.escape(name),
        "size": human_size(size),
        "listed": html.escape(listed),
        "heading": html.escape(heading or "Save backup"),
        "size_line": html.escape(size_line),
        "keep": html.escape(keep),
        "token": token,
        "style": _STYLE,
        "icon": _FAVICON,
    }


def _platform_choice(systems):
    """The platform dropdown above the picker, or "" when there is nothing to offer.

    `systems` is (database, label) or (database, label, installed). Installed
    ones come first; the rest are still offered, since games are often sent
    before their emulator is installed and the pick waits with the file.
    """
    if not systems:
        return ""

    def option(database, label):
        return '<option value="%s">%s</option>' % (
            html.escape(database, quote=True), html.escape(label))

    have = [one[:2] for one in systems if len(one) < 3 or one[2]]
    rest = [one[:2] for one in systems if len(one) >= 3 and not one[2]]
    if have and rest:
        options = (
            '<optgroup label="Installed">%s</optgroup>'
            '<optgroup label="Not installed yet">%s</optgroup>'
            % ("".join(option(*one) for one in have), "".join(option(*one) for one in rest)))
    else:
        options = "".join(option(*one) for one in have or rest)
    return (
        '  <label class="platform">Platform, for files several systems share'
        '<select id="platform"><option value="">Detect from the file</option>%s'
        '</select></label>\n' % options
    )


def upload_page(directory, arrived, token, durable, report, systems=()):
    """The upload page. Deliberately one self-contained file, no assets.

    `arrived` is (name, size[, platform label]) oldest first -- the newest is shown at the
    top, which is where somebody watching a transfer is looking. `durable` adds
    the bookmark hint, `report` the button beside the heading.
    """
    def platform_tag(one):
        if len(one) > 2 and one[2]:
            return '<div class="for">for %s</div>' % html.escape(one[2])
        return '<div class="for">detect from the file</div>'



    listed = "".join(
        '<li class="done"><div class="row"><div class="name">%s</div>%s'
        '<div class="size">%s</div></div></li>'
        % (html.escape(one[0]), platform_tag(one), human_size(one[1]))
        for one in reversed(arrived)
    )

    return hardware.say("""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s</style>
</head><body>
<main>
  <div class="head">
    <h1>Transfer to Deck</h1>
%(report)s
  </div>
  <p class="dir">Saving into %(dir)s</p>
%(keep)s
%(platform)s  <label class="pick" id="zone">
    <b>Choose files</b>
    <span>or drag them here</span>
    <input id="pick" type="file" multiple>
  </label>

  <!-- The same two words the panel on the Deck uses for the same two lists:
       a file is Arriving until it lands, then it is Received. Both sides of a
       transfer describing it differently is how someone watching one screen
       and holding the other ends up unsure whether they are looking at the
       same thing. -->
  <h2 id="arrivingHeading" style="display:none">Arriving</h2>
  <ul id="queue" aria-live="polite"></ul>

  <h2 id="receivedHeading"%(hide)s>Received</h2>
  <ul id="already" class="folded" aria-live="polite">%(listed)s</ul>
  <button id="moreReceived" class="more" type="button" style="display:none"></button>

  <!-- A definition can also be fetched by address, and this is the only place
       with a keyboard worth typing one on: the Deck is in Game Mode. It
       downloads into the same folder the files land in and stops there -- the
       plugin still shows what it would install and asks. -->
  <details class="link">
  <summary>Add an emulator or port from a link</summary>
  <form class="link" id="linkForm">
    <input id="linkUrl" type="url" inputmode="url" autocomplete="off"
           spellcheck="false" placeholder="https://example.com/ports.deckyemu.json">
    <button id="linkGo" type="submit">Fetch</button>
  </form>
  <p class="linkNote" id="linkNote">An emulator or ports definition. A shortened
    link is fine. It is downloaded, not imported: you confirm it on the Deck.</p>
  </details>

</main>

<script>
// An absolute path including the token. A relative 'upload/...' would resolve
// against /<token> -- which the browser treats as a file, not a directory -- and
// drop the token, so every upload would be refused.
const UPLOAD_BASE = '/%(token)s/upload/';
// Where to ask how much of a file the Deck already has, for carrying on from an
// upload that was cut off. Same token, same reason it is absolute.
const PENDING_BASE = '/%(token)s/pending/';
// Where a pasted link is sent. Absolute, and for the reason above.
const FETCH_URL = '/%(token)s/fetch';
%(script)s
</script>
</body></html>""") % {
        "dir": html.escape(directory or "?"),
        "token": token,
        "listed": listed,
        "platform": _platform_choice(systems),
        "hide": "" if arrived else ' style="display:none"',
        "keep": _BOOKMARK_HINT if durable else "",
        # The report is reached by its own address, which a camera gets from the
        # QR code. Somebody who came the other way -- short address, six digits
        # -- lands here instead, so the door has to be on this page too or the
        # keyboard route reaches everything except the thing they came for.
        # A button beside the heading rather than a line of text under it.
        # This page is a place you were sent to do one thing -- send files -- and
        # the report is the other reason somebody is here at all, so it belongs
        # where a second action belongs: on the header row, out of the way of the
        # thing the page is for, and not dressed up as prose to be read past.
        "report": (
            '    <a class="report" href="/%s/report">Diagnostic report</a>' % token
        ) if report else "",
        "style": _STYLE,
        "script": _SCRIPT,
        "icon": _FAVICON,
    }


def cloud_page(backends, logins, token):
    """The form a cloud remote is set up from, on a device with a keyboard.

    **Why this is not in the panel.** Setting up storage means typing a URL, a
    username and a password, and the Deck's on-screen keyboard makes that
    genuinely unpleasant -- which is the same argument that put ROM transfers on
    a phone in the first place. So it is the same server, the same QR code and
    the same six digits, showing a different errand.

    **Two kinds of storage, one page.** Some are a form -- a WebDAV server, an
    SFTP box, an S3 bucket -- and some are a login. The second sort send their answer
    to `localhost`, which from this page is the phone rather than the Deck, so
    the browser lands on a page that will not load. That page still has the code
    in its address, and the Deck can make the request rclone is waiting for, so
    what this page asks for is that address pasted back.

    **Nothing typed here is ever shown back.** The reply says whether the remote
    was made and whether it answered, and the fields are cleared either way; a
    password sitting in a form somebody walks away from is the one thing this
    page must not leave behind.
    """
    options = "\n".join(
        '<option value="%s">%s</option>' % (html.escape(kind), html.escape(spec["label"]))
        for kind, spec in sorted(backends.items(), key=lambda item: item[1]["label"])
    )
    groups = "\n".join(
        '<div class="fields" data-kind="%s" hidden>%s</div>' % (
            html.escape(kind),
            "".join(
                '<label>%s<input name="%s" type="%s" placeholder="%s" '
                'autocomplete="off" autocapitalize="off" '
                'spellcheck="false"></label>' % (
                    html.escape(field.replace("_", " ")),
                    html.escape(field),
                    "password" if field in spec["secret"] else "text",
                    html.escape((spec.get("hints") or {}).get(field, "")),
                )
                for field in spec["fields"]
            ),
        )
        for kind, spec in sorted(backends.items(), key=lambda item: item[1]["label"])
    )
    signins = "\n".join(
        '<option value="%s" data-login="1">%s</option>'
        % (html.escape(kind), html.escape(spec["label"]))
        for kind, spec in sorted(logins.items(), key=lambda item: item[1]["label"])
    )
    return hardware.say("""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s
  main { max-width: 30rem; margin: 0 auto; padding: 18px; }
  label { display: block; margin: 12px 0; font-size: 0.94rem; opacity: 0.85; }
  input, select { display: block; width: 100%%; margin-top: 5px; padding: 11px;
    font-size: 1rem; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 9px; box-sizing: border-box; }
  input:focus, select:focus { outline: none; border-color: var(--accent); }
  button { margin-top: 18px; width: 100%%; padding: 13px; font-size: 1rem;
    font-weight: 600; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 10px; }
  button:disabled { opacity: 0.55; }
  .note { opacity: 0.75; font-size: 0.9rem; }
  .said { margin-top: 16px; padding: 12px; border-radius: 9px;
    border: 1px solid var(--line); background: var(--card); }
  .said.bad { border-color: var(--accent); }
</style>
</head><body><main>
<h1>Cloud saves</h1>
<p class="note">Where save data gets copied to. The storage is yours -- this
only writes down how to reach it, and the password is kept on the Deck.</p>
<label>Storage<select id="kind">
<optgroup label="Sign in">%(signins)s</optgroup>
<optgroup label="Type the details">%(options)s</optgroup>
</select></label>
%(groups)s
<div id="login" hidden>
  <p class="note">Sign in on this device. You will land on a page that will not
  load -- that is expected. Copy its address, come back here, and press the
  button below.</p>
  <p><a id="link" class="get" href="#" rel="noopener">Sign in</a></p>
  <button id="grab" type="button">Paste the address and finish</button>
  <label>Or paste it here<input id="pasted" autocomplete="off"
    autocapitalize="off" spellcheck="false" placeholder="http://localhost:53682/?code=..."></label>
</div>
<button id="go">Save and test</button>
<div id="said" class="said" hidden></div>
<p class="note">Nothing is copied anywhere yet. This checks the storage answers,
and backing up stays something you ask for on the Deck.</p>
<script>
(function () {
  var kind = document.getElementById("kind");
  var said = document.getElementById("said");
  var go = document.getElementById("go");

  var login = document.getElementById("login");
  var link = document.getElementById("link");
  var pasted = document.getElementById("pasted");

  function isLogin() {
    var picked = kind.options[kind.selectedIndex];
    return !!(picked && picked.dataset.login);
  }

  function post(body) {
    return fetch("/%(token)s/cloud", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (response) { return response.json(); });
  }

  function shown() {
    var on = null;
    document.querySelectorAll(".fields").forEach(function (group) {
      var mine = !isLogin() && group.dataset.kind === kind.value;
      group.hidden = !mine;
      if (mine) on = group;
    });
    login.hidden = !isLogin();
    go.textContent = isLogin() ? "Finish signing in" : "Save and test";
    return on;
  }

  /* **Nothing starts a login except pressing the button.**
     This used to prepare the link whenever the dropdown changed, which was
     wrong on a phone: the native picker fires `change` for options scrolled
     past, so idly scrolling the list started a login for each one and left the
     link pointing at whichever was touched last. Picking Dropbox and pressing
     Sign in then opened Box. */
  function ready() {
    shown();
    said.hidden = true;
    pasted.value = "";
  }

  link.addEventListener("click", function (event) {
    event.preventDefault();
    if (link.dataset.busy) return;
    link.dataset.busy = "1";
    link.textContent = "Preparing...";

    /* Opened now, empty, while this is still inside the tap. A window opened
       later -- once the Deck has answered -- is a popup as far as a phone
       browser is concerned, and gets blocked. */
    var tab = window.open("", "_blank");

    post({ step: "start", kind: kind.value, pasted: "" })
      .then(function (result) {
        if (result.ok && result.url) {
          if (tab) { tab.location = result.url; } else { window.location = result.url; }
        } else {
          if (tab) tab.close();
          said.hidden = false;
          said.className = "said bad";
          said.textContent = result.error || "The Deck could not start that.";
        }
      })
      .catch(function () {
        if (tab) tab.close();
        said.hidden = false;
        said.className = "said bad";
        said.textContent = "The Deck stopped answering.";
      })
      .finally(function () {
        link.dataset.busy = "";
        link.textContent = "Sign in";
      });
  });
  kind.addEventListener("change", ready);
  ready();

  /* **The address, in one press instead of four.**

     What the sign-in leaves on the phone is a dead page whose address carries
     the code, so the last step was: copy it, come back, tap the field, paste,
     then press Save. The clipboard is readable on a tap -- a gesture is exactly
     what browsers require before handing it over -- so the tap that says "I
     have it" can do the rest as well.

     The field stays, and does the same thing on a paste. Between them they
     cover the browsers that refuse the clipboard, which is why neither is the
     only way in. */
  var grab = document.getElementById("grab");

  function carriesCode(text) {
    return /[?&]code=/.test(text || "");
  }

  function finish(text) {
    pasted.value = (text || "").trim();
    go.click();
  }

  function complain(text) {
    said.hidden = false;
    said.className = "said bad";
    said.textContent = text;
  }

  grab.addEventListener("click", function () {
    if (!navigator.clipboard || !navigator.clipboard.readText) {
      complain("This browser will not hand over the clipboard. Paste the address into the box instead.");
      return;
    }
    navigator.clipboard.readText().then(function (text) {
      if (!carriesCode(text)) {
        complain("That is not the sign-in address. Copy the whole address of the page that would not load.");
        return;
      }
      finish(text);
    }).catch(function () {
      complain("The browser would not share the clipboard. Paste the address into the box instead.");
    });
  });

  /* Pasting into the field is somebody saying the same thing, so it means the
     same thing: no second press to make it count. */
  pasted.addEventListener("paste", function (event) {
    var carried = event.clipboardData || window.clipboardData;
    var text = carried ? carried.getData("text") : "";
    if (!carriesCode(text)) return;
    event.preventDefault();
    finish(text);
  });

  go.addEventListener("click", function () {
    var group = shown();
    var values = {};
    if (group) {
      group.querySelectorAll("input").forEach(function (input) {
        values[input.name] = input.value;
      });
    } else if (!isLogin()) {
      return;
    }
    said.hidden = false;
    said.className = "said";
    said.textContent = "Checking...";
    go.disabled = true;

    post(isLogin()
      ? { step: "finish", kind: kind.value, pasted: pasted.value }
      : { kind: kind.value, values: values }
    ).then(function (result) {
      /* The next thing to do, which is nothing. It used to name the storage
         and say it had answered -- both of which this page already shows, in
         the box somebody picked it from -- so all it added was reading. */
      said.textContent = result.ok
        ? (result.renewed ? "Signed in again: that account was already on the Deck. You can close this." : "Ready. You can close this.")
        : (result.error || "That did not work.");
      said.className = result.ok ? "said" : "said bad";
      /* Cleared whichever way it went. A password left in a form on a phone
         somebody puts down is worse than making them type it again, and a
         used login code is worth nothing to anybody anyway. */
      if (group) {
        group.querySelectorAll("input").forEach(function (input) {
          input.value = "";
        });
      }
      pasted.value = "";
    }).catch(function () {
      said.textContent = "The Deck stopped answering.";
      said.className = "said bad";
    }).finally(function () {
      go.disabled = false;
    });
  });
})();
</script>
</main></body></html>""") % {
        "options": options,
        "signins": signins,
        "groups": groups,
        "token": token,
        "style": _STYLE,
        "icon": _FAVICON,
    }


def cheevos_page(token):
    """The RetroAchievements sign-in, on a device with a keyboard.

    The only way to sign in, and all three are needed: the password, which
    the Deck trades for RetroArch's token and forgets, and the web API key,
    which is on the account's settings page -- where this browser is usually
    already signed in, so the key is a copy and a paste. Nothing typed is
    shown back, and the password is cleared whichever way it went.
    """
    return hardware.say("""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s
  main { max-width: 30rem; margin: 0 auto; padding: 18px; }
  label { display: block; margin: 12px 0; font-size: 0.94rem; opacity: 0.85; }
  input { display: block; width: 100%%; margin-top: 5px; padding: 11px;
    font-size: 1rem; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 9px; box-sizing: border-box; }
  input:focus { outline: none; border-color: var(--accent); }
  button { margin-top: 18px; width: 100%%; padding: 13px; font-size: 1rem;
    font-weight: 600; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 10px; }
  button:disabled { opacity: 0.55; }
  .note { opacity: 0.75; font-size: 0.9rem; }
  .said { margin-top: 16px; padding: 12px; border-radius: 9px;
    border: 1px solid var(--line); background: var(--card); }
  .said.bad { border-color: var(--accent); }
</style>
</head><body><main>
<h1>RetroAchievements</h1>
<p class="note">The password is used once to sign RetroArch in, and is not
kept. The key lets the Deck list every achievement in a game.</p>
<label>Username<input id="username" autocomplete="username"
  autocapitalize="off" spellcheck="false"></label>
<label>Password<input id="password" type="password"
  autocomplete="current-password"></label>
<label>Web API key<input id="key" autocomplete="off"
  autocapitalize="off" spellcheck="false" placeholder="32 letters and digits"></label>
<p class="note">Your key is on the <a
href="https://retroachievements.org/settings?tab=applications"
target="_blank" rel="noopener">Applications tab of your RetroAchievements
settings</a>: copy it and paste it above.</p>
<button id="go">Sign in</button>
<div id="said" class="said" hidden></div>
<script>
(function () {
  var go = document.getElementById("go");
  var said = document.getElementById("said");
  var fields = ["username", "password", "key"].map(function (id) {
    return document.getElementById(id);
  });
  go.addEventListener("click", function () {
    if (fields.some(function (field) { return !field.value.trim(); })) {
      said.hidden = false;
      said.className = "said bad";
      said.textContent = "Fill in all three.";
      return;
    }
    said.hidden = false;
    said.className = "said";
    said.textContent = "Checking...";
    go.disabled = true;
    fetch("/%(token)s/cheevos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: fields[0].value.trim(),
        password: fields[1].value,
        key: fields[2].value.trim()
      })
    }).then(function (response) { return response.json(); })
      .then(function (result) {
        said.textContent = result.ok ? "Signed in. You can close this page."
          : (result.error || "That did not work.");
        said.className = result.ok ? "said" : "said bad";
        /* The password goes whichever way it went; the rest stays to fix. */
        fields[1].value = "";
        if (result.ok) fields[2].value = "";
      })
      .catch(function () {
        said.textContent = "The Deck stopped answering.";
        said.className = "said bad";
      })
      .finally(function () { go.disabled = false; });
  });
})();
</script>
</main></body></html>""") % {"token": token, "style": _STYLE, "icon": _FAVICON}


def igdb_page(token):
    """The IGDB sign-in: a Twitch application's client id and secret.

    Made on dev.twitch.tv, which wants two-factor sign-in, so it belongs on a
    phone or PC. The secret is not shown back, and is cleared either way.
    """
    return hardware.say("""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="icon" href="%(icon)s">
<title>DeckyEmu</title>
<style>%(style)s
  main { max-width: 30rem; margin: 0 auto; padding: 18px; }
  label { display: block; margin: 12px 0; font-size: 0.94rem; opacity: 0.85; }
  input { display: block; width: 100%%; margin-top: 5px; padding: 11px;
    font-size: 1rem; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 9px; box-sizing: border-box; }
  input:focus { outline: none; border-color: var(--accent); }
  button { margin-top: 18px; width: 100%%; padding: 13px; font-size: 1rem;
    font-weight: 600; color: var(--text); background: var(--card);
    border: 1px solid var(--line); border-radius: 10px; }
  button:disabled { opacity: 0.55; }
  .note { opacity: 0.75; font-size: 0.9rem; }
  ol { padding-left: 1.2rem; } li { margin: 6px 0; }
  code { font-size: 0.9rem; }
  .said { margin-top: 16px; padding: 12px; border-radius: 9px;
    border: 1px solid var(--line); background: var(--card); }
  .said.bad { border-color: var(--accent); }
</style>
</head><body><main>
<h1>IGDB</h1>
<p class="note">IGDB gives each game its description, developer, publisher
and release date. It signs in through a Twitch application, which takes a
minute to make:</p>
<ol class="note">
<li>Open the <a href="https://dev.twitch.tv/console/apps/create"
target="_blank" rel="noopener">Twitch developer console</a> and sign in.
Twitch asks for two-factor sign-in to be on first.</li>
<li>Give it any name, the redirect URL <code>http://localhost</code>, the
category Application Integration and the client type Confidential.</li>
<li>Open it with Manage, copy the Client ID, then press New Secret and copy
that too.</li>
</ol>
<label>Client ID<input id="client_id" autocomplete="off"
  autocapitalize="off" spellcheck="false"></label>
<label>Client secret<input id="client_secret" type="password" autocomplete="off"
  autocapitalize="off" spellcheck="false"></label>
<button id="go">Sign in</button>
<div id="said" class="said" hidden></div>
<script>
(function () {
  var go = document.getElementById("go");
  var said = document.getElementById("said");
  var id = document.getElementById("client_id");
  var secret = document.getElementById("client_secret");
  go.addEventListener("click", function () {
    if (!id.value.trim() || !secret.value.trim()) {
      said.hidden = false;
      said.className = "said bad";
      said.textContent = "Fill in both.";
      return;
    }
    said.hidden = false;
    said.className = "said";
    said.textContent = "Checking...";
    go.disabled = true;
    fetch("/%(token)s/igdb", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client_id: id.value.trim(), client_secret: secret.value.trim() })
    }).then(function (response) { return response.json(); })
      .then(function (result) {
        said.textContent = result.ok ? "Signed in. You can close this page."
          : (result.error || "That did not work.");
        said.className = result.ok ? "said" : "said bad";
        secret.value = "";
      })
      .catch(function () {
        said.textContent = "The Deck stopped answering.";
        said.className = "said bad";
      })
      .finally(function () { go.disabled = false; });
  });
})();
</script>
</main></body></html>""") % {"token": token, "style": _STYLE, "icon": _FAVICON}


def account_page(kind, token):
    """The sign-in form for `kind`, one of fileserver._FORM_FIELDS."""
    return igdb_page(token) if kind == "igdb" else cheevos_page(token)
