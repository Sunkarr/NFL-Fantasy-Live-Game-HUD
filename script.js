document.addEventListener('DOMContentLoaded', () => {
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

    // Scroll animations
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                observer.unobserve(entry.target);
            }
        });
    }, { threshold: 0.1 });
    document.querySelectorAll('.fade-in').forEach(el => observer.observe(el));

    // --- HUD simulation: the card changes and a touchdown moves the first matchup ---
    const cards = [
        { team: 'var(--cyan)', pos: 'QB', photo: 'allen', name: 'J. Allen', meta: 'Team A', tag: '#1', tagClass: 'rank', points: 25.0 },
        { team: 'var(--amber)', pos: 'WR', photo: 'chase', name: 'J. Chase', meta: '🏈 TOUCHDOWN', points: '+6.4', alert: true, scores: true },
        { team: 'var(--purple)', pos: 'RB', photo: 'mccaffrey', name: 'C. McCaffrey', meta: 'Ankle', tag: 'QUES', tagClass: 'ques', points: 13.6, alert: true }
    ];
    const start = { a: 115.3, b: 119.8 };
    const remaining = { a: 60, b: 36 }; // Projected points of the starters who are still playing
    const huds = document.querySelectorAll('[data-live]');

    function renderCard(hud, card) {
        const el = hud.querySelector('.hud-card');
        el.style.setProperty('--team', card.team);
        el.querySelector('.hud-photo b').textContent = card.pos;
        el.querySelector('.hud-photo img').src = `img/players/${card.photo}.jpg`;
        el.querySelector('.hud-who strong').textContent = card.name;
        el.querySelector('.hud-who span').textContent = card.meta;
        const tag = el.querySelector('.hud-tag');
        tag.hidden = !card.tag;
        tag.textContent = card.tag || '';
        tag.className = `hud-tag ${card.tagClass || ''}`;
        el.querySelector('.hud-points').textContent =
            typeof card.points === 'number' ? card.points.toFixed(1) : card.points;
        // A new timer element restarts its animation
        el.querySelector('.hud-timer')?.remove();
        if (card.alert) {
            const timer = document.createElement('div');
            timer.className = 'hud-timer';
            el.append(timer);
        }
        el.classList.toggle('alert', Boolean(card.alert));
        el.classList.remove('enter');
        void el.offsetWidth;
        el.classList.add('enter');
    }

    function renderScore(hud, a, b) {
        const [scoreA, scoreB] = hud.querySelectorAll('.m1 .hud-scores span');
        const [barA, barB] = hud.querySelectorAll('.m1 .score-bar span');
        scoreA.textContent = a.toFixed(1);
        scoreB.textContent = b.toFixed(1);
        scoreA.classList.toggle('leading', a > b);
        scoreB.classList.toggle('leading', b > a);
        const share = a / (a + b) * 100;
        barA.style.width = `${share}%`;
        barB.style.width = `${100 - share}%`;
        const projectedA = a + remaining.a;
        const projectedB = b + remaining.b;
        const dot = hud.querySelector('.m1 .score-bar i');
        dot.style.left = `${projectedA / (projectedA + projectedB) * 100}%`;
        dot.style.setProperty('--team', projectedA > projectedB ? 'var(--cyan)' : 'var(--pink)');
    }

    if (!reducedMotion) {
        let step = 0;
        let touchdowns = 0;
        setInterval(() => {
            if (document.hidden) return;
            step = (step + 1) % cards.length;
            const card = cards[step];
            if (card.scores) touchdowns = (touchdowns + 1) % 3;
            huds.forEach(hud => {
                renderCard(hud, card);
                renderScore(hud, start.a + touchdowns * 6.4, start.b);
            });
        }, 4500);
    }

    // --- Live table: the page has the final table, the animation starts with the one before ---
    const table = document.querySelector('.table');
    const rows = [...table.querySelectorAll('.table-row')].map(el => {
        const [move, rank, , record, points] = el.children;
        const cells = { move, rank, record, points };
        const after = Object.fromEntries(Object.entries(cells).map(([key, cell]) => [key, cell.textContent]));
        return { el, cells, after, before: { move: '–', ...el.dataset } };
    });

    function setRow({ el, cells }, state, keys) {
        keys.forEach(key => { cells[key].textContent = state[key]; });
        if (!keys.includes('rank')) return;
        el.style.setProperty('--rank', state.rank);
        el.classList.toggle('same', state.move === '–');
        el.classList.toggle('up', state.move.startsWith('▲'));
    }

    const showBefore = () => rows.forEach(row => setRow(row, row.before, ['move', 'rank', 'record', 'points']));

    async function runTable() {
        while (true) {
            table.classList.remove('folded');
            await wait(1900);
            rows.forEach(row => setRow(row, row.after, ['record', 'points']));
            await wait(900);
            rows.forEach(row => setRow(row, row.after, ['move', 'rank']));
            await wait(6500);
            table.classList.add('folded');
            await wait(750);
            showBefore(); // Jumps back while only the header is visible
            await wait(150);
        }
    }

    if (!reducedMotion) {
        table.classList.add('folded');
        showBefore();
        const tableObserver = new IntersectionObserver((entries) => {
            if (entries.some(entry => entry.isIntersecting)) {
                tableObserver.disconnect();
                runTable();
            }
        }, { threshold: 0.3 });
        tableObserver.observe(table);
    }

    // --- Terminal typewriter ---
    const command = document.getElementById('terminal-command').textContent;
    const typed = document.getElementById('terminal-typed');
    const cursor = document.getElementById('terminal-cursor');
    const nextPrompt = document.getElementById('terminal-new-prompt');

    async function runTerminal() {
        while (true) {
            nextPrompt.hidden = true;
            cursor.hidden = false;
            typed.textContent = '';
            for (const char of command) {
                typed.textContent += char;
                await wait(70 + Math.random() * 60);
            }
            await wait(900);
            cursor.hidden = true;
            nextPrompt.hidden = false;
            await wait(5000);
        }
    }

    if (reducedMotion) {
        typed.textContent = command;
    } else {
        const terminalObserver = new IntersectionObserver((entries) => {
            if (entries.some(entry => entry.isIntersecting)) {
                terminalObserver.disconnect();
                runTerminal();
            }
        }, { threshold: 0.2 });
        terminalObserver.observe(document.querySelector('.terminal-container'));
    }

    // Copy button
    const copyBtn = document.getElementById('terminal-copy-btn');
    copyBtn.addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(command);
        } catch (err) {
            console.error('Failed to copy text: ', err);
            return;
        }
        copyBtn.textContent = 'Copied!';
        copyBtn.classList.add('copied');
        setTimeout(() => {
            copyBtn.textContent = 'Copy';
            copyBtn.classList.remove('copied');
        }, 2000);
    });

    // --- Install steps for Mac or Windows ---
    const tabs = [...document.querySelectorAll('.os-toggle [role="tab"]')];

    function selectTab(tab) {
        tabs.forEach(other => {
            const selected = other === tab;
            other.setAttribute('aria-selected', selected);
            other.tabIndex = selected ? 0 : -1;
            document.getElementById(other.getAttribute('aria-controls')).classList.toggle('inactive', !selected);
        });
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener('click', () => selectTab(tab));
        tab.addEventListener('keydown', (event) => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            const next = tabs[(index + 1) % tabs.length];
            selectTab(next);
            next.focus();
        });
    });

    if (/Windows/.test(navigator.userAgent)) selectTab(document.getElementById('tab-windows'));

    // Show the matching install steps after a click on a download
    ['mac', 'windows'].forEach(os => {
        document.getElementById(`download-${os}`).addEventListener('click', () => {
            selectTab(document.getElementById(`tab-${os}`));
            document.getElementById('install-guide').scrollIntoView();
        });
    });
});
