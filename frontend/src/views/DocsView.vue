<template>
  <div class="mx-auto max-w-3xl"><div class="card prose-doc p-8">
    <h1 class="text-2xl font-bold">DocEditor documentation</h1>
    <h2>Overview</h2><p>Fill a form on the left, see a live A4 preview on the right, then print or save as PDF. Five document types: invoice, quote, proforma, credit note and delivery note.</p>
    <h2>Getting started</h2><ul><li><b>Documents</b> lists everything; <b>New document</b> asks which template to use.</li><li>Click the ✨ next to <i>Number</i> to generate the next number (<code>PREFIX-YYYYMMDD-N</code>).</li><li>The editor autosaves 8 seconds after your last change; <b>Save</b> saves immediately.</li></ul>
    <h2>Signing in</h2><p>Tick <i>Keep me signed in</i> to remember the browser. Every browser is a <b>device</b> listed under <b>Profile</b>, where you can sign any of them out. Changing your password or enabling two-step verification signs out all other devices.</p>
    <h3>Forgot password</h3><p>Use <i>Forgot password?</i> on the sign-in page. A single-use link valid for 15 minutes is emailed to you.</p>
    <h3>Authenticator app (2FA)</h3><p>In <b>Profile → Two-step verification</b> scan the QR code with Google Authenticator, Aegis, 1Password… and confirm a code. Save the 10 recovery codes: each works once if you lose the phone.</p>
    <h2>Documents page</h2><p>Search by number or customer; filter by type, status and date range (dd/mm/yyyy, with presets). Row actions: <b>Open</b>, <b>Copy</b> (number gets <code>-COPY</code>), <b>→ Invoice</b> (quotes only), <b>Delete</b>. Filters are remembered for the session.</p>
    <h2>The editor</h2>
    <h3>Header &amp; customer</h3><p>Fields shown depend on the template (a delivery note has no prices; a quote has no due date). <b>Pick customer</b> opens your catalogue — and lets you create a new customer on the spot. Customers are also created/updated automatically when you save.</p>
    <h3>Line items</h3><p>Name, reference, unit price, quantity and an optional description. <i>offert</i> makes a line free (shown as “offert”, excluded from the subtotal). <b>Pick item</b> adds from your catalogue (also with “create new”).</p>
    <h3>Totals &amp; VAT</h3><p>Subtotal = Σ price × qty; VAT = subtotal × rate / 100; balance = total − amount paid (when shown).</p>
    <h3>Convert a quote</h3><p><b>→ Invoice</b> creates a new draft invoice with a new number and today’s date; <code>quote_ref</code> points back. If the quote was already converted you are asked first.</p>
    <h3>Print &amp; PDF</h3><p><b>Print</b> opens the A4 print view (use Save as PDF). When the server has Playwright/Chromium, <b>PDF</b> downloads a file and <b>Email PDF</b> sends it as an attachment.</p>
    <h2>JSON &amp; AI</h2><ul><li><b>Model JSON</b>: an empty, annotated document to give to an AI assistant.</li><li><b>Paste JSON</b>: paste the assistant’s answer (code fences are fine).</li><li><b>Import / Export JSON</b>: one document as a file.</li><li><b>Settings → Export</b>: everything, optionally encrypted with a passphrase.</li></ul>
    <h2>Templates</h2><p>Each template is a folder in the backend’s <code>templates/</code> directory: <code>manifest.json</code> (numbering prefix, statuses, visible fields, default texts), optional <code>template.html</code> and <code>style.css</code>. Adding a folder adds a template — no code change.</p>
    <h2>Security in short</h2><ul><li>Login only, throttled; sessions are HttpOnly cookies, tokens rotate, copied cookies are detected.</li><li>Customer data and document content are encrypted at rest with <code>APP_KEY</code> — <b>back it up</b>.</li></ul>
    <h2>Troubleshooting</h2><table><tr><th>Symptom</th><th>Fix</th></tr><tr><td>No reset email</td><td>Check Logs for <code>mail.log_driver</code> (MAIL_DRIVER=log) or <code>password_reset.send_failed</code>.</td></tr><tr><td>PDF buttons missing</td><td>Playwright/Chromium is not installed on the server (<code>playwright install chromium</code>).</td></tr><tr><td>Garbled data after a restore</td><td>Wrong or missing <code>APP_KEY</code>.</td></tr></table>
  </div></div>
</template>
