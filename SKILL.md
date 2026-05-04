---
name: funnel-capture-with-browse
version: 1.0.0
description: >
  Use this skill whenever the user wants to capture screenshots of a website funnel, onboarding
  flow, checkout, or signup process. Triggers include: "capture the funnel",
  "screenshot every screen", "record the onboarding flow", "walk through this funnel
  and capture it", "get screenshots of each step", "document this checkout flow", or any request to
  systematically record a multi-step web flow. Outputs a folder of PNG
  screenshots (one per distinct screen) and a capture_manifest.json for downstream analysis.
  Uses browse CLI for headless Chromium automation (~100ms per command).
allowed-tools:
  - Bash
  - Read
  - Write
  - AskUserQuestion
---

# Funnel Capture Skill (browse)

Walk through a product funnel as a real user would, capturing every distinct screen as a
full-page PNG. Issue browse commands one at a time, adapting to modals, branching, auth
gates, and CAPTCHAs as they appear.

**Bundled JS helpers** live at `~/.claude/skills/funnel-capture-with-browse/js/` — use them
with `$B eval` throughout the capture.

---

## Setup

### 0. Build the browse binary (first time only)

If `browse/dist/browse` doesn't exist yet, run setup before anything else:

```bash
bash $HOME/.claude/skills/funnel-capture-with-browse/setup.sh
```

This installs dependencies, compiles the binary from source (~15s), and downloads
Chromium (~170MB). It's a one-time step — subsequent runs skip it automatically.

### 1. Locate the browse binary

```bash
_ROOT=$(git rev-parse --show-toplevel 2>/dev/null)
B=""
[ -n "$_ROOT" ] && [ -x "$_ROOT/.claude/skills/funnel-capture-with-browse/browse/dist/browse" ] && B="$_ROOT/.claude/skills/funnel-capture-with-browse/browse/dist/browse"
[ -z "$B" ] && B=~/.claude/skills/funnel-capture-with-browse/browse/dist/browse
if [ -x "$B" ]; then echo "READY: $B"; else echo "NEEDS_SETUP: run 'bash ~/.claude/skills/funnel-capture-with-browse/setup.sh'"; fi
```

Once found, note the full path. **Shell state doesn't persist between Bash calls**, so `$B`
is reset each time. Use one of these patterns per call:

```bash
# Option A: full path (most reliable for permission auto-approval)
~/.claude/skills/funnel-capture-with-browse/browse/dist/browse click @e3

# Option B: re-set B inline each call
B=~/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B click @e3
```

For permission auto-approval without prompts, add the full binary path to
`~/.claude/settings.json`:
```json
"Bash(/Users/YOUR_USERNAME/.claude/skills/funnel-capture-with-browse/browse/dist/browse *)"
```

### 2. Initialize the browser

UA must be set **before** viewport — it starts the daemon.

```bash
$B useragent "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
$B viewport 390x844
```

### 3. Copy JS helpers to `/tmp/`

`$B eval` only allows files within `/private/tmp` or the project directory. Copy the bundled
helpers once at session start, then use the `/tmp/` paths throughout:

```bash
cp $HOME/.claude/skills/funnel-capture-with-browse/js/scroll_load.js /tmp/scroll_load.js
cp $HOME/.claude/skills/funnel-capture-with-browse/js/dedup_key.js /tmp/dedup_key.js
cp $HOME/.claude/skills/funnel-capture-with-browse/js/find_buttons.js /tmp/find_buttons.js
```

Then use `$B eval /tmp/scroll_load.js` (not `~/.claude/skills/.../scroll_load.js`).

### 4. Create the output directory

Screenshots must go to `/tmp/` — `$B screenshot` rejects other paths. Copy to
`~/Downloads/` during post-processing.

```bash
_HOST=$(echo "https://example.com" | sed 's|https\?://||;s|^www\.||;s|/.*||;s|[^a-zA-Z0-9]|_|g')
_TS=$(date +%Y-%m-%d_%H-%M)
_OUTDIR=/tmp/${_HOST}_${_TS}
mkdir -p "$_OUTDIR"
echo "$_OUTDIR"
```

---

## Capture Loop

For every screen, follow this pattern in order:

