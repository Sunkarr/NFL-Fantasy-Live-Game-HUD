const { invoke, Channel } = window.__TAURI__.core;
const $ = (id) => document.getElementById(id);

const RELEASES = 'https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/releases';
const API = 'https://api.github.com/repos/Sunkarr/NFL-Fantasy-Live-Game-HUD/releases';
const LATEST = `${API}/latest`;
// The ids of the controls are the names of the settings
const SELECTS = ['platform', 'mode', 'speed', 'soundTheme', 'injurySoundTheme'];
const CHECKS = ['belowNotch', 'topPlayersOnly', 'standingsEnabled', 'highlightsEnabled', 'soundEnabled', 'injuriesEnabled', 'injurySoundEnabled'];
const TEXTS = ['espnS2', 'espnSwid'];
const NUMBERS = ['port', 'highlightThreshold'];

// Only macOS has a page that reaches into the title bar, see settings_window.rs
document.documentElement.classList.toggle('macos', navigator.userAgent.includes('Mac OS X') && !/Chrome/.test(navigator.userAgent));

let state;
const leagueIds = {}; // By platform, to switch back and forth
let updateTarget = RELEASES;
let canInstall = false; // Otherwise the button opens updateTarget in the browser

// Tabs -----------------------------------------------------------------------

function selectTab(name) {
  for (const tab of document.querySelectorAll('[role=tab]')) {
    const selected = tab.id === `tab-${name}`;
    tab.setAttribute('aria-selected', selected);
    tab.tabIndex = selected ? 0 : -1;
    $(tab.getAttribute('aria-controls')).hidden = !selected;
  }
  const title = name === 'credits' ? 'Welcome to NFL Fantasy HUD' : $(`tab-${name}`).textContent;
  $('title').textContent = title;
  window.__TAURI__.window.getCurrentWindow().setTitle(title);
  hideInfo();
}

// Called by the app when the window is already open
window.show = (section) => {
  if (section) selectTab('credits');
  if (section === 'updates') checkForUpdates(true);
};

for (const tab of document.querySelectorAll('[role=tab]')) {
  tab.addEventListener('click', () => selectTab(tab.getAttribute('aria-controls')));
}
document.querySelector('nav').addEventListener('keydown', (event) => {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!step) return;
  const tabs = [...document.querySelectorAll('[role=tab]')];
  const next = tabs[(tabs.indexOf(document.activeElement) + step + tabs.length) % tabs.length];
  next.focus();
  next.click();
});

// Info buttons ---------------------------------------------------------------

function showInfo(button) {
  const info = $('info');
  info.textContent = button.parentElement.dataset.info;
  info.hidden = false;
  const anchor = button.getBoundingClientRect();
  info.style.left = `${anchor.right - info.offsetWidth}px`;
  const below = anchor.bottom + 6;
  const fits = below + info.offsetHeight <= window.innerHeight - 8;
  info.style.top = `${fits ? below : anchor.top - info.offsetHeight - 6}px`;
}

function hideInfo() {
  $('info').hidden = true;
}

for (const row of document.querySelectorAll('[data-info]')) {
  const button = document.createElement('button');
  button.className = 'info';
  button.innerHTML = '<svg aria-hidden="true"><use href="#i-info" /></svg>';
  button.setAttribute('aria-label', `Info: ${row.dataset.info}`);
  for (const event of ['mouseenter', 'focus', 'click']) button.addEventListener(event, () => showInfo(button));
  for (const event of ['mouseleave', 'blur']) button.addEventListener(event, hideInfo);
  row.append(button);
}

// State ----------------------------------------------------------------------

for (let week = 1; week <= 18; week++) $('week').add(new Option(`Week ${week}`, week));

function updateControls() {
  const espn = $('platform').value === 'espn';
  $('leagueLabel').textContent = `${espn ? 'ESPN' : 'Sleeper'} League ID:`;
  $('leagueId').placeholder = espn ? 'e.g. 1162468' : 'e.g. 1390344846723543040';
  for (const row of document.querySelectorAll('.row.espn')) row.hidden = !espn;
  $('notchRow').hidden = state?.platform !== 'macos';
  $('belowNotch').disabled = !state?.hasNotch;
  // These have no effect while their alert or sound is turned off
  $('highlightThreshold').disabled = !$('highlightsEnabled').checked;
  $('soundEnabled').disabled = !$('highlightsEnabled').checked;
  $('soundTheme').disabled = !$('highlightsEnabled').checked || !$('soundEnabled').checked;
  $('injurySoundEnabled').disabled = !$('injuriesEnabled').checked;
  $('injurySoundTheme').disabled = !$('injuriesEnabled').checked || !$('injurySoundEnabled').checked;
}

