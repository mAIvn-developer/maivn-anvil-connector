# pyright: basic
"""Studio-aligned component styles that a host app can fully restyle.

Every colour, border, radius and font resolves in three steps: the host's own
``--maivn-*`` variable if it sets one, then the mAIvn design token when the
shared token sheet is loaded, then a light fallback. A host white-labels the
components by setting ``--maivn-*`` variables on ``:root`` (or on any element
around a component); it never needs to override a selector here.
"""

# The public variables, with what each one paints. The guide renders this list.
WHITE_LABEL_VARIABLES = [
    ("--maivn-font", "Text font for every component."),
    ("--maivn-font-size", "Base text size. Default 15px."),
    ("--maivn-font-mono", "Font for inline code, labels and the structured tree."),
    ("--maivn-color-surface", "Panel background."),
    ("--maivn-color-raised", "Message field, cards and prompts."),
    ("--maivn-color-sunk", "The person's own message, table heads and wells."),
    ("--maivn-color-text", "Main text."),
    ("--maivn-color-muted", "Secondary text and hints."),
    ("--maivn-color-faint", "Small labels."),
    ("--maivn-color-border", "Every border and divider."),
    ("--maivn-color-accent", "Send button and primary actions."),
    ("--maivn-color-on-accent", "Text and icons on the accent color."),
    ("--maivn-color-link", "Links, focus rings and timeline dots."),
    ("--maivn-color-warning", "Approval prompts waiting for an answer."),
    ("--maivn-color-error", "Failed messages and validation text."),
    ("--maivn-color-success", "Boolean values in a structured answer."),
    ("--maivn-border-width", "Border thickness. Default 1px."),
    ("--maivn-radius", "Corner radius of the panel and message field. Default 14px."),
    ("--maivn-radius-control", "Corner radius of cards, options and chips. Default 8px."),
    ("--maivn-panel-padding", "Space inside the chat panel. Default 20px."),
    ("--maivn-panel-shadow", "Shadow around the chat panel. Default none."),
    ("--maivn-thread-width", "Widest the conversation column grows. Default 52rem."),
    ("--maivn-code-font", "Font for code blocks. Default Source Code Pro."),
    ("--maivn-code-size", "Code text size. Default 13px."),
    ("--maivn-code-weight", "Code font weight. Default 500."),
    ("--maivn-code-surface", "Code block background."),
    ("--maivn-code-gutter", "Line-number gutter beside the code."),
    ("--maivn-code-client-bar", "Edge bar on client (form) code. Default Anvil blue."),
    ("--maivn-code-server-bar", "Edge bar on Server Module code. Default Anvil orange."),
    ("--maivn-code-text", "Plain code."),
    ("--maivn-code-keyword", "Keywords such as def, import and return."),
    ("--maivn-code-name", "Defined names and method calls."),
    ("--maivn-code-string", "Strings."),
    ("--maivn-code-constant", "Numbers, True, False and None."),
    ("--maivn-code-operator", "The * and ** operators."),
    ("--maivn-code-comment", "Comments."),
]