```
┌──────────────────────────────────────────────────────────────┐
│  1. DEDUP CHECK                                               │
│     $B eval ~/.claude/skills/funnel-capture-with-browse/js/dedup_key.js
│     → Compare against seen-keys. Stalled if same key 2x.     │
│                                                               │
│  2. SCROLL-AND-LOAD  (required — do not skip)                 │
│     $B eval ~/.claude/skills/funnel-capture-with-browse/js/scroll_load.js
│     For checkout/payment pages, use slower scroll (200ms/step)│
│     to give Stripe/payment iframes time to render:            │
│     $B js "(async()=>{const h=document.body.scrollHeight;for(let y=0;y<h;y+=300){window.scrollTo(0,y);await new Promise(r=>setTimeout(r,200));}window.scrollTo(0,0);await new Promise(r=>setTimeout(r,800));})()"
│                                                               │
│  3. SCREENSHOT (capture empty/arrival state)                  │
│     $B screenshot /tmp/{dir}/{NN}_{stage}_{descriptor}.png    │
│                                                               │
│  4. SNAPSHOT                                                  │
│     $B snapshot -i   ← fresh @refs after every navigation    │
│                                                               │
│  5. INTERACT                                                  │
│     $B click @eN       ← buttons, radio-style options         │
│     $B fill @eN "val"  ← text inputs                         │
│     $B select @eN "val" ← native HTML <select>               │
│     ⚠ If Next button has zero height after fill: React        │
│       state didn't update → see React controlled inputs       │
│       section for select/number/date fixes before handoff    │
│                                                               │
│  6. WAIT & CLEAN                                              │
│     $B wait --load                                            │
│     $B cleanup --all   ← if new overlays appear              │
│                                                               │
│  7. REPEAT                                                    │
└──────────────────────────────────────────────────────────────┘
```

### File naming

```
{NN}_{stage}_{descriptor}.png
```

| Part | Format | Examples |
|------|--------|---------|
| `NN` | Zero-padded index | `01`, `02`, `15` |
| `stage` | One of the stages below | `landing`, `quiz` |
| `descriptor` | 2–4 words, underscored | `hero`, `sex_at_birth` |

**Stages:** `landing` · `quiz` · `interstitial` · `loading` · `lead` · `approved` · `checkout`

**Stop when** you reach the payment/credit-card screen, the funnel loops, or you hit an
unresolvable blocker.

---

## Handling Blockers

### React controlled inputs — the #1 stall cause

React apps often render a Next/Continue button conditionally — it only appears when React's
internal state holds a valid value. `$B fill`, `$B type`, and JS DOM setters all update the
DOM but **not React state**, so the button stays hidden (height: 0).

**Detect it:**
```bash
# Write a one-off check to /tmp/
echo "document.querySelector('button[type=submit]')?.getBoundingClientRect().height" > /tmp/btn_height.js
$B eval /tmp/btn_height.js
# → 0 means React state didn't update
```

**Fix for `<select>` elements (height dropdowns):** `$B select` updates the DOM but not
React state. Use the native setter + staged delays so React can process each re-render:

```javascript
// Write to /tmp/set_selects.js
(async()=>{
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const selects = [...document.querySelectorAll('select')];
  const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
  setter.call(selects[0], '6');          // feet
  selects[0].dispatchEvent(new Event('change', { bubbles: true }));
  await delay(200);                       // wait for React re-render
  setter.call(selects[1], '2');          // inches (re-query after re-render)
  selects[1].dispatchEvent(new Event('change', { bubbles: true }));
  await delay(200);
  return { feet: selects[0].value, inches: selects[1].value };
})()
```

**Fix for `<input type="number">` (spinbuttons):** use native setter + input/change events:

```javascript
const numSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
numSetter.call(input, '300');
input.dispatchEvent(new Event('input', { bubbles: true }));
input.dispatchEvent(new Event('change', { bubbles: true }));
```

**Fix for date/DOB inputs:** `$B fill` alone doesn't trigger date parsing. Always follow
with `$B press "Tab"` to fire the blur event that triggers validation:

```bash
$B fill @e4 "01/15/1985"
$B press "Tab"
```