// Called by the app whenever something changes, also in its menus
window.refresh = async () => {
  state = await invoke('get_state');
  // Seed the remembered IDs from the saved settings (once), so switching keeps the other platform's ID
  if (leagueIds.sleeper === undefined) leagueIds.sleeper = state.settings.sleeperLeagueId ?? '';
  if (leagueIds.espn === undefined) leagueIds.espn = state.settings.espnLeagueId ?? '';
  for (const id of SELECTS) $(id).value = state.settings[id];
  for (const id of CHECKS) $(id).checked = state.settings[id];
  for (const id of ['leagueId', ...TEXTS, ...NUMBERS]) {
    if (document.activeElement !== $(id)) $(id).value = state.settings[id];
  }
  $('overlayUrl').value = state.overlayUrl;
  $('week').value = state.week ?? '';
  $('screen').replaceChildren(...state.screens.map((screen) => new Option(screen.label, screen.name)));
  $('screen').value = state.screen;
  $('version').textContent = state.versionText;
  $('status').textContent = state.status === 'running' && state.hidden ? 'Live Game Engine Connected, the HUD is hidden' : state.statusText;
  $('status').className = state.status;
  $('restart').hidden = state.status !== 'error';
  updateControls();
};

async function apply(event) {
  if (!state) return;
  const settings = { ...state.settings, leagueId: $('leagueId').value.trim() };
  for (const id of SELECTS) settings[id] = $(id).value;
  for (const id of CHECKS) settings[id] = $(id).checked;
  for (const id of TEXTS) settings[id] = $(id).value.trim();
  for (const id of NUMBERS) {
    if ($(id).checkValidity()) settings[id] = $(id).valueAsNumber;
    else $(id).value = settings[id];
  }
  // Only if picked: otherwise a screen that isn't connected right now would be forgotten
  if (event?.target === $('screen')) settings.screen = $('screen').value;
  if (event?.target === $('platform')) {
    // The ID of one platform is never valid on the other, so wait for the right one
    leagueIds[state.settings.platform] = settings.leagueId;
    settings.leagueId = $('leagueId').value = leagueIds[settings.platform] ?? '';
  }
  // Remember and persist both platforms' IDs so switching back and forth keeps them
  leagueIds[settings.platform] = settings.leagueId;
  settings.sleeperLeagueId = leagueIds.sleeper ?? '';
  settings.espnLeagueId = leagueIds.espn ?? '';
  state.settings = settings;
  state.week = Number($('week').value) || null;
  updateControls();
  if (!settings.leagueId) return $('leagueId').focus();
  await invoke('update_settings', { settings, week: state.week });
}

for (const control of document.querySelectorAll('main select, main input')) control.addEventListener('change', apply);
for (const id of ['leagueId', ...TEXTS, ...NUMBERS]) {
  $(id).addEventListener('keydown', (event) => {
    if (event.key === 'Enter') event.target.blur(); // Triggers "change"
  });
}

for (const button of document.querySelectorAll('[data-preview]')) {
  button.addEventListener('click', () => {
    const name = $(button.dataset.preview).selectedOptions[0].dataset.file;
    invoke('preview_sound', { name }).catch(console.error);
  });
}

// Works also while the table is turned off, to try it out
$('previewStandings').addEventListener('click', async () => {
  const button = $('previewStandings');
  if (state?.hidden) return flash(button, 'HUD Is Hidden');
  try {
    await invoke('preview_standings');
  } catch (error) {
    console.error(error);
    flash(button, 'Not Available');
  }
});

// Advanced -------------------------------------------------------------------

// Shows the result on the button for a moment
function flash(button, text) {
  button.dataset.text ??= button.textContent;
  button.textContent = text;
  clearTimeout(button.timer);
  button.timer = setTimeout(() => { button.textContent = button.dataset.text; }, 3000);
}

$('copyUrl').addEventListener('click', () => {
  $('overlayUrl').select();
  flash($('copyUrl'), document.execCommand('copy') ? 'Copied' : 'Failed');
});

$('refreshPlayers').addEventListener('click', async () => {
  const button = $('refreshPlayers');
  flash(button, 'Updating…');
  clearTimeout(button.timer);
  button.disabled = true;
  try {
    await invoke('refresh_players');
    flash(button, 'Updated');
  } catch (error) {
    console.error(error);
    flash(button, 'Update Failed');
  }
  button.disabled = false;
});

$('openFolder').addEventListener('click', () => invoke('open_data_folder').catch(console.error));

// The second click confirms it
$('reset').addEventListener('click', async () => {
  const button = $('reset');
  const confirmed = button.classList.toggle('confirm') === false;
  if (!confirmed) {
    flash(button, 'Really Reset?');
    setTimeout(() => button.classList.remove('confirm'), 3000);
    return;
  }
  await invoke('reset_settings');
  await window.refresh();
  flash(button, 'Reset');
});