CHAT_STYLES = """<style>
.maivn-ui {
  --chat-font:var(--maivn-font,Inter,system-ui,sans-serif);
  --chat-mono:var(--maivn-font-mono,var(--font-mono,ui-monospace,"Source Code Pro",
    Consolas,monospace));
  --chat-sheet:var(--maivn-color-surface,var(--sheet-surface,var(--console-2,#f5f7fa)));
  --chat-raised:var(--maivn-color-raised,var(--console,#fff));
  --chat-well:var(--maivn-color-sunk,var(--sheet-sunk,var(--void,#eef2f7)));
  --chat-ink:var(--maivn-color-text,var(--starlight,#17202e));
  --chat-muted:var(--maivn-color-muted,var(--dim,#57647c));
  --chat-faint:var(--maivn-color-faint,var(--dim,#57647c));
  --chat-line:var(--maivn-color-border,var(--hairline,#d7dfea));
  --chat-link:var(--maivn-color-link,var(--signal-text,#0b6f95));
  --chat-action:var(--maivn-color-accent,var(--ignition,#d97e06));
  --chat-on-action:var(--maivn-color-on-accent,var(--on-ignition,#17202e));
  --chat-warning:var(--maivn-color-warning,var(--caution-text,#7a5200));
  --chat-error:var(--maivn-color-error,var(--alert-text,#c03434));
  --chat-success:var(--maivn-color-success,var(--nominal-text,#157640));
  --chat-number:var(--maivn-color-warning,var(--ignition-text,#a35200));
  --chat-border:var(--maivn-border-width,1px);
  --chat-radius:var(--maivn-radius,14px);
  --chat-radius-control:var(--maivn-radius-control,8px);
  color:var(--chat-ink);
  font:var(--maivn-font-size,15px)/1.65 var(--chat-font);
  min-width:0;
}
.maivn-ui *, .maivn-ui *::before {box-sizing:border-box;}
.maivn-ui * {scrollbar-width:thin;scrollbar-color:var(--chat-line) transparent;}
.maivn-ui :focus-visible {outline:2px solid var(--chat-link);outline-offset:3px;}
.maivn-ui a {color:var(--chat-link);text-underline-offset:3px;}
.maivn-ui :is(button,textarea,input):disabled {opacity:.5;cursor:default;}
.maivn-ui textarea {caret-color:var(--chat-ink);}
.maivn-ui textarea::placeholder {color:var(--chat-muted);opacity:1;}

/* Panel */
.anvil-role-maivn-chat, .anvil-role-maivn-run {background:var(--chat-sheet);
  border:var(--chat-border) solid var(--chat-line);border-radius:var(--chat-radius);
  padding:var(--maivn-panel-padding,20px);box-shadow:var(--maivn-panel-shadow,none);
  container-type:inline-size;}

/* Workflow run: a status line, the plan, any question, then the result. */
.maivn-ui .maivn-run-header {display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;}
.maivn-ui .maivn-run-header h3 {flex:1;min-width:0;margin:0;color:var(--chat-ink);
  font-size:16px;font-weight:650;letter-spacing:-.01em;}
.maivn-ui .maivn-run-status {display:inline-flex;align-items:center;gap:6px;padding:3px 10px;
  border-radius:999px;background:color-mix(in srgb,var(--chat-muted) 12%,transparent);
  color:var(--chat-muted);font-size:12px;font-weight:600;font-variant-numeric:tabular-nums;}
.maivn-ui .maivn-run-status::before {content:"";width:7px;height:7px;border-radius:50%;
  background:currentColor;}
.maivn-ui .maivn-run-status[data-status=running] {color:var(--chat-link);
  background:color-mix(in srgb,var(--chat-link) 12%,transparent);}
.maivn-ui .maivn-run-status[data-status=running]::before {animation:maivn-pulse 1.2s
  ease-in-out infinite;}
.maivn-ui .maivn-run-status[data-status=asking] {color:var(--chat-warning);
  background:color-mix(in srgb,var(--chat-warning) 12%,transparent);}
.maivn-ui .maivn-run-status[data-status=done] {color:var(--chat-success);
  background:color-mix(in srgb,var(--chat-success) 12%,transparent);}
.maivn-ui .maivn-run-status:is([data-status=failed],[data-status=stopped]) {
  color:var(--chat-error);background:color-mix(in srgb,var(--chat-error) 10%,transparent);}
.maivn-ui .maivn-run-action {min-height:36px;padding:5px 12px;
  border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);color:var(--chat-ink);
  font:600 12.5px/1.2 var(--chat-font);cursor:pointer;}
.maivn-ui .maivn-run-action:hover {background:var(--chat-well);}
.anvil-role-maivn-run .maivn-transcript {min-height:0;max-height:none;padding:4px 0 0;
  overflow:visible;}
.anvil-role-maivn-run .maivn-empty {display:none;}
.anvil-role-maivn-run .maivn-msg-error .maivn-msg-header {display:none;}

/* Transcript: one centred column, so both sides of the exchange share a measure. */
.maivn-ui .maivn-transcript {min-height:220px;max-height:480px;overflow:auto;
  scrollbar-gutter:stable;padding:10px 8px 16px;overscroll-behavior:contain;
  scroll-padding-block:8px;}
.maivn-ui .maivn-transcript:focus {outline:none;}
.maivn-ui .maivn-transcript:focus-visible {outline:2px solid var(--chat-link);outline-offset:-2px;}
.maivn-ui .maivn-transcript-inner {display:flex;flex-direction:column;gap:24px;
  width:100%;max-width:var(--maivn-thread-width,52rem);margin-inline:auto;}
.maivn-ui .maivn-empty {color:var(--chat-muted);padding:38px 12px;max-width:min(100%,38rem);
  min-width:0;overflow-wrap:anywhere;}
.maivn-ui .maivn-empty strong {display:block;font-size:22px;line-height:1.35;
  font-weight:600;letter-spacing:-.02em;color:var(--chat-ink);margin-bottom:12px;}
.maivn-ui .maivn-empty span {display:block;font-size:14px;line-height:1.7;}

/* Messages */
.maivn-ui .maivn-msg {position:relative;display:grid;grid-template-columns:minmax(0,1fr);
  gap:6px;min-width:0;max-width:100%;
  line-height:1.7;overflow-wrap:anywhere;}
.maivn-ui .maivn-msg-header {display:flex;flex-wrap:wrap;align-items:center;gap:8px;
  min-width:0;color:var(--chat-muted);}
.maivn-ui .maivn-msg-header:empty {display:none;}
.maivn-ui .maivn-msg-role {color:var(--chat-muted);font-size:12px;font-weight:600;line-height:1.4;}
.maivn-ui .maivn-msg-status {display:inline-flex;align-items:center;gap:6px;
  color:var(--chat-link);font-family:var(--chat-mono);font-size:10px;font-weight:600;
  letter-spacing:.08em;line-height:1.2;text-transform:uppercase;}
.maivn-ui .maivn-msg-status::before {content:"";width:6px;height:6px;border-radius:50%;
  background:currentColor;}
.maivn-ui .maivn-msg-status[data-tone=failed] {color:var(--chat-error);}
.maivn-ui .maivn-msg-body {min-width:0;}
.maivn-ui .maivn-msg-user {justify-items:end;}
.maivn-ui .maivn-msg-user .maivn-msg-header {justify-content:flex-end;}
.maivn-ui .maivn-msg-user .maivn-msg-body {width:fit-content;max-width:calc(100% - 3rem);
  padding:10px 16px;border-radius:var(--chat-radius) var(--chat-radius) 4px var(--chat-radius);
  background:var(--chat-well);}
.maivn-ui .maivn-user-text {white-space:pre-wrap;}
/* A failed run says what happened and what to do next, with a way to try again. */
.maivn-ui .maivn-msg-error .maivn-msg-body {padding:12px 16px;
  border-radius:var(--chat-radius-control);
  border:var(--chat-border) solid color-mix(in srgb,var(--chat-error) 35%,var(--chat-line));
  background:color-mix(in srgb,var(--chat-error) 5%,var(--chat-raised));}
.maivn-ui .maivn-error-text {margin:0;color:var(--chat-error);font-weight:600;}
.maivn-ui .maivn-error-next {margin:4px 0 0;color:var(--chat-ink);font-size:14px;}
.maivn-ui .maivn-error-retry {display:inline-flex;align-items:center;gap:6px;margin-top:10px;
  padding:6px 12px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);color:var(--chat-ink);
  font:600 13px/1.2 var(--chat-font);cursor:pointer;}
.maivn-ui .maivn-error-retry:hover {border-color:color-mix(in srgb,var(--chat-muted) 58%,
  var(--chat-line));}
/* Attachments on your message, and files a reply returned. */
.maivn-ui .maivn-msg .maivn-message-files {display:flex;flex-wrap:wrap;gap:6px;list-style:none;
  padding:0;margin:8px 0 0;font-size:12px;}
.maivn-ui .maivn-msg .maivn-message-files li {margin:0;}
.maivn-ui .maivn-attachment {display:flex;align-items:center;gap:8px;max-width:16rem;
  padding:4px 10px 4px 4px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);}
.maivn-ui .maivn-attachment img {width:36px;height:36px;object-fit:cover;border-radius:6px;}
.maivn-ui :is(.maivn-attachment,.maivn-returned-file) .maivn-file-icon {display:inline-grid;
  place-items:center;flex:none;width:32px;height:32px;border-radius:6px;
  background:var(--chat-well);color:var(--chat-muted);}
.maivn-ui .maivn-file-name {min-width:0;overflow:hidden;color:var(--chat-ink);font-weight:600;
  text-overflow:ellipsis;white-space:nowrap;}
.maivn-ui .maivn-file-size {flex:none;color:var(--chat-muted);font-size:11.5px;}
.maivn-ui .maivn-returned-files {margin-top:14px;}
.maivn-ui .maivn-returned-files h4 {margin:0 0 6px;color:var(--chat-muted);font-size:11px;
  font-weight:600;letter-spacing:.08em;text-transform:uppercase;}
.maivn-ui .maivn-returned-files ul {display:grid;gap:6px;margin:0;padding:0;list-style:none;}
.maivn-ui .maivn-returned-file {display:flex;align-items:center;gap:10px;margin:0;
  padding:8px 8px 8px 10px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);}
.maivn-ui .maivn-file-text {display:grid;flex:1;min-width:0;font-size:13px;line-height:1.35;}
.maivn-ui .maivn-file-download {display:inline-flex;align-items:center;gap:6px;padding:6px 10px;
  border:var(--chat-border) solid var(--chat-line);border-radius:6px;background:transparent;
  color:var(--chat-ink);font:600 12px/1 var(--chat-font);cursor:pointer;}
.maivn-ui .maivn-file-download:hover {background:var(--chat-well);}
/* What a run took: one quiet line that opens into the full breakdown. */
.maivn-ui .maivn-run-details {margin-top:12px;color:var(--chat-muted);font-size:12px;}
.maivn-ui .maivn-run-details summary {display:inline-flex;align-items:center;gap:6px;
  min-height:28px;cursor:pointer;
  font-variant-numeric:tabular-nums;list-style:none;}
.maivn-ui .maivn-run-details summary::before {content:"";width:6px;height:6px;flex:none;
  border-right:1.5px solid;border-bottom:1.5px solid;transform:rotate(-45deg);}
.maivn-ui .maivn-run-details[open] summary::before {transform:rotate(45deg);}
.maivn-ui .maivn-run-details summary::-webkit-details-marker {display:none;}
.maivn-ui .maivn-run-details summary:hover {color:var(--chat-ink);}
.maivn-ui .maivn-run-details dl {display:flex;flex-wrap:wrap;gap:4px 18px;margin:8px 0 0;}
.maivn-ui .maivn-run-details dl div {display:flex;gap:6px;}
.maivn-ui .maivn-run-details dt {color:var(--chat-faint);}
.maivn-ui .maivn-run-details dd {margin:0;color:var(--chat-ink);font-variant-numeric:tabular-nums;}
.maivn-ui .maivn-msg-private {display:inline-flex;align-items:center;gap:5px;padding:2px 8px;
  border-radius:999px;background:color-mix(in srgb,var(--chat-success) 12%,transparent);
  color:var(--chat-success);font-size:11px;font-weight:600;}
.maivn-ui .maivn-processing-time {color:var(--chat-faint);font-variant-numeric:tabular-nums;
  font-size:12px;}

.maivn-ui .maivn-message-actions {display:flex;flex-wrap:wrap;align-items:center;gap:3px;
  max-width:100%;min-width:0;}
.maivn-ui .maivn-msg-user .maivn-message-actions {justify-content:flex-end;margin-inline-end:4px;}
.maivn-ui :is(.maivn-message-copy,.maivn-structured-toggle,.maivn-rich-toggle) {display:inline-flex;
  align-items:center;justify-content:center;min-width:30px;min-height:30px;padding:5px 7px;border:0;
  border-radius:6px;background:transparent;color:var(--chat-muted);
  font:500 12px/1 var(--chat-font);cursor:pointer;}
.maivn-ui .maivn-message-actions button:is(:hover,:focus-visible,[aria-pressed=true]) {
  background:color-mix(in srgb,var(--chat-ink) 8%,transparent);color:var(--chat-ink);}
.maivn-ui .maivn-message-actions button:focus-visible {outline-offset:-2px;}
.maivn-ui .maivn-copy-note {color:var(--chat-muted);font-size:12px;overflow-wrap:anywhere;}
.maivn-ui .maivn-copy-note:empty {position:absolute;}
.maivn-ui .maivn-message-copy.maivn-copied {color:var(--chat-success);}
.maivn-ui .maivn-message-source:not([hidden]) {display:block;white-space:pre-wrap;
  overflow-wrap:anywhere;font:400 .9em/1.65 var(--chat-mono);color:var(--chat-ink);}
@media (hover:hover) and (pointer:fine) {
  .maivn-ui .maivn-msg-assistant .maivn-message-actions {opacity:0;pointer-events:none;
    transition:opacity var(--t-fast,.12s) ease;}
  .maivn-ui .maivn-msg-assistant:is(:hover,:focus-within) .maivn-message-actions,
  .maivn-ui .maivn-message-actions:has(.maivn-copy-note:not(:empty),[aria-pressed=true]) {
    opacity:1;pointer-events:auto;}
  .maivn-ui .maivn-msg-assistant:focus-within .maivn-message-actions {transition:none;}
}
@media (hover:none), (pointer:coarse), (max-width:600px) {
  .maivn-ui .maivn-message-actions button,.maivn-ui .maivn-run-details summary {
    min-width:var(--target-touch,44px);min-height:var(--target-touch,44px);}
}

/* Written replies */
.maivn-ui .maivn-msg h1 {font-size:22px;}
.maivn-ui .maivn-msg h2 {font-size:20px;}
.maivn-ui .maivn-msg h3 {font-size:17px;}
.maivn-ui .maivn-msg :is(h1,h2,h3,h4,h5,h6) {line-height:1.4;color:var(--chat-ink);
  font-family:inherit;letter-spacing:-.015em;margin:24px 0 10px;font-weight:650;}
.maivn-ui .maivn-msg :is(h1,h2,h3,h4,h5,h6):first-child {margin-top:0;}
.maivn-ui .maivn-msg p {margin:0 0 14px;color:inherit;}
.maivn-ui .maivn-msg p:last-child {margin-bottom:0;}
.maivn-ui .maivn-msg li {margin:7px 0;padding-left:3px;}
.maivn-ui .maivn-msg :is(ul,ol) {padding-left:24px;margin:14px 0;}
.maivn-ui .maivn-msg li::marker {color:var(--chat-muted);}
.maivn-ui .maivn-msg blockquote {margin:18px 0;padding:10px 16px;border:0;
  border-left:var(--chat-border) solid var(--chat-link);background:var(--chat-well);
  color:var(--chat-muted);font-size:inherit;}
.maivn-ui .maivn-msg hr {border:0;border-top:var(--chat-border) solid var(--chat-line);
  margin:24px 0;}
.maivn-ui .maivn-table-wrap {max-width:100%;overflow:auto;margin:18px 0;}
.maivn-ui .maivn-table {border-collapse:collapse;font-size:14px;width:100%;}
.maivn-ui .maivn-table :is(th,td) {text-align:left;padding:10px 12px;
  border-bottom:var(--chat-border) solid var(--chat-line);}
.maivn-ui .maivn-table th {background:var(--chat-well);font-weight:600;}
.maivn-ui .maivn-msg :not(pre) > code {font:.88em/1.65 var(--chat-mono);background:var(--chat-well);
  color:var(--chat-ink);padding:2px 5px;border-radius:4px;}

/* Code blocks read like the Anvil editor: a dark editor surface, a line-number
   gutter, and the editor's bar on the left edge, blue for client (form) code and
   orange for Server Module code. Every colour is its own variable, and the rules
   need no component around them, so the guide and examples share them. */
.maivn-code-block {
  --code-font:var(--maivn-code-font,"Source Code Pro",ui-monospace,SFMono-Regular,Menlo,
    Consolas,monospace);
  --code-surface:var(--maivn-code-surface,#1e1f21);
  --code-gutter:var(--maivn-code-gutter,#2b2c2f);
  --code-ink:var(--maivn-code-text,#f2f2f2);
  --code-chrome:color-mix(in srgb,var(--code-ink) 58%,var(--code-surface));
  --code-rule:color-mix(in srgb,var(--code-ink) 12%,var(--code-surface));
  --code-bar:var(--code-rule);
  position:relative;margin:18px 0;overflow:hidden;
  border:1px solid var(--code-rule);border-left:4px solid var(--code-bar);
  border-radius:var(--maivn-radius-control,8px);
  background:var(--code-surface);color:var(--code-ink);text-align:left;}
.maivn-code-block[data-side=client] {--code-bar:var(--maivn-code-client-bar,#29a3dd);}
.maivn-code-block[data-side=server] {--code-bar:var(--maivn-code-server-bar,#f39a2e);}
.maivn-code-toolbar {display:flex;align-items:center;justify-content:space-between;
  min-height:34px;padding:0 4px 0 12px;border-bottom:1px solid var(--code-rule);}
.maivn-code-language {display:inline-flex;align-items:center;gap:7px;padding:0;
  color:var(--code-chrome);font:500 11px/1 var(--code-font);}
.maivn-code-block[data-side] .maivn-code-language {color:var(--code-ink);}
.maivn-code-block[data-side] .maivn-code-language::before {content:"";width:8px;height:8px;
  border-radius:2px;background:var(--code-bar);}
.maivn-copy-code {float:none;margin:0 0 0 auto;min-height:26px;padding:5px 9px;border:0;
  border-radius:5px;background:transparent;color:var(--code-chrome);
  font:500 11px/1 var(--code-font);cursor:pointer;}
.maivn-copy-code:is(:hover,:focus-visible) {background:var(--code-rule);color:var(--code-ink);}
.maivn-code-block .maivn-copy-code:focus-visible {
  outline:2px solid var(--code-ink);outline-offset:-2px;}
.maivn-code-body {display:flex;min-width:0;}
.maivn-code-block pre {margin:0;border:0;border-radius:0;max-width:none;white-space:pre;
  word-break:normal;overflow-wrap:normal;
  font:var(--maivn-code-weight,500) var(--maivn-code-size,13px)/1.65 var(--code-font);}
.maivn-code-block pre.maivn-code-gutter {flex:none;padding:12px 10px 12px 12px;
  background:var(--code-gutter);color:var(--code-chrome);text-align:right;
  user-select:none;-webkit-user-select:none;}
.maivn-code-block pre.maivn-code {flex:1 1 auto;min-width:0;overflow:auto;padding:12px 16px;
  background:transparent;color:inherit;scrollbar-width:thin;
  scrollbar-color:var(--code-rule) transparent;}
.maivn-code-block pre code {display:block;padding:0;border:0;border-radius:0;
  background:transparent;color:inherit;font:inherit;white-space:inherit;overflow-wrap:inherit;}
.maivn-tok-keyword {color:var(--maivn-code-keyword,#5eb1f7);}
.maivn-tok-name {color:var(--maivn-code-name,#f29583);}
.maivn-tok-string {color:var(--maivn-code-string,#b39ddb);}
.maivn-tok-constant, .maivn-tok-number {color:var(--maivn-code-constant,#ff6ba6);}
.maivn-tok-operator {color:var(--maivn-code-operator,#6aa5ee);}
.maivn-tok-comment {color:var(--maivn-code-comment,#9a94b0);}

/* Structured answers: Studio's card and tree. */
.maivn-ui .maivn-structured {width:100%;margin:16px 0 0;overflow:hidden;
  border:var(--chat-border) solid color-mix(in srgb,var(--chat-muted) 28%,var(--chat-line));
  border-radius:var(--chat-radius-control);background:var(--chat-raised);}
.maivn-ui .maivn-msg-body > .maivn-structured:first-child {margin-top:0;}
.maivn-ui .maivn-structured-header {display:flex;flex-wrap:wrap;align-items:baseline;
  gap:4px 12px;min-width:0;padding:8px 16px;
  border-bottom:var(--chat-border) solid color-mix(in srgb,var(--chat-muted) 20%,transparent);}
.maivn-ui .maivn-structured-header h3 {margin:0;color:var(--chat-ink);font-size:14px;
  font-weight:600;line-height:1.3;letter-spacing:0;}
.maivn-ui .maivn-structured-shape {color:var(--chat-muted);font-size:12px;}
.maivn-ui .maivn-structured[data-view=tree] .maivn-structured-raw,
.maivn-ui .maivn-structured[data-view=raw] .maivn-tree {display:none;}
.maivn-ui .maivn-msg pre.maivn-structured-raw {margin:0;max-width:100%;overflow:auto;border:0;
  border-radius:0;background:transparent;white-space:pre;word-break:normal;
  overflow-wrap:normal;color:var(--chat-ink);
  padding:10px 16px 14px;}
.maivn-ui .maivn-msg pre.maivn-structured-raw code {font:400 11px/1.6 var(--chat-mono);}
.maivn-ui .maivn-tree {min-width:0;padding:8px 12px 12px;color:var(--chat-ink);
  font:400 11px/1.4 var(--chat-mono);overflow-wrap:anywhere;}
.maivn-ui .maivn-tree, .maivn-ui .maivn-tree-guide {display:grid;gap:1px;}
.maivn-ui .maivn-tree-guide {margin-left:7px;padding-left:12px;
  border-left:var(--chat-border) solid color-mix(in srgb,var(--chat-link) 18%,
  var(--chat-line));}
.maivn-ui :is(.maivn-tree-row,.maivn-tree-summary) {display:grid;align-items:center;gap:4px;
  min-height:26px;padding:4px;border-radius:4px;}
.maivn-ui .maivn-tree-row {grid-template-columns:13px minmax(0,max-content) 18px auto
  minmax(0,1fr);}
.maivn-ui .maivn-tree-row:has(> .maivn-tree-value:only-child) {grid-template-columns:1fr;}
.maivn-ui .maivn-tree-summary {grid-template-columns:13px minmax(0,max-content) 18px auto
  minmax(0,1fr) max-content;list-style:none;cursor:pointer;}
.maivn-ui .maivn-tree-summary::-webkit-details-marker {display:none;}
.maivn-ui :is(.maivn-tree-row,.maivn-tree-summary):hover {
  background:color-mix(in srgb,var(--chat-well) 72%,transparent);}
.maivn-ui .maivn-tree-chevron {display:inline-grid;place-items:center;color:var(--chat-muted);
  transition:transform .12s ease;}
.maivn-ui .maivn-tree-branch[open] > .maivn-tree-summary .maivn-tree-chevron {
  transform:rotate(90deg);}
.maivn-ui .maivn-tree-branch[open] > .maivn-tree-summary .maivn-tree-preview {display:none;}
.maivn-ui .maivn-tree-key {min-width:0;color:var(--chat-ink);font-weight:650;}
.maivn-ui :is(.maivn-tree-punctuation,.maivn-tree-preview,.maivn-tree-empty) {
  color:var(--chat-muted);}
.maivn-ui .maivn-tree-empty {display:block;padding:8px;font-style:italic;}
.maivn-ui .maivn-tree-collection {color:var(--chat-link);font-weight:650;}
.maivn-ui .maivn-tree-icon {display:inline-grid;place-items:center;width:18px;height:18px;
  color:var(--chat-muted);}
.maivn-ui .maivn-tree-icon:is([data-value-icon=string],[data-value-icon=object],
  [data-value-icon=array]) {color:var(--chat-link);}
.maivn-ui .maivn-tree-icon[data-value-icon=number] {color:var(--chat-number);}
.maivn-ui .maivn-tree-icon[data-value-icon=boolean] {color:var(--chat-success);}
.maivn-ui .maivn-tree-value {min-width:0;}
.maivn-ui .maivn-tree-value[data-value-type=string] {color:var(--chat-link);}
.maivn-ui .maivn-tree-value[data-value-type=number] {color:var(--chat-number);
  font-variant-numeric:tabular-nums;}
.maivn-ui .maivn-tree-value[data-value-type=boolean] {color:var(--chat-success);}
.maivn-ui .maivn-tree-value[data-value-type=null] {color:var(--chat-muted);font-style:italic;}

.maivn-ui .maivn-answer-record {display:grid;gap:4px;padding:12px 16px;
  background:var(--chat-raised);border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);font-size:13px;}
.maivn-ui .maivn-answer-record span {color:var(--chat-muted);}

/* Activity: a quiet pill that names what the agent is doing, opening into a timeline card. */
.maivn-ui .maivn-feed {margin:10px 0;color:var(--chat-muted);}
.maivn-ui .maivn-feed-header {display:inline-flex;align-items:center;gap:7px;max-width:100%;
  min-height:36px;padding:5px 12px 5px 9px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);color:var(--chat-muted);cursor:pointer;
  font:500 12.5px/1.2 var(--chat-font);text-align:left;}
.maivn-ui .maivn-feed-header:hover {color:var(--chat-ink);
  border-color:color-mix(in srgb,var(--chat-muted) 50%,var(--chat-line));}
.maivn-ui .maivn-feed-header:focus-visible {outline-offset:-2px;}
.maivn-ui .maivn-feed-header svg {flex:none;color:var(--chat-link);transition:transform .15s ease;}
.maivn-ui .maivn-feed-header[aria-expanded=true] svg {transform:rotate(90deg);}
.maivn-ui .maivn-feed-title {color:var(--chat-ink);font-weight:600;}
.maivn-ui .maivn-feed-count {padding:0 7px;border-radius:999px;background:var(--chat-well);
  color:var(--chat-muted);font-size:11px;font-weight:600;line-height:18px;
  font-variant-numeric:tabular-nums;}
.maivn-ui .maivn-feed-now {min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.maivn-ui .maivn-feed-list {list-style:none;margin:8px 0 0;padding:6px 14px 4px 12px;
  max-height:260px;overflow:auto;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);font-size:13px;}
.maivn-ui .maivn-feed-item {position:relative;margin-left:5px;padding:7px 0 9px 18px;
  border-left:var(--chat-border) solid var(--chat-line);}
.maivn-ui .maivn-feed-item:first-child {padding-top:6px;}
.maivn-ui .maivn-feed-item:last-child {border-left-color:transparent;}
.maivn-ui .maivn-feed-item::before {content:"";position:absolute;left:-4px;top:13px;
  width:7px;height:7px;border-radius:50%;background:var(--chat-link);
  outline:3px solid var(--chat-raised);}
.maivn-ui .maivn-feed-item-head {display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.maivn-ui .maivn-feed-kind {color:var(--chat-ink);font-weight:600;}
.maivn-ui .maivn-feed-meta,.maivn-ui .maivn-feed-limit {color:var(--chat-muted);font-size:11px;}
.maivn-ui .maivn-feed-detail {display:block;margin-top:2px;color:var(--chat-muted);
  font-size:12.5px;overflow-wrap:anywhere;}
.maivn-ui .maivn-feed-status {padding:1px 7px;border-radius:999px;font-size:11px;
  font-weight:600;background:color-mix(in srgb,var(--chat-muted) 13%,transparent);
  color:var(--chat-muted);}
.maivn-ui .maivn-feed-status:is([data-status=running],[data-status=in_progress]) {
  background:color-mix(in srgb,var(--chat-link) 14%,transparent);color:var(--chat-link);}
.maivn-ui .maivn-feed-status[data-status=completed] {
  background:color-mix(in srgb,var(--chat-success) 14%,transparent);color:var(--chat-success);}
.maivn-ui .maivn-feed-status:is([data-status=failed],[data-status=error]) {
  background:color-mix(in srgb,var(--chat-error) 14%,transparent);color:var(--chat-error);}
.maivn-ui .maivn-feed-item[data-status=running]::before {animation:maivn-pulse 1.2s ease-in-out
  infinite;}
/* Inline activity uses the containing thread's width, including in a narrow host app. */
.maivn-ui .maivn-run-evidence {margin-top:10px;min-width:0;}
.maivn-ui .maivn-evidence-switch {display:inline-flex;gap:2px;padding:3px;
  border-radius:var(--chat-radius-control);background:var(--chat-well);}
.maivn-ui .maivn-evidence-switch label {position:relative;display:grid;place-items:center;
  font:500 13px/1.3 var(--chat-font);min-height:30px;padding:4px 14px;margin:0;cursor:pointer;
  border-radius:calc(var(--chat-radius-control) - 2px);}
.maivn-ui .maivn-evidence-switch input {position:absolute;inset:0;opacity:0;margin:0;
  width:100%;height:100%;cursor:pointer;}
.maivn-ui .maivn-evidence-switch label:has(:checked) {background:var(--chat-raised);
  color:var(--chat-ink);box-shadow:0 0 0 1px var(--chat-line);}
.maivn-ui .maivn-evidence-switch label:has(:focus-visible) {outline:2px solid var(--chat-link);
  outline-offset:1px;}
.maivn-ui .maivn-run-evidence .maivn-scope-list {list-style:none;margin:8px 0 0;padding:0;}
.maivn-ui .maivn-run-evidence .maivn-scope-list li {display:grid;gap:2px;margin:0;
  border-top:1px solid var(--chat-line);padding:8px 0;}
.maivn-ui .maivn-scope-list strong {color:var(--chat-ink);}
.maivn-ui .maivn-run-evidence .maivn-feed-list {margin:8px 0 0;padding:8px 14px;}
.maivn-ui .maivn-run-evidence .maivn-feed-item {margin:0;padding:6px 0 6px 14px;}
.maivn-ui .maivn-run-evidence:has([value=scope]:checked) .maivn-feed-list,
.maivn-ui .maivn-run-evidence:has([value=trace]:checked) .maivn-scope-list {display:none;}
/* The agent's plan: a checklist that updates as steps finish. */
.maivn-ui .maivn-tasks {margin:12px 0 4px;padding:10px 14px;
  border:var(--chat-border) solid var(--chat-line);border-radius:var(--chat-radius-control);
  background:var(--chat-raised);color:var(--chat-ink);}
.maivn-ui .maivn-tasks-head {display:flex;justify-content:space-between;gap:12px;
  margin-bottom:6px;font-size:12px;font-weight:600;}
.maivn-ui .maivn-tasks-head span:last-child {color:var(--chat-muted);font-weight:500;}
.maivn-ui .maivn-tasks ol {list-style:none;margin:0;padding:0;display:grid;gap:4px;
  font-size:13px;}
.maivn-ui .maivn-tasks li {display:flex;align-items:center;gap:9px;}
.maivn-ui .maivn-task-mark {flex:none;width:14px;height:14px;border-radius:50%;
  border:1.5px solid var(--chat-line);}
.maivn-ui .maivn-tasks li[data-status=in_progress] .maivn-task-mark {
  border-color:var(--chat-link);border-top-color:transparent;animation:maivn-spin 1s linear
  infinite;}
.maivn-ui .maivn-tasks li[data-status=completed] {color:var(--chat-muted);}
.maivn-ui .maivn-tasks li[data-status=completed] .maivn-task-mark {border-color:var(--chat-success);
  background:var(--chat-success);box-shadow:inset 0 0 0 2px var(--chat-raised);}
.maivn-ui .maivn-tasks li:is([data-status=failed],[data-status=cancelled]) .maivn-task-mark {
  border-color:var(--chat-error);}
@keyframes maivn-spin {to {transform:rotate(360deg);}}

/* Activity docked on the message box: a slightly narrower strip attached to the field's
   top edge. Its header sits on the box; the plan and timeline open upward inside it. */
.maivn-ui .maivn-composer-dock .maivn-feed {position:relative;z-index:1;display:flex;
  flex-direction:column;margin:0 14px -7px;overflow:hidden;
  border:var(--chat-border) solid var(--chat-line);border-bottom:0;
  border-radius:10px 10px 0 0;background:var(--chat-well);}
.maivn-ui .maivn-composer-dock .maivn-tasks {order:0;margin:0;border:0;border-radius:0;
  border-bottom:var(--chat-border) solid var(--chat-line);background:transparent;}
.maivn-ui .maivn-composer-dock .maivn-feed-list {order:1;margin:0;max-height:220px;border:0;
  border-radius:0;border-bottom:var(--chat-border) solid var(--chat-line);
  background:transparent;}
.maivn-ui .maivn-composer-dock .maivn-feed-item::before {outline-color:var(--chat-well);}
.maivn-ui .maivn-composer-dock .maivn-feed-header {order:2;display:flex;width:100%;
  min-height:36px;padding:6px 12px 8px;border:0;border-radius:0;background:transparent;}
.maivn-ui .maivn-composer-dock .maivn-feed-header:hover {background:color-mix(in srgb,
  var(--chat-ink) 4%,transparent);}
.maivn-ui .maivn-composer-dock .maivn-feed-count {background:var(--chat-raised);}

/* Composer: the field is the composer, with the send control inside it. */
.maivn-ui .maivn-composer {--send-size:2rem;--send-inset:.375rem;
  display:grid;grid-template-columns:minmax(0,1fr);gap:6px;
  width:100%;max-width:64rem;margin-inline:auto;}
.maivn-ui .maivn-composer-field {position:relative;background:var(--chat-raised);
  border:var(--chat-border) solid var(--chat-line);border-radius:var(--chat-radius);
  padding:var(--send-inset) calc(var(--send-size) + var(--send-inset) + .75rem)
    var(--send-inset) .75rem;transition:border-color .15s ease;}
.maivn-ui .maivn-composer-field:focus-within {
  border-color:var(--chat-link);}
/* Anvil can clip outside the component. Paint the full ring inside the rounded field. */
.maivn-ui .maivn-composer-field:has(textarea:focus-visible) {
  outline:2px solid var(--chat-link);outline-offset:-2px;}
.maivn-ui .maivn-composer-grow {display:block;min-width:0;margin:0;font-weight:400;}
.maivn-ui .maivn-input-label {position:absolute;width:1px;height:1px;overflow:hidden;
  clip-path:inset(50%);white-space:nowrap;}
.maivn-ui .maivn-composer-grow textarea {display:block;width:100%;min-height:var(--send-size);
  max-height:180px;max-height:min(12rem,34dvh);resize:none;box-shadow:none;background:transparent;
  color:var(--chat-ink);border:0;border-radius:0;margin:0;overflow-y:auto;field-sizing:content;
  padding:max(0px,calc((var(--send-size) - 1.5em)/2)) 0;font:400 1em/1.5 var(--chat-font);}
.maivn-ui .maivn-composer-grow textarea:is(:focus,:focus-visible) {outline:none;border:0;
  box-shadow:none;}
.maivn-ui .maivn-composer-send-slot {position:absolute;right:var(--send-inset);
  bottom:var(--send-inset);line-height:0;}
.maivn-ui :is(.anvil-role-maivn-composer-send,.anvil-role-maivn-composer-stop) {margin:0;
  padding:0;}
.maivn-ui :is(.anvil-role-maivn-composer-send,.anvil-role-maivn-composer-stop) button {
  display:inline-flex;align-items:center;justify-content:center;width:var(--send-size);
  height:var(--send-size);min-width:var(--send-size);
  min-height:0;padding:0;border:0;border-radius:var(--chat-radius-control);box-shadow:none;text-shadow:none;
  background:var(--chat-action);color:var(--chat-on-action);font-size:14px;line-height:1;
  transition:background-color .15s ease,color .15s ease;}
.maivn-ui :is(.anvil-role-maivn-composer-send,.anvil-role-maivn-composer-stop)
  :is(.button-text,.anvil-component-icon.right) {display:none;}
.maivn-ui :is(.anvil-role-maivn-composer-send,.anvil-role-maivn-composer-stop)
  .anvil-component-icon {margin:0;padding:0;}
.maivn-ui .anvil-role-maivn-composer-send button:hover:not(:disabled) {
  background:color-mix(in srgb,var(--chat-action) 86%,#fff);}
.maivn-ui .anvil-role-maivn-composer-send button:disabled {background:var(--chat-well);
  color:var(--chat-muted);opacity:1;}
.maivn-ui .anvil-role-maivn-composer-stop button {background:var(--chat-ink);
  color:var(--chat-raised);font-size:11px;}
/* Question mode: the same field, changed shape, while the agent waits on an answer. */
.maivn-ui .maivn-composer:is([data-mode=text],[data-mode=choice]) .maivn-composer-field {
  border-color:var(--chat-warning);
  background:color-mix(in srgb,var(--chat-warning) 7%,var(--chat-well));}
.maivn-ui .maivn-composer[data-mode=choice] .maivn-composer-field {padding:12px 16px 56px;}
.maivn-ui .maivn-composer[data-mode=choice] .maivn-composer-grow {display:none;}
.maivn-ui .maivn-composer[data-mode=text] .maivn-composer-field {
  padding:12px .75rem var(--send-inset);}
.maivn-ui .maivn-composer[data-mode=text] .maivn-composer-grow {
  margin-inline-end:calc(var(--send-size) + var(--send-inset));}
.maivn-ui .maivn-question {display:grid;grid-template-columns:minmax(0,1fr);
  gap:8px;margin-bottom:6px;overflow-wrap:anywhere;}
.maivn-ui .maivn-question-head {display:flex;align-items:center;justify-content:space-between;
  flex-wrap:wrap;gap:6px 12px;}
.maivn-ui .maivn-question-label {color:var(--chat-warning);font-size:13px;font-weight:600;}
.maivn-ui .maivn-question-stop {border:0;border-radius:6px;background:transparent;
  color:var(--chat-muted);padding:4px 8px;font:500 12px/1.2 var(--chat-font);cursor:pointer;}
.maivn-ui .maivn-question-stop:is(:hover,:focus-visible) {
  background:color-mix(in srgb,var(--chat-ink) 8%,transparent);color:var(--chat-ink);}
.maivn-ui .maivn-question-text {margin:0;color:var(--chat-ink);font-size:15px;font-weight:600;
  line-height:1.45;overflow-wrap:anywhere;}
.maivn-ui .maivn-question-options {display:grid;grid-template-columns:minmax(0,1fr);gap:6px;}
.maivn-ui .maivn-question-option {display:flex;align-items:center;gap:10px;width:100%;
  min-height:40px;padding:8px 12px;text-align:left;cursor:pointer;
  border:var(--chat-border) solid var(--chat-line);border-radius:var(--chat-radius-control);
  background:var(--chat-raised);color:var(--chat-ink);font:500 14px/1.4 var(--chat-font);}
.maivn-ui .maivn-question-option:hover:not(:disabled) {
  border-color:color-mix(in srgb,var(--chat-muted) 58%,var(--chat-line));}
.maivn-ui .maivn-question-option[aria-checked=true] {border-color:var(--chat-warning);
  background:color-mix(in srgb,var(--chat-action) 10%,var(--chat-raised));}
.maivn-ui :is(.maivn-question-option,.maivn-question-other) kbd {display:inline-grid;
  place-items:center;flex:none;
  min-width:20px;height:20px;padding:0 4px;border:var(--chat-border) solid var(--chat-line);
  border-radius:4px;background:var(--chat-sheet);color:var(--chat-muted);box-shadow:none;
  font:600 11px/1 var(--chat-mono);}
.maivn-ui .maivn-question-error {margin:0;color:var(--chat-error);font-size:13px;}
.maivn-ui .maivn-question-head .maivn-question-label {margin-right:auto;}
.maivn-ui .maivn-question-badge {padding:2px 8px;border-radius:999px;
  background:color-mix(in srgb,var(--chat-muted) 13%,transparent);color:var(--chat-muted);
  font-size:11px;font-weight:700;white-space:nowrap;}
.maivn-ui .maivn-question-explanation {margin:-4px 0 0;color:var(--chat-muted);font-size:13px;
  line-height:1.5;}
.maivn-ui .maivn-question-option-text {display:grid;gap:1px;min-width:0;}
.maivn-ui .maivn-question-option-detail {color:var(--chat-muted);font-size:12.5px;
  font-weight:400;line-height:1.4;}
.maivn-ui .maivn-question-option[role=checkbox][aria-checked=true] kbd {
  border-color:var(--chat-warning);background:var(--chat-warning);color:var(--chat-raised);}
.maivn-ui .maivn-question-other {display:flex;align-items:center;gap:10px;min-height:40px;
  padding:4px 4px 4px 12px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-raised);margin:0;
  font-weight:400;}
.maivn-ui .maivn-question-other[data-selected=true] {border-color:var(--chat-warning);}
.maivn-ui .maivn-question-input {width:100%;min-height:34px;padding:6px 10px;
  border:var(--chat-border) solid var(--chat-line);border-radius:6px;
  background:var(--chat-raised);color:var(--chat-ink);font:400 14px/1.4 var(--chat-font);
  box-shadow:none;}
.maivn-ui .maivn-question-other .maivn-question-input {border-color:transparent;
  background:transparent;padding-left:0;}
.maivn-ui .maivn-question-input:focus {outline:2px solid var(--chat-link);outline-offset:1px;}
.maivn-ui .maivn-question-form {display:grid;
  grid-template-columns:repeat(auto-fit,minmax(min(100%,12rem),1fr));
  gap:10px 14px;}
.maivn-ui .maivn-question-field {display:grid;gap:4px;margin:0;font-weight:400;}
.maivn-ui .maivn-question-field.is-check {grid-template-columns:auto 1fr;align-items:center;
  column-gap:8px;}
.maivn-ui .maivn-question-field.is-check .maivn-question-field-label {grid-column:2;grid-row:1;}
.maivn-ui .maivn-question-field.is-check input {grid-column:1;grid-row:1;margin:0;
  width:16px;height:16px;accent-color:var(--chat-warning);}
.maivn-ui .maivn-question-field-label {color:var(--chat-ink);font-size:13px;font-weight:600;}
.maivn-ui .maivn-question-field-label span {color:var(--chat-error);}
.maivn-ui .maivn-question-field-detail {color:var(--chat-muted);font-size:12px;}
.maivn-ui .maivn-composer-actions {display:flex;align-items:center;min-height:28px;
  padding:0 6px;}
.maivn-ui .maivn-composer-actions-left {display:flex;align-items:center;flex-wrap:wrap;
  gap:2px 14px;min-width:0;}
.maivn-ui .anvil-role-maivn-composer-hint {color:var(--chat-muted);font-size:11px;
  line-height:1.4;margin:0;padding:0;}
.maivn-ui .anvil-role-maivn-composer-files {max-width:100%;}
.maivn-ui .anvil-role-maivn-composer-files,
.maivn-ui .anvil-role-maivn-composer-files :is(button,a) {background:transparent;
  color:var(--chat-muted);border:0;box-shadow:none;font-size:12px;font-weight:500;
  text-transform:none;text-decoration:none;margin:0;padding:5px 0;}
.maivn-ui .anvil-role-maivn-composer-files:hover {color:var(--chat-ink);}
.maivn-ui .anvil-role-maivn-composer-files .anvil-component-icon.right {display:none;}
.maivn-ui .anvil-role-maivn-composer-files > label {border:0;background:transparent;
  padding:0;cursor:pointer;font:inherit;color:inherit;}
.maivn-ui .anvil-role-maivn-composer-files:focus-visible {
  outline:2px solid var(--chat-link);outline-offset:3px;border-radius:4px;}
.maivn-ui .anvil-role-maivn-composer-chip-list {margin-bottom:2px;}
.maivn-ui .anvil-role-maivn-composer-chip {display:flex;align-items:center;flex-wrap:wrap;
  gap:2px 8px;border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);background:var(--chat-sheet);padding:6px 10px;
  max-width:100%;}
.maivn-ui .anvil-role-maivn-composer-chip-name {font-size:12px;font-weight:600;
  overflow-wrap:anywhere;}
.maivn-ui .anvil-role-maivn-composer-chip-size {font-size:11px;color:var(--chat-muted);}
.maivn-ui .anvil-role-maivn-composer-chip-remove button {font-size:11px;
  background:transparent;color:var(--chat-link);padding:3px;border:0;box-shadow:none;
  text-transform:none;}

/* Interrupt prompt */
.anvil-role-maivn-interrupt.maivn-ui {background:var(--chat-raised);color:var(--chat-ink);
  border:var(--chat-border) solid var(--chat-warning);border-radius:var(--chat-radius);
  padding:16px 20px;}
.maivn-ui .anvil-role-maivn-interrupt-status {font-size:12px;color:var(--chat-warning);
  font-weight:600;}
.maivn-ui .anvil-role-maivn-interrupt-prompt {font-size:17px;line-height:1.45;
  font-weight:600;margin:6px 0 14px;}
.maivn-ui .anvil-role-maivn-interrupt-option {display:block;background:var(--chat-sheet);
  border:var(--chat-border) solid var(--chat-line);border-radius:var(--chat-radius-control);
  padding:10px 12px;margin:6px 0;font-size:14px;cursor:pointer;}
.maivn-ui .anvil-role-maivn-interrupt-option:hover {
  border-color:color-mix(in srgb,var(--chat-muted) 58%,var(--chat-line));}
.maivn-ui .anvil-role-maivn-interrupt-option:has(input:checked) {
  border-color:var(--chat-warning);
  background:color-mix(in srgb,var(--chat-action) 8%,var(--chat-raised));}
.maivn-ui .anvil-role-maivn-interrupt-option input {accent-color:var(--chat-warning);}
.maivn-ui .anvil-role-maivn-interrupt-error {color:var(--chat-error);font-size:13px;}
.maivn-ui .anvil-role-maivn-interrupt-submit button {background:var(--chat-action);
  color:var(--chat-on-action);border:0;border-radius:var(--chat-radius-control);
  padding:9px 14px;font-size:13px;font-weight:600;box-shadow:none;text-shadow:none;
  text-transform:none;}
.maivn-ui .maivn-interrupt-input {display:block;font-size:13px;margin-top:10px;}
.maivn-ui .maivn-interrupt-input textarea {color:var(--chat-ink);
  background:var(--chat-sheet);border:var(--chat-border) solid var(--chat-line);
  border-radius:var(--chat-radius-control);min-height:100px;line-height:1.65;font:inherit;}

.maivn-ui .maivn-powered {font-size:11px;color:var(--chat-muted);}

/* Processing */
.maivn-ui .maivn-processing {display:flex;align-items:center;gap:10px;
  color:var(--chat-muted);font-size:13px;padding:8px 0;}
.maivn-ui .maivn-processing-dots {display:flex;gap:4px;}
.maivn-ui .maivn-processing-dots i {width:4px;height:4px;border-radius:50%;
  background:currentColor;animation:maivn-pulse 1.2s ease-in-out infinite;}
.maivn-ui .maivn-processing-dots i:nth-child(2) {animation-delay:.2s;}
.maivn-ui .maivn-processing-dots i:nth-child(3) {animation-delay:.4s;}
@keyframes maivn-pulse {50% {opacity:.3;}}
@media (prefers-reduced-motion:reduce) {
  .maivn-ui *, .maivn-ui *::before {animation:none !important;transition:none !important;}
}
@media (hover:none), (pointer:coarse), (max-width:600px) {
  .maivn-ui .maivn-composer {--send-size:var(--target-touch,44px);--send-inset:.25rem;}
  .maivn-ui .maivn-composer-grow textarea,.maivn-ui .maivn-question-input {
    font-size:max(1rem,var(--maivn-font-size,15px));}
  .maivn-ui :is(.maivn-question-option,.maivn-question-stop,.maivn-question-input,
    .maivn-file-download,.maivn-evidence-switch label,.maivn-feed-header) {
    min-height:var(--target-touch,44px);}
}
@media (max-width:600px) {
  .anvil-role-maivn-chat {padding:min(var(--maivn-panel-padding,20px),12px);}
  .maivn-ui .maivn-transcript {padding-inline:2px;}
}
@container (max-width:520px) {
  .maivn-ui .maivn-msg-assistant .maivn-message-actions {opacity:1;pointer-events:auto;}
  .maivn-ui .maivn-composer[data-mode=message] .maivn-composer-actions {min-height:0;}
  .maivn-ui .maivn-composer[data-mode=message] .anvil-role-maivn-composer-hint {display:none;}
  .maivn-ui .maivn-question-form {grid-template-columns:minmax(0,1fr);}
  .maivn-ui .maivn-composer[data-mode=choice] .maivn-composer-field {padding-inline:10px;}
  .maivn-ui .maivn-msg-user .maivn-msg-body {max-width:calc(100% - 1.5rem);}
}
@container (max-width:300px) {
  .maivn-ui .maivn-message-actions .maivn-structured-toggle {
    flex-basis:var(--target-touch,44px);padding-inline:2px;white-space:normal;line-height:1.25;}
}
/* Toolbox controls: suggestions, sources, run status, usage, setup, example cards. */
.maivn-ui :is(.anvil-role-maivn-suggestions-heading,.anvil-role-maivn-sources-heading,
  .anvil-role-maivn-usage-heading,.anvil-role-maivn-setup-heading) {
  font-size:1.05rem;font-weight:650;color:var(--chat-ink);margin-bottom:.35rem;
}
.maivn-ui :is(.anvil-role-maivn-run-status,.anvil-role-maivn-setup-check) {
  font-weight:600;color:var(--chat-ink);
}
.maivn-ui :is(.anvil-role-maivn-run-detail,.anvil-role-maivn-source-description,
  .anvil-role-maivn-source-url,.anvil-role-maivn-sources-empty,.anvil-role-maivn-usage-empty,
  .anvil-role-maivn-suggestions-empty,.anvil-role-maivn-usage-note,.maivn-result-empty) {
  color:var(--chat-muted);overflow-wrap:anywhere;
}
.maivn-ui .anvil-role-maivn-setup-issue {
  border-inline-start:2px solid var(--chat-warning);padding-inline-start:.8em;
}
.maivn-ui .anvil-role-maivn-usage-item {
  font-variant-numeric:tabular-nums;border-bottom:1px solid var(--chat-line);
}
.maivn-ui :is(.anvil-role-maivn-source,.anvil-role-maivn-suggestion) button {
  color:var(--chat-link);background:var(--chat-raised);border:1px solid var(--chat-line);
  border-radius:8px;min-height:44px;max-width:100%;white-space:normal;
  overflow-wrap:anywhere;text-align:start;text-transform:none;padding:.5rem .85rem;
}
.maivn-ui :is(.anvil-role-maivn-source,.anvil-role-maivn-suggestion) button:hover {
  background:var(--chat-well);border-color:var(--chat-link);
}
.maivn-ui button:focus-visible {
  outline:2px solid var(--chat-link);outline-offset:2px;
}
.maivn-ui .maivn-cards {
  display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:.75rem;
}
.maivn-ui .maivn-card {
  text-align:start;border:1px solid var(--chat-line);border-radius:10px;
  background:var(--chat-raised);color:var(--chat-ink);font:inherit;padding:1rem;
}
.maivn-ui .maivn-card h3 {font-size:1.05rem;line-height:1.4;margin:.35em 0;}
.maivn-ui .maivn-card :is(.maivn-card-tag,.maivn-card-link) {color:var(--chat-link);}
</style>"""


def ensure_styles(component):
    """Install scoped styles once, including in apps that only import one control."""
    from anvil.js import get_dom_node, window

    get_dom_node(component).classList.add("maivn-ui")
    document = window.document
    if document.getElementById("maivn-anvil-components-v2") is None:
        style = document.createElement("style")
        style.id = "maivn-anvil-components-v2"
        style.textContent = CHAT_STYLES[7:-8]
        document.head.appendChild(style)