**Last resort — `$B handoff`:** only if all programmatic approaches fail (e.g. CAPTCHA).
Tell the user exactly what to fill and what to click:
```bash
$B handoff "Fill: Height 5ft 10in, Weight 195, Target 170. Click Next."
```

After the user is done:
```bash
$B resume
$B viewport 390x844   # viewport resets after every handoff — always re-set it
$B snapshot -i
```

### Auth gates (login / create account) — always handoff, never stop

When the funnel hits a login wall or account-creation screen, **always issue `$B handoff`
and let the user authenticate**. Never stop and report it as a blocker — the goal is to
reach the payment screen.

```bash
$B handoff "Please log in (or create an account if needed), then click Resume."
$B resume
$B viewport 390x844   # viewport resets after every handoff — always re-set it
$B snapshot -i
```

Continue the funnel capture from wherever the user lands after authentication.

### CAPTCHAs, MFA, and Cloudflare

Same pattern — hand off to the user:
```bash
$B handoff "Cloudflare challenge — solve it then click Resume"
# OR for Cloudflare specifically, try first:
$B cookie-import-browser chrome --domain example.com
```

### Stalled funnel (same heading twice)

Run the button diagnostic, then diagnose:
```bash
$B eval ~/.claude/skills/funnel-capture-with-browse/js/find_buttons.js
```

Common causes: modal blocking navigation · wrong click target · answer didn't register.

### Custom checkboxes

Telehealth sites hide `<input>` behind styled labels. Click the label, not the input:
```bash
echo "document.querySelector('input[type=checkbox]:not(:checked)')?.closest('label')?.click()" > /tmp/click_label.js
$B eval /tmp/click_label.js
```

### Custom checkboxes with NO ARIA roles (styled `<div>` fake-checkboxes)

Some React SPAs use `<label class="flex items-center ...">` elements with a styled `<div>`
as the visual checkbox — no `<input type="checkbox">`, no `role="checkbox"`, no
`aria-checked`. These are **completely invisible to the accessibility tree** (don't appear
in `$B snapshot`) and **all programmatic click approaches fail**:

- `label.click()` — doesn't update React state
- Pointer events (`pointerdown`/`mousedown`/`pointerup`/`mouseup`/`click`) — no effect
- Native setters — no underlying input to set

**Detect it:** If `document.querySelectorAll('input[type=checkbox]')` returns `[]` and the
labels have class patterns like `flex items-center gap-3 cursor-pointer`, this is the pattern.

**Only fix: `$B handoff`**
```bash
$B handoff "Please click any 2-3 checkboxes, then click Continue, then click Resume."
$B resume
$B viewport 390x844
```

### Landing page CTA links to a second sales page (not the quiz)

Some funnels have a two-level entry: the landing page links to a long-form sales page
(`get.site.com/s1/`), and *that* page's CTAs link to the actual quiz (`app.site.com/sv1`).
Navigating directly to the landing CTA won't start the quiz.

**Detect it:** After clicking "Get Started", if the resulting page is another long scrolling
sales page (not a step-1 question), inspect where its CTAs link:
```bash
$B js "JSON.stringify([...document.querySelectorAll('a')].filter(a => a.href.includes('app.') || a.href.includes('quiz') || a.href.includes('/q/')).slice(0,3).map(a => ({text: a.textContent.trim().slice(0,40), href: a.href})))"
```

**Fix:** Navigate directly to the quiz URL found above, capture the sales page as
`02_landing_sales_page.png` first, then proceed.

### Multiple "Continue" buttons

SPAs sometimes render a no-op button in a sticky header and the real one in the content
area. Use `$B snapshot -i` to see all refs, then click the last one.

### Pages with embedded payment iframes (Stripe, Braintree, Adyen)

`$B screenshot` stitches the page in viewport-height slices. Cross-origin iframes (Stripe
card fields, embedded payment forms) are blank in stitched regions — they only render
in the slice currently on screen.

**Fix:** Expand the viewport to the full page height, scroll to top, then take a
`--viewport` shot. Everything renders in one frame.

```bash
# 1. Measure the page
_PAGE_H=$($B js "document.body.scrollHeight")

# 2. Expand viewport height to fit the whole page
$B viewport 390x${_PAGE_H}

# 3. Scroll to top and shoot
$B js "window.scrollTo(0,0)"
$B screenshot --viewport /tmp/{dir}/{NN}_checkout.png

# 4. Reset viewport
$B viewport 390x844
```

