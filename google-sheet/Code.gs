/**
 * Marist leads -> Google Sheet
 *
 * One row per conversation. Both Marists (WhatsApp bot and website chat) post here.
 * Setup: Extensions > Apps Script, paste this file, change SECRET below,
 * Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone).
 * Put the web app URL in SHEET_WEBHOOK_URL and the SECRET in SHEET_WEBHOOK_KEY on Render.
 */
const SECRET = 'CHANGE-ME';   // must match SHEET_WEBHOOK_KEY on the servers
const TAB = 'Leads';
const HEAD = ['Conversation', 'First message', 'Last message at', 'Channel', 'WhatsApp', 'Email', 'Name',
              'Messages', 'Interested in', 'Last thing they said', 'Marist replied', 'Status / notes'];

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false }); }
  if (d.key !== SECRET) return out_({ ok: false, error: 'bad key' });

  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sh = ss.getSheetByName(TAB) || ss.insertSheet(TAB);
    if (sh.getLastRow() === 0) {
      sh.appendRow(HEAD);
      sh.setFrozenRows(1);
      sh.getRange(1, 1, 1, HEAD.length).setFontWeight('bold').setBackground('#eef0fb');
    }
    const now = new Date();
    const last = sh.getLastRow();
    const ids = last > 1 ? sh.getRange(2, 1, last - 1, 1).getValues().map(r => r[0]) : [];
    const i = ids.indexOf(d.conversation);
    if (i < 0) {
      sh.appendRow([safe_(d.conversation), now, now, safe_(d.channel), safe_(d.whatsapp), safe_(d.email), safe_(d.name),
                    1, safe_(d.interest), safe_(d.message), safe_(d.reply), '']);
    } else {
      const r = i + 2;
      const row = sh.getRange(r, 1, 1, 11).getValues()[0];
      sh.getRange(r, 3, 1, 9).setValues([[
        now, safe_(d.channel),
        d.whatsapp ? safe_(d.whatsapp) : row[4],
        d.email ? safe_(d.email) : row[5],
        d.name ? safe_(d.name) : row[6],
        (Number(row[7]) || 0) + 1,
        d.interest ? safe_(d.interest) : row[8],
        safe_(d.message), safe_(d.reply)
      ]]);
    }
    // Notify Maria for website form submissions; the sheet remains the source of record.
    if (d.channel === 'Website enquiry') {
      try {
        MailApp.sendEmail({
          to: 'maria@imadi.tech',
          subject: 'New project enquiry from IMADI Tech website',
          body: [
            'A new project enquiry was submitted on imadi.tech.',
            '',
            'Name: ' + (d.name || ''),
            'Email: ' + (d.email || ''),
            'Service: ' + (d.interest || ''),
            '',
            'Project details:',
            (d.message || ''),
            '',
            'Open the IMADI Tech leads sheet to review this enquiry.'
          ].join('\\n'),
          replyTo: d.email || undefined,
          name: 'IMADI Tech website'
        });
      } catch (mailErr) {
        console.error('Website enquiry email notification failed:', mailErr);
      }
    }
  } finally {
    lock.releaseLock();
  }
  return out_({ ok: true });
}

// Text that starts with = + - @ would be read as a formula or number (and +92 would lose its +).
function safe_(v) {
  v = (v === undefined || v === null) ? '' : String(v);
  return /^[=+\-@]/.test(v) ? "'" + v : v;
}

function out_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
