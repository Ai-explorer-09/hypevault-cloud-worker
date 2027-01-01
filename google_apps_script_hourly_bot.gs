/**
 * HypeVault Zero-Minute Hourly Telegram Status & Reply Bot (Google Apps Script)
 * ----------------------------------------------------------------------------
 * Runs LITERALLY every 1 hour for $0 on Google Cloud (script.google.com) with
 * your laptop OFF and uses 0 GitHub Actions minutes!
 *
 * Setup (takes ~2 minutes once):
 *   1. Open https://script.google.com -> New project -> paste this file.
 *   2. Project Settings -> Script Properties -> add:
 *        TG_BOT_TOKEN : Your Telegram bot token
 *        TG_CHAT_ID   : Your numeric Telegram chat ID
 *        GH_REPO      : Ai-explorer-09/hypevault-cloud-automation
 *        GH_PAT       : GitHub Personal Access Token (repo + workflow read/write)
 *   3. Triggers (clock icon) -> Add Trigger:
 *        Function: hourlyTelegramUpdate | Event: Time-driven | Hour timer -> Every hour
 *   4. Optional: Set .github/workflows/hourly-status.yml schedule to workflow_dispatch
 *      so GitHub Actions only runs the 4 daily 1-min uploads (~6% monthly quota!).
 */

function hourlyTelegramUpdate() {
  const props = PropertiesService.getScriptProperties();
  const botToken = props.getProperty('TG_BOT_TOKEN');
  const chatId = String(props.getProperty('TG_CHAT_ID') || '');
  const ghRepo = props.getProperty('GH_REPO') || 'Ai-explorer-09/hypevault-cloud-automation';
  const ghPat = props.getProperty('GH_PAT') || '';

  if (!botToken || !chatId) {
    throw new Error('Missing TG_BOT_TOKEN or TG_CHAT_ID in Script Properties.');
  }

  // 1. Check unread Telegram messages (2-way control without waking GitHub unnecessarily)
  const lastUpdateId = Number(props.getProperty('LAST_TG_UPDATE_ID') || '0');
  let maxSeen = lastUpdateId;
  let needsGithubSync = false;

  try {
    const updResp = UrlFetchApp.fetch(
      `https://api.telegram.org/bot${botToken}/getUpdates?offset=${lastUpdateId + 1}&timeout=1`,
      { muteHttpExceptions: true }
    );
    const updJson = JSON.parse(updResp.getContentText() || '{}');
    const updates = updJson.result || [];
    for (const u of updates) {
      if (u.update_id > maxSeen) maxSeen = u.update_id;
      const msg = u.message || u.edited_message;
      if (!msg || String((msg.chat || {}).id) !== chatId) continue;
      const txt = String(msg.text || msg.caption || '').trim();
      const lower = txt.toLowerCase();
      if (['pause', 'resume', 'rule:', 'views', 'script'].some(k => lower.includes(k)) || msg.document) {
        needsGithubSync = true;
      } else if (txt) {
        sendTg_(botToken, chatId, 'Got it! Checking status and forwarding commands to HypeVault cloud.');
        needsGithubSync = true;
      }
    }
    if (needsGithubSync && ghPat) {
      // Trigger hourly-status.yml ONLY when you actually send a new script/rule/command
      UrlFetchApp.fetch(`https://api.github.com/repos/${ghRepo}/actions/workflows/hourly-status.yml/dispatches`, {
        method: 'post',
        headers: { Authorization: `Bearer ${ghPat}`, Accept: 'application/vnd.github+json' },
        contentType: 'application/json',
        payload: JSON.stringify({ ref: 'main' }),
        muteHttpExceptions: true
      });
      return; // GitHub workflow will process the file/command and send the full report
    }
    if (maxSeen > lastUpdateId && !needsGithubSync) {
      props.setProperty('LAST_TG_UPDATE_ID', String(maxSeen));
    }
  } catch (e) {
    Logger.log('Telegram poll warning: ' + e);
  }

  // 2. Fetch pdf_scripts_state.json straight from GitHub (uses 0 Actions minutes!)
  const ghHeaders = ghPat ? { Authorization: `Bearer ${ghPat}`, Accept: 'application/vnd.github.raw+json' } : {};
  let state = { next_hi_id: 1, next_en_id: 2, completed: [], paused: false };
  try {
    const stResp = UrlFetchApp.fetch(
      `https://api.github.com/repos/${ghRepo}/contents/pdf_scripts_state.json`,
      { headers: ghHeaders, muteHttpExceptions: true }
    );
    if (stResp.getResponseCode() === 200) {
      state = JSON.parse(stResp.getContentText());
    }
  } catch (e) {
    Logger.log('State fetch warn: ' + e);
  }

  const nowIst = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'dd MMM yyyy, hh:mm a');
  const todayIso = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd');
  const doneToday = (state.completed || []).filter(c => String(c.published_at_ist || '').startsWith(todayIso));

  const bufCount = typeof state.buffer_count === 'number' ? state.buffer_count : null;
  const bufStr = bufCount !== null
    ? `${bufCount} videos ready (~${(bufCount / 4).toFixed(1)} days ahead)` + (bufCount <= 8 ? ' [LOW - refill soon!]' : '')
    : 'Check Google Drive HypeVault_Cloud_Queue';

  const doneCount = (state.completed || []).length;
  const totalScripts = Number(props.getProperty('TOTAL_SCRIPTS') || '430');
  const pct = totalScripts ? Math.round((doneCount / totalScripts) * 100) : 0;

  const report = [
    'HYPEVAULT HOURLY UPDATE',
    `Time: ${nowIst} IST`,
    '',
    `1. Uploaded Today (${doneToday.length}):`,
    ...(doneToday.length
      ? doneToday.map(d => `- ${d.lang === 'hi' ? 'Hindi' : 'English'} #${d.script_id}: ${d.title || ''}\n  YT: ${d.youtube_url || 'ok'}`)
      : ['- None yet today (waiting for next slot)']),
    '',
    '2. Cloud Buffer Status:',
    `- Drive Queue: ${bufStr}`,
    `- Status: ${state.paused ? 'PAUSED' : 'ACTIVE (Auto-posting ON)'}`,
    '',
    '3. Script Progress:',
    `- ${doneCount} / ${totalScripts} done (${pct}% | Next HI: #${state.next_hi_id} | Next EN: #${state.next_en_id})`,
    '- Slots (IST): 8 AM HI | 9 AM EN | 6 PM HI | 7 PM EN'
  ].join('\n');

  sendTg_(botToken, chatId, report);
}

function sendTg_(token, chatId, text) {
  UrlFetchApp.fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: 'post',
    contentType: 'application/json',
    payload: JSON.stringify({ chat_id: chatId, text: text.slice(0, 4000) }),
    muteHttpExceptions: true
  });
}