Apply this to **any screen that contains embedded payment fields** — checkout pages
almost always use a payment processor SDK that renders card inputs in cross-origin iframes.

### Single-viewport SPA pages with inner scrollable container

Some SPA checkout pages lock the `<body>` at exactly the viewport height (`body.scrollHeight === window.innerHeight`)
but put all their content inside a scrollable inner `<div>`. `scroll_load.js` scrolls `window`
— which doesn't move — so payment fields below the fold are never loaded or captured.

**Detect it:**
```javascript
// Write to /tmp/find_scrollable.js
[...document.querySelectorAll('*')].filter(el => {
  const s = getComputedStyle(el);
  return (s.overflowY === 'auto' || s.overflowY === 'scroll') &&
         el.scrollHeight > el.clientHeight + 5;
}).map(el => ({id: el.id, cls: el.className.slice(0,40), scrollH: el.scrollHeight, clientH: el.clientHeight}))
```

If this returns a container with significantly more `scrollHeight` than `clientHeight`,
that container is the real scroll target.

**Fix — scroll the inner container and use `--viewport` capture:**
```javascript
// Write to /tmp/scroll_inner.js — replace '#questionnaire-container' with the found id/class
(async()=>{
  const c = document.querySelector('#questionnaire-container');
  if (!c) return 'not found';
  const step = 300;
  for (let y = 0; y < c.scrollHeight; y += step) {
    c.scrollTo(0, y);
    await new Promise(r => setTimeout(r, 200));
  }
  c.scrollTo(0, 0);
  await new Promise(r => setTimeout(r, 500));
  return { scrollH: c.scrollHeight, clientH: c.clientHeight };
})()
```

Then expand the viewport to match the container's full scroll height and take a `--viewport`
screenshot so the payment iframe renders in one frame:

```bash
# After inner scroll, expand viewport and capture
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse
_INNER_H=$($B js "document.querySelector('#questionnaire-container')?.scrollHeight")
$B viewport 390x${_INNER_H}
$B js "document.querySelector('#questionnaire-container').scrollTo(0,0)"
$B screenshot --viewport /tmp/{dir}/{NN}_checkout_payment.png
$B viewport 390x844
```

---

### SPA session reset

If a quiz has been completed before, the site may redirect to the results page instead of
starting fresh. Clear all stored state before navigating:

```javascript
// Write to /tmp/clear_session.js
(()=>{
  localStorage.clear();
  sessionStorage.clear();
  document.cookie.split(';').forEach(c => {
    document.cookie = c.replace(/^ +/, '').replace(/=.*/, '=;expires=' + new Date().toUTCString() + ';path=/');
  });
  return 'cleared';
})()
```

```bash
$B eval /tmp/clear_session.js
$B goto "https://example.com/quiz"
$B wait --load
```

**Don't use `history.back()`** — SPA history is shallow. Navigating back from a quiz step
usually exits to the homepage, losing all session state.

---

### Permission prompts — keep each `$B` call in its own Bash invocation

The Claude allowlist patterns (`Bash($B *)`, `Bash(B=*)`) match **single-line** commands only.
Multi-line scripts where line 1 is `B=~/.claude/.../browse` and line 2 is `$B eval ...`
trigger a permission prompt for line 2 because the `*` doesn't span newlines.

**Rule: one `$B` command per Bash tool call.** Never chain multiple `$B` commands in the
same script block. Each capture step (goto, eval, screenshot, snapshot, click, fill) must
be its own separate Bash call.

```bash
# ✅ Correct — full path, no tilde, single line per Bash call
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B goto "https://example.com"
# (new Bash call)
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B wait --load
# (new Bash call)
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B screenshot /tmp/dir/01_foo.png

# ❌ Wrong — tilde triggers "Tilde in assignment value" security warning every time
B=~/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B goto "https://example.com"

# ❌ Wrong — multi-line script triggers prompt on lines 2+
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse
$B goto "https://example.com"
$B wait --load
```