// Updates --------------------------------------------------------------------

function isNewer(remote, local) {
  const [a, b] = [remote, local].map((version) => version.split('.').map(Number));
  for (let i = 0; i < 3; i++) {
    if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
  }
  return false;
}

// The text of every release since the installed version, newest first. If GitHub doesn't list them, only the
// newest one's
async function releaseNotes(latest) {
  const version = (release) => release.tag_name.replace(/^v/i, '');
  try {
    const response = await fetch(`${API}?per_page=100`, { signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw new Error(`GitHub answered ${response.status}`);
    const skipped = (await response.json())
      .filter((release) => !release.draft && !release.prerelease)
      .filter((release) => isNewer(version(release), state.version) && !isNewer(version(release), version(latest)))
      .sort((a, b) => (isNewer(version(a), version(b)) ? -1 : 1));
    if (skipped.length > 1) return skipped.map((release) => `## Version ${version(release)}\n${release.body ?? ''}`).join('\n');
  } catch (error) {
    console.error(error);
  }
  return latest.body;
}

// The release text is one section of CHANGELOG.md per version: headings and lists. "##" is a version, "###" a section
function showNotes(markdown) {
  const notes = $('notes');
  notes.replaceChildren();
  for (const line of (markdown ?? '').split(/\r?\n/)) {
    const [, level, heading] = line.match(/^(#+)\s+(.*)/) ?? [];
    const [, entry] = line.match(/^[-*]\s+(.*)/) ?? [];
    if (entry && notes.lastChild?.nodeName !== 'UL') notes.append(document.createElement('ul'));
    const parent = entry ? notes.lastChild : notes;
    const text = (heading ?? entry ?? line).replace(/`|\*\*/g, '').trim();
    const tag = heading ? (level.length <= 2 ? 'h2' : 'h3') : entry ? 'li' : 'p';
    if (text) parent.appendChild(document.createElement(tag)).textContent = text;
  }
  notes.hidden = !notes.hasChildNodes();
}

function showUpdate(text, button) {
  $('update-text').textContent = text;
  $('update-button').textContent = button ?? '';
  $('update-button').hidden = !button;
  $('update').hidden = false;
  $('about').hidden = true; // There is only room for one of them
}

async function checkForUpdates(asked) {
  if (asked) showUpdate('Checking for updates…');
  try {
    const response = await fetch(LATEST, { signal: AbortSignal.timeout(8000) });
    if (response.status === 404) {
      if (asked) showUpdate('There are no releases yet.');
      return;
    }
    if (!response.ok) throw new Error(`GitHub answered ${response.status}`);
    const release = await response.json();
    const version = release.tag_name.replace(/^v/i, '');
    if (isNewer(version, state.version)) {
      const ending = state.platform === 'macos' ? /\.dmg$/i : /windows.*\.(exe|msi|zip)$/i;
      const file = release.assets.find((asset) => ending.test(asset.name));
      updateTarget = file?.browser_download_url ?? release.html_url;
      // Releases made by scripts/sign_updates.sh have it. Without it, only the download is possible
      canInstall = Boolean(file) && release.assets.some((asset) => asset.name === 'latest.json');
      showUpdate(`Version ${version} is available.`, canInstall ? 'Install and Restart' : file ? 'Download' : 'Show Release');
      showNotes(await releaseNotes(release));
    } else if (asked) {
      showUpdate('You have the newest version.');
    }
  } catch (error) {
    console.error(error);
    if (asked) showUpdate("GitHub can't be reached. Try again later.");
  }
}

async function installUpdate() {
  if (!canInstall) return invoke('open_link', { url: updateTarget });
  showUpdate('Downloading the update…');
  const progress = new Channel();
  progress.onmessage = (percent) => showUpdate(percent < 100 ? `Downloading the update… ${percent} %` : 'Installing the update…');
  try {
    await invoke('install_update', { progress }); // Restarts the app
  } catch (error) {
    console.error(error);
    canInstall = false;
    showUpdate("The update can't be installed. Download it instead.", 'Download');
  }
}

// Start ----------------------------------------------------------------------

for (const link of document.querySelectorAll('[data-link]')) {
  link.addEventListener('click', () => invoke('open_link', { url: link.dataset.link }));
}
$('update-button').addEventListener('click', installUpdate);
$('logs').addEventListener('click', () => invoke('view_logs'));
$('bug').addEventListener('click', () => invoke('report_bug'));
$('restart').addEventListener('click', () => invoke('restart_backend'));
$('quit').addEventListener('click', () => invoke('quit'));
$('close').addEventListener('click', async () => {
  await apply();
  await invoke('close_settings');
});

selectTab('credits');
window.refresh().then(() => checkForUpdates(location.hash === '#updates'));