You can chain independent calls using `&&` on a single line:
```bash
B=$HOME/.claude/skills/funnel-capture-with-browse/browse/dist/browse; $B eval /tmp/scroll.js && $B screenshot /tmp/dir/01.png
```

### Inline JS safety

**Never** use `$B js` with nested quotes, async code, or template literals — quote mangling
causes `SyntaxError` or silently restarts the server (losing all cookies and viewport state).

**Preferred: use the `Write` tool** to create JS files — no quoting issues, no permission prompts:

```
Write tool → /tmp/my_script.js → $B eval /tmp/my_script.js
```

`echo "..." > /tmp/file` and `cat > /tmp/file << 'EOF'` also work but can trigger
permission prompts depending on settings. Prefer `Write`.

Simple one-liners are fine: `$B js "document.title"`.

---

## QA Pass (run before post-processing)

After all screens are captured, review every PNG using the `Read` tool before copying
to `~/Downloads/`. This catches problems while the browser session is still alive and
re-navigation is possible.

### For each screenshot, check:

| Issue | What it looks like | Fix |
|-------|-------------------|-----|
| **Duplicate** | Same heading + layout as the previous screen | Delete the worse one, renumber if needed |
| **Blank form section** | Section heading visible but no input fields below it | Slow scroll-load + `--viewport` capture (see iframe fix above) |
| **Spinner / skeleton** | Loading animation, grey placeholders, no real content | Wait longer, re-screenshot |
| **Wrong layout** | Two columns side-by-side (desktop layout at mobile width) | Reload page with viewport set *before* navigation |
| **Content cut off** | Page ends abruptly mid-section | Check `document.body.scrollHeight`, retake with full-page or expanded viewport |
| **Overlay / banner** | Cookie/chat widget covering content | `$B cleanup --all`, retake |

**Arrival-state validation hints are not QA failures.** Some checklist screens always
display "Please select at least one option" in red on load — before any interaction.
This is deliberate UI design. Only flag as an issue if the content itself is cut off or
missing (e.g. the first item of a list is not visible at the top of the screenshot).

### QA loop pattern

```
for each captured PNG (in order):
  1. Read the file (Claude views the image)
  2. Check against the issue list above
  3. If PASS → continue
  4. If FAIL → note the issue and the URL/step needed to recapture
     then: re-navigate, re-apply the correct capture technique, overwrite the file
```

**Re-navigate efficiently** — most funnels preserve session state (cookies/localStorage)
so you can `$B goto {url}` directly to a screen without replaying the whole quiz. For
SPAs that don't expose URLs per-step, you may need to replay from the last branching
point.

### Capturing loading/transition screens

Multi-step funnels often show animated loading sequences between major steps (e.g. after
contact form submission). These are deliberate engagement screens worth capturing — they
typically cycle through product benefits, social proof, and guarantee messaging.

**Technique:** Submit the form, then take rapid successive screenshots before the sequence ends:

```bash
$B click @eN        # submit the form
$B screenshot /tmp/{dir}/{NN}_loading_slide1.png   # immediate — catch first frame
$B screenshot /tmp/{dir}/{NN+1}_loading_slide2.png # a few frames later
$B screenshot /tmp/{dir}/{NN+2}_loading_commitment.png  # final stable slide
$B wait --load      # let it fully settle
$B screenshot /tmp/{dir}/{NN+3}_approved_results.png
```

Use stage `loading` in the manifest. Each distinct slide with different content is its own screen.

**After fixing, re-read the replacement screenshot** to confirm the issue is resolved
before moving on.

---

## Post-Processing

```bash
# 1. Copy from /tmp/ to ~/Downloads/
cp -r /tmp/{output_dir}/ ~/Downloads/

# 2. Upscale to 780px (gstack captures at 390px, DPR=1)
# macOS:
for f in ~/Downloads/{output_dir}/*.png; do
  sips --resampleWidth 780 "$f" --out "$f"
done
# Linux equivalent (requires ImageMagick):
# for f in ~/Downloads/{output_dir}/*.png; do
#   convert "$f" -resize 780 "$f"
# done
```

---

## Generate Manifest

```bash
python3 ~/.claude/skills/funnel-capture-with-browse/scripts/write_manifest.py \
  --name "Site Name" \
  --url "https://example.com/start" \
  --base-dir ~/Downloads \
  --viewport "390x844" \
  --profile-sex male --profile-age 30 --profile-height "5'10\"" --profile-weight 195 \
  --screens \
    "1,01_landing_hero.png,landing,Landing Page Hero" \
    "2,02_quiz_sex.png,quiz,Sex at Birth" \
    ...
```

---

## Deliver

Report:
- Output folder path (`~/Downloads/{dir}/`)
- Number of screens captured
- Manifest path
- Any screens skipped or blocked

Suggest: `"To run CRO analysis: Analyse the funnel captures at {manifest_path}"`

---

## Bundled JS Helpers

Located at `~/.claude/skills/funnel-capture-with-browse/js/`. Use directly with `$B eval`:

| File | Purpose |
|------|---------|
| `dedup_key.js` | Returns `url::heading` — use to detect duplicate screens |
| `scroll_load.js` | Scrolls the full page to trigger lazy-loaded content |
| `find_buttons.js` | Lists all buttons with visibility, disabled state, height |
| `click_submit.js` | Clicks the first `button[type="submit"]` on the page |

For site-specific JS (custom label clicks, one-off events), write to `/tmp/` as needed.

### Auth0 / 2-step login flows

Auth0 shows email + password on the same page, but the flow is two steps:
1. Fill email → click "Continue" → Auth0 checks if account exists
2. Password field appears → fill password → click "Continue"

**CRITICAL: switch to login mode first** — the default form is "Create account". Click the
"Sign in" link before filling credentials, otherwise you'll hit a CAPTCHA after ~30 signup
attempts (Auth0 detects repeated signups from the same IP — once CAPTCHA appears it cannot
be solved programmatically).

```bash
# Switch to login mode
$B snapshot -i
# click the "Sign in" link/button
$B click @eN   # ref for "Sign in"
$B wait --load

# Fill email, click Continue, then wait for password field
$B fill @eN "email@example.com"
$B click @eN   # Continue button

# After ~3s, password field appears on same page
$B snapshot -i
$B fill @eN "password"
$B click @eN   # Continue
```

Always use credentials for an **existing** account created manually in a real browser —
never automate account creation on a re-run.

### Email verification gates

Some quiz SPAs require the user to click a verification link before single-choice buttons
will trigger navigation. Symptoms:
- Clicking an option visually selects it (other buttons disable)
- URL does not change after 15+ seconds
- No quiz API call in network traffic — only analytics (Segment, Stripe tracking)

**Detect it:**
```bash
# Note the URL before clicking
$B js "location.href"
$B click @eN   # click the option
# Wait 15s, check URL again
$B js "location.href"
# If unchanged → email verification gate
```

**Work-around:** Capture everything up to and including the email-input screen, submit
the email form, then stop. Tell the user to click the verification link and resume:

```bash
$B handoff "Please check your email and click the verification link, then click Resume"
$B resume
$B viewport 390x844
```

### Loading / calculation animation pages

After form submission some SPAs show a "Calculating…" animation before the next screen.
**Capture the animation screen first, then wait for it to finish:**

```bash
# Screenshot the animation state immediately
$B screenshot /tmp/{dir}/{NN}_loading_calculating.png

# Wait for animation text to disappear
cat > /tmp/wait_calc.js << 'EOF'
(async () => {
  const start = Date.now();
  while (Date.now() - start < 15000) {
    if (!document.body.innerText.includes('Calculating')) return 'done';
    await new Promise(r => setTimeout(r, 500));
  }
  return 'timeout';
})()
EOF
$B eval /tmp/wait_calc.js

$B wait --load
$B snapshot -i
```

Do NOT interact with the next screen (e.g. the email input) until this completes — the
form may be hidden or belong to a stale component while the animation runs.

### Profile / address forms

Many health/wellness funnels gate checkout behind a profile completion form. Fill it to
advance. Ask for real user data in Step 1 (see "Required inputs" above).

**Match fields by `name` or `id` — not placeholder text:**

```javascript
// Write to /tmp/fill_profile.js
(async () => {
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  const fill = (input, val) => {
    setter.call(input, val);
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  };

  // Common field name patterns:
  const fieldMap = [
    [['firstname','first'],   'Jane'],
    [['lastname','last'],     'Doe'],
    [['line1','street','address'], '123 Main St'],
    [['line2','apt','suite'], ''],
    [['city'],                'Chicago'],
    [['zip','postal'],        '60601'],
    [['phone','tel'],         '4155550100'],  // MUST be a real number — see phone note below
  ];

  for (const [names, value] of fieldMap) {
    for (const name of names) {
      const input = document.querySelector(`input[name*="${name}" i], input[id*="${name}" i]`);
      if (input && !input.value) { fill(input, value); await delay(100); break; }
    }
  }
  return 'filled';
})()
```

**For `<select>` state dropdowns:** use native setter + `change` event (same as height
select fix). **Important:** option values are often lowercase full state names
(`"illinois"`, `"california"`) — NOT abbreviations (`"IL"`, `"CA"`). Always inspect
option values before setting:

```javascript
// Write to /tmp/inspect_state.js
(()=>{
  const sel = document.querySelector('select[name*="state" i], select[id*="state" i]');
  if (!sel) return 'not found';
  return [...sel.options].slice(0,5).map(o => ({text: o.text, value: o.value}));
})()
```

Then use the exact value string:
```javascript
const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
setter.call(sel, 'illinois');   // NOT 'IL'
sel.dispatchEvent(new Event('change', { bubbles: true }));
```

**Button label is "Save and continue"** on profile forms — add it to your click sequence:
```bash
# Try in order: "Save and continue" → "Continue" → "Next" → submit
```

**Phone numbers:** telehealth platforms tie phone numbers to accounts. If the phone number
is already registered to a different account, the API returns a silent 400 error and the
form never submits. Always use the real phone number belonging to the account you logged
into — not a 555 number or a different user's number.

```bash
# Detect silent API errors — add this listener before clicking Submit:
cat > /tmp/watch_api.js << 'EOF'
(()=>{
  const orig = window.fetch;
  window.fetch = async (url, opts) => {
    const resp = await orig(url, opts);
    if (!resp.ok) {
      const body = await resp.clone().text().catch(()=>'');
      console.error('API error', resp.status, url, body.slice(0,200));
    }
    return resp;
  };
  return 'watching';
})()
EOF
$B eval /tmp/watch_api.js
```

### Custom option tiles (non-checkbox, non-radio)

Health/wellness quiz SPAs style their answer options as `<div>` or `<li>` tiles, not
`<input>` elements. `$B click @eN` works but finding the right ref is key.

**Most reliable — match by text:**
```javascript
// Write to /tmp/click_option.js — replace 'Lose weight' with the option text
[...document.querySelectorAll('[class*="option"],[class*="card"],[class*="item"],[role="radio"],[role="checkbox"]')]
  .find(el => el.textContent.trim().includes('Lose weight') && el.offsetParent)
  ?.click()
```

**Common `data-test-id` patterns** (ro.co and similar SPAs):
- `[data-test-id="multi-choice-item-0"]` — checkbox-style (check all that apply)
- `[data-test-id="single-choice-item-0"]` — radio-style (pick one, auto-advances)

For multi-select, click each option then click the continue button.
For single-select, one click often auto-advances.

### Height/weight inputs with `type="tel"`

Health sites use `type="tel"` on numeric inputs (height, weight, age) for mobile keyboards.
**Always match by `name` attribute, not `type`** — otherwise height fields get filled with
the phone number.

```javascript
// Write to /tmp/fill_measurements.js
(async () => {
  const delay = ms => new Promise(r => setTimeout(r, ms));
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  const fillByName = (name, val) => {
    const el = document.querySelector(`input[name="${name}"]`);
    if (!el) return false;
    setter.call(el, val);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;
  };
  // Order matters: fill height/weight BEFORE phone to avoid type="tel" mismatches
  fillByName('height.feet', '5');    await delay(150);
  fillByName('height.inches', '6'); await delay(150);
  fillByName('weight', '167');       await delay(150);
  return 'done';
})()
```

---

## Quick Reference — Common Gotchas

| Symptom | Cause | Fix |
|---------|-------|-----|
| Next button height is 0 after fill | React controlled input | Use native HTMLInputElement setter + dispatch `input`/`change` events; `$B handoff` as last resort |
| `$B select` doesn't advance form | React dropdown — `$B select` updates DOM only | Native HTMLSelectElement setter + `change` event with 200ms delay between each select |
| Radio click times out | Hidden input behind `<label>` | Click the label via `/tmp/` JS |
| Server loses cookies/viewport | Server restarted (JS error or `location.reload()`) | Re-run setup from scratch |
| Viewport is desktop after handoff | Handoff resets viewport | `$B viewport 390x844` after `$B resume` |
| `$B js` causes SyntaxError | Quote mangling | Write JS to `/tmp/` file, use `$B eval` |
| Cookie import re-prompts Keychain | macOS Keychain permission loop | Use `$B handoff` instead |
| Two Continue buttons, wrong one clicked | Sticky header button is a no-op | Use `$B snapshot -i` to find the content-area ref |
| Stripe/payment card fields appear blank in screenshot | Cross-origin iframes don't render in full-page stitch | Set `$B viewport 390x{page_height}`, scroll to top, use `$B screenshot --viewport`, then reset viewport |
| Form fields missing from checkout screenshot | Lazy-loading iframes not given time to render | Use slow scroll (200ms/step) before shooting; use `--viewport` capture not full-page stitch |
| `$B select` on height dropdown doesn't update React state | Playwright selectOption doesn't trigger React's synthetic onChange | Use native HTMLSelectElement setter + `change` event with 200ms delay between each select |
| DOB field shows value but fails validation | `$B fill` doesn't trigger blur/date-parse event | Always follow `$B fill @ref "MM/DD/YYYY"` with `$B press "Tab"` |
| Checklist items don't respond to `$B click` | Items are `<label>` elements, not buttons | Find label by text: `[...document.querySelectorAll('label.relative')].find(l => l.textContent.trim() === 'None of the below')?.click()` |
| Auth0 shows CAPTCHA on signup | Too many automated signups from same IP | Use existing account — never automate account creation on re-runs. Click "Sign in" link FIRST to switch to login mode |
| Auth0 password field never appears | Email step not completed | Wait 3–4s after first Continue click — password field appears on the same page without navigation |
| Single-choice option selected but URL never changes | Email verification gate — site requires inbox verification before quiz can proceed | Monitor network: no quiz API call = verification gate. Capture up to email form, submit, use `$B handoff` for user to verify |
| "Calculating…" animation stalls interaction | Form/button belongs to next screen that hasn't rendered yet | Screenshot animation first, then `$B eval /tmp/wait_calc.js` to wait for text to disappear |
| Profile form submits silently with no error | Phone number already registered to a different account (silent API 400) | Use real phone belonging to the logged-in account. Use `/tmp/watch_api.js` fetch interceptor to catch silent 400s |
| "Save and continue" button not clicked | Button label not in click list | Add `"Save and continue"` as first option before `"Continue"` / `"Next"` / `"Submit"` |
| Height input filled with phone number | `type="tel"` on height field matched phone logic | Match by `name` attribute (`height.feet`, `height.inches`) not `type`. Fill height/weight before phone |
| Multi-select checkboxes all stay unchecked despite JS clicks | Custom `<label>+<div>` fake-checkboxes — no `<input>`, no ARIA roles, invisible to snapshot and all JS click approaches | `$B handoff` — only the real browser mouse click updates React state |
| "Get Started" CTA leads to another sales page, not the quiz | Two-level funnel: landing → sales page → quiz | Inspect CTA hrefs (`app.*` or `/q/`) on the second page to find the real quiz URL; capture sales page as `02_landing_sales_page.png` |
| Funnel hits a login or create-account wall | Auth gate | `$B handoff "Please log in, then click Resume"` — never stop, always push through to point of purchase |
| State `<select>` value not set even with native setter | Option values are lowercase full names, not abbreviations | Inspect values first: `[...sel.options].slice(0,5).map(o=>({text:o.text,value:o.value}))`. Use `'illinois'` not `'IL'` |
| Payment card fields missing despite slow scroll | Body is viewport-locked; content is in an inner scrollable `<div>` | `find_scrollable.js` to detect inner container, scroll it, then `viewport 390x{container.scrollHeight}` + `screenshot --viewport` |
